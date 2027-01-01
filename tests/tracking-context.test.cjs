'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const brief=require('../android/src/main/assets/brief.js');
const tracker=require('../desktop/ui/radar.js');
const ctx=require('../android/src/main/assets/prior-evidence.js').create(require('../android/src/main/assets/context.js'),tracker);
const at=Date.parse('2026-05-05T02:03:00Z');
const item=(title,id,delta=0)=>({title,id,url:'https://news.example/'+id,platform:'weibo',
  public:true,current:true,status:'direct',at:at+delta,updatedAt:at+delta});
const first=item('滨江步道计划开放，夜间照明将于周三启用','early',-12000);
const event=item('滨江步道已经开放，夜间照明已启用','news/215');
const other=item('滨江步道新增两条公交线路','other',15000);

test('a reader can change focus without mutating chronology, cursor or membership',()=>{
  let saved;
  const app=tracker.create({},data=>saved=structuredClone(data));
  const t=app.start('滨江步道',first);
  app.ingest([event,other]);
  const before=t.stories.map(s=>s.title);
  assert.equal(app.pending(t)[0].title,other.title);
  assert.throws(()=>app.action(t.id,'focus','夜'),/两个字/);
  app.action(t.id,'focus','照明,亮灯');
  assert.equal(app.pending(t)[0].title,event.title);
  const next=tracker.create(saved),again=next.get(t.id);
  assert.equal(next.pending(again)[0].title,event.title);
  assert.equal(next.unread(again),2);
  assert.equal(again.read,1);
  assert.deepEqual(again.stories.map(s=>s.title),before);
  next.action(t.id,'focus','');
  assert.equal(next.pending(again)[0].title,other.title);
  next.action(t.id,'read');
  assert.equal(next.pending(again).length,0);
});
test('two related cues and a dated change can flag a nonnumeric follow-up, unrelated searches cannot',()=>{
  const run=(rows,word)=>{
    const app=tracker.create(),t=app.start('滨江步道',first);
    app.action(t.id,'focus',word);
    app.ingest(rows);
    return app.followUp(t,t.stories.at(-1));
  };
  assert.match(run([event],'照明').reason,/预告后的进展/);
  assert.equal(run([other],'照明'),undefined);
  assert.equal(run([event],''),undefined);
  assert.equal(run([{...event,url:'https://s.weibo.com/weibo?q=example'}],'照明'),undefined);
  assert.equal(run([{...event,url:'https://news.example/news'}],'照明'),undefined);
  assert.match(run([item('滨江步道夜间照明调整，管理方更正此前开放时间','correct')],'照明').reason,/澄清或修订/);
});
test('context excludes later records, blocked rows, a private feed, irrelevant editions and copied titles',()=>{
  const n=item('第三届青年图书节展览正式开放','y');
  const yes=item('第三届青年图书节展览进入布展阶段','h',-5000);
  const no=item('第二届青年图书节展览圆满结束','o',-10000);
  const rows=[item(yes.title,'future',5000),{...yes,public:false},{...yes,remote:true},{...yes,blocked:true},
    {...yes,url:'javascript:alert(1)'},{...yes,sameAs:2},{...yes,title:n.title},no];
  assert.deepEqual(ctx.rank(n,rows),[]);
  assert.equal(ctx.rank(n,[yes,...rows])[0].prior.url,yes.url);
  assert.deepEqual(ctx.rank(n,[yes],{exclude:r=>r.url===yes.url}),[]);
});
test('a shared venue and compatible stages do not identify the same facility or course',()=>{
  for(const [place,target,otherTarget,earlier,later] of [
    ['海港市博物馆','停车场','文创店','开始试运行','正式启用'],
    ['凌河国际机场','第二跑道','航站楼','进入施工阶段','已投用'],
    ['青岚高新产业园','西区车库','东区车库','开始试运行','正式启用'],
    ['白沙港','西区车库','东区车库','开始试运行','正式启用'],
    ['松林工人文化宫','书法课','摄影课','开始报名','正式开课']
  ]){
    const current=item(place+target+later,'current');
    const prior=item(place+target+earlier,'prior',-5000);
    const other=item(place+otherTarget+earlier,'other',-5000);
    assert.equal(ctx.rank(current,[prior])[0]?.direct,true,prior.title);
    assert.notEqual(ctx.rank(current,[other])[0]?.direct,true,other.title);
  }
});
test('a search page is not a stable article, a prior version of one article is',()=>{
  const published={...event,url:'https://news.example/news/2026/519.html'};
  const h={...first,url:published.url,historical:true};
  const revision=ctx.rank(published,[h])[0];
  assert.match(revision.basis,/同一原文/);
  assert.equal(revision.direct,true);
  for(const url of ['https://news.example/','https://news.example/news','https://news.example/channel/17']){
    const proposal=ctx.rank({...event,url},[{...h,url}])[0];
    assert.equal(proposal?.direct===true,false);
    assert.doesNotMatch(proposal?.basis||'',/同一原文/);
  }
  const url='https://www.baidu.com/s?wd=example';
  assert.deepEqual(ctx.rank({...event,url},[{...h,url}]),[]);
  assert.deepEqual(ctx.rank({...published,digest:true},[{...h,historical:false}]),[]);
  assert.deepEqual(ctx.rank(published,[{...h,at:at}]),[]);
});
test('local extracts keep qualifiers, group citations by source and drop repeated headlines',()=>{
  const s={...event,excerpt:event.title+'。夜间灯光沿步道两侧铺设。'};
  const q={...first,platform:'zhihu',excerpt:'管理处预计周末增设休息点。目前尚未开工。'};
  const groups=[[s,q,{...q,public:false,url:'https://private.example/things'},
    {...q,blocked:true,url:'https://blocked.example/'},{...q,remote:true,url:'https://remote.example/'}]];
  const {markdown,editions}=brief.compose(groups,{tracker,brands:{weibo:'微博',zhihu:'知乎'}});
  assert.equal(editions.length,1);
  assert.match(markdown,/夜间灯光沿步道两侧铺设/);
  assert.match(markdown,/预计周末增设休息点。目前尚未开工/);
  assert.equal(markdown.split(event.title).length,2);
  assert.match(markdown,/微博 · 原文/);assert.match(markdown,/知乎 · 原文/);
  assert.doesNotMatch(markdown,/private|blocked|remote/);
  assert.deepEqual(brief.extract([{...s,excerpt:s.title}],s.title),[]);
  assert.deepEqual(brief.extract([{...s,excerpt:'管理处预计周末增设休息点，但…'}],s.title),[]);
  assert.throws(()=>brief.compose([[{...event,public:false}]],{tracker,brands:{weibo:'微博'}}),/没有/);
});
test('identical leads choose a second supported sentence without losing either link',()=>{
  const shared='全线改造将在本周末结束，首批设备已经送达站点。';
  const groups=[[{...first,excerpt:shared}],[{...other,excerpt:shared+'新的换乘点位于广场北侧。'}]];
  const {markdown}=brief.compose(groups,{tracker,brands:{weibo:'微博'},limit:2,rank:new Map([[first.id,0]])});
  assert.equal(markdown.split(shared).length,2);
  assert.match(markdown,/新的换乘点位于广场北侧/);
  assert.ok(markdown.includes(first.url)&&markdown.includes(other.url));
  assert.equal(tracker.isTopic('https://www.douyin.com/hot/89201'),true);
  assert.equal(tracker.isSearch('https://www.douyin.com/video/199889'),false);
});
test('library projects older public titles while respecting hidden historical versions and disabled sources',()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/library.js','utf8'),{window,URL});
  const lib=window.newsLibrary({},()=>{});
  const ingest=(rows,sources,t)=>lib.ingest({items:rows,health:{weibo:{status:'direct'},rss:{status:'direct'}}},
    {sources},()=>'',t);
  const shared={...first,url:event.url},privateRow={...other,platform:'rss'};
  ingest([shared,privateRow],['weibo','rss'],first.at);
  ingest([event],['weibo','rss'],at);
  assert.equal(lib.evidenceRows().length,2);
  assert.equal(lib.evidenceRows().filter(r=>r.historical)[0].title,first.title);
  lib.rule('计划','block');
  assert.equal(lib.evidenceRows().length,1);
  lib.rule('计划','off');
  lib.rule('已启用','block');
  assert.equal(lib.evidenceRows().length,0);
  lib.rule('已启用','off');
  ingest([],['rss'],at+1000);
  assert.equal(lib.evidenceRows().length,0);
});
test('pinned context survives restart without becoming an unread item or changing a shared message',()=>{
  let saved;
  const app=tracker.create({},value=>saved=structuredClone(value));
  const t=app.start('滨江步道',event);
  app.ingest([other]);
  const seq=t.stories.at(-1).seq, order=t.stories.map(r=>r.seq),pending=app.pending(t).map(r=>r.seq);
  const action=row=>app.action(t.id,'reference',{seq,row});
  assert.equal(action(other),false);
  assert.equal(action({...first,url:'javascript:void(0)'}),false);
  assert.equal(action({...first,url:first.url+'?token=removed',spare:'unused',reference:first}),true);
  assert.equal(action({...other,origin:'search'}),false);
  const restored=tracker.create(saved), topic=restored.get(t.id);
  assert.deepEqual(topic.stories.map(r=>r.seq),order);
  assert.equal(t.read,topic.read);
  assert.deepEqual(restored.pending(topic).map(r=>r.seq),pending);
  const owner=topic.stories.at(-1);
  assert.equal(owner.reference.url,first.url);
  assert.equal(owner.reference.spare,undefined);
  assert.equal(owner.reference.reference,undefined);
  assert.doesNotMatch(tracker.content(owner),/计划/);
  assert.equal(action(null),true);
  assert.equal(action({...first,at:0,origin:'search'}),true);
  assert.equal(t.stories.at(-1).reference.at,0);
  assert.equal(t.stories.at(-1).reference.origin,'search');
  assert.deepEqual(t.stories.map(r=>r.seq),order);
});

test('demo is offline, uses the earlier link and does not alter tracking state',()=>{
  const window={NewsContext:ctx,NewsRadarTracker:tracker};
  vm.runInNewContext(fs.readFileSync('android/src/main/assets/context-ui.js','utf8'),{window});
  const app=tracker.create(),t=app.start('滨江步道',first);
  app.action(t.id,'focus','照明');
  app.ingest([event]);
  const before=JSON.stringify(t);
  let shown='';
  window.newsContextUI({article:t.stories[0],options:{topic:t,replay:true},esc:String,sourceAction:String,
    sheet:(name,html)=>shown=html,api:assert.fail,evidence:assert.fail,brands:{weibo:'微博'}});
  assert.match(shown,/前情线索/);
  assert.ok(shown.includes(first.url)&&shown.includes(event.url));
  assert.doesNotMatch(shown,/data-past-ask/);
  assert.equal(JSON.stringify(t),before);
});

test('the phone shows only one earlier public report and never attaches it to a digest action',async()=>{
  const source={...first,excerpt:'滨江步道全长约十公里，起点位于江北公园。'};
  const current={...event,excerpt:'步道照明每晚开放至十点。'};
  function display(rows,{markdown='# 本机简报\n',split='',hidden='',seen=false,observed=false}={}){
    const notes=[],buttons=[],requests=[],clippings=[],queued=[];
    const window={NewsRadarTracker:tracker,NewsPrior:ctx,NewsBrief:brief};
    if(observed)window.IntersectionObserver=class{
      constructor(callback){this.callback=callback;}
      observe(target){queued.push(()=>this.callback([{target,isIntersecting:true}]));}
      unobserve(){}
    };
    const document={createElement:()=>({dataset:{},setAttribute(){},before(el){
      if(el.className==='nr-past-detail')notes.push(el.innerHTML);
    },append(...els){buttons.push(...els);}})};
    vm.runInNewContext(fs.readFileSync('desktop/ui/radar-ui.js','utf8'),{
      window,document,localStorage:{getItem:()=>null,setItem:assert.fail}
    });
    const state={digest:{id:'issue',markdown},history:[{id:'issue',kind:'digest',time:new Date(at+60000).toISOString()}]};
    const ui=window.newsRadarUI({state,mobile:true,brands:{weibo:'微博'},icon:()=>'',esc:String,
      getStory:id=>({split:id===split}),hidePast:r=>r.id===hidden,api:()=>requests.push(1),background:r=>clippings.push(r)});
    ui.setDigestEvidence(()=>rows);
    const citation={tagName:'P',className:'citation',querySelectorAll:()=>[
      {textContent:'微博 · 原文',getAttribute:()=>current.url}],after(){}};
    const heading={isConnected:true,textContent:current.title,querySelector:()=>null,nextElementSibling:{
      tagName:'P',textContent:current.excerpt,nextElementSibling:citation}};
    ui.digest({querySelectorAll:()=>[heading,...(seen?[{textContent:source.title,querySelector:()=>null}]:[])]});
    if(observed){assert.equal(notes.length,0);queued.forEach(run=>run());}
    assert.equal(state.digest.markdown,markdown);
    assert.deepEqual(requests,[]);
    return {ui,notes,buttons,clippings};
  }
  const good=display([source,current],{observed:true});
  assert.equal(good.notes.length,1);
  assert.match(good.notes[0],/较早收录.*微博.*计划开放.*江北公园/);
  assert.equal(good.buttons[0].textContent,'对照阅读');
  await good.ui.click(good.buttons[0]);
  assert.equal(good.clippings[0].detail,current.excerpt);
  assert.doesNotMatch(JSON.stringify(good.clippings),/计划开放|江北公园/);
  const revised=display([current,{...source,historical:true,url:current.url}]);
  assert.match(revised.notes[0],/原文旧版.*计划开放/);
  const alternate={...source,url:'https://news.example/extra',title:'滨江步道夜间照明将于周四启用，首期施工进入尾声'};
  assert.equal(ctx.rank(current,[source,alternate]).length,2);
  for(const rows of [[source],[source,current,alternate],...[{at:at+500},{at},{public:false},{remote:true},
    {blocked:true},{url:'https://s.weibo.com/weibo?q=test'}].map(delta=>[current,{...source,...delta}])]){
    assert.equal(display(rows).notes.length,0);
  }
  for(const options of [{seen:true},{hidden:source.id},{split:source.id},{split:current.id},{markdown:'# 每日简报\n'}]){
    assert.equal(display([source,current],options).notes.length,0);
  }
});
