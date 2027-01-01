// NewsRadar · Copyright © 2026 Batch-Li
// Exercise the production browser and Android readers with an in-memory clock and bridge.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const time = '2026-12-29T18:00:00+08:00';

test('refreshing one source keeps the other board, clock and comparison intact',()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/changes.js','utf8'),{window});
  const changes=window.newsBoardChanges();
  const prefs={sources:['weibo','zhihu']};
  const row=(platform,n)=>({platform,url:'https://example.org/'+platform+n,rank:1});
  const health={weibo:{status:'direct',time:'08:01'},zhihu:{status:'direct',time:'08:02'}};
  changes.update({health,items:[row('weibo',1),row('zhihu',1)]},prefs);
  const state={prefs,health,updated:'08:02',...changes.update({health,items:[row('weibo',1),row('zhihu',2)]},prefs)};
  const kept=state.items[1];
  const result={health:{weibo:{status:'direct',time:'09:01'},zhihu:{status:'missing'}},
    updated:'09:01',items:[row('weibo',2),row('zhihu',3)]};
  Object.assign(state,changes.replaceSource(state,'weibo',result));
  assert.equal(state.items.length,2);
  assert.equal(state.items[0].url,result.items[0].url);
  assert.equal(state.items[0].added,true);
  assert.equal(state.items[1],kept);
  assert.equal(kept.added,true);
  assert.equal(state.health.zhihu,health.zhihu);
  assert.equal(state.health.weibo.time,'09:01');
  assert.equal(state.updated,'08:02');
  assert.ok(state.comparedSources.includes('zhihu'));
  assert.throws(()=>changes.replaceSource(state,'unknown',result));
  const successful=state.items;
  for(const failure of [null,{items:[]},{...result,health:{weibo:{status:'cached'}}}]){
    Object.assign(state,changes.replaceSource(state,'weibo',failure));
    assert.equal(state.items,successful);
    assert.equal(state.health.weibo.status,'cached');
    assert.equal(state.health.weibo.time,'09:01');
    assert.equal(state.health.zhihu.status,'direct');
    assert.equal(state.offline,false);
  }
  const next=changes.replaceSource(state,'zhihu',{...result,health});
  assert.equal(next.items[1].added,true);
});
function board(title, stamp=time) {
  return {platform:'weibo', time:stamp, size:50, snapshot:false,
    entries:[{rank:1, title, url:'https://s.weibo.com/weibo?q=news'}]};
}
function reader(sources=['weibo'],prefs={},web=false) {
  let now=Date.parse(time), payload, live, feed;
  const storage=new Map(), calls=[];
  const window={Reader:{
    cancel(){calls.push({action:'cancel'});},
    request(id, action, json) {
      const data=JSON.parse(json);
      calls.push({action,data});
      let value;
      if(action==='state')value={prefs:sources?{sources,...prefs}:prefs,history:[],stored:{key:true}};
      else if(action==='charts')value=live;
      else if(action==='feed'&&feed)value=feed;
      else if(action==='feed')return window.readerReply(id,{error:'offline'});
      else if(action==='startAnalysis')value={id:1,state:'running'};
      else throw Error('Unexpected action '+action);
      window.readerReply(id,{value});
    }
  }};
  if(web)window.Reader=undefined;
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
    cached:(...boards)=>storage.set('newsradar.public.v1',JSON.stringify({updated:time,boards})),
    feed:title=>{feed=title;},
    direct:(...boards)=>{live={updated:time,boards};},
    advance:minutes=>{now+=minutes*60000;},
    serve:(...boards)=>{payload=boards.length?{updated:time,boards}:null;}};
}

const domestic=['weibo','zhihu','bilibili','douyin','baidu','toutiao'];
const chart=(platform,url)=>({...board(''),platform,entries:[{title:platform,rank:3,url}]});
const baidu=chart('baidu','https://www.baidu.com/s?wd=city%20bus');
const toutiao=chart('toutiao','https://www.toutiao.com/trending/1234567890123456789/');

test('Web and Android defaults use six domestic boards',async()=>{
  const web=reader(null,{},true);
  assert.deepEqual([...(await web.charts('state')).prefs.sources],domestic);
  web.serve(toutiao,baidu,chart('retired','https://example.org/item'));
  const data=await web.charts('refresh');
  assert.deepEqual(Array.from(data.items,i=>i.platform),['baidu','toutiao']);
  assert.ok(data.items.every(i=>i.relative.place===3&&i.relative.total===50));
  const mobile=reader(null);
  assert.deepEqual([...(await mobile.mobile('state')).prefs.sources],
    [...domestic,'twitter','reddit','github','hackernews']);
  const custom=reader(['toutiao','baidu']);
  custom.direct(baidu,chart('toutiao','https://www.toutiao.com/article/7654321'));
  await custom.mobile('state');
  await custom.mobile('generate',{deliver:false});
  assert.deepEqual(custom.calls.find(c=>c.action==='charts').data.sources,['toutiao','baidu']);
  assert.deepEqual(custom.calls.at(-1).data.items.map(i=>i.source),['今日头条','百度']);
});

test('New charts reject off-site links and unexpected paths before caching',async()=>{
  const r=reader();
  r.serve(chart('baidu','https://www.baidu.com.example.org/s?wd=city'),
    chart('toutiao','https://www.toutiao.com/article/no-id'));
  await assert.rejects(r.charts('refresh'),/暂无可用榜单/);
  r.serve(chart('baidu','https://www.baidu.com/link?wd=city'),
    chart('toutiao','http://www.toutiao.com/trending/42/'));
  await assert.rejects(r.charts('refresh'),/暂无可用榜单/);
});

test('Preview supports the new charts and filters unsupported sources',async()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/demo.js','utf8'),{window});
  const preview=window.previewApi;
  const sources=(await preview('state')).prefs.sources;
  assert.deepEqual([...sources.slice(0,6)],domestic);
  assert.equal(sources[6],'twitter');
  await preview('save',{prefs:{sources:['baidu','toutiao']}});
  const digest=await preview('read',{id:'0'});
  assert.match(digest.markdown,/百度/);
  assert.match(digest.markdown,/今日头条/);
  await preview('save',{prefs:{sources:['retired']}});
  assert.equal((await preview('refresh')).items.length,0);
});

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

test('Android rejects invalid and disabled single-source refreshes before making a request',async()=>{
  const r=reader(['weibo']);
  await r.mobile('state');
  for(const source of ['','  ','baidu','rss','unknown','__proto__',null,undefined,['weibo'],42]){
    await assert.rejects(r.mobile('refresh',{source}),/信息源/);
  }
  assert.deepEqual(r.calls.map(c=>c.action),['state']);
});

test('Android updates only the requested chart or feed and keeps the original digest deadline',async()=>{
  const rss='https://example.org/feed';
  const r=reader(['weibo','baidu','rss','github'],{rss,github:'sample/project'});
  await r.mobile('state');
  r.direct(board('初始微博'),baidu);
  r.feed('初始订阅');
  await r.mobile('initial');
  const start=r.calls.length;
  r.advance(3);
  r.direct(board('新微博','2026-12-29T18:03:00+08:00'),{...baidu,entries:[{...baidu.entries[0],title:'其他榜单'}]});
  const chart=await r.mobile('refresh',{source:'weibo'});
  assert.deepEqual(Array.from(chart.items,i=>i.title),['新微博']);
  assert.deepEqual(Object.keys(chart.health),['weibo']);
  assert.equal(chart.health.weibo.time,'12-29 18:03');
  assert.equal(chart.health.weibo.preciseTime,'12-29 18:03:00');
  assert.equal((await r.charts('cached')).items.find(i=>i.platform==='baidu').title,'baidu');
  r.advance(1);
  r.feed('新订阅');
  const feed=await r.mobile('refresh',{source:'rss'});
  assert.deepEqual(Array.from(feed.items,i=>i.title),['新订阅']);
  assert.deepEqual(Object.keys(feed.health),['rss']);
  assert.equal(feed.health.rss.time,'12-29 18:04');
  assert.equal(feed.health.rss.preciseTime,'12-29 18:04:00');
  assert.deepEqual(r.calls.slice(start),[
    {action:'charts',data:{sources:['weibo']}},{action:'feed',data:{url:rss}}
  ]);
  const digest=await r.mobile('generate',{deliver:false});
  assert.equal(r.calls.length,start+3);
  assert.deepEqual(r.calls.at(-1).data.items.map(i=>i.title),['新微博','baidu','新订阅','初始订阅']);
  assert.equal(digest.updated,feed.updated);
  r.advance(1);
  await r.mobile('generate',{deliver:false});
  assert.deepEqual(r.calls[start+3],{action:'charts',data:{sources:['weibo','baidu']}});
});

test('An Android single-source refresh alone cannot replace a full digest',async()=>{
  const r=reader(['weibo','baidu']);
  await r.mobile('state');
  r.direct(board('单榜'));
  await r.mobile('refresh',{source:'weibo'});
  r.direct(board('完整榜'),baidu);
  await r.mobile('generate',{deliver:false});
  assert.deepEqual(r.calls.filter(c=>c.action==='charts').map(c=>c.data.sources),[['weibo'],['weibo','baidu']]);
  assert.deepEqual(r.calls.at(-1).data.items.map(i=>i.title),['完整榜','baidu']);
});

test('Failed and cancelled Android refreshes leave the previous batch and caches intact',async()=>{
  const r=reader(['weibo','baidu','rss']);
  await r.mobile('state');
  r.direct(board('保留微博'));
  r.feed('保留订阅');
  await r.mobile('initial');
  await assert.rejects(r.mobile('refresh',{source:'baidu'}),/未获取到榜单/);
  r.direct(board('取消微博'));
  r.feed('取消订阅');
  for(const source of ['weibo','rss']){
    const running=r.mobile('refresh',{source});
    await r.mobile('cancel');
    await assert.rejects(running,/操作已取消/);
  }
  assert.equal((await r.charts('cached')).items[0].title,'保留微博');
  const before=r.calls.length;
  await r.mobile('generate',{deliver:false});
  assert.equal(r.calls.length,before+1);
  assert.deepEqual(r.calls.at(-1).data.items.map(i=>i.title),['保留微博','保留订阅']);
  r.feed(null);
  const cached=await r.mobile('refresh',{source:'rss'});
  assert.equal(cached.offline,true);
  assert.equal(cached.items[0].title,'保留订阅');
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
  const items=[...domestic,'twitter','reddit','github','hackernews','rss'].map(platform=>({platform,title:platform}));
  const prefs={sources:items.map(i=>i.platform),publicFeeds:['reddit','github','hackernews']};
  const health=Object.fromEntries(prefs.sources.map(id=>[id,{status:'direct'}]));
  assert.ok(domestic.every(id=>publicChart(id,prefs)));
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

test('Mobile migrates the original preset and retains only selected supported sources',async()=>{
  const overseas=['twitter','reddit','github','hackernews'];
  const original=reader([...domestic.slice(0,4),'retired',...overseas]);
  assert.deepEqual([...(await original.mobile('state')).prefs.sources],[...domestic,...overseas]);
  const custom=reader(['rss','retired','weibo']);
  custom.cached(board('保留'),chart('retired','https://example.org/item'));
  const loaded=await custom.mobile('state');
  assert.deepEqual([...loaded.prefs.sources],['rss','weibo']);
  assert.deepEqual(Array.from(loaded.items,i=>i.title),['保留']);
  assert.equal(Object.hasOwn((await custom.charts('cached')).health,'retired'),false);
  const empty=reader(['retired']);
  assert.deepEqual([...(await empty.mobile('state')).prefs.sources],[]);
  await assert.rejects(empty.mobile('refresh'),/信息源/);
  assert.equal(empty.calls.length,1);
});
