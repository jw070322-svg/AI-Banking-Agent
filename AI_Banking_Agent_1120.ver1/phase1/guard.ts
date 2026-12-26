export function publish(current:boolean, readable:boolean, now:number, expiry:number, first:string,last:string,expected:string,received:string){
  return current && readable && now<expiry && first===last && expected===received
}

export function readRequest(path:string,signal:AbortSignal):[string,RequestInit]{
  const routes=['snapshot','accounts/overview','experience/status','finance-news']
  if(!routes.includes(path) && !/^transactions\?month=\d{4}-(0[1-9]|1[012])$/.test(path))throw Error('Unknown read')
  return ['/api/'+path,{method:'GET',signal,mode:'same-origin',credentials:'same-origin',redirect:'error',cache:'no-store'}]
}
