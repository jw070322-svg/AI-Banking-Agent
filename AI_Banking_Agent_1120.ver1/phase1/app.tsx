import {Modules,details} from './modules'
import {publish,readRequest} from './guard'
import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'

function check(ok:unknown):asserts ok {if(!ok) throw Error('invalid')}
function obj(x:unknown){check(x && typeof x==='object' && !Array.isArray(x));return x as Record<string,unknown>}
function str(x:unknown){check(typeof x==='string' && x.length);return x}
function int(x:unknown){check(typeof x==='number' && Number.isSafeInteger(x));return x}
function rows(x:unknown){
  check(Array.isArray(x))
  return x.map(raw=>{
    const t=obj(raw),date=str(t.date)
    check(/^\d{4}-\d\d-\d\d$/.test(date))
    return {date,status:typeof t.status==="string"?t.status:null,name:str(t.name),amount:int(t.amount)}
  })
}
async function get(path:string,signal:AbortSignal){
  const res=await fetch(...readRequest(path,signal))
  const env=obj(await res.json())
  check(res.ok && env.schema_version==='1.0.0' && env.status==='succeeded' && env.error===null && env.simulated===true && Array.isArray(env.trace))
  str(env.request_id)
  return obj(env.data)
}
async function snapshot(signal:AbortSignal){
  const data=await get('snapshot',signal),s=obj(data.state)
  check(obj(s.consent).read===true)
  const deadline=s.consentExpiresAt
  check(deadline==null || typeof deadline==='number')
  const expiry=deadline==null?Infinity:int(Math.floor(deadline))
  check(expiry>Date.now())
  const key=s.account==null?'default':str(obj(s.account).key)
  const income=s.planning_profile!=null && obj(s.planning_profile).income_ready===true?int(obj(s.simulation).monthly_income_minor):null
  return {extra:details(s,data),readable:obj(s.consent).read===true,key,customer:str(s.customer_id),expiry,income,total:int(data.total),available:int(s.available),version:int(s.version),month:new Date(int(s.day)).toISOString().slice(0,7),items:rows(s.transactions)}
}
async function load(month:string,signal:AbortSignal){
  const a=await snapshot(signal),m=month||a.month
  check(/^\d{4}-(0[1-9]|1[012])$/.test(m))
  const o=await get('accounts/overview',signal)
  check(o.currency==='CNY' && int(o.total_minor)===a.total && int(o.available_minor)===a.available && int(o.version)===a.version)
  const items=rows((await get('transactions?month='+m,signal)).items)
  const b=await snapshot(signal)
  check(publish(!signal.aborted,b.readable,Date.now(),b.expiry,JSON.stringify(a),JSON.stringify(b),JSON.stringify(b.items.filter(t=>t.date.startsWith(m))),JSON.stringify(items)))
  check(!signal.aborted && Date.now()<b.expiry)
  return {...b,items,month:m}
}
type View=Awaited<ReturnType<typeof load>>
const money=(n:number)=>new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'}).format(n/100)
function App(){
  const [v,show]=useState<View>(),[error,fail]=useState(false),[month,pick]=useState('')
  const [tick,refresh]=useState(0)
  useEffect(()=>{
    let controller:AbortController|undefined,timer:number|undefined
    function clear(){controller?.abort();clearTimeout(timer);show(undefined)}
    function run(){
      clear();fail(false)
      if(document.hidden)return
      const {signal}=controller=new AbortController()
      load(month,signal).then(data=>{
        if(signal.aborted)return
        show(data)
        timer=window.setTimeout(()=>{clear();fail(true)},Math.min(60000,data.expiry-Date.now()))
      }).catch(()=>{if(!signal.aborted)fail(true)})
    }
    run()
    document.addEventListener('visibilitychange',run)
    window.addEventListener('pagehide',clear)
    return ()=>{clear();document.removeEventListener('visibilitychange',run);window.removeEventListener('pagehide',clear)}
  },[tick,month])
  return <><header><h1>账户总览</h1><button onClick={()=>refresh(tick+1)}>重新核对</button></header>
    {!v?<p role="status">{error?'数据或授权待核对，请返回工作台确认账户及权限。':'正在核对账户…'}</p>:<>
    <div>模拟账户 · {v.key}</div>
    <section>{[['总资产',v.total],['可用余额',v.available],['已核实月收入',v.income]].map(([title,n])=><div key={title}>{title}<strong>{typeof n==='number'?money(n):'暂无估计'}</strong></div>)}</section>
    <Modules key={JSON.stringify([v.key,v.version,v.month])} v={v}/><header><h2>交易记录</h2><input aria-label="月份" type="month" value={v.month} onChange={e=>pick(e.target.value)}/></header>
    {v.items.length===0?<p>当月暂无记录</p>:v.items.map((t,i)=><article key={i}><div>{t.name}<small>{t.date}</small></div><b>{money(t.amount)}</b></article>)}</>}
  </>
}
createRoot(document.querySelector('main')!).render(<App/>)
