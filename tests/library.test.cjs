// NewsRadar · Copyright © 2026 Batch-Li
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const window={};
vm.runInNewContext(fs.readFileSync('desktop/ui/library.js','utf8'),{window,URL});
const library=window.newsLibrary;
const headline=(platform,url,title,rank=1)=>({platform,url:'https://example.org/'+url,title,rank});
const all={view:'all'};
function ingest(lib,items,at=1000,status='direct',extra={},translate){
  const sources=[...new Set(items.map(row=>row.platform))];
  const health=Object.fromEntries(sources.map(id=>[id,{status}]));
  lib.ingest({items,health},{sources,...extra},translate,at);
}
const a=headline('zhihu','1','市图书馆开放夜间自习室');
const b=headline('weibo','2','市博物馆调整开放时间');

test('Baidu and Toutiao survive backups as public charts without adding search permissions',()=>{
  const lib=library();
  const baidu={platform:'baidu',url:'https://www.baidu.com/s?wd=city',title:'城市书房开放',rank:1};
  const toutiao={platform:'toutiao',url:'https://www.toutiao.com/trending/123/',title:'城市交通调整',rank:2};
  lib.follow('城市','本地',['weibo']);
  ingest(lib,[baidu,toutiao]);
  lib.favorite(lib.meta(baidu).id);
  ingest(lib,[baidu,{...toutiao,title:'城市交通调整公告'}],2000);
  const backup=lib.export(), restored=library(backup);
  assert.deepEqual(Array.from(restored.searches(),job=>job.site),['weibo']);
  assert.equal(restored.list({view:'saved'})[0].platform,'baidu');
  assert.equal(restored.list({source:'toutiao'})[0].timeline.length,2);
  assert.equal(restored.list().filter(item=>item.public).length,2);
  backup.items[0].url='https://example.org/fake';
  assert.equal(library(backup).list().length,1);
});

test('Baidu and Toutiao search permissions and bookmarks stay separate from the public charts',()=>{
  const lib=library();
  lib.follow('城市','本地',['baidu','toutiao']);
  const rows=[
    {platform:'baidu',url:'https://baijiahao.baidu.com/s?id=123',title:'城市公交调整'},
    {platform:'toutiao',url:'https://www.toutiao.com/article/456',title:'城市书房延长开放'}
  ].map(item=>({...item,remote:true,matched:['城市']}));
  lib.ingest({items:rows},{sources:[]});
  assert.equal(lib.list().length,2);
  assert.equal(lib.list(all).length,0);
  assert.equal(lib.export().items.length,0);
  lib.favorite(rows.map(item=>lib.meta(item).id));
  const saved=lib.export(),restored=library(saved);
  assert.deepEqual(Array.from(restored.searches(),j=>j.site),['baidu','toutiao']);
  assert.equal(restored.list().length,0);
  assert.equal(restored.list({view:'saved'}).filter(r=>r.remote&&!r.public).length,2);
  for(const item of saved.items)item.url+=(item.platform==='baidu'?'&':'?')+'tracking=extra';
  assert.equal(library(saved).list({view:'saved'}).length,0);
});

test('Chart and timeline buttons distinguish web searches, topics and articles',()=>{
  vm.runInNewContext(fs.readFileSync('desktop/ui/reader.js','utf8'),{window,URL});
  const {sourceAction}=window.newsReader({});
  assert.equal(sourceAction('https://www.baidu.com/s?wd=city'),'相关搜索');
  assert.equal(sourceAction('https://baijiahao.baidu.com/s?id=123','查看原文'),'查看原文');
  assert.equal(sourceAction('https://www.toutiao.com/trending/123/'),'查看话题');
  assert.equal(sourceAction('https://www.toutiao.com/article/123/','查看原文'),'查看原文');
});

test('Follows match original and translated titles, with categories, muting and explicit read state',()=>{
  const lib=library();
  const english=headline('hackernews','news','The new AI libraries');
  const other=headline('github','art','Railway opening date');
  lib.follow('ＡＩ','海外');
  lib.follow('ai','技术');
  lib.follow('图书馆','本地');
  ingest(lib,[a,english,other]);
  assert.equal(lib.follows().length,2);
  assert.equal(lib.list({category:'技术'}).length,1);
  assert.equal(lib.list({keyword:'AI'})[0].title,english.title);
  lib.markRead(lib.meta(english).id);
  ingest(lib,[a,english,other],1100,'direct',{},t=>t===english.title?'新一代 AI 图书馆':'');
  assert.equal(lib.list({category:'本地'}).length,2);
  assert.equal(lib.follows()[1].unread,1);
  assert.equal(lib.list({query:'新一代'})[0].read,true);
  lib.mute('图书馆');
  assert.equal(lib.list().length,1);
  assert.equal(lib.list({keyword:'图书馆'}).length,2);
  assert.equal(lib.list({view:'unread'}).length,1);
  lib.unfollow('ai');
  assert.equal(lib.list().length,0);
  const next=library(lib.export());
  next.mute('图书馆',false);
  assert.equal(next.list().length,2);
  assert.equal(next.meta(english).read,true);
});

test('Changes stay available across several refreshes and a restart without polluting current charts',()=>{
  const lib=library();
  lib.follow('开放');
  ingest(lib,[a]);
  ingest(lib,[b],2000);
  ingest(lib,[headline('zhihu','3','体育中心发布参赛名单')],3000);
  assert.equal(lib.list().length,2);
  assert.equal(lib.list({current:true}).length,0);
  assert.equal(lib.list({...all,current:true}).length,1);
  const loaded=library(lib.export());
  assert.equal(loaded.list({view:'unread',keyword:'开放'}).length,2);
  loaded.markRead(loaded.list().flatMap(g=>g.items.map(i=>i.id)));
  assert.equal(loaded.follows()[0].unread,0);
  loaded.markRead(loaded.meta(a).id,false);
  assert.equal(loaded.follows()[0].unread,1);
});

test('Same link keeps title history and read state across cache, tracking, rank and translation updates',()=>{
  const lib=library();
  ingest(lib,[a]);
  const id=lib.meta(a).id;
  lib.markRead(id);
  const tracked={...a,url:a.url+'?utm_source=reader',rank:7};
  ingest(lib,[tracked],2000);
  assert.equal(lib.meta(tracked).id,id);
  assert.equal(lib.get(id).rank,7);
  assert.equal(lib.get(id).read,true);
  const changed={...a,title:'市图书馆延长夜间开放时间至 22 点'};
  ingest(lib,[changed],3000,'cached');
  assert.equal(lib.get(id).read,true);
  assert.equal(lib.get(id).status,'cached');
  assert.equal(lib.get(id).timeline.length,1);
  ingest(lib,[changed],4000);
  assert.equal(lib.get(id).firstSeen,1000);
  assert.equal(lib.get(id).updatedAt,4000);
  assert.equal(lib.get(id).read,false);
  assert.equal(lib.get(id).timeline.length,2);
  assert.equal(lib.get(id).timeline[1].title,a.title);
  ingest(lib,[a],3500);
  assert.equal(lib.get(id).title,changed.title);
  assert.equal(library(lib.export()).get(id).timeline.length,2);
});

test('Old boards have details but do not count as unread before the first direct observation',()=>{
  const lib=library();
  lib.follow('图书馆');
  for(const status of ['cached','snapshot','published','partial','delayed']){
    ingest(lib,[a],1000,status);
    assert.equal(lib.follows()[0].unread,0);
    assert.equal(lib.get(lib.meta(a).id).status,status);
  }
  ingest(lib,[a],2000);
  assert.equal(lib.follows()[0].unread,1);
  lib.markRead(lib.meta(a).id);
  ingest(lib,[a],3000,'cached');
  ingest(lib,[a],4000);
  assert.equal(lib.follows()[0].unread,0);
});

test('New public snapshots can revise older snapshots without reopening them or displacing direct data',()=>{
  const lib=library();
  ingest(lib,[{...a,timestamp:1}],1200,'snapshot');
  const id=lib.meta(a).id;
  ingest(lib,[{...a,title:'图书馆开放时间调整',timestamp:2}],2200,'published');
  assert.equal(lib.get(id).title,'图书馆开放时间调整');
  assert.equal(lib.get(id).read,true);
  assert.equal(lib.get(id).timeline.length,2);
  ingest(lib,[{...a,timestamp:1}],2400,'snapshot');
  assert.equal(lib.get(id).title,'图书馆开放时间调整');
  ingest(lib,[a],3000);
  ingest(lib,[{...a,title:'过时标题',timestamp:4}],4100,'snapshot');
  assert.equal(lib.get(id).title,a.title);
});

test('Conservative clustering keeps source links and respects persistent manual separation',()=>{
  const lib=library();
  const related=headline('weibo','4','市图书馆开放夜间自习室！');
  const en=headline('hackernews','6','Municipal library opens an evening study room');
  ingest(lib,[a,related,en],1000,'direct',{},title=>title===en.title?a.title:'');
  const [story]=lib.list(all);
  assert.equal(story.items.length,3);
  assert.equal(story.timeline.length,3);
  lib.markRead(story.items.map(i=>i.id));
  assert.equal(lib.list(all)[0].read,true);
  const id=lib.meta(related).id;
  lib.split(id);
  const saved=library(lib.export());
  assert.equal(saved.list(all).length,2);
  saved.split(id,false);
  assert.equal(saved.list(all).length,1);
});

test('Different numbers, denials and inverse direction override near-identical headlines',()=>{
  const lib=library();
  const titles=['城市轨道交通集团宣布下月增加 20 辆新列车','城市轨道交通集团宣布下月增加 30 辆新列车',
    '城市轨道交通集团否认下月增加 20 辆新列车','城市轨道交通集团宣布下月减少 20 辆新列车'];
  ingest(lib,titles.map((t,i)=>headline(['weibo','zhihu','douyin','bilibili'][i],i,t)));
  assert.equal(lib.list(all).length,4);
});

test('Rules are reversible and keep a blocked item in explicitly saved bookmarks',()=>{
  const lib=library();
  ingest(lib,[a],1000);
  ingest(lib,[b],2000);
  lib.favorite(lib.meta(b).id);
  lib.rule('博物馆','reduce');
  assert.equal(lib.list(all)[0].title,a.title);
  assert.equal(lib.meta(b).reduced,true);
  lib.rule('博物馆','block');
  assert.equal(lib.list(all).length,1);
  assert.equal(lib.list({view:'saved'})[0].title,b.title);
  const loaded=library(lib.export());
  assert.equal(loaded.meta(b).blocked,true);
  loaded.rule('博物馆','off');
  assert.equal(loaded.list(all).length,2);
  assert.equal(loaded.rules().length,0);
});

test('Private subscriptions persist only the chosen bookmark, never other versions or feed credentials',()=>{
  const writes=[];
  const lib=library(null,s=>writes.push(JSON.stringify(s)));
  const privateItem={...headline('reddit','community','PRIVATE TITLE'),detail:'BODY',comments:[{text:'COMMENT'}]};
  const rss=headline('rss','private','RSS TITLE');
  const config={publicFeeds:[],reddit:'CUSTOM TARGET',rss:'https://example.org/?token=secret'};
  ingest(lib,[privateItem,rss,a],1000,'direct',config);
  const id=lib.meta(privateItem).id;
  lib.markRead(id);
  assert.doesNotMatch(writes.join(''),/PRIVATE|RSS TITLE|CUSTOM|secret|COMMENT|BODY/);
  assert.equal(lib.export().items.length,1);
  lib.favorite(id);
  ingest(lib,[{...privateItem,title:'LATER PRIVATE VERSION'},rss],2000,'direct',config);
  assert.equal(lib.export().items.length,2);
  assert.doesNotMatch(JSON.stringify(lib.export()),/LATER|RSS TITLE|CUSTOM|secret|COMMENT|BODY/);
  const restored=library(lib.export());
  assert.equal(restored.get(id).title,privateItem.title);
  assert.equal(restored.get(id).timeline.length,1);
  restored.favorite(id,false);
  assert.doesNotMatch(JSON.stringify(restored.export()),/PRIVATE|community/);
});

test('Scope changes isolate public and custom stories with the same link and reject invalid URLs',()=>{
  const lib=library();
  const post=headline('twitter','status/1','公开标题');
  ingest(lib,[post],1000,'direct',{publicFeeds:['twitter']});
  const first=lib.meta(post).id;
  ingest(lib,[{...post,title:'私人订阅标题'}],2000,'direct',{xFeed:'https://example.org/feed'});
  assert.notEqual(lib.meta(post).id,first);
  assert.doesNotMatch(JSON.stringify(lib.export()),/私人订阅/);
  ingest(lib,[{...a,url:'javascript:alert(0)'},{...b,url:'https://name:pass@example.org'}],3000);
  assert.equal(lib.list({...all,current:true}).length,0);
  assert.equal(library({version:1,items:[null,{},false]}).list(all).length,0);
});

test('Backup always stays bounded and preserves intentional bookmarks ahead of routine history',()=>{
  const lib=library();
  ingest(lib,[a]);
  const id=lib.meta(a).id;
  lib.favorite(id);
  const rows=Array.from({length:1600},(_,i)=>headline('weibo',i+'?q='+'x'.repeat(1200),'新闻'.repeat(245)+i));
  ingest(lib,rows,2000);
  const data=lib.export();
  assert.ok(Buffer.byteLength(JSON.stringify(data))<2000000);
  assert.ok(data.items.length<1600);
  assert.equal(library(data).get(id).saved,true);
});
test('Analysis state survives rereading and rank changes but expires with the story',()=>{
  let lib=library();
  ingest(lib,[a,b]);
  lib.markAnalyzed([lib.meta(a).id]);
  lib=library(lib.export());
  ingest(lib,[{...a,rank:7},b],2000);
  assert.equal(lib.meta(a).analyzed,true);
  assert.equal(lib.meta(b).analyzed,false);
  ingest(lib,[{...a,title:'新的标题'}],3000);
  assert.equal(lib.meta(a).analyzed,false);
});

test('An excerpt can add a match without reopening a read item or retaining stale details',()=>{
  const lib=library();
  lib.follow('航天');
  ingest(lib,[a]);
  lib.markRead(lib.meta(a).id);
  const detail=a.title+'：航天资料室同步开放，晚间仍可向馆员借阅。';
  ingest(lib,[{...a,detail}],1200);
  const story=lib.list({query:'晚间'})[0];
  assert.equal(story.excerpt,'航天资料室同步开放，晚间仍可向馆员借阅。');
  assert.equal(story.read,true);
  assert.equal(library(lib.export()).list()[0].excerpt,story.excerpt);
  ingest(lib,[a],1300,'cached');
  assert.equal(lib.list()[0].excerpt,story.excerpt);
  ingest(lib,[{...a,title:'图书馆发布新公告'}],1400);
  assert.equal(lib.list().length,0);
  assert.equal(lib.get(story.id).timeline[1].excerpt,story.excerpt);
});

test('Remote results are private to active follows and persist only as bookmarks',()=>{
  const lib=library();
  lib.follow('航天','科技',true);
  lib.follow('夜间');
  assert.deepEqual([...library(lib.export()).active()],['航天']);
  const hit={...headline('cctv','report','夜间开放'),detail:'航天资料室增设讲解，游客需提前预约。'};
  ingest(lib,[hit,hit]);
  assert.equal(lib.list().length,1);
  assert.equal(lib.list(all).length,0);
  assert.equal(lib.list({keyword:'夜间'}).length,0);
  assert.equal(lib.export().items.length,0);
  lib.favorite(lib.meta(hit).id);
  lib.mute('航天');
  assert.equal(lib.active().length,0);
  assert.equal(lib.list().length,0);
  lib.mute('航天',false);
  lib.follow('航天','科技',false);
  assert.equal(lib.active().length,0);
  assert.equal(library(lib.export()).list({view:'saved'}).length,1);
});

test('Only enabled words leave the device and a late result cannot re-enable a muted word',async()=>{
  const calls=[];
  let resolve;
  const s={items:[],prefs:{sources:[]},health:{},page:'overview'};
  vm.runInNewContext(fs.readFileSync('desktop/ui/reader.js','utf8'),{window,URL});
  const api=(_,data)=>{calls.push(data.keyword);return new Promise(done=>{resolve=done;});};
  const data={version:1,follows:[{keyword:'公开',active:true},{keyword:'静音',active:true,muted:true},{keyword:'本地'}]};
  const web=window.newsReader({state:s,web:true,api});
  web.init(data);
  web.search();
  assert.equal(calls.length,0);
  const reader=window.newsReader({state:s,web:false,api});
  reader.init(data);reader.search();reader.search();
  assert.deepEqual(calls,['公开']);
  reader.init({version:1,follows:[{keyword:'公开',muted:true,active:true}]});
  resolve([{published:'',title:'公开',url:'https://news.cctv.com/old.shtml'}]);
  await new Promise(r=>setImmediate(r));
  reader.search();
  assert.deepEqual(calls,['公开']);
});

test('Search scopes migrate CCTV only, stay independent per word, and do not widen the chart',()=>{
  const lib=library({version:1,follows:[{keyword:'航天',active:true},{keyword:'科技'}]});
  assert.deepEqual([...lib.searches()].map(j=>j.site),['cctv']);
  lib.follow('航天','科学',['weibo','bilibili','weibo','invalid']);
  lib.follow('科技','科学',['zhihu']);
  const restored=library(lib.export());
  assert.deepEqual([...restored.searches()].map(j=>j.site),['weibo','bilibili','zhihu']);
  const item={...headline('weibo','social','航天科技新进展'),remote:true,matched:['航天']};
  restored.ingest({items:[item]}, {sources:['zhihu']});
  assert.equal(restored.list({keyword:'航天'}).length,1);
  assert.equal(restored.list({keyword:'科技'}).length,0);
  assert.equal(restored.list(all).length,0);
  assert.equal(restored.list({view:'unread'}).length,0);
  assert.equal(restored.export().items.length,0);
  restored.favorite(restored.meta(item).id);
  assert.equal(restored.export().items[0].public,false);
  restored.mute('航天');
  assert.deepEqual([...restored.searches()].map(j=>j.site),['zhihu']);
  assert.equal(restored.list().length,0);
  restored.ingest({items:[]});
  assert.equal(library(restored.export()).list({view:'saved'}).length,1);
});

test('A blocked platform cannot stop other searches or pass on tokens and off-site links',async()=>{
  const sites=['weibo','zhihu','bilibili','douyin'];
  const urls=['https://weibo.com/detail/42','https://www.zhihu.com/question/123/answer/456',
    'https://www.bilibili.com/video/BV1abc','https://www.douyin.com/video/12345?token=private'];
  const calls=[],state={items:[],health:{},prefs:{sources:[]},page:'overview'};
  const api=async(action,{keyword,site})=>{
    assert.equal(action,'searchNews');
    calls.push(site);
    if(site==='weibo')return {status:'login'};
    return {status:'ok',query:keyword,items:[{url:urls[sites.indexOf(site)],title:keyword+site},
      {url:'https://fake.example/track',title:keyword+'bad'}]};
  };
  const esc=String;
  vm.runInNewContext(fs.readFileSync('desktop/ui/reader.js','utf8'),{window,URL});
  const reader=window.newsReader({state,api,esc,icon:esc,badge:esc,brands:{}});
  reader.init({version:1,follows:[{keyword:'航天',sites}]});
  reader.search();
  await new Promise(r=>setImmediate(r));
  const html=reader.following();
  assert.deepEqual(calls.sort(),[...sites].sort());
  assert.match(html,/需登录/);
  assert.match(html,/航天douyin/);
  assert.equal((html.match(/class="eventMain"/g)||[]).length,3);
  assert.doesNotMatch(html,/航天bad/);
});

test('Retired search permissions and charts are ignored while explicit bookmarks survive',()=>{
  const lib=library();
  ingest(lib,[a,b]);
  lib.favorite(lib.meta(a).id);
  const data=lib.export();
  for(const row of data.items)row.platform='retired';
  data.follows=[{keyword:'图书馆',sites:['retired','weibo']},{keyword:'开放',sites:['retired']}];
  const restored=library(library(data).export());
  assert.deepEqual(Array.from(restored.searches(),j=>j.site),['weibo']);
  assert.equal(restored.list().length,0);
  assert.equal(restored.list(all).length,0);
  const saved=restored.list({view:'saved'});
  assert.equal(saved.length,1);
  assert.equal(saved[0].url,a.url);
  assert.equal(saved[0].title,a.title);
});
