"""Session-scoped environment accounts for the web workspace.

Each local browser session may switch the demo ledger between the built-in
fixture account and three validated synthetic environment cases (A/D/F) from
modules/环境生成agent. Design boundaries (mirrors Dashboard/dashboard_ui.py):

- Synthetic demo credentials stay server-side in the env_cases table and are
  never part of the banking state, snapshots, exports or audit rows.
- A random exact-fraction challenge bound to (session, target account)
  authorizes a ONE-TIME credential fill into the login form only; the user
  still confirms the login explicitly. The challenge expires in three minutes
  and is consumed by the first submission, right or wrong.
- Switching an account swaps whole ledger states inside one transaction, so
  planning, tasks, consent, pending operations and idempotency records stay
  isolated per account, and a page refresh keeps the current account.
- Case states are built from the de-identified integer-fen contract
  (scenario_adapter.to_contract_scenario) projected onto a fresh engine
  skeleton, so every existing page keeps working unchanged.
"""
from __future__ import annotations

from datetime import datetime, timezone
from fractions import Fraction
import importlib
import json
import math
import secrets
import sys
import threading
import time
from pathlib import Path

CASE_KEYS = ('A', 'D', 'F')
DEFAULT_KEY = 'default'
CHALLENGE_TTL_SECONDS = 180
MIN_PASSWORD_LENGTH = 8
# 环境组合的资产类别映射到演示产品目录中最接近的类别。
HOLDING_PRODUCT_MAP = {'定期存款': 'TERM12', '模拟债券基金': 'TERM6', '模拟股票基金': 'BALANCED'}
CATEGORY_MAP = {
    '工资': 'income', '收入': 'income',
    '房租': 'housing', '居住': 'housing',
    '餐饮': 'dining',
    '购物': 'shopping',
    '交通': 'transport',
    '订阅': 'subscription',
    '转账': 'transfer',
}
FALLBACK_TYPE_NAMES = {'A': '普通银行用户', 'D': '余额不足', 'F': '家庭生日跨场景联动'}
ACTIONS = {'env.cases', 'env.challenge', 'env.answer', 'env.login', 'env.credentials.update'}
# 登录与改密是合法凭据流：Guardian 先把口令与被筛查参数分离（注入防护把出现
# “password”一词的参数按密钥外传拦截），派发到业务层前原样还原。
CREDENTIAL_ACTIONS = {'env.login', 'env.credentials.update'}
# 注册表载荷版本：版本变化时按会话重建案例登记（如显示名从编号改为姓名）。
REGISTRY_VERSION = 2
ENV_DIR = Path(__file__).resolve().parents[1] / 'modules' / '环境生成agent'
_ADAPTER = None
_ADAPTER_LOCK = threading.Lock()


def _adapter():
    """Import the environment generation adapter once, without leaking its
    generic module names (main / validator / banking_domain) into sys.modules."""
    global _ADAPTER
    if _ADAPTER is not None:
        return _ADAPTER
    with _ADAPTER_LOCK:
        if _ADAPTER is not None:
            return _ADAPTER
        if not ENV_DIR.is_dir():
            from .service import Fault
            raise Fault('ENV_UNAVAILABLE', '环境生成模块不可用', 500)
        added = str(ENV_DIR) not in sys.path
        if added:
            sys.path.insert(0, str(ENV_DIR))
        try:
            adapter = importlib.import_module('scenario_adapter')
        finally:
            if added:
                sys.path.remove(str(ENV_DIR))
            for name in ('main', 'banking_domain', 'validator', 'scenario_adapter'):
                # The adapter keeps its own references; drop the generic aliases.
                sys.modules.pop(name, None)
        _ADAPTER = adapter
        return _ADAPTER


def default_identity():
    return {'key': DEFAULT_KEY, 'kind': 'fixture', 'label': '默认演示账户', 'name': '谢涵微'}


def account_of(state):
    account = state.get('account') if isinstance(state, dict) else None
    if isinstance(account, dict) and isinstance(account.get('key'), str):
        return account
    return default_identity()


def account_key_of(state):
    return account_of(state)['key']


def _public_account(record, active=False):
    account = {
        'key': record['case_key'], 'kind': record['kind'], 'label': record['label'],
        'name': record['name'], 'tag': record.get('tag') or 'DEMO',
        'scenario_id': record.get('scenario_id'),
        'scenario_type': record.get('scenario_type'),
    }
    if active:
        # 只有当前账户展示登录名；目标账户登录名与全部口令不进入公开响应。
        account['username'] = record['credentials']['username']
    return account


def _parse_day(value):
    text = str(value or '')[:10]
    try:
        day = datetime.strptime(text, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        return int(day.timestamp()) * 1000
    except ValueError:
        return None


def _map_category(transaction):
    return CATEGORY_MAP.get(str(transaction.get('category') or ''), 'other')


def _factorial(value):
    result = 1
    for step in range(2, value + 1):
        result *= step
    return result


def _challenge_question():
    """与 Streamlit 版一致的随机精确积分题：∫₀¹ scale·x^n(1−x)^m dx。"""
    from random import SystemRandom
    rng = SystemRandom()
    n, m = rng.randint(1, 4), rng.randint(1, 4)
    scale = rng.choice([1, 2, 3, 4, 6])
    answer = Fraction(scale, 1) * Fraction(_factorial(n) * _factorial(m), _factorial(n + m + 1))
    question = f'计算 ∫₀¹ {scale} x^{n} (1−x)^{m} dx，填写精确分数（例如 1/6）。'
    return question, f'{answer.numerator}/{answer.denominator}'


def _default_payload():
    return {
        'version': REGISTRY_VERSION,
        'case_key': DEFAULT_KEY, 'kind': 'fixture', 'label': '默认演示账户', 'name': '谢涵微',
        'tag': 'DEMO',
        'scenario_id': 'FIXTURE-2026-10', 'scenario_type': None,
        'credentials': {'username': 'demo-cust-001', 'password': secrets.token_urlsafe(16)},
        'contract': None,
    }


# 场景类别的短标签（侧栏紧凑显示用）；分类全名见 SCENARIO_TYPE_NAMES。
SCENARIO_SHORT = {'A': '普通用户', 'D': '余额不足', 'F': '家庭联动'}


def _case_payload(case_key):
    adapter = _adapter()
    raw = adapter.generate_dashboard_case(case_key)
    contract = adapter.to_contract_scenario(raw)
    credentials = raw.get('demo_credentials') or {}
    if not isinstance(credentials.get('username'), str) or not isinstance(credentials.get('password'), str):
        from .service import Fault
        raise Fault('ENV_UNAVAILABLE', '环境案例凭据缺失', 500)
    type_names = getattr(getattr(adapter, 'main', None), 'SCENARIO_TYPE_NAMES', {}) or FALLBACK_TYPE_NAMES
    # 显示名用案例的合成人物姓名（仅虚构演示名）；内部编号保留在 scenario_id 与登录名里。
    person_name = str((raw.get('user') or {}).get('name') or '').strip()
    return {
        'version': REGISTRY_VERSION,
        'case_key': case_key, 'kind': 'environment', 'scenario_type': case_key,
        'label': type_names.get(case_key, case_key),
        'name': person_name or f'环境账户{case_key}',
        'tag': SCENARIO_SHORT.get(case_key, '环境'),
        'scenario_id': contract.get('scenario_id'),
        'credentials': {'username': credentials['username'], 'password': credentials['password']},
        'contract': contract,
    }


def ensure_env_tables(db):
    db.executescript('''CREATE TABLE IF NOT EXISTS env_cases(
        sid TEXT NOT NULL,case_key TEXT NOT NULL,payload TEXT NOT NULL,
        PRIMARY KEY(sid,case_key));
        CREATE TABLE IF NOT EXISTS env_stash(
        sid TEXT NOT NULL,account_key TEXT NOT NULL,state TEXT NOT NULL,
        PRIMARY KEY(sid,account_key));
        CREATE TABLE IF NOT EXISTS env_challenges(
        sid TEXT PRIMARY KEY,target TEXT NOT NULL,question TEXT NOT NULL,
        answer TEXT NOT NULL,expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS env_fills(
        sid TEXT PRIMARY KEY,target TEXT NOT NULL,grant TEXT NOT NULL,
        expires REAL NOT NULL);''')


def load_records(db, sid):
    return {row[0]: json.loads(row[1])
            for row in db.execute('SELECT case_key,payload FROM env_cases WHERE sid=?', (sid,))}


def ensure_registry(db, sid):
    """Lazily create this session's default credentials and the A/D/F cases.

    Payloads carry a registry version; rows from an older version (e.g. built
    before display names were introduced) are regenerated so identity fields
    stay current, while ledger states in env_stash remain untouched.
    """
    ensure_env_tables(db)
    existing = {row[0]: json.loads(row[1])
                for row in db.execute('SELECT case_key,payload FROM env_cases WHERE sid=?', (sid,))}
    if existing.get(DEFAULT_KEY, {}).get('version') != REGISTRY_VERSION:
        db.execute('INSERT OR REPLACE INTO env_cases(sid,case_key,payload) VALUES(?,?,?)',
                   (sid, DEFAULT_KEY, canonical_payload(_default_payload())))
    for key in CASE_KEYS:
        if existing.get(key, {}).get('version') != REGISTRY_VERSION:
            db.execute('INSERT OR REPLACE INTO env_cases(sid,case_key,payload) VALUES(?,?,?)',
                       (sid, key, canonical_payload(_case_payload(key))))


def canonical_payload(payload):
    from .service import canonical
    return canonical(payload)


def load_stashed(db, sid, key):
    row = db.execute('SELECT state FROM env_stash WHERE sid=? AND account_key=?', (sid, key)).fetchone()
    return json.loads(row[0]) if row else None


def apply_planning_profile(state, contract):
    """Calculate risk from the active case, without replaying its ledger."""
    raw = _adapter().planning_profile(contract)
    money_fields = ('monthly_income_minor', 'monthly_expense_minor', 'cash_minor',
                    'emergency_minor', 'upcoming_obligations_minor')
    inputs = {key: raw.get(key) for key in money_fields
              if type(raw.get(key)) is int and raw[key] >= 0}
    preference = raw.get('max_acceptable_loss_pct')
    if type(preference) is int and 0 <= preference <= 100:
        inputs['max_acceptable_loss_pct'] = preference
        tolerance = 1 + sum(preference >= threshold for threshold in (5, 10, 20, 30))
    else:
        tolerance = 1

    capacity = 1
    capacity_ready = all(key in inputs for key in money_fields) and inputs['monthly_expense_minor'] > 0
    if capacity_ready:
        income, expense, cash, emergency, obligations = (inputs[k] for k in money_fields)
        surplus = income - expense
        free_cash = cash - emergency - obligations
        # Both the cash buffer (months of expenses) and the savings rate must
        # pass a level. Integer cents keep threshold comparisons exact.
        if surplus > 0:
            capacity += sum(free_cash >= months * expense and surplus * 100 >= rate * income
                            for months, rate in ((1, 10), (3, 15), (6, 25), (12, 40)))
    settings = {key: raw[key] for key in ('salary_day', 'expense_day')
                if type(raw.get(key)) is int and 1 <= raw[key] <= 28}
    settings.update({key: raw[key] for key, limit in (('annual_return', .30), ('annual_volatility', 1))
                     if type(raw.get(key)) in (int, float) and math.isfinite(raw[key]) and 0 <= raw[key] <= limit})
    settings.update({key: inputs[key] for key in money_fields[:2] if key in inputs})
    goal = {field: inputs[key] for key, field in (
        ('cash_minor', 'total'), ('emergency_minor', 'emergency'),
        ('upcoming_obligations_minor', 'need')) if key in inputs}
    if type(raw.get('horizon_months')) is int and 1 <= raw['horizon_months'] <= 36:
        goal['months'] = raw['horizon_months']
    assessment = {'source': 'environment_agent', 'inputs': inputs, 'settings': settings, 'goal': goal,
                  'risk_tolerance': tolerance, 'risk_capacity': capacity,
                  'preference_ready': 'max_acceptable_loss_pct' in inputs, 'capacity_ready': capacity_ready}
    if state.get('planning_profile') != assessment:
        state['simulation'].update(settings)
        if 'monthly_expense_minor' in settings:
            state['budget'] = settings['monthly_expense_minor']
        state['goal'].update(goal)
        state['planning_profile'] = assessment
        state['version'] += 1
        for op in state['operations'] + state['transfer_ops']:
            if op['status'] == 'awaiting_confirmation':
                op['status'] = 'invalidated'
    state['personal_profile'] = {'risk_tolerance': tolerance, 'risk_capacity': capacity}


def sync_account_identity(db, state, case_key=None):
    """Refresh the active account's display identity from the registry.

    Called on session load and by env.cases, so a registry update (for example
    display names replacing internal codes) reaches every snapshot without
    rebuilding the stored ledger states. No-op when no registry row exists.
    """
    key = case_key or account_key_of(state)
    if not isinstance(state.get('session_id'), str):
        return
    try:
        row = db.execute('SELECT payload FROM env_cases WHERE sid=? AND case_key=?',
                         (state['session_id'], key)).fetchone()
    except Exception:
        return  # 登记表尚未建立：保持现有身份不动
    if not row:
        return
    payload = json.loads(row[0])
    if payload.get('version') != REGISTRY_VERSION:
        # 旧版登记（如显示名还是内部编号的会话）在下次加载时就地重建，
        # 既有账本状态不动，仅身份显示随新登记刷新。
        payload = _default_payload() if key == DEFAULT_KEY else _case_payload(key)
        db.execute('INSERT OR REPLACE INTO env_cases(sid,case_key,payload) VALUES(?,?,?)',
                   (state['session_id'], key, canonical_payload(payload)))
    desired = {
        'key': payload['case_key'], 'kind': payload['kind'], 'label': payload['label'],
        'name': payload['name'], 'tag': payload.get('tag') or 'DEMO',
        'username': payload['credentials']['username'],
        'scenario_id': payload.get('scenario_id'), 'scenario_type': payload.get('scenario_type'),
    }
    account = state.get('account')
    if not isinstance(account, dict) or any(account.get(field) != value for field, value in desired.items()):
        merged = {**account} if isinstance(account, dict) else {}
        merged.update(desired)
        state['account'] = merged
    if payload.get('contract'):
        apply_planning_profile(state, payload['contract'])


def build_case_state(service, record, sid):
    """Project a validated case onto a fresh engine skeleton (integer fen throughout)."""
    contract = record['contract'] or {}
    st = dict(service.engine()['state'])
    day = _parse_day(contract.get('created_at')) or int(service.clock() * 1000)
    portfolio = contract.get('portfolio') or {}
    cash = int(portfolio.get('cash_minor', 0))
    essential = int(portfolio.get('monthly_essential_minor', 0))
    obligations = int((contract.get('credit_card_bill') or {}).get('outstanding_amount_minor', 0))
    positions = []
    for index, holding in enumerate(portfolio.get('holdings') or []):
        value = int(holding.get('value_minor', 0))
        if value <= 0:
            continue
        positions.append({
            'id': f"POS-ENV-{record['case_key']}-{index + 1}",
            'productId': HOLDING_PRODUCT_MAP.get(str(holding.get('asset_class') or ''), 'FLEX'),
            'amount': value, 'reserved': 0, 'openedAt': day, 'maturesAt': day,
            'source': '期初模拟储蓄持仓',
        })
    transactions = []
    for transaction in contract.get('transactions') or []:
        transactions.append({
            'id': str(transaction.get('transaction_id')),
            'date': str(transaction.get('date')),
            'name': str(transaction.get('merchant') or transaction.get('description')
                        or transaction.get('category') or '环境样本交易'),
            'category': _map_category(transaction),
            'amount': int(transaction.get('amount', 0)),
            'status': 'booked' if transaction.get('status') == 'booked' else str(transaction.get('status') or 'booked'),
            'source': '环境样本账单',
            'note': str(transaction.get('description') or '环境生成 Agent 的已入账样本记录。'),
        })
    subscriptions = [{
        'id': str(item.get('subscription_id')),
        'name': str(item.get('merchant') or item.get('category') or '订阅样本'),
        'amount': int(item.get('amount_minor', 0)),
        'reviewed': False,
        'status': 'active' if item.get('status') == 'active' else 'cancelled',
        'usage': '模拟使用记录：待核实',
        'note': f"{item.get('cycle') or '周期样本'} · {item.get('category') or '订阅'}",
    } for item in contract.get('subscriptions') or []]
    calendar_events = [{
        'id': str(event.get('event_id')),
        'date': str(event.get('date')),
        'title': str(event.get('title') or '日历事件'),
        'special': bool(event.get('budget_minor')) or '生日' in str(event.get('category') or '')
                   or '节日' in str(event.get('category') or ''),
        'kind': str(event.get('category') or 'environment'),
        'source': 'environment',
    } for event in contract.get('calendar_events') or []]
    need = max(0, essential * 2 + obligations)
    emergency = max(0, essential)
    planning_cash = cash - essential * 3 - obligations
    st.update({
        'day': day,
        'available': cash,
        'positions': positions,
        'transactions': transactions,
        'subscriptions': subscriptions,
        'calendar_events': calendar_events,
        'goal': {'total': max(0, min(cash, need + emergency)), 'need': need, 'emergency': emergency, 'months': 6},
        'budget': essential,
        'initialTotal': cash + sum(item['amount'] for item in positions),
        'externalOut': 0, 'externalIn': 0,
        'profile': 'valid',
        # 明确记录规划映射假设，导出与审计可追溯；不作为收益或结余承诺。
        'planning_reserve': {'monthly_essential_minor': essential, 'obligations_minor': obligations,
                             'assumption': '必要用款按 2 个月基础必要支出加信用卡未还估算；应急金按 1 个月基础必要支出估算。'},
        'consent': {'read': False, 'subscriptions': False, 'trade': False, 'cards': False},
        'version': 1, 'selected': 'FLEX', 'active': True, 'locked': False, 'failures': 0,
        'operations': [], 'events': [], 'transfer_ops': [], 'daily_transfers': {},
        'task_log': [], 'clarification': None, 'chat_draft_id': None, 'planSaved': False,
        'event_reservations': {}, 'valuation_events': [],
        'amount': max(0, planning_cash // 2),
        'customer_id': 'CUST-001', 'session_id': sid,
        'account': {
            'key': record['case_key'], 'kind': 'environment', 'label': record['label'],
            'name': record['name'], 'username': record['credentials']['username'],
            'tag': record.get('tag') or '环境',
            'scenario_id': record.get('scenario_id'), 'scenario_type': record.get('scenario_type'),
        },
    })
    apply_planning_profile(st, contract)
    return st


def dispatch(service, db, state, action, args):
    from .service import Fault, canonical
    if not isinstance(args, dict):
        raise Fault('INVALID_ARGUMENT', '参数应为对象')
    sid = state.get('session_id')
    if not isinstance(sid, str) or not sid:
        raise Fault('AUTH_REQUIRED', '演示会话不存在，请重新进入', 401)
    ensure_registry(db, sid)
    records = load_records(db, sid)
    active = account_key_of(state)
    if active not in records:
        active = DEFAULT_KEY

    if action == 'env.cases':
        # 当前账户身份随登记表同步：显示名、分类与登录名始终来自最新登记，
        # 已切换账户的历史账本无需重建即可显示新姓名与分类。
        sync_account_identity(db, state, active)
        row = db.execute('SELECT target,question,expires FROM env_challenges WHERE sid=?', (sid,)).fetchone()
        challenge = None
        if row and row[2] > time.time():
            challenge = {'target': row[0], 'question': row[1], 'expires_at_ms': int(row[2] * 1000)}
        fill_row = db.execute('SELECT target,grant,expires FROM env_fills WHERE sid=?', (sid,)).fetchone()
        fill = None
        if fill_row and fill_row[2] > time.time():
            fill_target = fill_row[0]
            fill = {'target': fill_target,
                    'username': records[fill_target]['credentials']['username'] if fill_target in records else '',
                    'fill_grant': fill_row[1], 'expires_at_ms': int(fill_row[2] * 1000)}
        order = [DEFAULT_KEY, *CASE_KEYS]
        return {'active': active, 'challenge': challenge, 'fill': fill,
                'accounts': [_public_account(records[key], active=(key == active))
                             for key in order if key in records]}

    if action == 'env.challenge':
        target = args.get('target')
        if target not in records:
            raise Fault('ENV_TARGET_UNKNOWN', '目标账户不存在')
        if target == active:
            raise Fault('ENV_TARGET_ACTIVE', '当前已在该账户，无需登录')
        question, answer = _challenge_question()
        expires = time.time() + CHALLENGE_TTL_SECONDS
        db.execute('''INSERT INTO env_challenges(sid,target,question,answer,expires) VALUES(?,?,?,?,?)
                      ON CONFLICT(sid) DO UPDATE SET target=excluded.target,question=excluded.question,
                      answer=excluded.answer,expires=excluded.expires''',
                   (sid, target, question, answer, expires))
        # 新授权题使旧的一次性填充授权失效（绑定目标账户）。
        db.execute('DELETE FROM env_fills WHERE sid=?', (sid,))
        return {'target': target, 'question': question,
                'expires_at_ms': int(expires * 1000), 'ttl_seconds': CHALLENGE_TTL_SECONDS}

    if action == 'env.answer':
        target = args.get('target')
        raw = args.get('answer')
        row = db.execute('SELECT target,answer,expires FROM env_challenges WHERE sid=?', (sid,)).fetchone()
        if not row:
            raise Fault('CHALLENGE_MISSING', '没有待验证的授权题，请先申请授权题')
        challenge_target, expected, expires = row
        if expires <= time.time():
            db.execute('DELETE FROM env_challenges WHERE sid=?', (sid,))
            raise Fault('CHALLENGE_EXPIRED', '授权题已过期，请重新申请')
        if target != challenge_target:
            raise Fault('CHALLENGE_TARGET_MISMATCH', '授权题与所选目标账户不一致，请重新申请')
        db.execute('DELETE FROM env_challenges WHERE sid=?', (sid,))  # 单次提交：对错都作废
        try:
            given = Fraction(str(raw).strip())
        except (ValueError, ZeroDivisionError, AttributeError):
            raise Fault('CHALLENGE_MISMATCH', '答案格式不正确，请填写精确分数')
        if given != Fraction(expected):
            raise Fault('CHALLENGE_MISMATCH', '答案不正确。本次授权题已作废，可重新申请')
        credentials = records[challenge_target]['credentials']
        grant = secrets.token_urlsafe(16)
        fill_expires = time.time() + CHALLENGE_TTL_SECONDS
        db.execute('''INSERT INTO env_fills(sid,target,grant,expires) VALUES(?,?,?,?)
                      ON CONFLICT(sid) DO UPDATE SET target=excluded.target,grant=excluded.grant,
                      expires=excluded.expires''', (sid, challenge_target, grant, fill_expires))
        # 口令不回传客户端：授权通过后发放一次性填充授权，登录时由本机服务端核对。
        return {'target': challenge_target, 'username': credentials['username'],
                'fill_grant': grant, 'expires_at_ms': int(fill_expires * 1000),
                'note': '授权通过：登录名已填入表单，请在时限内核对并点击登录确认；核对由本机服务完成。'}

    if action == 'env.login':
        target = args.get('target')
        username, password = args.get('username'), args.get('password')
        fill_grant = args.get('fill_grant')
        if not isinstance(username, str) or not username.strip():
            raise Fault('INVALID_ARGUMENT', '请输入登录名')
        if target not in records:
            raise Fault('ENV_TARGET_UNKNOWN', '目标账户不存在')
        if target == active:
            raise Fault('ENV_TARGET_ACTIVE', '当前已在该账户')
        credentials = records[target]['credentials']
        if fill_grant is not None:
            row = db.execute('SELECT target,grant,expires FROM env_fills WHERE sid=?', (sid,)).fetchone()
            if not row:
                raise Fault('ENV_FILL_MISSING', '没有有效的授权填充，请重新申请授权题')
            fill_target, expected_grant, fill_expires = row
            if fill_expires <= time.time():
                db.execute('DELETE FROM env_fills WHERE sid=?', (sid,))
                raise Fault('ENV_FILL_EXPIRED', '授权填充已过期，请重新申请授权题')
            if target != fill_target:
                raise Fault('ENV_FILL_TARGET_MISMATCH', '授权填充与所选目标账户不一致，请重新申请')
            if not isinstance(fill_grant, str) or not secrets.compare_digest(fill_grant, expected_grant):
                raise Fault('ENV_FILL_INVALID', '授权填充校验失败，请重新申请授权题')
            db.execute('DELETE FROM env_fills WHERE sid=?', (sid,))  # 单次使用
            if not secrets.compare_digest(username.strip(), credentials['username']):
                raise Fault('ENV_LOGIN_FAILED', '登录名与授权填充的账户不一致，请核对后重试')
        else:
            if not isinstance(password, str) or not password:
                raise Fault('INVALID_ARGUMENT', '请输入登录名和密码')
            if not secrets.compare_digest(username.strip(), credentials['username']) \
                    or not secrets.compare_digest(password, credentials['password']):
                raise Fault('ENV_LOGIN_FAILED', '登录名或登录凭据未通过核对；可通过授权题自动填充后再登录')
        stashed_before = canonical(state)
        db.execute('''INSERT INTO env_stash(sid,account_key,state) VALUES(?,?,?)
                      ON CONFLICT(sid,account_key) DO UPDATE SET state=excluded.state''',
                   (sid, active, stashed_before))
        first_login = load_stashed(db, sid, target) is None
        target_state = load_stashed(db, sid, target) or build_case_state(service, records[target], sid)
        state.clear()
        state.update(target_state)
        if records[target].get('contract'):
            apply_planning_profile(state, records[target]['contract'])
        return {'first_login': first_login, 'account': _public_account(records[target], active=True)}

    if action == 'env.credentials.update':
        username, password = args.get('username'), args.get('password')
        if not isinstance(username, str) or not 1 <= len(username.strip()) <= 64:
            raise Fault('INVALID_ARGUMENT', '登录名需为 1–64 个字符')
        username = username.strip()
        if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
            raise Fault('INVALID_ARGUMENT', f'新密码至少 {MIN_PASSWORD_LENGTH} 个字符')
        if any(key != active and records[key]['credentials']['username'] == username for key in records):
            raise Fault('ENV_USERNAME_TAKEN', '该登录名已被本会话其他账户使用')
        payload = records[active]
        payload['credentials'] = {'username': username, 'password': password}
        db.execute('UPDATE env_cases SET payload=? WHERE sid=? AND case_key=?',
                   (canonical_payload(payload), sid, active))
        account = state.get('account')
        if not isinstance(account, dict):
            account = {'key': active, 'kind': payload['kind'], 'label': payload['label'],
                       'name': payload['name'], 'scenario_id': payload.get('scenario_id')}
            state['account'] = account
        account['username'] = username
        return {'account': _public_account(payload, active=True)}

    raise Fault('NOT_FOUND', '接口不存在', 404)
