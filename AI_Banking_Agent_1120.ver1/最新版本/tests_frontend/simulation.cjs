const assert=require('node:assert/strict');
const {createSession}=require('../web/journey-engine.js');
const cases=[];function test(name,fn){fn();cases.push(name);}
function ready(){
  const now=Date.now;
  Date.now=()=>Date.UTC(2026,9,26);
  let b;
  try {
    b=createSession();
  } finally {
    Date.now=now;
  }
  b.authorize({read:true,trade:true,subscriptions:true,transfer:true,cards:true});
  return b;
}
function riskTwo(){const state=ready().state;state.personal_profile={risk_tolerance:2,risk_capacity:2};return createSession(state);}
function run(b,type,id,n,mode='success'){const o=b.propose(type,id,n);if(o.level==='red')b.verify(o.id,'246810');b.execute(o.id,mode);return o;}
test('800 元转账同步余额资产账单与任务',()=>{const b=ready(),o=run(b,'transfer','R-WANG',80000);assert.equal(b.state.available,3784000);assert.equal(b.total(),12784000);assert.equal(b.summary().expense,1366000);assert.equal(b.state.transactions.at(-1).id,'TX-'+o.id);assert.equal(b.state.operations.at(-1).status,'succeeded');assert.equal(b.state.externalOut+b.total(),12864000);assert.throws(()=>b.execute(o.id,'success'));});
test('转账与卡管理分别授权',()=>{const b=createSession();b.authorize({read:true,trade:false,subscriptions:true});assert.throws(()=>b.propose('transfer','R-WANG',1));assert.throws(()=>b.propose('card_loss','CARD-DEBIT'));});
test('失败转账不扣款，未知阻止重复，查询只入账一次',()=>{const b=ready();run(b,'transfer','R-WANG',80000,'failed');assert.equal(b.state.available,3864000);const o=run(b,'transfer','R-WANG',80000,'unknown');assert.throws(()=>b.propose('transfer','R-WANG',80000));b.reconcile(o.id,'pending');assert.equal(b.state.available,3864000);b.reconcile(o.id,'success');assert.equal(b.state.available,3784000);assert.throws(()=>b.reconcile(o.id,'success'));assert.equal(b.state.transactions.filter(t=>t.category==='transfer').length,1);});
test('红色转账验证必需、错误验证码、关闭确认均不扣款',()=>{const b=ready(),o=b.propose('transfer','R-WANG',120000);assert.throws(()=>b.execute(o.id,'success'));assert.throws(()=>b.verify(o.id,'000000'));b.cancel(o.id);assert.throws(()=>b.verify(o.id,'246810'));assert.equal(b.state.available,3864000);});
test('超额非整数未知联系人均拒绝',()=>{const b=ready();for(const n of [-1,0,1.5,Infinity,3864001])assert.throws(()=>b.propose('transfer','R-WANG',n));assert.throws(()=>b.propose('transfer','INVALID',100));});
test('累计日限额与额度调整，不生成资金',()=>{const b=ready();run(b,'card_limit','CARD-DEBIT',100000);const total=b.total();run(b,'transfer','R-WANG',80000);assert.throws(()=>b.propose('transfer','R-LIN',20001));assert.throws(()=>b.propose('card_limit','CARD-DEBIT',79999));assert.equal(b.total(),total-80000);b.advance(1);run(b,'transfer','R-WANG',80000);});
test('限制解锁挂失联动转账，挂失不可解锁',()=>{const b=ready(),total=b.total();run(b,'card_lock','CARD-DEBIT');assert.throws(()=>b.propose('transfer','R-WANG',100));run(b,'card_unlock','CARD-DEBIT');run(b,'transfer','R-WANG',100);run(b,'card_loss','CARD-DEBIT');assert.throws(()=>b.propose('card_unlock','CARD-DEBIT'));assert.throws(()=>b.propose('transfer','R-WANG',1));assert.equal(b.total(),total-100);});
test('未知卡操作查询后同步状态，失败不改卡',()=>{const b=ready();run(b,'card_loss','CARD-DEBIT',null,'failed');assert.equal(b.state.cards[0].status,'active');const o=run(b,'card_lock','CARD-DEBIT',null,'unknown');b.reconcile(o.id,'success');assert.equal(b.state.cards[0].status,'locked');});
test('申请需次日审核，不当作立即开卡且重复查询不再开卡',()=>{const b=ready(),o=run(b,'card_apply');assert.equal(b.state.cards.length,2);assert.throws(()=>b.settleCard(o.id,'success'));b.advance(1);b.settleCard(o.id,'success');assert.equal(b.state.cards.length,3);assert.equal(b.total()+b.state.externalOut,b.state.initialTotal+b.state.externalIn);assert.throws(()=>b.settleCard(o.id,'success'));});
test('卡申请拒绝不增加卡数与余额',()=>{const b=ready(),o=run(b,'card_apply');b.advance(1);b.settleCard(o.id,'failed');assert.equal(b.state.cards.length,2);assert.equal(b.total()+b.state.externalOut,b.state.initialTotal+b.state.externalIn);});
test('快照恢复金额记录卡状态一致且编号不重复',()=>{let b=ready();run(b,'transfer','R-WANG',80000);run(b,'card_lock','CARD-DEBIT');const snapshot=b.state;b=createSession(snapshot);assert.equal(b.state.available,3784000);assert.equal(b.state.cards[0].status,'locked');assert.equal(b.summary().expense,1366000);const op=run(b,'card_unlock','CARD-DEBIT');assert.equal(new Set(b.state.operations.map(o=>o.id)).size,b.state.operations.length);assert.equal(b.total()+b.state.externalOut,b.state.initialTotal+b.state.externalIn);});
test('刷新恢复待确认要求重新验证',()=>{let b=ready();const o=b.propose('transfer','R-WANG',120000);b.verify(o.id,'246810');b=createSession(b.state);assert.throws(()=>b.execute(o.id,'success'));b.verify(o.id,'246810');b.execute(o.id,'success');});
test('授权变更/中断/目标变更使新操作失效，不回滚已执行',()=>{const b=ready();run(b,'transfer','R-WANG',100);const o=b.propose('card_loss','CARD-DEBIT');b.pause();assert.throws(()=>b.verify(o.id,'246810'));assert.equal(b.state.available,3863900);b.resume();const q=b.propose('transfer','R-WANG',100);b.authorize({read:true,trade:false,subscriptions:true,transfer:false,cards:true});assert.throws(()=>b.verify(q.id,'246810'));});
test('六个月锁定期加结算日不可用于六个月目标',()=>{const b=riskTwo();assert.equal(b.eligibility('TERM6').eligible,false);assert.equal(b.eligibility('TERM3').eligible,true);});
test('持续操作混合申购赎回订阅和转账资金守恒',()=>{const b=ready();run(b,'transfer','R-WANG',80000);run(b,'purchase');b.reviewSubscription('video');run(b,'subscription','video');const o=run(b,'redeem','POS-SEED',100000);b.advance(1);b.settle(o.id,'success');assert.equal(b.total()+b.state.externalOut,b.state.initialTotal+b.state.externalIn);});
console.log(JSON.stringify({passed:cases.length,cases},null,2));
