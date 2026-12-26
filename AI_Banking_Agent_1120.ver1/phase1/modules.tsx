import {readRequest} from './guard'
import {useEffect,useState} from 'react'

type Dict=Record<string,unknown>
function record(x:unknown):Dict {
  return x && typeof x==='object' && !Array.isArray(x)?x as Dict:{}
}
const text=(x:unknown)=>typeof x==='string' && x.length?x:null
const amount=(x:unknown)=>typeof x==='number' && Number.isSafeInteger(x)?x:null
const count=(x:unknown)=>typeof x==='number' && Number.isSafeInteger(x) && x>=0?x:null
const money=(x:number|null)=>x===null?'待核对':new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'}).format(x/100)
export function details(s:Dict,data:Dict){
  const account=record(s.account),g=record(s.goal),m=record(s.market_status)
  return {
    name:text(account.name),label:text(account.label),profile:text(s.profile),
    budget:count(s.budget),months:count(g.months),need:count(g.need),reserve:count(g.emergency),
    capacity:amount(data.capacity),market:m.loaded===true?{
      end:text(m.end_date),indices:count(m.index_count),products:count(m.product_count)
    }:null,
    products:Array.isArray(data.catalog)?data.catalog.flatMap(raw=>{
      const p=record(raw),name=text(p.name),risk=count(p.risk),min=count(p.min)
      return name && risk!==null && min!==null?[{name,risk,min,source:text(p.source)}]:[]
    }):[]
  }
}

type Row={amount:number,status:string|null}
export function totals(rows:Row[]){
  if(rows.some(t=>!t.status))return null
  const booked=rows.filter(t=>t.status==='booked')
  const income=amount(booked.reduce((n,t)=>n+Math.max(0,t.amount),0))
  const expense=amount(booked.reduce((n,t)=>n-Math.min(0,t.amount),0))
  return income===null||expense===null?null:{income,expense}
}

function parseFeed(x:unknown,news:boolean){
  const env=record(x)
  if(news){
    if(!Array.isArray(env.items)||count(env.checked)===null)throw Error()
    return env.items.map(raw=>{
      const row=record(raw),title=text(row.title),source=text(row.source),time=count(row.published)
      if(!title||!source||time===null)throw Error()
      return title+' · '+source+' · '+new Date(time*1000).toISOString().slice(0,10)
    })
  }
  const d=record(env.data)
  if(env.status!=='succeeded'||env.error!==null||env.schema_version!=='1.0.0'||env.simulated!==true||
     d.identity_scope!=='local_demo_session'||count(d.count)===null||!text(d.coverage)||!text(d.retention))throw Error()
  return ['本机演示会话 · '+d.count+' 条摘要',String(d.coverage),String(d.retention)]
}

function Feed({news}:{news:boolean}){
  const [lines,set]=useState<string[]>(['正在读取…'])
  useEffect(()=>{
    const c=new AbortController()
    fetch(...readRequest(news?'finance-news':'experience/status',c.signal))
      .then(r=>{if(!r.ok)throw Error();return r.json()})
      .then(x=>parseFeed(x,news)).then(rows=>{if(!c.signal.aborted)set(rows.length?rows:['暂无内容'])})
      .catch(()=>{if(!c.signal.aborted)set(['暂不可用，请返回工作台核对'])})
    return ()=>c.abort()
  },[news])
  return <div role="status">{lines.map((line,i)=><p key={i}>{line}</p>)}</div>
}

const labels={profile:'客户资料',budget:'月度预算',plan:'资金规划',market:'市场与产品',chart:'收支图表',news:'财经新闻（展开后请求新闻源）',review:'服务工具 · 操作摘要'}
export function Modules({v}:{v:{extra:ReturnType<typeof details>,items:Row[],month:string}}){
  const d=v.extra,t=totals(v.items)
  const [open,toggle]=useState<string[]>([])
  const off=new URLSearchParams(location.search).getAll('off')
  const panels={
    profile:<p>{d.name??'未提供姓名'} · {d.label??'演示账户'} · 资料状态 {d.profile??'待核对'}</p>,
    budget:<p>{v.month} 已入账支出 {money(t?.expense??null)}　当前月预算 {money(d.budget)}</p>,
    plan:<p>{d.months??'—'} 个月后必要用款 {money(d.need)}　独立应急金 {money(d.reserve)}　可配置上限 {money(d.capacity)}</p>,
    market:<>{d.market?<p>本地 Wind 截至 {d.market.end??'未知'} · {d.market.indices??'—'} 个指数 · {d.market.products??'—'} 个产品</p>:<p>本地行情不可用</p>}
      {d.products.map((p,i)=><p key={i}>{p.name} · R{p.risk} · 起点 {money(p.min)}<small>{p.source??'演示目录'}</small></p>)}</>,
    chart:t?<>{(['income','expense'] as const).map(k=><p key={k}>{k==='income'?'入账':'支出'} <meter value={t[k]} max={Math.max(t.income,t.expense,1)}/> {money(t[k])}</p>)}</>:<p>账单状态待核对</p>,
    news:<Feed news/>,review:<Feed news={false}/>
  }
  return <nav aria-label="服务工具">{(Object.keys(labels) as (keyof typeof labels)[]).map(k=>
    <details key={k} onToggle={e=>{const active=e.currentTarget.open;toggle(old=>active?[...old,k]:old.filter(x=>x!==k))}}>
      <summary>{labels[k]}</summary>
      {!off.includes(k)&&open.includes(k)&&panels[k]}
      <a href="/">在原工作台处理</a>
    </details>)}</nav>
}
