const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

async function main() {
  const cases = [
    ['杭州', '3'], ['珠海', '206'], ['广州', '4'], ['深圳市', '7'],
    ['北京', '2'], ['上海', '1'], [' 香港特别行政区 ', '341'], ['澳門', '342'],
    ['成都', null], ['', null], ['constructor', null],
  ];
  const today = '2026-11-24';
  const events = cases.map(([city], index) => ({
    id: String(index), date: today, title: '合成测试事件', city, source: 'local', special: true,
  }));
  const calendar = { today, events };
  const stock = { symbol: '600000.SH', p_up: .6, mu_net: .02, weight: .5 };
  const market = {
    cn_quant: { strategy: 'cn_factor_v2', universe_size: 1, days: [
      { date: '2026-09-17', cash: .5, stocks: [stock] },
      { date: '2026-09-18', cash: 1, stocks: [{ ...stock, weight: 0 }] },
    ] },
  };
  const listeners = new Map();
  const elements = new Map();
  const document = {
    createElement() {
      return { setAttribute() {}, addEventListener() {}, querySelectorAll: () => [], showModal() { this.open = true; } };
    },
    body: { append(...nodes) { nodes.forEach(node => elements.set(node.id, node)); } },
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, { elements: { event_id: {}, amount: {} } });
      return elements.get(id);
    },
  };
  const reads = [];
  const window = {
    addEventListener: (name, callback) => listeners.set(name, callback),
    BankSession: {
      state: { simulation: {}, goal: {} },
      capacity: () => 0,
      extension: async () => ({ calendar }),
      extensionRead: async name => { reads.push(name); return name === 'market/context' ? market : calendar; },
    },
  };
  const source = fs.readFileSync(path.join(__dirname, '../web/planning-market.js'), 'utf8');
  vm.runInNewContext(source, { document, window });
  listeners.get('bank-feature-open')({ detail: { tab: 'planning' } });
  await new Promise(resolve => setImmediate(resolve));

  assert.deepEqual(reads, ['calendar']);
  const dialog = elements.get('feature-dialog');
  assert.equal(dialog.open, true);
  const links = [...dialog.innerHTML.matchAll(/href="(https:\/\/www\.dianping\.com\/[^"]*)" target="_blank" rel="noopener noreferrer"/g)];
  assert.equal(links.length, cases.length);
  const pairs = [...dialog.innerHTML.matchAll(/<div class="merchant-actions">([\s\S]*?)<\/div>/g)];
  assert.equal(pairs.length, cases.length);
  for (const [, pair] of pairs) {
    assert.match(pair, /href="https:\/\/www\.meituan\.com\/"/);
    assert.match(pair, /href="https:\/\/www\.dianping\.com\//);
  }
  const names = cases.map(([city, code], index) => {
    const url = new URL(links[index][1]);
    assert.equal(url.search, '');
    assert.equal(url.pathname, code ? '/search/keyword/' + code + '/0_' + encodeURIComponent('餐厅') : '/');
    return '事件行点评链接：' + (city || '空城市');
  });
  // 每个本地事件行同时提供编辑与删除入口（删除需两次点击确认，由绑定阶段处理）。
  assert.equal([...dialog.innerHTML.matchAll(/data-edit-event="/g)].length, cases.length);
  assert.equal([...dialog.innerHTML.matchAll(/data-delete-event="/g)].length, cases.length);
  assert.match(dialog.innerHTML, /删除事件/);
  names.push('个性化事件行提供编辑与删除入口');
  assert.match(dialog.innerHTML, /当前账户暂无环境画像/);
  assert.doesNotMatch(dialog.innerHTML, /保存个人条件/);

  window.BankSession.state.planning_profile = {
    inputs: { monthly_income_minor: 2500000, monthly_expense_minor: 1200000 },
    settings: { salary_day: 15, expense_day: 5 },
    goal: { months: 6, emergency: 200000, need: 300000 },
    risk_tolerance: 5, risk_capacity: 2, preference_ready: true, capacity_ready: true,
  };
  listeners.get('bank-feature-open')({ detail: { tab: 'planning' } });
  await new Promise(resolve => setImmediate(resolve));
  assert.match(dialog.innerHTML, /风险偏好<\/dt><dd>5 \/ 5/);
  assert.match(dialog.innerHTML, /风险承受能力<\/dt><dd>2 \/ 5/);
  assert.doesNotMatch(dialog.innerHTML, /profile-form|name="risk_capacity"|保存个人条件/);
  names.push('画像缺失有提示，切到环境账户后只读显示两个独立计算的等级');

  listeners.get('bank-feature-open')({ detail: { tab: 'market' } });
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(reads, ['calendar', 'calendar', 'calendar', 'market/context']);
  assert.match(dialog.innerHTML, /A 股量化研究/);
  assert.match(dialog.innerHTML, /2026-09-18/);
  assert.match(dialog.innerHTML, /模型现金权重 100\.00%/);
  const date = elements.get('cn-research-date');
  date.value = '0';
  date.onchange();
  assert.match(elements.get('cn-research-day').innerHTML, /模型现金权重 50\.00%/);
  names.push('从日历进入市场后可切换 A 股研究日期');
  console.log(JSON.stringify({ passed: names.length, cases: names }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
