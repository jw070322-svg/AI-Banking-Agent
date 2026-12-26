from pathlib import Path
import tempfile, os, socket, subprocess, sys, time, urllib.request
from itertools import product
from dashboard import allowed
from types import SimpleNamespace
from dashboard import project, ui
from dataclasses import asdict

here = Path(__file__).resolve().parent
pages=['overview','matching','stress','activity']
cases=0
for halt,q,page,off in product([True,False],[None,False,0,9.99,10,100,101,float('nan')],pages+['invalid'],[True,False]):
    assert allowed(halt,q,page,[page] if off else []) == (not halt and q in (10,100) and page in pages and not off)
    cases+=1
print('visibility states',cases,flush=True)

p=ui.Profile(15430000,750000,500000,3,3000000,6,3,2,ui.OBJECTIVES[0])
s=SimpleNamespace(profile=asdict(p),results=ui.match_products(p),selected='SIM-01',
    stress_inputs={'extra':20000,'delay':18000},stress_key=(ui.profile_key(p),'SIM-01',20000,18000),
    stress=ui.stress_test(p,'SIM-01',2000000,1800000),plans=[],events=[])
assert project(s,'stress')[2][1]==ui.money(s.stress['gap'])
assert any(v=='已选择' for _,v in project(s,'matching'))
for field in ('extra','delay'):
    s.stress_inputs[field]+=1
    assert project(s,'stress')==[]
    s.stress_inputs[field]-=1

def exercise(entry):
  with tempfile.TemporaryDirectory() as tmp:
    env=dict(os.environ,BANKING_SESSION_DIR=tmp,BANKING_DEMO_QUOTA='100',STREAMLIT_BROWSER_GATHER_USAGE_STATS='false')
    env.pop('BANKING_QUOTA_FILE',None)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,'-B','-m','streamlit','run',entry,'--server.headless=true',
        '--server.address=127.0.0.1',f'--server.port={port}','--server.fileWatcherType=none'],env=env,cwd=here)
    try:
        for _ in range(60):
            if proc.poll() is not None: raise RuntimeError('fixture exited')
            try:
                with urllib.request.urlopen(url+'/_stcore/health',timeout=1): break
            except OSError: time.sleep(.25)
        subprocess.run(['node','dashboard_test.mjs',url,entry],cwd=here,check=True,timeout=65)
        if entry != 'dashboard.py': return
        docs=[p.read_text(encoding='utf8') for p in Path(tmp).glob('*.md')]
        assert len(docs)>=2 and sum('session_paused' in x for x in docs)==1
        print('isolated recovery PASS')
    finally:
        proc.terminate()
        proc.wait(10)
        for _ in range(20):
            with socket.socket() as probe:
                probe.settimeout(.5)
                if probe.connect_ex(('127.0.0.1',port)) != 0: break
            time.sleep(.2)
        else: raise RuntimeError(f'fixture port {port} still listening')

exercise('../Dashboard/dashboard_ui.py')
exercise('dashboard.py')

from streamlit.testing.v1 import AppTest
with tempfile.TemporaryDirectory() as tmp:
    os.environ.pop('BANKING_QUOTA_FILE',None)
    os.environ.update(BANKING_SESSION_DIR=tmp,BANKING_DEMO_QUOTA='10')
    app=AppTest.from_file(str(here/'dashboard.py'),default_timeout=20).run()
    assert not app.exception and not app.session_state['halted']
    os.environ['BANKING_DEMO_QUOTA']='9.99'
    app.run()
    assert not app.exception and app.session_state['halted']
    assert app.session_state['events'][-1]['intent']=='session_halted'
    assert app.get('download_button') and not app.get('iframe')
    print('quota boundary PASS')
