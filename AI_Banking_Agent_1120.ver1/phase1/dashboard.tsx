import {createRoot} from 'react-dom/client'

function isPair(x:unknown): x is [string,string] {
  return Array.isArray(x)&&x.length===2&&x.every(t=>typeof t==='string')
}
function Panel({data}:{data:unknown}){
  if(!data||typeof data!=='object'||!('title' in data)||typeof data.title!=='string'||
    !('rows' in data)||!Array.isArray(data.rows)||!data.rows.every(isPair))return null
  return <main style={{background:'#103f36',color:'white',padding:18,borderRadius:16,font:'15px system-ui'}}>
    <header style={{display:'flex',justifyContent:'space-between'}}><b>{data.title}</b><span>模拟 · 只读摘要</span></header>
    {data.rows.length===0?<p>暂无当前结果，请使用下方工作台。</p>:
    <dl style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(165px,1fr))',gap:12}}>
      {data.rows.map(([label,value],i)=><div key={i} style={{padding:10,background:'#ffffff12',borderRadius:10}}>
      <dt style={{color:'#a8e7ce'}}>{label}</dt><dd style={{margin:0,paddingTop:5,overflowWrap:'anywhere'}}>{value}</dd></div>)}
    </dl>}
  </main>
}
createRoot(document.getElementById('view')!).render(<Panel data={JSON.parse(document.getElementById('data')!.textContent!)}/>)
