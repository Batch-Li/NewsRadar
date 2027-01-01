// NewsRadar · Copyright © 2026 Batch-Li
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

const now='2026-12-29T18:00:00+08:00';
const earlier='2026-12-29T17:30:00+08:00';
const hosts={weibo:'s.weibo.com',zhihu:'www.zhihu.com',github:'github.com'};
const board=(platform,title,time=now)=>({platform,time,size:1,snapshot:false,
  entries:[{rank:1,title,url:'https://'+hosts[platform]+'/topic'}]});
const payload=(...boards)=>({updated:now,boards});
const weibo=board('weibo','微博',earlier),zhihu=board('zhihu','知乎');
const combined='./charts.json',single='./charts/weibo.json';
function reader(android=false){
  const window={Reader:android?{}:undefined},calls=[],files={};
  let cache;
  vm.runInNewContext(fs.readFileSync('desktop/ui/charts.js','utf8'),{
    window,URL,AbortController,setTimeout,clearTimeout,
    Date:class extends Date {static now(){return Date.parse(now);}},
    localStorage:{getItem:()=>cache,setItem:(_,data)=>{cache=data;}},
    fetch:async path=>{
      calls.push(path);
      return {ok:!!files[path],json:async()=>files[path]};
    }
  });
  return {api:window.chartApi,calls,files,saved:()=>JSON.parse(cache)};
}

test('Pages refreshes one board and keeps other cached boards and their timestamps',async()=>{
  const r=reader();
  r.files[combined]=payload(board('weibo','旧榜',earlier),zhihu);
  await r.api('refresh',{});
  r.files[single]=payload(weibo,board('zhihu','无关数据'));
  const result=await r.api('refresh',{source:'weibo'});
  assert.deepEqual(r.calls,[combined,single]);
  assert.deepEqual(Object.keys(result.health),['weibo']);
  assert.equal(result.health.weibo.status,'direct');
  assert.equal(result.updated,'12-29 17:30');
  assert.deepEqual(Array.from(result.items,i=>i.title),['微博']);
  assert.deepEqual(r.saved().boards.find(b=>b.platform==='zhihu'),zhihu);
  assert.equal(r.saved().updated,now);
  assert.deepEqual(Array.from((await r.api('cached')).items,i=>i.title),['微博','知乎']);
});

test('An older site can supply one platform, never a different platform or an expired board',async()=>{
  const r=reader();
  r.files[combined]=payload(zhihu);
  await r.api('refresh');
  r.files[combined]=payload(board('weibo','过期','2026-12-29T06:00:00+08:00'),board('zhihu','无关数据'));
  await assert.rejects(r.api('refresh',{source:'weibo'}),/暂无可用榜单/);
  assert.deepEqual(r.saved().boards,[zhihu]);
  r.files[combined]=payload(weibo,board('zhihu','无关数据'));
  await r.api('refresh',{source:'weibo'});
  assert.deepEqual(r.calls.slice(-2),[single,combined]);
  assert.deepEqual(r.saved().boards,[zhihu,weibo]);
  r.files[combined]=payload(zhihu);
  const cached=await r.api('refresh',{source:'weibo'});
  assert.equal(cached.health.weibo.status,'cached');
  assert.equal(cached.offline,true);
});

test('Reject unknown, overseas web or mismatched Android sources before any request',async()=>{
  const web=reader(),android=reader(true);
  let loads=0;
  const load=()=>{loads++;};
  for(const source of ['../weibo','github','rss','',null,undefined,['weibo']]){
    await assert.rejects(web.api('refresh',{source,load}),/公开榜单/);
  }
  await assert.rejects(android.api('refresh',{source:'weibo',sources:['zhihu'],load}),/公开榜单/);
  assert.equal(loads,0);
  assert.equal(web.calls.length+android.calls.length,0);
});

test('Android isolates native and published boards and honours cancellation before writing',async()=>{
  const r=reader(true),github=board('github','项目');
  const result=await r.api('refresh',{source:'github',sources:['github'],load:()=>payload(github,zhihu)});
  assert.deepEqual(Object.keys(result.health),['github']);
  assert.deepEqual(r.saved().boards,[github]);
  assert.equal(r.calls.length,0);
  const request={source:'weibo',sources:['weibo'],load:()=>payload(zhihu)};
  r.files[single]=payload(weibo,zhihu);
  const published=await r.api('refresh',request);
  assert.equal(published.health.weibo.status,'published');
  assert.deepEqual(r.calls,[single]);
  assert.deepEqual(r.saved().boards,[github,weibo]);
  r.files[single]=payload(board('weibo','已取消'));
  const ensure=()=>{if(r.calls.length>1)throw Error('已取消');};
  await assert.rejects(r.api('refresh',{...request,ensure}),/已取消/);
  assert.deepEqual(r.saved().boards,[github,weibo]);
});

test('Android checks cancellation before retrying the combined file on older sites',async()=>{
  const r=reader(true);
  const request={source:'weibo',sources:['weibo'],load:()=>payload()};
  r.files[combined]=payload(weibo,zhihu);
  const ensure=()=>{if(r.calls.length)throw Error('已取消');};
  await assert.rejects(r.api('refresh',{...request,ensure}),/已取消/);
  assert.deepEqual(r.calls,[single]);
  await r.api('refresh',request);
  assert.deepEqual(r.calls.slice(1),[single,combined]);
  assert.deepEqual(r.saved().boards,[weibo]);
});
