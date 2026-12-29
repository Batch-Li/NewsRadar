// NewsRadar · Copyright © 2026 Batch-Li
// Exercise the production browser and Android readers with an in-memory clock and bridge.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const time = '2026-12-29T18:00:00+08:00';
function board(title, stamp=time) {
  return {platform:'weibo', time:stamp, size:50, snapshot:false,
    entries:[{rank:1, title, url:'https://s.weibo.com/weibo?q=news'}]};
}
function reader(sources=['weibo'],prefs={}) {
  let now=Date.parse(time), payload, live, feed;
  const storage=new Map(), calls=[];
  const window={Reader:{
    request(id, action, json) {
      const data=JSON.parse(json);
      calls.push({action,data});
      let value;
      if(action==='state')value={prefs:{sources,...prefs},history:[],stored:{key:true}};
      else if(action==='charts')value=live;
      else if(action==='feed'&&feed)value=feed;
      else if(action==='feed')return window.readerReply(id,{error:'offline'});
      else if(action==='startAnalysis')value={id:1,state:'running'};
      else throw Error('Unexpected action '+action);
      window.readerReply(id,{value});
    }
  }};
  const context=vm.createContext({
    window, URL, AbortController, setTimeout, clearTimeout,
    Date:class extends Date {static now(){return now;}},
    DOMParser:class {
      parseFromString(title) {
        const item={querySelector:key=>key==='title'?{textContent:title}:
          key.startsWith('link')?{getAttribute:()=>'https://news.ycombinator.com/item?id=1'}:null};
        return {querySelector:key=>key==='feed,rss,channel',querySelectorAll:()=>[item]};
      }
    },
    localStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value)},
    fetch:async()=>({ok:!!payload,json:async()=>payload})
  });
  for(const path of ['desktop/ui/charts.js','android/src/main/assets/mobile.js']){
    vm.runInContext(fs.readFileSync(path,'utf8'),context,{filename:path});
  }
  return {calls,charts:window.chartApi,mobile:window.mobileApi,
    feed:title=>{feed=title;},
    direct:(...boards)=>{live={updated:time,boards};},
    advance:minutes=>{now+=minutes*60000;},
    serve:(...boards)=>{payload=boards.length?{updated:time,boards}:null;}};
}

test('RSS refresh retains the last successful fetch time during an outage and respects expiry',async()=>{
  const r=reader(['rss']);
  await r.mobile('state');
  r.feed('订阅标题');
  const initial=await r.mobile('initial');
  assert.equal(initial.health.rss.status,'direct');
  r.advance(1);
  r.feed(null);
  const local=await r.mobile('refresh');
  assert.equal(local.items[0].title,'订阅标题');
  assert.equal(local.offline,true);
  assert.equal(local.health.rss.preciseTime,'12-29 18:00:00');
  r.advance(12*60);
  await assert.rejects(r.mobile('refresh'),/未获取到榜单/);
});

test('Public overseas charts need no subscription URLs and never use stored custom targets',async()=>{
  const hosts={twitter:'x.com',reddit:'www.reddit.com',github:'github.com',hackernews:'news.ycombinator.com'};
  const names=Object.keys(hosts);
  const r=reader(names,{publicFeeds:names,xFeed:'https://example.org/private',github:'sample/project'});
  r.direct(...names.map(platform=>({...board(''),platform,entries:[{title:platform,rank:1,url:'https://'+hosts[platform]+'/topic'}]})));
  await r.mobile('state');
  const data=await r.mobile('refresh');
  assert.deepEqual(Array.from(data.items,i=>i.platform),names);
  assert.equal(r.calls.some(c=>c.action==='feed'),false);
  assert.equal(JSON.stringify(r.calls).includes('private'),false);
});

test('Existing custom X and GitHub subscriptions stay on their own feeds',async()=>{
  const r=reader(['twitter','github'],{xFeed:'https://example.org/feed',github:'sample/project'});
  r.feed('更新');
  await r.mobile('state');
  await r.mobile('refresh');
  assert.deepEqual(r.calls.filter(c=>c.action==='feed').map(c=>c.data.url),
    ['https://example.org/feed','https://github.com/sample/project/releases.atom']);
});

test('An older response cannot replace a newer cached board or extend its expiry',async()=>{
  const r=reader();
  r.serve(board('当前榜单'));
  await r.charts('refresh');
  r.serve(board('回退榜单','2026-12-29T17:00:00+08:00'));
  const cached=await r.charts('refresh');
  assert.equal(cached.items[0].title,'当前榜单');
  assert.equal(cached.updated,'12-29 18:00');
  assert.equal(cached.offline,true);
  r.advance(12*60);
  await assert.rejects(r.charts('refresh'),/暂无可用榜单/);
});

test('Selected sources retain their own timestamps and delay status',async()=>{
  const r=reader();
  await r.mobile('state');
  r.serve(board('热榜','2026-12-29T16:00:00+08:00'),
    {...board('其他平台'),platform:'zhihu',entries:[{title:'标题',rank:1,url:'https://www.zhihu.com/question/1'}]});
  const result=await r.mobile('initial');
  assert.equal(result.items.length,1);
  assert.equal(result.updated,'12-29 16:00');
  assert.equal(result.health.weibo.status,'delayed');
  r.serve();
  assert.equal((await r.mobile('refresh')).offline,true);
});

test('Manual refresh uses direct responses and keeps the original time on fallback',async()=>{
  const r=reader();
  await r.mobile('state');
  r.serve(board('网站数据','2026-12-29T17:58:00+08:00'));
  assert.equal((await r.mobile('initial')).health.weibo.status,'published');
  r.direct(board('实时榜单'));
  const updated=await r.mobile('refresh');
  assert.equal(updated.items[0].title,'实时榜单');
  assert.equal(updated.health.weibo.status,'direct');
  r.direct();
  const fallback=await r.mobile('refresh');
  assert.equal(fallback.health.weibo.status,'cached');
  assert.equal(fallback.updated,'12-29 18:00');
  assert.equal(fallback.items[0].title,'实时榜单');
});

test('Android refreshes the digest input and requests delivery only when selected',async()=>{
  const r=reader();
  await r.mobile('state');
  r.serve(board('启动时'));
  await r.mobile('initial');
  r.advance(6);
  r.serve(board('生成时','2026-12-29T18:06:00+08:00'));
  const result=await r.mobile('generate',{deliver:false});
  assert.equal(r.calls.find(c=>c.action==='startAnalysis').data.items[0].title,'生成时');
  assert.equal(result.items[0].title,'生成时');
  assert.equal(r.calls.at(-1).data.deliver,false);
  await r.mobile('generate',{deliver:true});
  assert.equal(r.calls.at(-1).data.deliver,true);
  r.advance(12*60);
  r.serve();
  await assert.rejects(r.mobile('generate',{deliver:true}),/未获取到榜单/);
  assert.equal(r.calls.filter(c=>c.action==='startAnalysis').length,2);
});

test('Manually translated text maps by ID, reuses translations and never includes URLs or credentials',async()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/translate.js','utf8'),{window});
  const reader=window.newsTranslations();
  const original=['World','Hello','World'];
  const request=async data=>{
    assert.equal(data.items.length,2);
    assert.deepEqual(Object.keys(data.items[0]),['id','text']);
    return JSON.stringify({items:[{id:1,text:'你好'},{id:0,text:'世界'}]});
  };
  await reader.translate(reader.batches(original),request);
  assert.equal(reader.read('World'),'世界');
  assert.equal(reader.read('Hello'),'你好');
  assert.equal(reader.batches(original).length,0);
  assert.equal(original[0],'World');
  reader.clear();
  await assert.rejects(reader.translate(reader.batches(original),async()=>JSON.stringify({
    items:[{id:0,text:'误译'},{id:0,text:'重复'}]
  })),/保留原文/);
  assert.equal(reader.read('World'),undefined);
  assert.equal(reader.batches(Array.from({length:65},(_,i)=>String(i))).length,3);
});

test('Chart comparisons survive repeat refreshes and restarts without recording private subscriptions',()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/changes.js','utf8'),{window});
  let saved;
  const prefs={sources:['weibo','twitter'],take:3,xFeed:'https://example.org/private'};
  let changes=window.newsBoardChanges({},data=>{saved=data;});
  function refresh(names,status='direct',now=1000){
    const items=names.map((url,index)=>({platform:'weibo',rank:index+1,url}));
    items.push({platform:'twitter',rank:null,url:'private-item'});
    return changes.update({items,health:{weibo:{status},twitter:{status:'direct'}}},prefs,now).items;
  }
  assert.ok(refresh(['a','b']).every(r=>!r.added));
  assert.ok(refresh(['x','y'],'cached').every(r=>!r.added));
  const current=refresh(['b','c']);
  assert.equal(current[0].move,1);
  assert.equal(current[1].added,true);
  assert.equal(JSON.stringify(saved).includes('private'),false);
  changes=window.newsBoardChanges(saved);
  assert.equal(refresh(['b','c'])[1].added,true);
  assert.equal(refresh(['c','b'])[0].added,true);
  assert.ok(refresh(['z','w'],'snapshot').every(r=>!r.added));
  assert.ok(refresh(['d','e'],'direct',90000000).every(r=>!r.added));
  prefs.take=5;
  assert.ok(refresh(['d','e','f'],'direct',90000100).every(r=>!r.added));
});

test('Automatic translation only selects new foreign titles on enabled public boards',()=>{
  const window={};
  for(const file of ['changes','translate']){
    vm.runInNewContext(fs.readFileSync('desktop/ui/'+file+'.js','utf8'),{window});
  }
  const reader=window.newsTranslations();
  const {publicChart}=window.newsBoardChanges();
  const items=['weibo','twitter','reddit','github','hackernews','rss'].map(platform=>({platform,title:platform}));
  const prefs={sources:items.map(i=>i.platform),publicFeeds:['reddit','github','hackernews']};
  const health=Object.fromEntries(prefs.sources.map(id=>[id,{status:'direct'}]));
  health.reddit.status='snapshot';
  health.github.status='cached';
  items.push({platform:'reddit',title:'纯中文标题'});
  const selected=reader.publicTitles(items,prefs,health,publicChart);
  assert.deepEqual([...selected],['reddit','hackernews']);
  reader.restore([['reddit','帖子']]);
  assert.deepEqual([...reader.batches(selected)[0].map(r=>r.text)],['hackernews']);
  prefs.publicFeeds=null;
  prefs.reddit='personal';
  prefs.xFeed='https://example.org/custom';
  assert.deepEqual([...reader.publicTitles(items,prefs,health,publicChart)],['hackernews']);
});

test('Analysis scope keeps the chosen headline, optional public excerpt and translation only',async()=>{
  const r=reader(['weibo'],{includeDetails:true});
  const data=board('公开标题');
  data.entries[0].detail='补充信息';
  data.entries.push({rank:2,title:'未选条目',url:'https://s.weibo.com/weibo?q=other'});
  r.direct(data);
  await r.mobile('state');
  const live=await r.mobile('initial');
  const chosen={...live.items[0],translated:'已翻译'};
  await r.mobile('generate',{selection:[chosen]});
  const {items}=r.calls.find(e=>e.action==='startAnalysis').data;
  assert.equal(items.length,1);
  assert.equal(items[0].detail,'补充信息');
  assert.equal(items[0].translated,'已翻译');
  await assert.rejects(r.mobile('generate',{selection:[{...chosen,title:'已过期'}]}),/已变化/);
});

test('Xiaohongshu compares daily fallback, published ranking and the last newer board',async()=>{
  const r=reader(['xiaohongshu']);
  const xhs=(title,at,snapshot=false)=>({...board(title,at),platform:'xiaohongshu',snapshot,
    entries:[{rank:1,title,url:'https://www.xiaohongshu.com/search_result?keyword=travel'}]});
  await r.mobile('state');
  r.direct(xhs('旧日榜','2026-12-29T06:00:00+08:00',true));
  r.serve(xhs('网页热搜','2026-12-29T17:50:00+08:00'));
  const fresh=await r.mobile('refresh');
  assert.equal(fresh.items[0].title,'网页热搜');
  assert.equal(fresh.health.xiaohongshu.status,'published');
  r.direct(xhs('更新热搜',time));
  assert.equal((await r.mobile('refresh')).items[0].title,'更新热搜');
  r.direct(xhs('旧日榜','2026-12-29T06:00:00+08:00',true));
  const cached=await r.mobile('refresh');
  assert.equal(cached.health.xiaohongshu.status,'cached');
  assert.equal(cached.items[0].title,'更新热搜');
  r.advance(24*60);
  await assert.rejects(r.mobile('refresh'),/未获取到榜单/);
});
