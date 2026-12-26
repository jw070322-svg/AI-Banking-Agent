"""Optional entry. Only Streamlit owns state and actions."""
from pathlib import Path
import json
import sys
import streamlit as st


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Dashboard'))
import dashboard_ui as ui


def allowed(halted, quota, page, disabled):
    return (halted is False and type(quota) in (int, float) and 10 <= quota <= 100
            and page in ('overview','matching','stress','activity') and page not in disabled)


def project(s, page):
    p = ui.Profile(**s.profile)
    if page == 'overview':
        return [('可用现金',ui.money(p.cash)), ('预留现金',ui.money(p.reserve)),
                ('可规划金额',ui.money(p.available)), ('已保存方案',str(len(s.plans)))]
    if page == 'matching':
        return [(r['product']['name'], ('已选择' if s.selected == r['product']['id'] else '符合条件')
                 if r['eligible'] else '；'.join(r['reasons'])) for r in s.results]
    if page == 'stress':
        args = (ui.profile_key(p),s.selected,s.stress_inputs['extra'],s.stress_inputs['delay'])
        r = s.stress
        if not r or not s.selected or s.stress_key != args:
            return []
        return [('可及时动用的现金',ui.money(r['accessible_after'])),
                ('情景下需要的现金',ui.money(r['required'])),('资金缺口',ui.money(r['gap'])),
                ('验证结果','通过' if r['passed'] else '存在缺口')]
    return [('已保存方案',str(len(s.plans)))] + [
        (e['intent'],e['timestamp']) for e in reversed(s.events[-8:])]


def main():
    slot = st.empty()
    slot.empty()
    if '--classic' in sys.argv[1:]:
        st.warning('经典样本暂不支持，请使用原工作台。')
        return
    ui.main()
    s = st.session_state
    page = ('overview','matching','stress','activity')[ui.PAGES.index(s.page)]
    if not allowed(s.halted,(s.quota or {}).get('remaining_percent'),page,st.query_params.get_all('off')):
        return
    bundle = HERE / 'dashboard.js'
    if not bundle.is_file():
        return
    payload = json.dumps(dict(title=s.page,rows=project(s,page)),ensure_ascii=True).replace('<',r'\u003c')
    html = ('<div id="view"></div><script type="application/json" id="data">'+payload+
            '</script><script>'+bundle.read_text(encoding='utf8')+'</script>')
    with slot.container():
        st.iframe(html,height='content',alt='只读摘要')


if __name__ == '__main__':
    main()
