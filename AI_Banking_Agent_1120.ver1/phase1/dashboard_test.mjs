import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const url=process.argv[2]
assert.match(url,/^http:\/\/127\.0\.0\.1:\d+$/)
const browser=await chromium.launch({channel:'msedge',headless:true})
try{
 async function open(suffix=''){
  const p=await browser.newPage({viewport:{width:1400,height:960}})
  p.setDefaultTimeout(7500)
  await p.route('**/*',r=>r.request().url().startsWith(url+'/')?r.continue():r.abort())
  await p.goto(url+'/'+suffix)
  return p
 }
 const a=await open()
 async function legacy(p){
  await p.getByText('可规划金额',{exact:true}).first().waitFor()
  for(const [label,title] of [['产品匹配','找到适合你的安排'],['情景验证','意外发生时，现金还够吗？'],['方案与活动','SAVED & TRACEABLE / 04']]){
   await p.locator('[data-testid="stSidebar"]').getByText(label,{exact:true}).first().click()
   await p.getByText(title,{exact:true}).first().waitFor()
   assert.equal(await p.locator('iframe[srcdoc]').count(),0)
  }
 }
 if(process.argv[3]!=='dashboard.py'){
   await legacy(a)
   console.log('Legacy Dashboard four pages PASS')
 }else{
 await legacy(await open('?off=overview&off=matching&off=stress&off=activity'))
 const frame=p=>p.frameLocator('iframe[srcdoc]').first()
 const see=async(p,t)=>frame(p).getByText(t,{exact:true}).first().waitFor()
 const nav=async t=>a.locator('[data-testid="stSidebar"]').getByText(t,{exact:true}).first().click()
 const click=async name=>a.getByRole('button',{name,exact:true}).first().click()
 async function checkFit(name){
  for(const width of [1366,390]){
   await a.setViewportSize({width,height:850})
   const panel=frame(a).locator('main')
   await panel.waitFor()
   await a.evaluate(()=>document.querySelectorAll('[data-testid="stMain"]').forEach(e=>e.scrollTop=0))
   await a.waitForTimeout(600)
   const measure=()=>panel.evaluate(el=>{
    const root=document.documentElement
    return [innerHeight,Math.ceil(el.getBoundingClientRect().bottom),root.scrollWidth-innerWidth]
   })
   const [height,bottom,overflow]=await measure()
   console.log(name,width,height,bottom,overflow)
   assert(bottom>0 && bottom<=height && overflow<=0)
   await a.waitForTimeout(200)
   assert.deepEqual(await measure(),[height,bottom,overflow])
  }
  await a.setViewportSize({width:1366,height:850})
 }
 await see(a,'可规划金额')
 await checkFit('overview')
 await nav('产品匹配')
 await see(a,'产品匹配')
 for(const [key,value] of Object.entries({cash:154300,essential:7500,obligations:5000,amount:30000})){
  const input=a.locator('.st-key-'+key+'_input input').first()
  await input.fill(String(value))
  await input.press('Enter')
  await a.waitForTimeout(400)
  await see(a,'产品匹配')
 }
 await click('生成匹配方案')
 await see(a,'符合条件')
 await click('选择此方案')
 await see(a,'已选择')
 await checkFit('matching')
 await nav('情景验证')
 await see(a,'情景验证')
 await click('运行情景验证')
 await see(a,'资金缺口')
 await checkFit('stress')
 await nav('方案与活动')
 await see(a,'scenario_tested')
 await checkFit('activity')
 const b=await open('?off=overview')
 await b.getByText('可规划金额',{exact:true}).first().waitFor()
 assert.equal(await b.locator('iframe[srcdoc]').count(),0)
 await b.locator('[data-testid="stSidebar"]').getByText('方案与活动',{exact:true}).first().click()
 await see(b,'session_started')
 assert.equal(await frame(b).getByText('scenario_tested').count(),0)
 await click('暂停并保存当前工作')
 await a.getByText('当前工作已暂停').waitFor()
 await a.getByText('下载中断成果与接续上下文').waitFor()
 await a.locator('iframe[srcdoc]').waitFor({state:'detached'})
 await see(b,'session_started')
 console.log('Edge Streamlit PASS four pages, two contexts, pause, fallback')
 }
}finally{await browser.close()}
