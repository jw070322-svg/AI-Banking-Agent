import {publish} from './guard.ts'
import assert from 'node:assert/strict'
let count=0,allowed=0
for(const request of [0,1])
for(const latest of [0,1])
for(const read of [false,true])
for(const now of [0,1,2])
for(const first of ['A','B'])
for(const last of ['A','B'])
for(const rows of ['A','B']){
  const show=publish(request===latest,read,now,1,first,last,last,rows)
  const forbidden=request!==latest || !read || now>=1 || first!==last || rows!==first
  assert.equal(show,!forbidden)
  count++;allowed+=Number(show)
}
console.log('bounded publish predicate',count,'states',allowed,'allowed')

import {readRequest} from './guard.ts'
const paths=['snapshot','accounts/overview','transactions?month=2026-11','experience/status','finance-news',
 'rpc','profile','transfers/confirm','developer/reset','../rpc','transactions?month=2026-13']
let traces=0
function explore(depth,history){
 if(!depth){traces++;return}
 for(const p of paths){
  let req
  try{req=readRequest(p,new AbortController().signal)}catch{}
  assert.equal(Boolean(req),paths.indexOf(p)<5)
  if(req){
   const [url,init]=req
   assert.equal(url,'/api/'+p)
   assert.equal(init.method,'GET')
   assert.equal(init.mode,'same-origin')
   assert.equal(init.redirect,'error')
   assert.equal(init.body,undefined)
  }
  explore(depth-1,history.concat(p))
 }
}
explore(3,[])
console.log('read-only traces',traces)
