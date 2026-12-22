const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { webcrypto } = require('node:crypto');

const web = path.resolve(__dirname, '../web');
const source = fs.readFileSync(path.join(web, 'backend-client.js'), 'utf8');
const workspace = fs.readFileSync(path.join(web, 'journey-workspace.js'), 'utf8');
const formatLine = workspace.match(/^const fmt=.*$/m)[0];
const format = vm.runInNewContext(formatLine + '\nfmt', { ui: { hidden: false } });

function snapshot(available) {
  return { state: { available }, catalog: [], total: available, capacity: 0 };
}

function succeeded(data) {
  return { ok: true, body: { status: 'succeeded', data, error: null } };
}

const malformed = [
  ['missing available cents', succeeded({ ...snapshot(0), state: {} })],
  ['unsafe available cents', succeeded(snapshot(Number.MAX_SAFE_INTEGER + 1))],
  ['fractional available cents', succeeded(snapshot(0.5))],
  ['string available cents', succeeded(snapshot('12345'))],
  ['bad catalog', succeeded({ ...snapshot(0), catalog: {} })],
  ['missing envelope', { ok: true, body: snapshot(0) }],
  ['service error', { ok: false, body: { status: 'failed', data: null, error: { message: 'Synthetic failure' } } }],
  ['failed status with payload', { ok: true, body: { status: 'failed', data: snapshot(0), error: null } }],
];

function gateway(initial) {
  let reply = initial;
  const calls = [];
  const ctx = {
    structuredClone, crypto: webcrypto, setTimeout, clearTimeout, AbortController, Event,
    dispatchEvent() {},
    async fetch(url, options) {
      calls.push([options.method, url]);
      assert.ok(url === '/api/session' || url === '/api/snapshot', 'unexpected request');
      const next = url === '/api/session' ? succeeded({}) : reply;
      return { ok: next.ok, json: async () => structuredClone(next.body) };
    },
  };
  vm.runInNewContext(source, ctx);
  return {
    connect: () => ctx.BankGateway.createBackendSession(),
    setReply(next) { reply = next; },
    calls,
  };
}

const sessionRequests = [['POST', '/api/session'], ['GET', '/api/snapshot']];
const refreshRequest = ['GET', '/api/snapshot'];

(async () => {
  const failures = [];
  let passed = 0;
  async function check(name, test) {
    try {
      await test();
      passed++;
    } catch (error) {
      failures.push(name);
      console.error(name + ': ' + error.message);
    }
  }

  await check('zero and positive cents display identically after refresh', async () => {
    const connection = gateway(succeeded(snapshot(12345)));
    const bank = await connection.connect();
    assert.equal(bank.state.available, 12345);
    assert.equal(format(bank.state.available), '¥123.45');
    connection.setReply(succeeded(snapshot(0)));
    await bank.refresh();
    assert.equal(bank.state.available, 0);
    assert.equal(format(bank.state.available), '¥0');
    connection.setReply(succeeded(snapshot(12345)));
    await bank.refresh();
    assert.equal(format(bank.state.available), '¥123.45');
    assert.deepEqual(connection.calls, [...sessionRequests, refreshRequest, refreshRequest]);
  });

  for (const [name, bad] of malformed) {
    await check('startup rejects ' + name, async () => {
      const connection = gateway(bad);
      await assert.rejects(connection.connect);
      assert.deepEqual(connection.calls, sessionRequests);
    });

    await check('refresh rejects ' + name + ' and keeps the last verified balance', async () => {
      const connection = gateway(succeeded(snapshot(12345)));
      const bank = await connection.connect();
      connection.setReply(bad);
      const result = await bank.refresh().then(() => 'resolved', () => 'rejected');
      assert.deepEqual(connection.calls, [...sessionRequests, refreshRequest]);
      assert.equal(result, 'rejected');
      assert.equal(bank.state.available, 12345);
      assert.equal(format(bank.state.available), '¥123.45');
      assert.equal(bank.networkBusy, false);
    });
  }

  console.log(JSON.stringify({ passed, failed: failures.length }));
  if (failures.length) process.exitCode = 1;
})().catch(error => { console.error(error); process.exitCode = 1; });
