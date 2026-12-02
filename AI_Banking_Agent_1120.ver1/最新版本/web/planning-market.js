/* Calendar -> consented reserve -> cash capacity -> historical product research. */
(()=>{'use strict';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>'¥'+(n/100).toLocaleString('zh-CN',{maximumFractionDigits:2});
const pct=n=>typeof n==='number'?(n*100).toFixed(2)+'%':'暂无';
const buttons=document.createElement('div');buttons.id='feature-launchers';buttons.innerHTML='<button data-feature="planning">日历与个性化</button><button data-feature="market">Wind 市场研究</button>';
const dialog=document.createElement('dialog');dialog.id='feature-dialog';dialog.setAttribute('aria-labelledby','feature-title');
const merchantDialog=document.createElement('dialog');merchantDialog.id='merchant-confirm';merchantDialog.setAttribute('aria-labelledby','merchant-title');document.body.append(merchantDialog);
const bubble=document.createElement('aside');bubble.id='event-bubble';bubble.hidden=true;bubble.setAttribute('aria-live','polite');
document.body.append(buttons,dialog,bubble);let bank,current='planning',calendarData,contextData,ranking,busy=false,opened=false,editing=null,budgetEventId=null,armedDelete=null;
const $=id=>document.getElementById(id);
function launchState(){buttons.querySelectorAll('button').forEach(b=>b.disabled=!window.BankSession||window.BankSession.networkBusy||busy);}
window.addEventListener('bank-network-state',launchState);launchState();
function notify(text,error=false){const target=$('feature-status');if(target&&dialog.open){target.textContent=text;target.className=error?'feature-error':'feature-status';}else if(error){bubble.hidden=false;bubble.textContent=text;}}
async function run(fn){if(busy)return;busy=true;const activeButtons=dialog.querySelectorAll('button:not(:disabled)');activeButtons.forEach(x=>x.disabled=true);try{await fn();}catch(e){notify(e.message,true);}finally{busy=false;activeButtons.forEach(x=>x.disabled=false);launchState();}}
function changed(){window.dispatchEvent(new Event('bank-feature-refresh'));}
// 城市编号来自大众点评官方城市列表。
const dianpingCityCodes=new Map([
 ['杭州','3'],['珠海','206'],['广州','4'],['深圳','7'],
 ['北京','2'],['上海','1'],['香港','341'],['澳门','342'],
]);
const dianpingHome='https://www.dianping.com/';
const defaultMerchantKeyword='餐厅';

function dianpingSearchUrl(city,keyword){
 const cityName=String(city??'').trim().replace(/(?:特别行政区|市)$/,'').replace(/^澳門$/,'澳门');
 const code=dianpingCityCodes.get(cityName);
 return code?dianpingHome+`search/keyword/${code}/0_${encodeURIComponent(keyword)}`:dianpingHome;
}
function merchantLinks(dianpingUrl,dianpingLabel){
 return `<div class="merchant-actions">
  <a href="https://www.meituan.com/" target="_blank" rel="noopener noreferrer">打开美团官网</a>
  <a href="${dianpingUrl}" target="_blank" rel="noopener noreferrer">${dianpingUrl===dianpingHome?'打开大众点评官网':dianpingLabel}</a>
 </div>`;
}
function queryLinks(city){
 return merchantLinks(dianpingSearchUrl(city,defaultMerchantKeyword),'在大众点评搜索「餐厅」');
}
function reservationForm(e){return `<form class="event-budget" data-event="${esc(e.id)}"><b>${esc(e.date)} · ${esc(e.title)}</b><small>${e.source==='google'?'Google 日历':'项目内日历'}</small><label>大致预算（元）<input name="amount" type="number" min="0.01" step="0.01" required placeholder="例如 1000"></label><div><button type="submit">确认预留</button><button type="button" data-decline="${esc(e.id)}">暂不预留</button></div></form>`;}
function currentReservation(id){
 return calendarData?.reservations?.find(r=>r.event_id===id&&r.status==='reserved');
}
function hasReminder(id){return !!calendarData?.reminders?.some(e=>e.id===id);}
function budgetPanel(){
 const events=(calendarData?.events||[]).filter(event=>currentReservation(event.id)||
  (event.special&&event.date>=calendarData.today&&!(event.source==='google'&&calendarData.google?.status==='sync_failed')));
 if(!events.some(event=>event.id===budgetEventId))budgetEventId=events[0]?.id??null;
 const saved=currentReservation(budgetEventId);
 return `<section class="scenario-budget" aria-labelledby="scenario-budget-title">
 <h3 id="scenario-budget-title">场景预算</h3>
 <p id="scenario-budget-help">为事件预留预算，确认后会更新可配置资金。账户余额不会扣款。</p>
 <form class="event-budget" id="scenario-budget-form">
 <div class="scenario-budget-fields">
 <label>选择事件<select name="event_id" required ${events.length?'':'disabled'}>${events.map(event=>`<option value="${esc(event.id)}" ${event.id===budgetEventId?'selected':''}>${esc(event.date)} · ${esc(event.title)}${event.source==='google'?'（Google）':''}</option>`).join('')||'<option value="">暂无可设置预算的事件</option>'}</select></label>
 <label>预算金额（元）<input name="amount" type="number" inputmode="decimal" min="0.01" step="0.01" required value="${saved?(saved.amount_minor/100).toFixed(2):''}" placeholder="例如 1000.00" aria-describedby="scenario-budget-help" ${events.length?'':'disabled'}></label>
 </div>
 <button type="submit" ${events.length?'':'disabled'}>${saved?'更新预留':'确认预留'}</button>
 <button type="button" id="scenario-budget-decline" ${hasReminder(budgetEventId)?'':'hidden'}>暂不预留</button>
 ${events.length?'':'<button type="button" id="budget-add-event">添加事件以设置预算</button>'}
 <p id="scenario-budget-status" role="status"></p>
 </form></section>`;
}
function bubbleView(){const events=calendarData?.reminders||[];bubble.hidden=!events.length;if(!events.length)return;bubble.innerHTML=`<button class="bubble-close" aria-label="本次稍后提醒">×</button><b>未来一周有 ${events.length} 个特别事件</b>${reservationForm(events[0])}<p id="bubble-status" role="status">需要为这次安排预留多少预算？确认后会同步调整推荐额度。</p><button id="bubble-all">查看全部日历</button>`;bubble.querySelector('.bubble-close').onclick=()=>bubble.hidden=true;$('bubble-all').onclick=()=>open('planning');bindBudget(bubble);}
function budgetMessage(message,error=false){
 const target=dialog.open?$('scenario-budget-status'):$('bubble-status');
 if(target){target.textContent=message;target.className=error?'feature-error':'feature-status';}
}
function bindBudget(container){
 container.querySelectorAll('.event-budget').forEach(form=>form.onsubmit=e=>{
  e.preventDefault();
  const data=new FormData(form),raw=String(data.get('amount'));
  const [yuan,fraction='']=raw.split('.');
  const amount=Number(yuan)*100+Number(fraction.padEnd(2,'0'));
  if(!/^\d+(\.\d{1,2})?$/.test(raw)||!Number.isSafeInteger(amount)||amount<=0){
   budgetMessage('请输入大于 0 的预算金额，最多保留两位小数。',true);return;
  }
  reserve(form.dataset.event||data.get('event_id'),amount,'reserve');
 });
 container.querySelectorAll('[data-decline]').forEach(button=>button.onclick=()=>reserve(button.dataset.decline,0,'decline'));
}
async function reserve(id,amount,decision){
 if(!id||busy)return;
 if(bank.networkBusy){budgetMessage('上一项操作正在处理，请稍后再试。',true);return;}
 const event=calendarData?.events?.find(e=>e.id===id);
 busy=true;
 try{
  const result=await bank.extension('calendar/reserve',{event_id:id,amount_minor:amount,decision});
  calendarData=result.calendar;budgetEventId=id;ranking=null;bubbleView();changed();
  if(dialog.open){render();budgetMessage(result.conclusion);}
  if(decision==='reserve'&&event)offerMerchant(event,amount);
 }catch(e){budgetMessage(e.message,true);}finally{busy=false;launchState();}
}
function offerMerchant(event,amount){
 const city=String(event.city??'').trim();
 merchantDialog.innerHTML=`
  <h2 id="merchant-title">查找商户</h2>
  <p>已预留 ${money(amount)} · ${esc(event.title)}${city?` · ${esc(city)}`:''}</p>
  <label>公开搜索词<input id="merchant-query" maxlength="120" value="${defaultMerchantKeyword}"></label>
  <p id="merchant-dianping-help"></p>
  ${merchantLinks(dianpingSearchUrl(city,defaultMerchantKeyword),'在大众点评搜索')}
  <div class="merchant-tools">
   <button type="button" id="merchant-copy">复制搜索词</button>
   <button type="button" id="merchant-cancel">暂不跳转</button>
  </div>
  <p id="merchant-status" role="status"></p>`;
 const query=merchantDialog.querySelector('#merchant-query');
 const dianping=merchantDialog.querySelector('.merchant-actions a:last-child');
 const help=merchantDialog.querySelector('#merchant-dianping-help');
 const status=merchantDialog.querySelector('#merchant-status');
 function keyword(){
  const value=query.value.trim()||defaultMerchantKeyword;
  return value.toWellFormed?.()??value;
 }
 function updateSearch(){
  const value=keyword();
  const url=dianpingSearchUrl(city,value);
  dianping.href=url;
  dianping.textContent=url===dianpingHome?'打开大众点评官网':'在大众点评搜索';
  help.textContent=url===dianpingHome
   ?'可复制搜索词，在美团或大众点评官网选择城市后粘贴搜索。'
   :'大众点评链接会带上城市和搜索词。若遇到登录页或搜索框未带入，可复制搜索词后粘贴。美团从官网进入。';
  status.textContent='';
 }
 query.oninput=updateSearch;
 merchantDialog.querySelector('#merchant-copy').onclick=async()=>{
  const value=keyword();
  try{
   await navigator.clipboard.writeText(value);
   status.textContent='已复制搜索词，可在商户网站粘贴。';
  }catch{
   query.value=value;
   query.focus();
   query.select();
   status.textContent='未能自动复制。搜索词已选中，请手动复制。';
  }
 };
 merchantDialog.querySelector('#merchant-cancel').onclick=()=>merchantDialog.close();
 updateSearch();
 if(!merchantDialog.open)merchantDialog.showModal();
}
function planning(){const s=bank.state,p=s.personal_profile||{},sim=s.simulation,events=calendarData?.events||[],edit=events.find(e=>e.id===editing);if(armedDelete&&!events.some(e=>e.id===armedDelete))armedDelete=null;return `<div class="feature-note"><b>事件预留 ${money(calendarData?.reserved_minor||0)}</b><span>当前可配置 ${money(bank.capacity())}。预留不会扣款；到期后保留，直到你手动释放。</span></div>
${budgetPanel()}
<details id="local-calendar" open><summary>项目内日历</summary><form id="event-form"><input type="hidden" name="id" value="${esc(edit?.id||'')}"><div class="feature-grid"><label>事件名称<input name="title" maxlength="120" placeholder="家人生日、纪念日、聚餐" value="${esc(edit?.title||'')}" required></label><label>日期<input name="date" type="date" required value="${esc(edit?.date||calendarData?.today)}"></label><label>城市（可选）<input name="city" maxlength="40" placeholder="仅用于商户搜索" value="${esc(edit?.city||'')}"></label></div><button>${edit?'保存事件修改':'添加特别事件'}</button>${edit?'<button type="button" id="event-edit-cancel">取消编辑</button>':''}</form><div class="calendar-list">${events.map(e=>`<div><b>${esc(e.date)}</b> ${esc(e.title)} <small>${e.source==='google'?'Google':'本地'}</small> ${e.source==='local'?`<button data-edit-event="${esc(e.id)}">编辑事件</button><button data-delete-event="${esc(e.id)}" class="${armedDelete===e.id?'delete-armed':''}">${armedDelete===e.id?'确认删除':'删除事件'}</button>`:''}${e.city?` <small>${esc(e.city)}</small>`:''}${queryLinks(e.city)}</div>`).join('')||'<p>尚未添加事件。</p>'}</div></details>
<h3>Google 日历</h3><p>${esc(calendarData?.google?.message||'尚未连接')}</p><p>保留独立的只读同步：配置服务器授权后，每次打开页面读取未来一周。授权设置见交付目录中的 GOOGLE_CALENDAR.md。</p><button id="google-sync">读取 Google 日历</button>
<h3>已确认预留</h3>${(calendarData?.reservations||[]).filter(r=>r.status==='reserved').map(r=>`<div class="reserved-row"><span>${esc(r.title)} · ${esc(r.date)} · ${money(r.amount_minor)}</span><button data-release="${esc(r.event_id)}">释放预留</button></div>`).join('')||'<p>暂无资金预留。</p>'}
<h3>个性化收支与风险条件</h3><form id="profile-form"><div class="feature-grid">${field('每月工资（元）','monthly_income_minor',sim.monthly_income_minor/100,0,10000000,.01)}${field('每月支出（含订阅，元）','monthly_expense_minor',sim.monthly_expense_minor/100,0,10000000,.01)}${field('发薪日','salary_day',sim.salary_day,1,28,1)}${field('月度支出日','expense_day',sim.expense_day,1,28,1)}${field('风险偏好（1–5）','risk_tolerance',p.risk_tolerance||1,1,5,1)}${field('风险承受力（1–5）','risk_capacity',p.risk_capacity||1,1,5,1)}${field('用款期限（月）','horizon_months',s.goal.months,1,36,1)}${field('应急金（元）','emergency_minor',s.goal.emergency/100,0,10000000,.01)}${field('其他必要用款（不含事件，元）','upcoming_obligations_minor',s.goal.need/100,0,10000000,.01)}${field('持仓模拟年收益（%）','annual_return',sim.annual_return*100,0,30,.1)}${field('收益预演年波动（%）','annual_volatility',sim.annual_volatility*100,0,100,.1)}</div><p>模拟参数只影响未来入账与预演，历史流水不改写。模拟收益累积在持仓市值中，赎回后才成为现金；不是市场实时行情。开发者工具可推进模拟日期。</p><button>保存个人条件</button></form>`;}
function field(label,name,value,min,max,step){return `<label>${label}<input name="${name}" type="number" min="${min}" max="${max}" step="${step}" value="${value}" required></label>`;}
function spark(points){if(!points||points.length<2)return '';const values=points.map(x=>x.close),min=Math.min(...values),max=Math.max(...values);return `<svg viewBox="0 0 260 70" aria-label="最近60个观察日走势" role="img"><polyline fill="none" stroke="#6c64d4" stroke-width="2" points="${values.map((v,i)=>`${4+252*i/(values.length-1)},${64-58*(v-min)/(max-min||1)}`).join(' ')}"/></svg>`;}
function navSpark(points){if(!points||points.length<2)return '';const values=points.map(x=>x.close),times=points.map(x=>Date.parse(x.date+'T00:00:00Z')),min=Math.min(...values),max=Math.max(...values),span=times[times.length-1]-times[0];const xy=(i)=>`${(4+252*(times[i]-times[0])/(span||1)).toFixed(2)},${(64-58*(values[i]-min)/(max-min||1)).toFixed(2)}`;let sections=[],part=[xy(0)];for(let i=1;i<points.length;i++){if((times[i]-times[i-1])/86400000>12){if(part.length>1)sections.push(part);part=[];}part.push(xy(i));}if(part.length>1)sections.push(part);return `<svg viewBox="0 0 260 70" aria-label="最近净值走势，超过12天的缺口断开" role="img">${sections.map(s=>`<polyline fill="none" stroke="#6c64d4" stroke-width="2" points="${s.join(' ')}"/>`).join('')}</svg>`;}
function cnDay(day){
  const rows = day.stocks.map(stock => `<tr><td>${esc(stock.symbol)}</td><td>${pct(stock.p_up)}</td><td>${pct(stock.mu_net)}</td><td>${pct(stock.weight)}</td></tr>`).join('');
  return `<p>模型现金权重 ${pct(day.cash)}</p><div class="feature-table"><table><thead><tr><th>股票代码</th><th>模型上涨概率</th><th>预计扣费后收益</th><th>模型目标权重</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function cnResearch(data){
  if(!data) return '';
  if(!data.days?.length) return `<h3>A 股量化研究</h3><p>${esc(data.error||'暂无历史预测。')}</p>`;
  const days=data.days;
  const options=days.map((day,i)=>`<option value="${i}" ${i===days.length-1?'selected':''}>${esc(day.date)}</option>`).reverse().join('');
  return `<h3>A 股量化研究</h3><p>${esc(data.strategy)} · 沪深 ${esc(data.universe_size)} 股历史样本。以下为样本外预测及模拟配置。</p><label>研究交易日 <select id="cn-research-date">${options}</select></label><div id="cn-research-day">${cnDay(days[days.length-1])}</div>`;
}
function market(){const status=bank.state.market_status||{};return `<div class="feature-note"><b>${esc(contextData?.headline||'本地 Wind 数据暂不可用')}</b><span>${status.synthetic?'当前全部或部分数据为合成样本。':''}</span></div><div class="index-grid">${(contextData?.indices||[]).map(i=>`<article><small>${esc(i.code)} · ${esc(i.as_of)} ${i.stale?'（数据已过时）':''}</small><h3>${esc(i.name)}</h3><b>${i.close.toFixed(2)}</b><p>单日 ${pct(i.change_1d)} / 20日 ${pct(i.change_20d)}</p>${spark(i.points)}<small>${esc(i.sector||'宽基指数')} · ${esc(i.source)}</small></article>`).join('')||'<p>暂无可用指数数据。</p>'}</div>
${(contextData?.macro||[]).length?'<h3>宏观观察</h3><p>表中标注的发布日期未经独立核验，宏观数据暂不触发风险门槛。</p><div class="feature-table"><table><tr><th>指标</th><th>数值</th><th>观察日</th><th>标注的发布日期</th></tr>'+contextData.macro.map(m=>`<tr><td>${esc(m.indicator)}</td><td>${m.value} ${esc(m.unit)}</td><td>${esc(m.date)}</td><td>${esc(m.available_date)} ${m.stale?'过时':''}</td></tr>`).join('')+'</table></div>':''}
${cnResearch(contextData?.cn_quant)}
<h3>已接入的 Wind 数据</h3><p>${status.loaded?`服务启动时读取项目内固定数据快照：${status.product_count} 个产品、${status.price_rows} 条净值、${status.index_count} 个指数、${status.macro_rows} 条宏观记录。数据区间 ${esc(status.start_date)} 至 ${esc(status.end_date)}。` :esc(status.message||'本地数据暂不可用。')}</p>${(status.warnings||[]).map(w=>`<p class="feature-error">${esc(w)}</p>`).join('')}
<details><summary>查看产品历史净值（${(contextData?.product_observations||[]).length} 项）</summary><p>仅展示实际观测，不填补缺口；图上超过12天的间隔断开。近20个观察间隔变化不是年化收益，银行理财单位净值和基金复权净值口径不同，不能直接混排。</p><div class="feature-table"><table><thead><tr><th>产品与净值口径</th><th>最近净值</th><th>近20观察间隔变化</th><th>历史走势</th></tr></thead><tbody>${(contextData?.product_observations||[]).map(p=>`<tr><td>${esc(p.name)}<small>${esc(p.code)} · ${esc(p.basis_label)}</small></td><td>${p.latest_nav.toFixed(4)}<small>${esc(p.as_of)} ${p.stale?'（过时）':''}</small></td><td>${pct(p.change_20_observations)}</td><td>${navSpark(p.points)}<small>${esc(p.points[0]?.date||'')} — ${esc(p.as_of)}</small></td></tr>`).join('')}</tbody></table></div></details>
<h3>产品候选与情景收益</h3><p>已扣除事件预留 ${money(calendarData?.reserved_minor||0)}，可配置资金 ${money(bank.capacity())}。此处是研究演示，不代表购买资格或收益保证。手动风险参数并非正式风险问卷或适当性评估。</p><button id="quant-rank">计算推荐</button><div>${ranking?renderRanking(ranking):'<p>点击计算，或先修改个人条件。</p>'}</div>`;}
function renderRanking(r){return `<p>${esc(r.methodology)}</p>${r.warnings.map(w=>`<p class="feature-error">${esc(w)}</p>`).join('')}<div class="feature-table"><table><thead><tr><th>产品</th><th>年化收益</th><th>波动</th><th>夏普</th><th>回撤</th><th>期限情景收益</th></tr></thead><tbody>${r.ranked.map(p=>`<tr><td>${esc(p.name)}<small>${esc(p.metrics.start_date)} — ${esc(p.metrics.end_date)} · ${p.metrics.observations} 个日收益</small></td><td>${pct(p.metrics.annualized_return)}</td><td>${pct(p.metrics.annualized_volatility)}</td><td>${p.metrics.sharpe.toFixed(3)}</td><td>${pct(p.metrics.max_drawdown)}</td><td>${pct(p.scenario_return)} / ${money(p.scenario_gain_minor)}</td></tr>`).join('')}</tbody></table></div>${!r.ranked.length?'<p>没有满足当前条件且数据充分的候选产品。</p>':''}<details open><summary>排除原因</summary>${r.excluded.map(p=>`<p>${esc(p.name)}：${p.reasons.map(esc).join('；')}</p>`).join('')||'<p>无。</p>'}</details>`;}
function render(){dialog.innerHTML=`<button id="feature-close" aria-label="关闭个性化与市场面板">关闭</button><h2 id="feature-title">${current==='planning'?'日历与个性化资金安排':'Wind 市场与产品研究'}</h2><nav><button data-tab="planning">日历与预算</button><button data-tab="market">市场与推荐</button></nav><p id="feature-status" role="status"></p>${current==='planning'?planning():market()}<hr><button id="audit-export">下载本会话操作日志</button>`;bind();}
dialog.addEventListener('close',()=>{armedDelete=null;});
async function open(tab){bank=window.BankSession;if(!bank){notify('账户服务尚未就绪，请启动本机服务后刷新页面。',true);return;}if(bank.networkBusy){notify('上一项操作正在处理，请稍后打开面板。',true);return;}await run(async()=>{calendarData=await bank.extensionRead('calendar');if(tab==='market')contextData=await bank.extensionRead('market/context');current=tab;render();if(!dialog.open)dialog.showModal();});}
function bind(){ $('feature-close').onclick=()=>dialog.close();dialog.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{if(current!==b.dataset.tab)open(b.dataset.tab);});bindBudget(dialog);
 const researchDate=$('cn-research-date');
 if(researchDate) researchDate.onchange=()=>{$('cn-research-day').innerHTML=cnDay(contextData.cn_quant.days[Number(researchDate.value)]);};
 const budget=$('scenario-budget-form');
 if(budget){
  const decline=$('scenario-budget-decline');
  decline.onclick=()=>reserve(budget.elements.event_id.value,0,'decline');
  budget.elements.event_id.onchange=e=>{
   budgetEventId=e.target.value;const saved=currentReservation(budgetEventId);
   budget.elements.amount.value=saved?(saved.amount_minor/100).toFixed(2):'';
   decline.hidden=!hasReminder(budgetEventId);
   budget.querySelector('button[type=submit]').textContent=saved?'更新预留':'确认预留';budgetMessage('');
  };
 }
 if($('budget-add-event'))$('budget-add-event').onclick=()=>{$('local-calendar').open=true;$('event-form').elements.title.focus();};
 dialog.querySelectorAll('[data-release]').forEach(b=>b.onclick=()=>run(async()=>{const r=await bank.extension('calendar/release',{event_id:b.dataset.release});calendarData=r.calendar;ranking=null;changed();render();bubbleView();notify('预留已释放。');}));
 if($('event-form'))$('event-form').onsubmit=e=>{e.preventDefault();run(async()=>{const f=new FormData(e.target),r=await bank.extension('calendar/save',{...(f.get('id')?{id:f.get('id')}:{}),title:f.get('title'),date:f.get('date'),city:f.get('city'),special:true});calendarData=r.calendar;budgetEventId=r.event.id;editing=null;render();bubbleView();const amount=$('scenario-budget-form').elements.amount;if(budgetEventId===r.event.id){notify('事件已保存，可以设置预算。');amount.focus();}else notify('事件已保存。可为今天及以后的事件设置预算。');});};
 dialog.querySelectorAll('[data-edit-event]').forEach(b=>b.onclick=()=>{editing=b.dataset.editEvent;armedDelete=null;render();});
 if($('event-edit-cancel'))$('event-edit-cancel').onclick=()=>{editing=null;render();};
 dialog.querySelectorAll('[data-delete-event]').forEach(b=>b.onclick=()=>{const id=b.dataset.deleteEvent;
  if(armedDelete!==id){armedDelete=id;render();notify('再次点击「确认删除」将移除该事件。若已有资金预留，请先释放预留。');Array.from(dialog.querySelectorAll('[data-delete-event]')).find(button=>button.dataset.deleteEvent===id)?.focus();return;}
  armedDelete=null;
  run(async()=>{let r;
  try{r=await bank.extension('calendar/delete',{id});}catch(error){render();throw error;}calendarData=r.calendar;if(editing===id)editing=null;if(budgetEventId===id)budgetEventId=null;ranking=null;changed();render();bubbleView();notify('事件已删除。');});});
 if($('profile-form'))$('profile-form').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target),body={};for(const [k,v] of f)body[k]=k.endsWith('_minor')?Math.round(Number(v)*100):k.startsWith('annual_')?Number(v)/100:Number(v);run(async()=>{await bank.extension('profile',body);ranking=null;changed();render();notify('个人条件已保存。');});};
 if($('google-sync'))$('google-sync').onclick=()=>run(async()=>{const r=await bank.extension('calendar/google/sync',{calendar_only:true});calendarData=r.calendar;render();bubbleView();notify(calendarData.google.message);});
 if($('quant-rank'))$('quant-rank').onclick=()=>run(async()=>{ranking=await bank.extension('market/recommend',{});contextData=ranking.market;render();notify('已根据历史数据和事件预留完成筛选。');});
 $('audit-export').onclick=()=>run(async()=>{const r=await bank.extensionRead('audit/export'),url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='AI_Banking_Agent_1027.ver2-session-log.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify('日志已导出。');});
}
buttons.onclick=e=>{const b=e.target.closest('[data-feature]');if(b)open(b.dataset.feature);};
window.addEventListener('bank-feature-open',e=>{if(['planning','market'].includes(e.detail.tab))open(e.detail.tab);});
async function startup(){if(opened||!window.BankSession)return;opened=true;bank=window.BankSession;try{const r=await bank.extension('page/open',{calendar_only:true});calendarData=r.calendar;bubbleView();}catch(e){bubble.hidden=false;bubble.textContent='日历读取暂未完成：'+e.message;}}
window.addEventListener('bank-ready',startup);if(window.BankSession)startup();
})();
