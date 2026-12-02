"""Environment account integration tests for the web workspace (2026-11-27).

Covers the HANDOFF_1102_WEB_DASHBOARD.md boundaries: session-scoped A/D/F case
registry, challenge expiry and single-attempt semantics, one-time fill grants
(the password never leaves the server), credential isolation in snapshots/
exports/audit, per-account ledger isolation, refresh persistence, per-account
idempotency, and the full hardened Guardian chain used by the 8820 runtime.
"""
from fractions import Fraction
from math import factorial
from pathlib import Path
from re import search as research
from tempfile import TemporaryDirectory
from urllib.request import Request, build_opener, HTTPCookieProcessor
from urllib.error import HTTPError
import json, threading, unittest, uuid
from first_agent.service import AgentService
from first_agent.server import make_server

CATEGORIES = {'income', 'housing', 'dining', 'shopping', 'transport', 'subscription', 'other', 'transfer'}


class EnvHTTPHelpers:
    """Shared HTTP-level helpers; subclasses provide service/server/client."""

    def call(self, path, body=None, key=None):
        headers = {}
        data = None
        if body is not None:
            headers = {'Content-Type': 'application/json', 'Idempotency-Key': key or uuid.uuid4().hex}
            data = json.dumps(body).encode()
        try:
            r = self.client.open(Request(self.base + path, data=data, headers=headers))
        except HTTPError as e:
            r = e
        return json.loads(r.read())

    def env(self, action, args=None, key=None):
        return self.call('/api/' + action, args or {}, key=key)

    def state(self):
        return self.call('/api/snapshot')['data']['state']

    def sid(self):
        with self.service.transaction() as db:
            row = db.execute('SELECT sid FROM sessions').fetchone()
        return row[0]

    @staticmethod
    def answer_of(question):
        m = research(r'∫₀¹ (\d+) x\^(\d) \(1−x\)\^(\d) dx', question)
        assert m, question
        scale, n, m2 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        answer = Fraction(scale, 1) * Fraction(factorial(n) * factorial(m2), factorial(n + m2 + 1))
        return f'{answer.numerator}/{answer.denominator}'

    def authorized_fill(self, target):
        challenge = self.env('env/challenge', {'target': target})['data']
        return self.env('env/answer', {'target': target, 'answer': self.answer_of(challenge['question'])})['data']

    def challenge_and_login(self, target):
        """One authorized fill + login round trip; returns the fill payload."""
        fill = self.authorized_fill(target)
        login = self.env('env/login', {'target': target, 'username': fill['username'], 'fill_grant': fill['fill_grant']})
        self.assertIsNone(login['error'])
        return fill

    def stored_credentials(self, target):
        """Server-side registry credentials (the test holds the same trust level as the service)."""
        sid = self.sid()  # 先取回会话号，避免嵌套写事务
        with self.service.transaction() as db:
            row = db.execute('SELECT payload FROM env_cases WHERE sid=? AND case_key=?',
                             (sid, target)).fetchone()
        return json.loads(row[0])['credentials']

    def spin_server(self, service):
        self.service = service
        self.server = make_server(service, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:' + str(self.server.server_port)
        self.client = build_opener(HTTPCookieProcessor())
        self.call('/api/session', {})

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()


class EnvAccountHTTPTests(EnvHTTPHelpers, unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.spin_server(AgentService(Path(self.temp.name) / 'env.sqlite3'))

    def tearDown(self):
        self.stop_server()

    def test_01_registry_lazy_public_and_snapshot_identity(self):
        data = self.env('env/cases')['data']
        self.assertEqual([a['key'] for a in data['accounts']], ['default', 'A', 'D', 'F'])
        self.assertEqual(data['active'], 'default')
        for account in data['accounts']:
            # 只有当前账户展示登录名；目标账户登录名与全部口令不进入响应
            if account['key'] != data['active']:
                self.assertNotIn('username', account)
            self.assertNotIn('password', account)
        kinds = {a['key']: a['kind'] for a in data['accounts']}
        self.assertEqual(kinds['default'], 'fixture')
        self.assertEqual({kinds['A'], kinds['D'], kinds['F']}, {'environment'})
        account = self.state()['account']
        self.assertEqual(account['key'], 'default')
        self.assertIn('username', account)
        blob = json.dumps(self.call('/api/snapshot'))
        self.assertNotIn('password', blob)
        self.assertNotIn('demo_credentials', blob)

    def test_02_challenge_single_attempt_wrong_answer_and_target_mismatch(self):
        self.env('env/cases')
        challenge = self.env('env/challenge', {'target': 'A'})['data']
        self.assertLessEqual(challenge['ttl_seconds'], 180)
        wrong = self.env('env/answer', {'target': 'A', 'answer': '999/1'})
        self.assertEqual(wrong['error']['code'], 'CHALLENGE_MISMATCH')
        # 单次提交后即作废：即使答案正确也拒绝
        correct = self.env('env/answer', {'target': 'A', 'answer': self.answer_of(challenge['question'])})
        self.assertEqual(correct['error']['code'], 'CHALLENGE_MISSING')
        self.env('env/challenge', {'target': 'D'})
        mismatch = self.env('env/answer', {'target': 'A', 'answer': self.answer_of(challenge['question'])})
        self.assertEqual(mismatch['error']['code'], 'CHALLENGE_TARGET_MISMATCH')
        bad_format = self.env('env/answer', {'target': 'D', 'answer': '不是分数'})
        self.assertEqual(bad_format['error']['code'], 'CHALLENGE_MISMATCH')

    def test_03_challenge_expiry_requires_reissue(self):
        self.env('env/cases')  # 先建表
        sid = self.sid()  # 独立短事务取回会话，避免嵌套写事务
        with self.service.transaction() as db:
            db.execute('INSERT INTO env_challenges(sid,target,question,answer,expires) VALUES(?,?,?,?,?)',
                       (sid, 'A', '过期题', '1/6', 0))
        r = self.env('env/answer', {'target': 'A', 'answer': '1/6'})
        self.assertEqual(r['error']['code'], 'CHALLENGE_EXPIRED')

    def test_04_wrong_login_keeps_default_ledger(self):
        self.env('env/cases')
        before = self.state()
        for credentials in ({'username': 'demo-cust-001', 'password': 'wrong-pass'},
                            {'username': 'demo-someone-else', 'password': 'wrong-pass'}):
            r = self.env('env/login', {'target': 'A', **credentials})
            self.assertEqual(r['error']['code'], 'ENV_LOGIN_FAILED')
        after = self.state()
        self.assertEqual(after['account']['key'], 'default')
        self.assertEqual(after['available'], before['available'])
        self.assertEqual(after['transactions'], before['transactions'])
        self.assertEqual(after['goal'], before['goal'])

    def test_05_authorized_fill_then_login_switches_to_case_ledger(self):
        self.env('env/cases')
        challenge = self.env('env/challenge', {'target': 'A'})['data']
        fill = self.env('env/answer', {'target': 'A', 'answer': self.answer_of(challenge['question'])})['data']
        self.assertEqual(fill['target'], 'A')
        self.assertTrue(fill['username'].startswith('demo-'))
        self.assertGreaterEqual(len(fill['fill_grant']), 16)
        # 口令不回传客户端：响应不含口令字段
        self.assertNotIn('password', fill)
        consumed = self.env('env/answer', {'target': 'A', 'answer': self.answer_of(challenge['question'])})
        self.assertEqual(consumed['error']['code'], 'CHALLENGE_MISSING')
        # 授权填充登录：一次性授权 + 用户确认
        login = self.env('env/login', {'target': 'A', 'username': fill['username'], 'fill_grant': fill['fill_grant']})
        self.assertIsNone(login['error'])
        self.assertTrue(login['data']['first_login'])
        # 已在目标账户：重复登录被拒
        replay = self.env('env/login', {'target': 'A', 'username': fill['username'], 'fill_grant': fill['fill_grant']})
        self.assertEqual(replay['error']['code'], 'ENV_TARGET_ACTIVE')
        state = self.state()
        self.assertEqual(state['account']['key'], 'A')
        self.assertEqual(state['account']['username'], fill['username'])
        self.assertGreater(state['available'], 0)
        self.assertGreater(len(state['transactions']), 0)
        for t in state['transactions']:
            self.assertIn(t['category'], CATEGORIES)
            self.assertEqual(t['status'], 'booked')
        self.assertEqual(state['initialTotal'],
                         state['available'] + sum(p['amount'] for p in state['positions']))
        self.assertEqual(state['consent'], {'read': False, 'subscriptions': False, 'trade': False, 'cards': False})
        blob = json.dumps(self.call('/api/snapshot'))
        self.assertNotIn(fill['fill_grant'], blob)
        self.assertNotIn(self.stored_credentials('A')['password'], blob)
        self.assertNotIn('demo_credentials', blob)

    def test_06_ledger_isolation_round_trip_and_refresh(self):
        self.env('env/cases')
        default_available = self.state()['available']
        self.challenge_and_login('A')
        self.assertIsNone(self.env('rpc', {'method': 'authorize',
                                           'args': [{'read': True, 'subscriptions': True, 'trade': True, 'cards': True}]})['error'])
        case_state = self.state()
        self.assertEqual(case_state['planning_profile']['source'], 'environment_agent')
        self.assertTrue(case_state['consent']['trade'])
        case_available = case_state['available']
        self.assertNotEqual(case_available, default_available)
        # 切到 D：全新账本与全新授权
        self.challenge_and_login('D')
        fresh = self.state()
        self.assertEqual(fresh['account']['key'], 'D')
        self.assertEqual(fresh['consent']['trade'], False)
        self.assertNotEqual(fresh['available'], case_available)
        # 跨账户幂等隔离：同账户同 key 重放返回缓存；跨账户复用同一 key 视为冲突
        reused = uuid.uuid4().hex
        self.assertIsNone(self.env('env/cases', {}, key=reused)['error'])
        self.assertIsNone(self.env('env/cases', {}, key=reused)['error'])  # 同账户缓存重放
        self.challenge_and_login('default')
        conflict = self.env('env/cases', {}, key=reused)
        self.assertEqual(conflict['error']['code'], 'IDEMPOTENCY_CONFLICT')
        # 当前已在默认账户：确认默认账本未被 A/D 串改
        self.assertEqual(self.state()['available'], default_available)
        # 回到 A：A 的授权与账本保留
        self.challenge_and_login('A')
        back = self.state()
        self.assertEqual(back['available'], case_available)
        self.assertTrue(back['consent']['trade'])
        # 刷新（/api/session 重入）保持当前账户与状态
        self.assertIsNone(self.call('/api/session', {})['error'])
        reloaded = self.state()
        self.assertEqual(reloaded['account']['key'], 'A')
        self.assertEqual(reloaded['available'], case_available)
        self.assertTrue(reloaded['consent']['trade'])

    def test_environment_profile_scores_and_migrates_without_replaying_ledger(self):
        self.env('env/cases')
        self.challenge_and_login('A')
        before = self.state()
        sid = self.sid()
        with self.service.transaction() as db:
            payload = json.loads(db.execute(
                'SELECT payload FROM env_cases WHERE sid=? AND case_key=?', (sid, 'A')
            ).fetchone()[0])
            generated = payload['contract']['user']['profile']
            self.assertEqual(before['simulation']['monthly_income_minor'], generated['monthly_income_minor'])
            self.assertIn('max_acceptable_loss_pct', generated)
            generated.update(monthly_income_minor=100000, monthly_expense_minor=50000,
                             cash_minor=500000, emergency_minor=50000,
                             upcoming_obligations_minor=100000, max_acceptable_loss_pct=30)
            db.execute('UPDATE env_cases SET payload=? WHERE sid=? AND case_key=?',
                       (json.dumps(payload), sid, 'A'))
            state = json.loads(db.execute('SELECT state FROM sessions WHERE sid=?', (sid,)).fetchone()[0])
            state.pop('planning_profile', None)
            state['personal_profile'] = {'risk_tolerance': 1, 'risk_capacity': 1}
            db.execute('UPDATE sessions SET state=? WHERE sid=?', (json.dumps(state), sid))
        after = self.state()
        self.assertEqual(after['personal_profile'], {'risk_tolerance': 5, 'risk_capacity': 4})
        self.assertEqual(after['simulation']['monthly_expense_minor'], 50000)
        self.assertEqual(after['goal']['emergency'], 50000)
        for key in ('transactions', 'positions', 'available'):
            self.assertEqual(after[key], before[key])
        spoof = self.env('profile', {'risk_tolerance': 1, 'risk_capacity': 1})
        self.assertEqual(spoof['error']['code'], 'PROFILE_MANAGED')
        spoof = self.env('rpc', {'method': 'configureSimulation',
                                 'args': [{'monthly_income_minor': 9999999}]})
        self.assertEqual(spoof['error']['code'], 'PROFILE_MANAGED')
        self.challenge_and_login('D')
        self.challenge_and_login('A')
        self.assertEqual(self.state()['planning_profile'], after['planning_profile'])

    def test_07_credential_update_unique_and_effective(self):
        self.env('env/cases')
        self.challenge_and_login('A')
        old_credentials = dict(self.stored_credentials('A'))
        d_credentials = self.stored_credentials('D')
        # 与其他账户登录名冲突
        taken = self.env('env/credentials', {'username': d_credentials['username'], 'password': 'new-password-1'})
        self.assertEqual(taken['error']['code'], 'ENV_USERNAME_TAKEN')
        short = self.env('env/credentials', {'username': 'demo-a-new', 'password': 'short'})
        self.assertEqual(short['error']['code'], 'INVALID_ARGUMENT')
        updated = self.env('env/credentials', {'username': 'demo-a-new', 'password': 'new-password-1'})
        self.assertIsNone(updated['error'])
        self.assertEqual(self.state()['account']['username'], 'demo-a-new')
        # 切到 D 后，手工口令路径：旧口令失败、新口令成功
        self.challenge_and_login('D')
        old_login = self.env('env/login', {'target': 'A', 'username': old_credentials['username'], 'password': old_credentials['password']})
        self.assertEqual(old_login['error']['code'], 'ENV_LOGIN_FAILED')
        new_login = self.env('env/login', {'target': 'A', 'username': 'demo-a-new', 'password': 'new-password-1'})
        self.assertIsNone(new_login['error'])
        self.assertEqual(self.state()['account']['key'], 'A')

    def test_08_audit_and_export_credential_isolation(self):
        self.env('env/cases')
        fill = self.challenge_and_login('A')
        stored = self.stored_credentials('A')
        self.env('env/credentials', {'username': 'demo-a-new', 'password': 'new-password-1'})
        sid = self.sid()  # 先取回会话号，避免嵌套写事务
        with self.service.transaction() as db:
            rows = db.execute("SELECT detail FROM audit WHERE sid=?", (sid,)).fetchall()
        blob = json.dumps([row[0] for row in rows])
        self.assertNotIn(stored['password'], blob)
        self.assertNotIn('new-password-1', blob)
        self.assertNotIn(fill['fill_grant'], blob)
        self.assertNotIn(fill['username'], blob)
        snapshot_blob = json.dumps(self.call('/api/snapshot'))
        self.assertNotIn('new-password-1', snapshot_blob)


class EnvAccountGuardianChainTests(EnvHTTPHelpers, unittest.TestCase):
    """The 8820 runtime uses IntegratedService; credentials must pass the hardened
    chain (injection screening treats any “password” text as exfiltration, so the
    Guardian splits the credential field out before screening and restores it on
    dispatch). These tests exercise the full chain, unlike the AgentService tests."""

    def setUp(self):
        from security_integration.runtime import IntegratedService
        self.temp = TemporaryDirectory()
        self.spin_server(IntegratedService(Path(self.temp.name) / 'guardian.sqlite3'))

    def tearDown(self):
        self.stop_server()

    def test_guardian_chain_authorized_fill_and_login_switch(self):
        cases = self.env('env/cases')['data']
        self.assertEqual(cases['active'], 'default')
        challenge = self.env('env/challenge', {'target': 'A'})['data']
        fill = self.env('env/answer', {'target': 'A', 'answer': self.answer_of(challenge['question'])})['data']
        self.assertTrue(fill['username'].startswith('demo-'))
        self.assertNotIn('password', fill)
        login = self.env('env/login', {'target': 'A', 'username': fill['username'], 'fill_grant': fill['fill_grant']})
        self.assertIsNone(login['error'], login.get('error'))
        state = self.state()
        self.assertEqual(state['account']['key'], 'A')
        blob = json.dumps(self.call('/api/snapshot'))
        self.assertNotIn(fill['fill_grant'], blob)

    def test_guardian_chain_wrong_password_rejected_with_reason(self):
        self.env('env/cases')
        r = self.env('env/login', {'target': 'A', 'username': 'demo-cust-001', 'password': 'wrong-pass'})
        self.assertIsNotNone(r['error'])
        self.assertEqual(r['error']['code'], 'ENV_LOGIN_FAILED')
        self.assertEqual(self.state()['account']['key'], 'default')

    def test_guardian_chain_credentials_update(self):
        self.env('env/cases')
        fill = self.authorized_fill('A')
        self.assertIsNone(self.env('env/login', {'target': 'A', 'username': fill['username'], 'fill_grant': fill['fill_grant']})['error'])
        updated = self.env('env/credentials', {'username': 'demo-a-new', 'password': 'new-password-1'})
        self.assertIsNone(updated['error'], updated.get('error'))
        self.assertEqual(self.state()['account']['username'], 'demo-a-new')

    def test_guardian_chain_manual_password_login(self):
        """手工凭据登录走完整链路：口令在 Guardian 侧与筛查参数分离后还原到业务层。"""
        self.env('env/cases')
        self.challenge_and_login('A')
        credentials = self.stored_credentials('A')
        self.challenge_and_login('default')
        r = self.env('env/login', {'target': 'A', 'username': credentials['username'], 'password': credentials['password']})
        self.assertIsNone(r['error'], r.get('error'))
        self.assertEqual(self.state()['account']['key'], 'A')


if __name__ == '__main__':
    unittest.main()
