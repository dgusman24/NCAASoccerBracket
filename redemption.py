import base64
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import streamlit as st

ROOT = Path(__file__).parent
SETTINGS = ROOT / 'data/redemption/settings.json'
ROUNDS = ['Elite Eight', 'Final Four', 'Championship']

def compact(d):
    out = deepcopy(d)
    lookup = {g['id']: g for g in d['games']}
    out['games'] = [g for g in out['games'] if g['round'] >= 4]
    for g in out['games']:
        if g['round'] == 4:
            g['team1'], g['team2'] = [lookup[f]['winner'] for f in g['feeders']]
            g['feeders'] = []
        g['round'] -= 3
    out['picks'] = {}
    return out

def candidates(g, picks):
    return [g['team1'], g['team2']] if not g['feeders'] else [picks.get(f, '') for f in g['feeders']]

def merge_round(d, picks, r, new):
    games = [g for g in d['games'] if g['round'] == r]
    if set(new) != {g['id'] for g in games}:
        raise ValueError('Submit every game in this round.')
    for g in games:
        options = candidates(g, picks)
        if not all(options) or not new[g['id']] or new[g['id']] not in options:
            raise ValueError('Save the previous round and select valid winners first.')
    result = dict(picks, **new)
    for g in sorted(d['games'], key=lambda g:g['round']):
        if g['round'] > r and (not all(candidates(g,result)) or result.get(g['id']) not in candidates(g,result)):
            result.pop(g['id'], None)
    return result

class Store:
    def __init__(self):
        cfg = st.secrets['github']
        self.base = 'https://api.github.com/repos/' + cfg['repo'] + '/contents/'
        self.branch = cfg.get('branch','main')
        self.headers = {'Authorization':'Bearer '+cfg['token'], 'Accept':'application/vnd.github+json', 'X-GitHub-Api-Version':'2022-11-28'}
    def read(self,path,missing=False):
        res = requests.get(self.base+path,headers=self.headers,params={'ref':self.branch},timeout=15)
        if res.status_code == 404 and missing: return {}, None
        res.raise_for_status()
        obj=res.json()
        return json.loads(base64.b64decode(obj['content'])),obj['sha']
    def write(self,path,value,sha):
        body={'message':'Save redemption picks','branch':self.branch,'content':base64.b64encode(json.dumps(value,indent=2).encode()).decode()}
        if sha: body['sha']=sha
        res=requests.put(self.base+path,headers=self.headers,json=body,timeout=20)
        if res.status_code in (409,422): raise ValueError('Submission changed concurrently. Refresh and try again.')
        res.raise_for_status()

def path_for(gender,person):
    return f'data/redemption/{gender.lower()}/{person}.json'

def deadline(settings,gender):
    raw=settings.get(gender.lower())
    if not raw: return None
    dt=datetime.fromisoformat(raw)
    if dt.tzinfo is None: raise ValueError('Deadline must include a timezone offset.')
    return dt

def is_open(d, cutoff):
    return bool(cutoff and datetime.now(timezone.utc)<cutoff and all(all(candidates(g,{})) for g in d['games'] if g['round']==1) and not any(g['winner'] for g in d['games']))

def settings_page(gender):
    st.title('Redemption settings')
    st.caption('Local only. Commit and push settings.json after saving. Use Pacific time; set the first Elite Eight kickoff.')
    settings=json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    existing=deadline(settings,gender)
    local=existing.astimezone(ZoneInfo('America/Los_Angeles')) if existing else datetime.now(ZoneInfo('America/Los_Angeles'))
    with st.form('redemption-deadline'):
        day=st.date_input('Kickoff date',local.date())
        time=st.time_input('Kickoff time (Pacific)',local.time().replace(second=0,microsecond=0))
        if st.form_submit_button('Save deadline locally'):
            settings[gender.lower()]=datetime.combine(day,time,ZoneInfo('America/Los_Angeles')).isoformat()
            SETTINGS.parent.mkdir(parents=True,exist_ok=True)
            SETTINGS.write_text(json.dumps(settings,indent=2))
            st.success('Saved. Push data/redemption/settings.json to GitHub.')

def render(page,gender,d,score_table,tournament_bracket,display_round):
    st.title(f'{gender}’s {page}')
    try:
        store=Store()
        settings,_=store.read('data/redemption/settings.json')
        actual,_=store.read(f'data/{gender.lower()}.json')
        rd=compact(actual)
        cutoff=deadline(settings,gender)
        opened=is_open(rd,cutoff)
        st.caption('Deadline: '+(cutoff.astimezone(ZoneInfo('America/Los_Angeles')).strftime('%b %d, %Y at %I:%M %p %Z') if cutoff else 'Not configured'))
        if page=='Submit Redemption Picks':
            person=st.selectbox('Participant',rd['participants'])
            path=path_for(gender,person)
            record,sha=store.read(path,missing=True)
            picks=record.get('picks',{})
            st.write(f'{len(picks)}/7 predictions saved')
            if not opened: st.warning('Submissions are closed or not yet configured.')
            else: st.info('Save each round separately. All seven picks must be saved before the deadline. Changing earlier picks may clear later picks.')
            for r,tab in enumerate(st.tabs(ROUNDS),1):
                with tab:
                    games=[g for g in rd['games'] if g['round']==r]
                    if not all(all(candidates(g,picks)) for g in games):
                        st.info('Save the previous round first (or wait for the final eight teams).')
                        continue
                    with st.form(f'red-{gender}-{person}-{r}-{sha}'):
                        new={}
                        for g in games:
                            opts=['— Select winner —']+candidates(g,picks)
                            old=picks.get(g['id'])
                            new[g['id']]=st.selectbox(' vs '.join(opts[1:]),opts,index=opts.index(old) if old in opts else 0,disabled=not opened)
                        if st.form_submit_button('Save '+ROUNDS[r-1],disabled=not opened):
                            fresh, fresh_sha=store.read(path,missing=True)
                            if fresh_sha!=sha: raise ValueError('Picks changed since this page loaded. Refresh and try again.')
                            current,_=store.read(f'data/{gender.lower()}.json')
                            config,_=store.read('data/redemption/settings.json')
                            current=compact(current)
                            updated=merge_round(current,fresh.get('picks',{}),r,new)
                            if not is_open(current,deadline(config,gender)): raise ValueError('Submission deadline passed or games have started.')
                            store.write(path,{'picks':updated,'updated_at':datetime.now(timezone.utc).isoformat()},fresh_sha)
                            st.rerun()
            return
        for person in rd['participants']:
            record,_=store.read(path_for(gender,person),missing=True)
            rd['picks'][person]=record.get('picks',{})
        if opened or not cutoff:
            st.info('Picks are hidden in this view until submissions close. Public GitHub files remain accessible.')
            st.dataframe([{'Participant':p,'Picks saved':len(rd['picks'][p])} for p in rd['participants']],hide_index=True)
            return
        if page=='Redemption Leaderboard':
            st.dataframe(score_table(rd),hide_index=True,use_container_width=True)
            st.caption('Elite Eight: 10 points · Final Four: 20 · Championship: 40. Maximum 120.')
        else:
            person=st.selectbox('Participant',rd['participants'])
            a,b=st.tabs(['Tournament Bracket','All picks table'])
            with a: tournament_bracket(rd,person,round_names=ROUNDS)
            with b: display_round(rd,person,round_names=ROUNDS)
    except (KeyError,FileNotFoundError):
        st.error('Redemption setup is incomplete. Configure GitHub secrets and upload settings.json.')
    except requests.RequestException:
        st.error('GitHub request failed. Check repository access, token permissions and connection; then refresh.')
    except ValueError as e:
        st.error(str(e))
