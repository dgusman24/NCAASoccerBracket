"""Exact remaining-outcome analysis for single-elimination brackets."""
from itertools import product
import pandas as pd


def enumerate_bracket(data, people):
    games = sorted(data['games'], key=lambda g: g['round'])
    picks = [data['picks'].get(p, {}) if p in data['participants'] else {} for p in people]
    states = [({}, (0,) * len(people), ())]
    for g in games:
        gid = g['id']
        next_states = []
        for winners, scores, path in states:
            teams = list(dict.fromkeys([t for t in (g['team1'], g['team2']) if t] + [winners[f] for f in g['feeders']]))
            if len(teams) != 2:
                raise ValueError(f'{gid}: expected two teams')
            actual = g['winner']
            for winner in ([actual] if actual else teams):
                if winner not in teams:
                    continue
                new_scores = tuple(s + (10 * 2**(g['round']-1) if p.get(gid) == winner else 0) for s,p in zip(scores,picks))
                result = (data['gender'], g['round'], gid, ' vs '.join(teams), winner)
                next_states.append(({**winners, gid:winner}, new_scores, path + (() if actual else (result,))))
        states = next_states
    if not states:
        raise ValueError('Recorded winners are inconsistent with the bracket.')
    return [(scores,path) for _,scores,path in states]


def analyze(datasets):
    people = list(dict.fromkeys(p for d in datasets for p in d['participants']))
    pending = sum(not g['winner'] for d in datasets for g in d['games'])
    if pending > 16:
        raise ValueError('Scenario analysis opens when 16 or fewer games remain across the selected tournaments.')
    current = [sum(10 * 2**(g['round']-1) for d in datasets if p in d['participants'] for g in d['games'] if g['winner'] and d['picks'].get(p,{}).get(g['id']) == g['winner']) for p in people]
    stats = [dict(best=len(people), worst=1, outright=False, count=0, paths=[], required=None) for p in people]
    total = 0
    for combination in product(*(enumerate_bracket(d,people) for d in datasets)):
        total += 1
        scores = tuple(map(sum,zip(*(s for s,_ in combination))))
        path = tuple(r for _,rows in combination for r in rows)
        winners = {(r[0],r[1],r[2],r[4]) for r in path}
        for i,s in enumerate(scores):
            rank = 1 + sum(x>s for x in scores)
            a = stats[i]
            a['worst'] = max(a['worst'],rank)
            a['outright'] |= rank == 1 and scores.count(s)==1
            if rank < a['best'] or a['count']==0:
                a.update(best=rank,count=0,paths=[],required=set(winners))
            if rank == a['best']:
                a['count'] += 1
                a['required'].intersection_update(winners)
                if len(a['paths']) < 100:
                    a['paths'].append((scores,path))
    rows = [dict(Participant=p, **{'Current rank':1+sum(x>current[i] for x in current),'Best finish':a['best'],'Worst finish':a['worst'],'Outright win':'Yes' if a['outright'] else 'No','Best-finish scenarios':a['count']}) for i,(p,a) in enumerate(zip(people,stats))]
    return people, rows, stats, total


def render(datasets, key):
    import streamlit as st
    st.divider()
    st.subheader('Best Possible Finish & Scenarios')
    try:
        people, rows, stats, total = st.cache_data(show_spinner=False, max_entries=16)(analyze)(datasets)
    except ValueError as e:
        st.info(str(e))
        return
    st.caption(f'{total:,} valid remaining outcomes analyzed. Equal points share a rank; original brackets only. Scenario counts are not probabilities.')
    st.dataframe(pd.DataFrame(rows).sort_values(['Current rank','Participant']).style.set_properties(subset=['Best finish'], **{'color':'#19bb91','font-weight':'bold'}),hide_index=True,use_container_width=True)
    person = st.selectbox('Path to your best finish',people,key=key+'-person')
    a = stats[people.index(person)]
    st.markdown(f"**{person}: best finish #{a['best']}** — {a['count']:,} valid outcomes")
    names = ['First round','Second round','Third round','Quarterfinals','Semifinals','Championship']
    if a['required']:
        st.markdown('**Required results in every best-finish scenario**')
        st.dataframe(pd.DataFrame([{'Tournament':g,'Round':names[r-1],'Game':gid,'Required winner':w} for g,r,gid,w in sorted(a['required'])]),hide_index=True,use_container_width=True)
    else:
        st.caption('No individual remaining winner is required in every best-finish scenario.')
    st.caption('Required results alone may not be sufficient; each complete path below guarantees the displayed best rank.')
    idx = st.selectbox('Complete best-finish scenario',range(len(a['paths'])),format_func=lambda i:f'Scenario {i+1}',key=key+'-path-'+person)
    if a['count']>len(a['paths']):
        st.caption('Showing the first 100 valid paths; rankings and required results use all outcomes.')
    scores,path = a['paths'][idx]
    if path:
        st.dataframe(pd.DataFrame([{'Tournament':g,'Round':names[r-1],'Game':gid,'Matchup':m,'Winner needed':w} for g,r,gid,m,w in path]),hide_index=True,use_container_width=True)
    else:
        st.success('All tournament results are final.')
    with st.expander('Projected final standings for this scenario'):
        st.dataframe(pd.DataFrame([{'Rank':1+sum(x>s for x in scores),'Participant':p,'Final points':s} for p,s in zip(people,scores)]).sort_values(['Rank','Participant']),hide_index=True,use_container_width=True)
