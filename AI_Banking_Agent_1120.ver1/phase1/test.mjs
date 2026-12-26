import {chromium} from 'playwright-core'
import {createServer} from 'node:http'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {once} from 'node:events'
const ledger=['A','B'].map((key,i)=>({account:{key},customer_id:'demo',consent:{read:true},version:1,day:Date.UTC(2026,10,2),available:12000+i,planning_profile:{income_ready:i===1},simulation:{monthly_income_minor:i?0:99999},transactions:[{date:'2026-11-01',name:key+'-bill',amount:-100-i}]}))
import {createRequire} from 'node:module'
const original=createRequire(import.meta.url)('../最新版本/web/journey-engine.js').createSession()
const requests=[]
for(const s of ledger){
 Object.assign(s,{profile:original.state.profile,budget:original.state.budget,goal:original.state.goal,
   market_status:{loaded:true,index_count:2,product_count:3,end_date:'2026-11-12'}})
 s.account.name=s.account.key+'-profile'
 s.transactions[0].status='booked'
}
const before=structuredClone(ledger)
let active=0,delay=false,deny=false,invalid=false,expiry=null,release,started
const methods=[]
const server=createServer((req,res)=>{
 methods.push(req.method)
 const path=req.url.split('?')[0]==='/readonly.html'?'/readonly.html':req.url
 requests.push(path)
 if(path==='/api/finance-news')return res.end(JSON.stringify({checked:100,items:[{title:'Fixture headline',source:'Local',published:99}]}))
 if(path==='/api/experience/status')return res.end(JSON.stringify({schema_version:'1.0.0',status:'succeeded',error:null,simulated:true,data:{identity_scope:'local_demo_session',count:7,coverage:'Fixture coverage',retention:'Fixture retention'}}))
 if(['/readonly.js','/readonly.html','/'].includes(path)){
  res.setHeader('content-type',path.endsWith('.js')?'application/javascript':'text/html;charset=utf-8')
  return res.end(readFileSync(new URL('../最新版本/web'+(path==='/'?'/index.html':path),import.meta.url)))
 }
 if(!path.startsWith('/api/')){res.statusCode=404;return res.end()}
 const s={...ledger[active],consentExpiresAt:expiry}
 const data=path==='/api/snapshot'?{state:s,total:s.available,capacity:original.capacity(),catalog:original.catalog}:path==='/api/accounts/overview'?{version:1,currency:'CNY',available_minor:s.available,total_minor:invalid?'bad':s.available}:path.startsWith('/api/transactions?month=')?{items:s.transactions.filter(t=>t.date.startsWith(path.split('=')[1]))}:null
 const body=JSON.stringify({schema_version:'1.0.0',status:deny?'rejected':'succeeded',error:deny?{code:'SCOPE_EXPIRED'}:null,trace:[],simulated:true,request_id:'test',data:deny?null:data})
 if(delay && path.includes('transactions')){delay=false;release=()=>res.end(body);started();return}
 res.end(body)
})
server.listen(0,'127.0.0.1')
await once(server,'listening')
let browser
try{
 browser=await chromium.launch({channel:'msedge',headless:true})
 const page=await browser.newPage()
 page.setDefaultTimeout(4000)
 const base='http://127.0.0.1:'+server.address().port
 await page.route('**/*',r=>r.request().url().startsWith(base+'/')?r.continue():r.abort())
 const visible=t=>page.getByText(t,{exact:false}).waitFor()
 const retry=()=>page.getByRole('button').click()
 const blocked=async()=>{await page.getByText(/授权待核对/).waitFor();assert.equal(await page.locator('article').count(),0)}
 await page.goto(base+'/readonly.html')
 await visible('A-bill');await visible('暂无估计')
 assert(!requests.includes('/api/finance-news'))
 for(const panel of await page.locator('summary').all())await panel.click()
 await visible('A-profile');await visible('12,860.00');await visible('30,000.00')
 await visible('现金管理类理财');await visible('2026-11-12')
 await visible('Fixture headline');await visible('7 条摘要')
 await page.locator('meter').first().waitFor()
 assert.deepEqual(await page.locator('meter').evaluateAll(ms=>ms.map(m=>m.value)),[0,100])
 await page.locator('input').fill('2026-10');await visible('当月暂无记录')
 await page.locator('input').fill('2026-11');await visible('A-bill')
 delay=true
 const pending=new Promise(r=>started=r)
 await retry();await pending;active=1;release();await blocked()
 await retry();await visible('B-bill');await visible('¥0.00')
 active=0;delay=true
 const stale=new Promise(r=>started=r)
 await retry();await stale;active=1;await retry();await visible('B-bill');release()
 await page.waitForTimeout(100);assert.equal(await page.getByText('A-bill').count(),0)
 assert.equal(await page.getByText(/A-profile/).count(),0)
 await page.getByText('客户资料').click();await visible('B-profile')
 await page.getByText('收支图表').click()
 await page.locator('meter').first().waitFor()
 assert.deepEqual(await page.locator('meter').evaluateAll(ms=>ms.map(m=>m.value)),[0,101])
 deny=true;await retry();await blocked();deny=false
 invalid=true;await retry();await blocked();invalid=false
 expiry=Date.now()+1200.75;await retry();await visible('B-bill');await blocked()
 expiry=null
 const originalState=original.state
 const month=new Date(originalState.day).toISOString().slice(0,7)
 const summary=original.summary(month)
 const fixture=structuredClone(ledger[1])
 ledger[1].transactions=originalState.transactions
 ledger[1].day=originalState.day
 await page.goto(base+'/readonly.html')
 await page.getByText('收支图表').click()
 await page.locator('meter').first().waitFor()
 assert.deepEqual(await page.locator('meter').evaluateAll(ms=>ms.map(m=>m.value)),[summary.income,summary.expense])
 assert.equal(await page.locator('article').count(),originalState.transactions.filter(t=>t.date.startsWith(month)).length)
 assert.deepEqual(ledger[1].transactions,originalState.transactions)
 ledger[1]=fixture
 await page.goto(base+'/readonly.html?off=profile');await visible('B-bill');await page.getByText('客户资料').click();assert.equal(await page.getByText('B-profile').count(),0);await page.getByRole('link',{name:'在原工作台处理'}).waitFor()
 await page.getByRole('link',{name:/返回工作台/}).click()
 assert.equal(page.url(),base+'/')
 assert.equal(await page.locator('#bank-app').count(),1)
 assert.deepEqual(ledger,before);assert(methods.every(m=>m==='GET'))
 console.log('Edge HTTP PASS',methods.length,'GETs')
}finally{await browser?.close();server.closeAllConnections();server.close()}
