import argparse, json, re, unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent

def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    s = re.sub(r'\bst\.?\b', 'state', s)
    return re.sub(r'[^a-z0-9]', '', s)

def candidates(g, lookup):
    return [t for t in (g['team1'], g['team2']) if t] + [lookup[f]['winner'] for f in g['feeders'] if lookup[f]['winner']]

def apply(d, records, min_round=4):
    lookup = {g['id']: g for g in d['games']}
    changes = []
    for g in sorted(d['games'], key=lambda g:g['round']):
        if g['round'] < min_round or g['winner']: continue
        teams = candidates(g, lookup)
        if len(teams) != 2: continue
        matches = set()
        for row in records:
            if str(row.get('gameState','')).lower() != 'final': continue
            sides = [row.get(k,{}) for k in ('home','away')]
            names = [{norm(v) for v in s.get('names',{}).values() if isinstance(v,str) and v} for s in sides]
            mapped = [[t for t in teams if norm(t) in n] for n in names]
            if any(len(m)!=1 for m in mapped) or mapped[0]==mapped[1]: continue
            if not (row.get('championshipId') or row.get('championshipGame') or row.get('bracketId')): continue
            winners = [i for i,s in enumerate(sides) if s.get('winner') is True or str(s.get('winner')).lower()=='true']
            if len(winners)==1: matches.add(mapped[winners[0]][0])
        if len(matches)==1:
            winner = matches.pop(); g['winner']=winner; changes.append((g['id'],winner))
        elif matches: print('Conflicting results:',g['id'])
        else: print('No verified final:',g['id'],teams)
    return changes

def main():
    p=argparse.ArgumentParser(); p.add_argument('--write',action='store_true'); p.add_argument('--days',type=int,default=3); a=p.parse_args()
    today=datetime.now(ZoneInfo('America/New_York')).date()
    failures=[]
    for gender, sport, min_round in [('men','soccer-men',4), ('women','soccer-women',4), ('volleyball','volleyball-women',1)]:
        path=ROOT/'data'/f'{gender}.json'; d=json.loads(path.read_text()); year=d['year']; records=[]
        for n in range(a.days):
            day=today-timedelta(days=n)
            if not date(year,11,28)<=day<=date(year,12,31): continue
            url=f'https://ncaa-api.henrygd.me/scoreboard/{sport}/d1/{day:%Y/%m/%d}'
            try:
                with urlopen(Request(url,headers={'User-Agent':'CollegeCupPickem/1.0'}),timeout=30) as r: payload=json.load(r)
                records.extend(x['game'] for x in payload['games'])
            except (OSError, ValueError, KeyError) as e:
                print(f'Fetch failed: {sport} {day}: {e}'); failures.append(url); continue
            import time; time.sleep(0.5)
        changes=apply(d,records,min_round); print(gender,changes)
        if changes and a.write:
            d['updated_at']=datetime.now(timezone.utc).isoformat(timespec='seconds'); path.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')
    if failures: raise SystemExit('Some scoreboard requests failed; inspect logs before retrying.')
if __name__=='__main__': main()
