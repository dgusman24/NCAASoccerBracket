import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
import requests
from redemption import Store, candidates

ROOT=Path(__file__).parent
PATH='data/volleyball.json'
ROUNDS=['First Round','Second Round','Sweet Sixteen','Elite Eight','Final Four','Championship']

def opened(d):
    cutoff=datetime.fromisoformat(d['deadline'])
    return cutoff.tzinfo is not None and datetime.now(timezone.utc)<cutoff and not any(g['winner'] for g in d['games'])

def merge(d,picks,r,new):
    games=[g for g in d['games'] if g['round']==r]
    if set(new)!={g['id'] for g in games}: raise ValueError('Invalid round.')
    if any(not picks.get(g['id']) for g in d['games'] if g['round']<r): raise ValueError('Complete previous rounds first.')
    result=dict(picks)
    for g in games:
        v=new[g['id']]; opts=candidates(g,picks)
        if v and (not all(opts) or v not in opts): raise ValueError('Invalid selection.')
        if v: result[g['id']]=v
        else: result.pop(g['id'],None)
    for g in sorted(d['games'],key=lambda g:g['round']):
        if g['round']>r and (not all(candidates(g,result)) or result.get(g['id']) not in candidates(g,result)):
            result.pop(g['id'],None)
    return result

def render(editor,score_table,bracket,table,participants_for,game_map):
    st.title('🏐 2026 Women’s Volleyball')
    pages=['Submit Picks','Leaderboard','Actual Bracket','Participant Picks']
    if editor: pages+=['Admin / Enter Results','Deadline Settings']
    page=st.sidebar.radio('Navigate',pages,key='vb-page')
    try:
        if page in ['Admin / Enter Results','Deadline Settings']:
            d=json.loads((ROOT/PATH).read_text())
            if page=='Deadline Settings':
                local=datetime.fromisoformat(d['deadline']).astimezone(ZoneInfo('America/Los_Angeles'))
                with st.form('vb-deadline'):
                    day=st.date_input('Deadline date',local.date()); time=st.time_input('Pacific time',local.time())
                    if st.form_submit_button('Save deadline locally'):
                        d['deadline']=datetime.combine(day,time,ZoneInfo('America/Los_Angeles')).isoformat(); (ROOT/PATH).write_text(json.dumps(d,indent=2)); st.success('Saved locally. Commit and push data/volleyball.json.')
                return
            r=st.selectbox('Round',range(1,7),format_func=lambda r:ROUNDS[r-1]); lookup=game_map(d)
            with st.form('vb-results-'+str(r)):
                new={}
                for g in d['games']:
                    if g['round']!=r: continue
                    opts=['']+participants_for(g,lookup,{})
                    new[g['id']]=st.selectbox(g['id']+' · '+g['region'],opts,index=opts.index(g['winner']) if g['winner'] in opts else 0,format_func=lambda x:x or 'Pending')
                if st.form_submit_button('Save results locally'):
                    for g in d['games']:
                        if g['id'] in new: g['winner']=new[g['id']]
                        elif g['round']>r and g['winner'] not in participants_for(g,lookup,{}): g['winner']=''
                    (ROOT/PATH).write_text(json.dumps(d,indent=2)); st.success('Saved locally. Commit and push data/volleyball.json.')
            return
        store=Store(); d,_=store.read(PATH); active=opened(d)
        st.caption('Deadline: '+datetime.fromisoformat(d['deadline']).astimezone(ZoneInfo('America/Los_Angeles')).strftime('%b %d at %I:%M %p %Z'))
        if page=='Actual Bracket':
            st.link_button('Official NCAA bracket','https://www.ncaa.com/brackets/volleyball-women/d1/2026'); a,b=st.tabs(['Bracket','Results'])
            with a: bracket(d,round_names=ROUNDS)
            with b: table(d,round_names=ROUNDS)
            return
        if page=='Submit Picks':
            person=st.selectbox('Participant',d['participants']); path=f'data/volleyball_picks/{person}.json'; record,sha=store.read(path,missing=True); picks=record.get('picks',{})
            st.progress(len(picks)/63,text=f'{len(picks)}/63 predictions saved'); st.info('Save each round before advancing. Partial rounds can be saved. All picks lock at the deadline.' if active else 'Submissions closed.')
            for r,tab in enumerate(st.tabs(ROUNDS),1):
                with tab:
                    if any(not picks.get(g['id']) for g in d['games'] if g['round']<r): st.info('Complete and save earlier rounds first.'); continue
                    with st.form(f'vb-{person}-{r}-{sha}'):
                        new={}; last=None
                        for g in d['games']:
                            if g['round']!=r: continue
                            if g['region']!=last: st.subheader(g['region']); last=g['region']
                            opts=['']+candidates(g,picks); old=picks.get(g['id'],'')
                            new[g['id']]=st.selectbox(' vs '.join(opts[1:]),opts,index=opts.index(old) if old in opts else 0,format_func=lambda x:x or 'Select winner',key=f'vb-{person}-{g["id"]}-{sha}',disabled=not active)
                        if st.form_submit_button('Save '+ROUNDS[r-1],disabled=not active):
                            fresh,fsha=store.read(path,missing=True); current,_=store.read(PATH)
                            if fsha!=sha: raise ValueError('Picks changed. Refresh and retry.')
                            updated=merge(current,fresh.get('picks',{}),r,new)
                            if not opened(current): raise ValueError('Submissions closed.')
                            store.write(path,{'picks':updated,'updated_at':datetime.now(timezone.utc).isoformat()},fsha); st.rerun()
            return
        for person in d['participants']:
            record,_=store.read(f'data/volleyball_picks/{person}.json',missing=True); d['picks'][person]=record.get('picks',{})
        if active:
            st.info('Predictions hidden in this view until the deadline.'); st.dataframe([{'Participant':p,'Picks saved':len(v)} for p,v in d['picks'].items()],hide_index=True); return
        if page=='Leaderboard':
            board=score_table(d); st.dataframe(board,hide_index=True); st.bar_chart(board.set_index('Participant')['Points']); st.caption('Maximum 1,920 points.')
        else:
            person=st.selectbox('Participant',d['participants']); a,b=st.tabs(['Bracket','All picks'])
            with a: bracket(d,person,round_names=ROUNDS)
            with b: table(d,person,round_names=ROUNDS)
    except (requests.RequestException,KeyError,ValueError,FileNotFoundError) as e:
        st.error(str(e) if isinstance(e,ValueError) else 'Unable to load volleyball data. Check GitHub secrets, repository access and files.')
