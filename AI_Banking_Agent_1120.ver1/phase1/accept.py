"""Phase 4 offline integration. Temporary SQLite fixtures only."""
import sys, os, socket, subprocess, unittest, json
from pathlib import Path
from urllib.request import build_opener, HTTPCookieProcessor

here=Path(__file__).resolve().parent
root=here.parent/'最新版本'
sys.path.insert(0,str(root))
os.chdir(root)
os.environ['NO_PROXY']='127.0.0.1,localhost'
def local(event,args):
    if event=='socket.connect' and args[1][0] not in ('127.0.0.1','::1'):
        raise RuntimeError('offline fixture')
sys.addaudithook(local)
from security_integration.test_chain import GuardianHTTPJourneys as Base

class Checks(Base):
    def test_boundary(self):
        self.ready()
        before=self.state()
        op=self.rpc('propose','transfer','R-LIN',30000,{'cardId':'CARD-DEBIT'})['data']
        other=build_opener(HTTPCookieProcessor())
        self.call('/api/session',{},client=other)
        body={'method':'execute','args':[op['id'],'success']}
        self.assertTrue(self.call('/api/rpc',body,client=other)['error'])
        self.assertEqual(self.state()['available'],before['available'])
        first=self.call('/api/rpc',body,key='interrupted')
        self.assertIsNone(first['error'])
        self.assertEqual(first,self.call('/api/rpc',body,key='interrupted'))
        conflict=self.rpc('budget',100,key='interrupted')
        self.assertEqual(conflict['error']['code'],'IDEMPOTENCY_CONFLICT')
        after=self.state()
        self.assertEqual(before['available']-after['available'],30000)
        self.assertEqual(after['externalOut']-before['externalOut'],30000)
        self.assertEqual(after['available']+after['externalOut'],before['available']+before['externalOut'])

    def test_expiry(self):
        self.ready()
        before=self.state()['available']
        op=self.rpc('propose','transfer','R-LIN',30000,{'cardId':'CARD-DEBIT'})['data']
        with self.service.transaction() as db:
            sid=db.execute('SELECT sid FROM sessions').fetchone()[0]
            state=self.service.load(db,sid)
            next(o for o in state['operations'] if o['id']==op['id'])['expiresAt']=1
            db.execute('UPDATE sessions SET state=? WHERE sid=?',(json.dumps(state),sid))
        self.assertTrue(self.rpc('execute',op['id'],'success')['error'])
        self.assertEqual(self.state()['available'],before)

    def test_expired_read(self):
        self.ready()
        with self.service.transaction() as db:
            sid=db.execute('SELECT sid FROM sessions').fetchone()[0]
            state=self.service.load(db,sid)
            state['consentExpiresAt']=1
            db.execute('UPDATE sessions SET state=? WHERE sid=?',(json.dumps(state),sid))
        self.assertTrue(self.call('/api/accounts/overview')['error'])

    def test_lost_response(self):
        import http.client
        self.ready()
        before=self.state()['available']
        op=self.rpc('propose','transfer','R-LIN',30000,{'cardId':'CARD-DEBIT'})['data']
        sid=next(c for h in self.client.handlers if hasattr(h,'cookiejar') for c in h.cookiejar if c.name.startswith('banking_'))
        body={'method':'execute','args':[op['id'],'success']}
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            conn.request('POST','/api/rpc',json.dumps(body),{'Content-Type':'application/json','Cookie':sid.name+'='+sid.value,'Idempotency-Key':'lost-body'})
            response=conn.getresponse()
            self.assertEqual(response.status,200)
            response.close()
        finally:
            conn.close()
        self.assertEqual(self.state()['available'],before-30000)
        self.assertIsNone(self.call('/api/rpc',body,key='lost-body')['error'])
        self.assertEqual(self.state()['available'],before-30000)

    def test_account_replay(self):
        self.ready()
        first=self.rpc('budget',123400,key='account-bound')
        self.assertIsNone(first['error'])
        with self.service.transaction() as db:
            sid=db.execute('SELECT sid FROM sessions').fetchone()[0]
            state=self.service.load(db,sid)
            state['account']={'key':'fixture-B'}
            db.execute('UPDATE sessions SET state=? WHERE sid=?',(json.dumps(state),sid))
        replay=self.rpc('budget',123400,key='account-bound')
        self.assertEqual(replay['error']['code'],'IDEMPOTENCY_CONFLICT')

    def test_browser(self):
        subprocess.run(['node','integrated.mjs',self.base],cwd=here,timeout=65,check=True)

    def tearDown(self):
        port=self.server.server_port
        super().tearDown()
        with socket.socket() as s:
            self.assertNotEqual(s.connect_ex(('127.0.0.1',port)),0)

names='account_replay expired_read lost_response boundary expiry actual_shared_gateway_called_and_ledger_once parallel_retry_has_one_financial_commit restart_does_not_reauthorize_consumed_operation modified_amount_invalidates_old_approval guardian_audit_failure_cannot_move_funds guardian_output_block_rolls_back_local_mutation each_financial_business_rechecks_current_scope risk_denial_blocks_actual_web_handler browser'.split()
selected=sys.argv[1:] or names
assert set(selected)<=set(names)
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(Checks('test_'+n) for n in selected))
sys.exit(not result.wasSuccessful())
