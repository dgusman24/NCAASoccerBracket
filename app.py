import json
import os
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from html import escape
import redemption
import volleyball
import scenarios

ROOT=Path(__file__).parent
DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
PDFS=ROOT/'pdfs'
# Viewer mode is the safe default for any public deployment.
# Run locally with PICKEM_MODE=editor to enable all editing features.
EDITOR_MODE = os.environ.get('PICKEM_MODE', 'viewer').strip().lower() == 'editor'
ROUND=['First round','Second round','Third round','Quarterfinals','Semifinals','Championship']
PEOPLE=['Jamie','Goga','Flaujae','Emma','Dom','Johnnie','Brycen','Jacie']
NCAA={'Men':'https://www.ncaa.com/sports/soccer-men/d1','Women':'https://www.ncaa.com/sports/soccer-women/d1'}
st.set_page_config(page_title='NCAA Bracket Challenge 2026',page_icon='🏆',layout='wide')
# st.markdown('''<style>.stApp{background:#0c1525;color:#ffffff}[data-testid="stSidebar"]{background:#142239}.block-container{padding-top:1.5rem}h1,h2,h3{color:#f1f5f9!important}</style>''',unsafe_allow_html=True)

st.markdown("""
<style>
/* Main app background */
.stApp {
    background-color: #0c1525;
    color: #ffffff;
}

/* Sidebar background */
[data-testid="stSidebar"] {
    background-color: #142239;
}

/* All standard text and labels */
.stApp p,
.stApp label,
.stApp small,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp h5,
.stApp h6 {
    color: #ffffff !important;
}

/* Metric labels: Participants, Games, Points, etc. */
[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] * {
    color: #ffffff !important;
}

/* Metric values: 8, 47, 190, etc. */
[data-testid="stMetricValue"],
[data-testid="stMetricValue"] * {
    color: #ffffff !important;
}

/* Selectbox and radio labels */
[data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] *,
[data-testid="stRadio"] label,
[data-testid="stRadio"] label * {
    color: #ffffff !important;
}

/* Dropdown selected values should stay dark on white */
[data-baseweb="select"] [role="combobox"],
[data-baseweb="select"] [role="combobox"] * {
    color: #202020 !important;
}

/* Sidebar text */
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label {
    color: #ffffff !important;
}

/* Main page spacing */
.block-container {
    padding-top: 1.5rem;
}
            /* NCAA homepage link button */
.stLinkButton a {
    background-color: #d8344b !important;
    color: #ffffff !important;
    border: 1px solid #d8344b !important;
    border-radius: 10px !important;
}

/* Keep button text white */
.stLinkButton a *,
.stLinkButton a p {
    color: #ffffff !important;
}

/* Hover effect */
.stLinkButton a:hover {
    background-color: #b7253b !important;
    border-color: #b7253b !important;
}
</style>
""", unsafe_allow_html=True)


def load(g):return json.loads((DATA/f'{g.lower()}.json').read_text())
def save(g,d):
    if not EDITOR_MODE:
        raise PermissionError('This deployment is read-only. Changes can only be saved in local editor mode.')
    d['updated_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
    (DATA/f'{g.lower()}.json').write_text(json.dumps(d,indent=2,ensure_ascii=False))
def points(r):return 10*2**(r-1)
def game_map(d):return {g['id']:g for g in d['games']}
def participants_for(g,lookup,cache):
    if g['id'] in cache:return cache[g['id']]
    if not g['feeders']:result=[x for x in (g['team1'],g['team2']) if x]
    else:
        result=([g['team1']] if g['team1'] else [])
        for feed in g['feeders']:
            source=lookup[feed]
            if source['winner']:result.append(source['winner'])
    cache[g['id']]=result
    return result

def all_teams(g,lookup,cache):
    if not g['feeders']:return [g['team1'],g['team2']]
    out=([g['team1']] if g['team1'] else [])
    for feeder in g['feeders']:
        for team in all_teams(lookup[feeder],lookup,cache):
            if team not in out:out.append(team)
    return out

def pick_candidates(g,lookup,picks):
    if not g['feeders']:return [g['team1'],g['team2']]
    out=[g['team1']] if g['team1'] else []
    for feeder in g['feeders']:
        team=picks.get(feeder)
        if team and team not in out:out.append(team)
    return out


def possible_teams(g, lookup):
    # A completed game can only advance its actual winner
    if g['winner']:
        return {g['winner']}

    teams = {
        team for team in (g['team1'], g['team2'])
        if team
    }

    # Check which teams can still advance from feeder games
    for feeder_id in g['feeders']:
        teams.update(possible_teams(lookup[feeder_id], lookup))

    return teams


def score_table(d):
    rows = []
    lookup = game_map(d)

    for person in d['participants']:
        picks = d['picks'].get(person, {})

        correct = 0
        score = 0
        remaining = 0

        for g in d['games']:
            pick = picks.get(g['id'], '')

            if not pick:
                continue

            if g['winner']:
                if pick == g['winner']:
                    correct += 1
                    score += points(g['round'])

            elif pick in possible_teams(g, lookup):
                remaining += points(g['round'])

        rows.append({
            'Participant': person,
            'Points': score,
            'Points remaining': remaining,
            'Max possible score': score + remaining,
            'Correct': correct,
            'Picks entered': sum(bool(v) for v in picks.values())
        })

    return pd.DataFrame(rows).sort_values(
        ['Points', 'Correct', 'Participant'],
        ascending=[False, False, True]
    ).reset_index(drop=True)


def overall_score_table():
    men = score_table(load('Men'))
    women = score_table(load('Women'))

    men = men.rename(columns={
        'Points': "Men's Points",
        'Points remaining': "Men's Remaining",
        'Max possible score': "Men's Max",
        'Correct': "Men's Correct"
    })

    women = women.rename(columns={
        'Points': "Women's Points",
        'Points remaining': "Women's Remaining",
        'Max possible score': "Women's Max",
        'Correct': "Women's Correct"
    })

    combined = men.merge(
        women,
        on='Participant',
        how='outer'
    ).fillna(0)

    combined['Total Points'] = (
        combined["Men's Points"] +
        combined["Women's Points"]
    )

    combined['Points Remaining'] = (
        combined["Men's Remaining"] +
        combined["Women's Remaining"]
    )

    combined['Max Possible Score'] = (
        combined["Men's Max"] +
        combined["Women's Max"]
    )

    combined['Correct Picks'] = (
        combined["Men's Correct"] +
        combined["Women's Correct"]
    )

    combined = combined.sort_values(
        ['Total Points', 'Correct Picks', 'Participant'],
        ascending=[False, False, True]
    ).reset_index(drop=True)

    combined.insert(
        0, 'Rank',
        combined['Total Points'].rank(
            method='min', ascending=False
        ).astype(int)
    )

    return combined[[
        'Rank',
        'Participant',
        "Men's Points",
        "Women's Points",
        'Total Points',
        'Points Remaining',
        'Max Possible Score',
        'Correct Picks'
    ]]


def pdf_view(person,gender):
    path=PDFS/f'{person}_{gender.lower()}_bracket.pdf'
    if path.exists():
        st.download_button('📄 Download original submitted PDF',path.read_bytes(),file_name=path.name,mime='application/pdf')
    # else:st.warning('Original PDF not found')


def status(g, p, lookup):
    if not p:
        return 'Not entered'

    if g['winner']:
        return '✅ Correct' if g['winner'] == p else '❌ Incorrect'

    if p not in possible_teams(g, lookup):
        return '❌ Incorrect — Eliminated'

    return '⏳ Awaiting result'


def display_round(d, person=None, round_names=ROUND):
    picks = d['picks'].get(person, {}) if person else {}
    lookup = game_map(d)

    def get_matchup(g):
        teams = []

        # Include teams already assigned to the game
        if g.get('team1'):
            teams.append(g['team1'])
        if g.get('team2'):
            teams.append(g['team2'])

        # Fill remaining positions from previous-round winners
        for feeder_id in g.get('feeders', []):
            feeder = lookup.get(feeder_id)
            if feeder:
                winner = feeder.get('winner', '')
                if winner:
                    teams.append(winner)
                else:
                    teams.append('TBD')

        # Make sure every game has two slots
        while len(teams) < 2:
            teams.append('TBD')

        return f"{teams[0]} vs {teams[1]}"

    rows = []

    for g in d['games']:
        rows.append({
            'Round': round_names[g['round'] - 1],
            'Game': g['id'],
            'Match': get_matchup(g),
            'Actual winner': g['winner'] or 'Pending',
            **({
                'Prediction': picks.get(g['id'], '—'),
                # 'Status': status(g, picks.get(g['id']))
                'Status': status(g, picks.get(g['id']), lookup)
            } if person else {})
        })

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        use_container_width=True,
        height=540
    )


def tournament_bracket(d, person=None, round_names=ROUND):
    lookup = game_map(d)
    picks = d['picks'].get(person, {}) if person else {}

    card_width = 210
    card_height = 76
    column_gap = 45
    row_gap = 20
    top = 65
    left = 20

    positions = {}
    connectors = []
    cards = []
    headings = []

    # Determine the teams in each matchup
    def matchup(g):
        teams = [
            t for t in (g['team1'], g['team2']) if t
        ]

        for feeder_id in g['feeders']:
            if person:
                team = picks.get(feeder_id, '')
            else:
                team = lookup[feeder_id]['winner']

            teams.append(team or 'TBD')

        while len(teams) < 2:
            teams.append('TBD')

        return teams[:2]

    # Position each game in its round
    for r in range(1, len(round_names)+1):
        games = [
            g for g in d['games'] if g['round'] == r
        ]

        x = left + (r - 1) * (card_width + column_gap)

        headings.append(f'''
            <text x="{x + card_width / 2}" y="25"
                  fill="#ffffff" font-size="16"
                  font-weight="bold" text-anchor="middle">
                {round_names[r - 1]}
            </text>
            <text x="{x + card_width / 2}" y="44"
                  fill="#94a3b8" font-size="12"
                  text-anchor="middle">
                {points(r)} points
            </text>
        ''')

        for i, g in enumerate(games):
            feeders = g['feeders']

            if not feeders:
                y = top + i * (card_height + row_gap)
            else:
                y = sum(
                    positions[f][1] for f in feeders
                ) / len(feeders)

            positions[g['id']] = (x, y)

    # Draw connections between games
    for g in d['games']:
        x, y = positions[g['id']]

        for feeder_id in g['feeders']:
            fx, fy = positions[feeder_id]

            start_x = fx + card_width
            start_y = fy + card_height / 2
            end_x = x
            end_y = y + card_height / 2
            middle_x = (start_x + end_x) / 2

            connectors.append(f'''
                <path
                    d="M {start_x} {start_y}
                       H {middle_x}
                       V {end_y}
                       H {end_x}"
                    fill="none"
                    stroke="#64748b"
                    stroke-width="1.5"
                />
            ''')

    # Draw the matchup cards
    for g in d['games']:
        x, y = positions[g['id']]
        teams = matchup(g)

        winner = g['winner']
        pick = picks.get(g['id'], '') if person else winner

        border_color = '#475569'

        if person:
            pick_status = status(g, pick, lookup)

            if pick_status.startswith('✅'):
                border_color = '#19bb91'
            elif pick_status.startswith('❌'):
                border_color = '#f07079'
            elif pick:
                border_color = '#4c90e8'

        elif winner:
            border_color = '#19bb91'

        cards.append(f'''
            <rect x="{x}" y="{y}"
                  width="{card_width}"
                  height="{card_height}"
                  rx="6"
                  fill="#192943"
                  stroke="#35465e"/>

            <rect x="{x}" y="{y}"
                  width="5" height="{card_height}"
                  rx="2"
                  fill="{border_color}"/>

            <text x="{x + 13}" y="{y + 13}"
                  fill="#94a3b8" font-size="10">
                {escape(g['id'])}
            </text>
        ''')

        # Draw both teams
        for i, team in enumerate(teams):
            text_y = y + 31 + i * 22

            selected = team == pick and team != 'TBD'

            if selected:
                text_color = border_color
                weight = 'bold'
                marker = '● '
            else:
                text_color = '#ffffff'
                weight = 'normal'
                marker = ''

            if team == 'TBD':
                text_color = '#94a3b8'

            cards.append(f'''
                <text x="{x + 13}" y="{text_y}"
                      fill="{text_color}"
                      font-size="13"
                      font-weight="{weight}">
                    {escape(marker + team)}
                </text>
            ''')

        cards.append(f'''
            <line x1="{x + 12}" y1="{y + 38}"
                  x2="{x + card_width - 12}" y2="{y + 38}"
                  stroke="#35465e"/>
        ''')

        # Show actual winner on participant brackets
        if person:
            result = f"Actual: {winner or 'Pending'}"
        else:
            result = f"Winner: {winner or 'Pending'}"

        cards.append(f'''
            <text x="{x + 13}" y="{y + 68}"
                  fill="#cbd5e1" font-size="10">
                {escape(result)}
            </text>
        ''')

    width = left * 2 + len(round_names) * card_width + (len(round_names)-1) * column_gap

    height = int(
        max(y for x, y in positions.values())
        + card_height + 30
    )

    html = f'''
        <div style="
            background:#0c1525;
            overflow:auto;
            width:100%;
            height:{min(height+10,780)}px;
            border:1px solid #35465e;
            border-radius:8px;
        ">
            <svg xmlns="http://www.w3.org/2000/svg"
                 width="{width}"
                 height="{height}"
                 style="font-family:Arial,sans-serif;">

                {''.join(headings)}
                {''.join(connectors)}
                {''.join(cards)}

            </svg>
        </div>
    '''

    components.html(html, height=min(height+30,800), scrolling=False)


def graphic(d, person):
    picks = d['picks'].get(person, {})
    lookup = game_map(d)

    st.caption(
        'Green = correct · Red = incorrect or eliminated · '
        'Blue = pending · White = not entered'
    )

    for r in range(1, 7):
        with st.expander(
            f'{ROUND[r-1]} — {points(r)} points per correct pick',
            expanded=r == 6
        ):
            games = [g for g in d['games'] if g['round'] == r]
            cols = st.columns(2 if len(games) > 1 else 1)

            for i, g in enumerate(games):
                pick = picks.get(g['id'], '')
                pick_status = status(g, pick, lookup)

                if not pick:
                    color = '#ffffff'
                elif pick_status.startswith('✅'):
                    color = '#19bb91'
                elif pick_status.startswith('❌'):
                    color = '#f07079'
                else:
                    color = '#4c90e8'

                cols[i % len(cols)].markdown(
                    f'''
                    <div style="
                        background:#192943;
                        color:#ffffff;
                        border-left:5px solid {color};
                        padding:11px;
                        margin:6px 0;
                        border-radius:8px">
                        <small>{g['id']} · {g['region']}</small><br>
                        <b>{pick or 'Pick not entered'}</b><br>
                        <small>
                            Actual: {g['winner'] or 'Pending'}
                            · {pick_status}
                        </small>
                    </div>
                    ''',
                    unsafe_allow_html=True
                )


st.sidebar.title('🏆 NCAA Bracket Challenge')
sport=st.sidebar.radio('Sport',['Soccer','Women’s Volleyball'])
if sport=='Women’s Volleyball':
    volleyball.render(EDITOR_MODE, score_table, tournament_bracket, display_round, participants_for, game_map)
    st.stop()
gender=st.sidebar.radio('Tournament',['Men','Women'],horizontal=True)
d=load(gender)
pages=['Overall Leaderboard','Home','Leaderboard','Actual Bracket','Participant Picks']
redemption_pages=['Submit Redemption Picks','Redemption Leaderboard','View Redemption Brackets']
if EDITOR_MODE:
    pages.append('Admin / Enter Results')
    redemption_pages.append('Redemption Settings')
if 'soccer_page' not in st.session_state:
    st.session_state.soccer_page='Overall Leaderboard'
def choose_soccer_page(key):
    st.session_state.soccer_page=st.session_state[key]
    other='redemption_nav' if key=='original_nav' else 'original_nav'
    st.session_state[other]=None
st.sidebar.markdown('### Original Brackets')
st.sidebar.radio('Original navigation',pages,index=pages.index(st.session_state.soccer_page) if st.session_state.soccer_page in pages else None,key='original_nav',on_change=choose_soccer_page,args=('original_nav',),label_visibility='collapsed')
st.sidebar.divider()
st.sidebar.markdown('### Redemption')
st.sidebar.radio('Redemption navigation',redemption_pages,index=redemption_pages.index(st.session_state.soccer_page) if st.session_state.soccer_page in redemption_pages else None,key='redemption_nav',on_change=choose_soccer_page,args=('redemption_nav',),label_visibility='collapsed')
page=st.session_state.soccer_page
st.sidebar.caption('2026 NCAA Division I Soccer · ' + ('Local editor' if EDITOR_MODE else 'Original brackets read-only'))

if page=='Overall Leaderboard':
    st.title('🏆 Overall Soccer Leaderboard')
    st.caption('Combined Men’s and Women’s NCAA Soccer Bracket Challenge')

    overall = overall_score_table()

    if not overall.empty:
        leader = overall.iloc[0]

        a, b, c = st.columns(3)

        a.metric(
            'Current Leader',
            leader['Participant']
        )

        b.metric(
            'Leading Score',
            int(leader['Total Points'])
        )

        c.metric(
            'Highest Possible Score',
            int(overall['Max Possible Score'].max())
        )

    st.subheader('Combined Standings')

    st.dataframe(
        overall.style.format(precision=0).set_properties(
            subset=['Total Points'],
            **{
                'color': '#19bb91',
                'font-weight': 'bold'
            }
        ),
        hide_index=True,
        use_container_width=True
    )

    st.caption(
        'Total points combine both original soccer brackets. '
        'Maximum possible scores include earned points '
        'and all remaining achievable points.'
    )

    scenarios.render([load('Men'), load('Women')], 'overall')

elif page=='Home':
    st.title('⚽ 2026 College Cup Pick’em')
    st.subheader(f'{gender}’s Tournament')
    a,b,c=st.columns(3)
    a.metric('Participants',len(d['participants']))
    b.metric('Games',len(d['games']))
    c.metric('Results entered',sum(bool(g['winner']) for g in d['games']))
    st.subheader('🏆 Standings')
    st.dataframe(score_table(d),hide_index=True,use_container_width=True)
    st.caption('Predictions and results reflect the latest published data. Some participant picks may still need transcription.')

elif page=='Leaderboard':
    st.title(f'🏆 {gender}’s Leaderboard')
    board=score_table(d)
    st.dataframe(board,hide_index=True,use_container_width=True)
    st.bar_chart(board.set_index('Participant')['Points'])
    st.caption('A pick earns points only when the corresponding actual game has a recorded winner. Missing picks earn zero until entered.')

    scenarios.render([d], gender)

elif page == 'Actual Bracket':
    st.title(f'🌐 {gender}’s Actual Bracket')

    st.link_button(
        'Go to NCAA home page',
        NCAA[gender]
    )

    bracket_tab, table_tab = st.tabs([
        'Tournament Bracket',
        'Results Table'
    ])

    with bracket_tab:
        st.caption(
            'Green = confirmed winner · '
            'Scroll horizontally to view later rounds.'
        )
        tournament_bracket(d)

    with table_tab:
        display_round(d)

    st.caption(
        'Results are maintained by the organizer. '
        'Future matchups update automatically.'
    )


elif page=='Participant Picks':
    st.title('👥 Participant Brackets')
    person=st.selectbox('Participant',d['participants'])
    row=score_table(d).set_index('Participant').loc[person]
    a,b,c=st.columns(3)
    a.metric('Points',int(row['Points']))
    b.metric('Correct picks',int(row['Correct']))
    c.metric('Predictions entered',f"{int(row['Picks entered'])}/{len(d['games'])}")
    pdf_view(person,gender)
    tab_names = [
        'Tournament Bracket',
        'Visual comparison'
    ] + (
        ['Edit predictions'] if EDITOR_MODE else []
    ) + ['All picks table']

    tabs = st.tabs(tab_names)

    bracket_tab = tabs[0]
    tab1 = tabs[1]
    tab2 = tabs[2] if EDITOR_MODE else None
    tab3 = tabs[-1]

    with bracket_tab:
        st.caption(
            'Green = correct · '
            'Red = incorrect or eliminated · '
            'Blue = still possible'
        )
        tournament_bracket(d, person)

    with tab1:
        graphic(d, person)


    if EDITOR_MODE:
        with tab2:
            # st.info('Use the original PDF to transcribe each round. Earlier-round predictions determine which teams are available in later rounds. Saved picks are preserved when the app restarts.')
            r=st.selectbox('Round to edit',range(1,7),format_func=lambda x:ROUND[x-1])
            lookup=game_map(d); picks=d['picks'].setdefault(person,{})
            with st.form(f'edit-{gender}-{person}-{r}'):
                new={}
                for g in [g for g in d['games'] if g['round']==r]:
                    candidates=pick_candidates(g,lookup,picks)
                    existing=picks.get(g['id'],'')
                    options=['— Not entered —']+list(dict.fromkeys(candidates+([existing] if existing else [])))
                    label = f"{g['id']} · {' vs '.join(candidates) if candidates else 'TBD vs TBD'}"
                    selected=st.selectbox(label,options,index=options.index(existing) if existing else 0,key=f'pick-{gender}-{person}-{g["id"]}')
                    new[g['id']]='' if selected==options[0] else selected
                if st.form_submit_button('Save this round’s picks',type='primary'):
                    for k,v in new.items():
                        if v:picks[k]=v
                        else:picks.pop(k,None)
                    save(gender,d);st.success('Predictions saved');st.rerun()
            st.caption('For a complete, consistent bracket, enter round 1 first, then continue in order. The championship pick was transcribed from the submitted PDF.')
    with tab3:display_round(d,person)

elif page=='Redemption Settings' and EDITOR_MODE:
    redemption.settings_page(gender)

elif page in ['Submit Redemption Picks','Redemption Leaderboard','View Redemption Brackets']:
    redemption.render(page,gender,d,score_table,tournament_bracket,display_round)

elif page=='Admin / Enter Results' and EDITOR_MODE:
    st.title('⚙️ Admin / Enter Results')
    st.info('Local editor mode. Public deployments default to read-only.')
    st.caption('Only enter a winner after the match is officially final, including penalty shootouts where applicable.')
    lookup=game_map(d); cache={}
    r=st.selectbox('Round',range(1,7),format_func=lambda x:ROUND[x-1])
    games=[g for g in d['games'] if g['round']==r]
    with st.form(f'results-{gender}-{r}'):
        selections={}
        for g in games:
            options=participants_for(g,lookup,cache)
            if g['winner'] and g['winner'] not in options:options.append(g['winner'])
            choices=['— Pending —']+options
            current=g['winner'] if g['winner'] in choices else '— Pending —'
            selections[g['id']]=st.selectbox(f"{g['id']} · {g['region']}",choices,index=choices.index(current),key=f'result-{gender}-{g["id"]}')
        if st.form_submit_button('Save results for this round',type='primary'):
            for g in games:g['winner']='' if selections[g['id']]=='— Pending —' else selections[g['id']]
            save(gender,d);st.success('Results saved and leaderboard recalculated');st.rerun()
    st.divider()
    st.subheader('Data backup')
    st.download_button('Download current tournament JSON',json.dumps(d,indent=2),file_name=f'{gender.lower()}_backup.json',mime='application/json')
    upload=st.file_uploader('Restore a tournament backup',type=['json'])
    if upload and st.button('Restore uploaded backup'):
        try:
            restored=json.load(upload)
            if not all(k in restored for k in ('games','picks','participants')):raise ValueError('Not a valid backup')
            if restored.get('gender')!=gender:raise ValueError('Backup is for the other tournament')
            save(gender,restored);st.rerun()
        except Exception as e:st.error(str(e))
