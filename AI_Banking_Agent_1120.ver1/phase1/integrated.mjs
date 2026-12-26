import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const base=process.argv[2]
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/)
const browser=await chromium.launch({channel:'msedge',headless:true})
try{
 const page=await browser.newPage()
 page.setDefaultTimeout(8000)
 const writes=[]
 await page.route('**/*',r=>{
   const req=r.request(),url=new URL(req.url())
   if(url.origin!==base)return r.abort()
   if(url.pathname==='/api/finance-news')return r.fulfill({json:{items:[{title:'Offline sample',source:'Fixture',published:42}],checked:100}})
   if(/^\/api\/(market|external|chat|analysis|knowledge)/.test(url.pathname))return r.abort()
   if(req.method()!=='GET')writes.push(url.pathname)
   return r.continue()
 })
 await page.goto(base+'/')
 await page.waitForFunction(()=>window.BankSession && document.querySelector('#bank-app')?.innerText.includes('总览'))
 await page.waitForFunction(()=>!window.BankSession.networkBusy);await page.evaluate(async()=>{await window.BankSession.authorize({read:true,trade:false,subscriptions:false,cards:false})})
 const old=await page.evaluate(()=>{const b=window.BankSession;return {total:b.total(),available:b.state.available,budget:b.state.budget,month:new Date(b.state.day).toISOString().slice(0,7),rows:b.state.transactions}})
 const fmt=n=>new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'}).format(n/100)
 writes.length=0
 await page.goto(base+'/readonly.html')
 await page.getByText('交易记录',{exact:true}).waitFor()
 const visible=async t=>page.getByText(t).first().waitFor()
 await visible(fmt(old.total));await visible(fmt(old.available))
 const rows=old.rows.filter(t=>t.date.startsWith(old.month))
 assert.equal(await page.locator('article').count(),rows.length)
 for(const [i,row] of rows.entries()){
   const line=await page.locator('article').nth(i).innerText()
   assert(line.includes(row.name)&&line.includes(fmt(row.amount)))
 }
 for(const el of await page.locator('summary').all())await el.click()
 await visible(fmt(old.budget));await visible('资料状态');await visible('可配置上限')
 await visible('现金管理类理财');await visible('Offline sample');await visible('本机演示会话')
 await page.locator('meter').first().waitFor()
 assert.equal(await page.locator('meter').count(),2)
 assert.equal(await page.locator('details').count(),7)
 for(const [i,key] of ['profile','budget','plan','market','chart','news','review'].entries()){
   await page.goto(base+'/readonly.html?off='+key)
   const box=page.locator('details').nth(i)
   await box.locator('summary').click()
   await box.locator('a').waitFor()
   assert.equal(await box.locator('p,meter').count(),0)
 }
 assert.deepEqual(writes,[])
 await page.locator('header a').first().click()
 await page.waitForFunction(()=>window.BankSession && document.querySelector('#bank-app')?.innerText.includes('总览'))
 assert.equal(await page.evaluate(()=>window.BankSession.state.available),old.available)
 console.log('Guardian Edge parity PASS',rows.length,'transactions, 7 rollbacks')
}finally{await browser.close()}
