const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

function reader(saved=new Map(),bridge,background,hidePast) {
  let inbox=[],requests=[];
  const window={Reader:bridge},modal={innerHTML:''},fields={'#modal':modal};
  const state={page:'overview',busy:false,health:{weibo:{status:'direct'}}};
  const env=vm.createContext({window,URL,document:{querySelector:q=>fields[q],
    createElement:()=>({dataset:{},setAttribute(k,v){this[k]=v;}})},localStorage:{
    getItem:key=>saved.get(key), setItem:(key,data)=>saved.set(key,data),removeItem:key=>saved.delete(key)
  }});
  env.globalThis=window;
  for(const file of ['signal-model','signal-facts','signal-event','signal-links','radar','radar-ui']){
    vm.runInContext(fs.readFileSync('desktop/ui/'+file+'.js','utf8'),env,{filename:file});
  }
  const ui=window.newsRadarUI({
    state,mobile:true,web:false,background,hidePast,brands:{weibo:'微博'},icon:()=>'',badge:()=>'',notify:()=>{},
    esc:text=>String(text).replaceAll('<','&lt;'),draw:()=>{modal.innerHTML='';ui.page();},
    api:async(action,data)=>{
      requests.push({action,data});
      if(action==='takeSharedNews')return {text:inbox.shift(),remaining:inbox.length};
    },
    navigate:page=>{state.page=page;modal.innerHTML='';ui.page();},recheck:()=>{}
  });
  return {state,saved,requests,modal,ui,fields,share:async text=>{inbox.push(text);await ui.receiveShare();},
    click:(radar,value='')=>ui.click({dataset:{radar,value}})};
}

test('a share needs an explicit date choice and a manual clipping can omit or replace it',async()=>{
  const key='newsradar.tracking.v1',seen=[];
  const r=reader(new Map(),null,(row,options)=>seen.push({row,options}));
  const body='城市书展报名100人\n发布于 2024年2月29日 https://news.example/a';
  await r.share(body);
  r.fields['#nr-body']={value:body};
  r.fields['#nr-target']={value:''};
  r.fields['#nr-query']={value:'城市书展'};
  await r.click('review');
  assert.match(r.modal.innerHTML,/原文发布日期<small>选填/);
  assert.match(r.modal.innerHTML,/id="nr-published"[^>]+value=""/);
  assert.match(r.modal.innerHTML,/采用摘录中的 2024-02-29/);
  const field=r.fields['#nr-published']={value:''};
  await r.click('use-date','2024-02-29');
  await r.click('check-prior');
  assert.equal(seen[0].row.publishedOn,'2024-02-29');
  assert.equal(seen[0].options.incoming,true);
  await r.click('clear-date');
  assert.equal(field.value,'');
  field.value='2023-02-29';
  await assert.rejects(r.click('save'),/发布日期/);
  assert.equal(r.saved.size,0);
  await r.click('clear-date');
  await r.click('save');
  assert.equal(JSON.parse(r.saved.get(key)).topics[0].stories[0].publishedOn,undefined);
  await r.click('paste');
  r.fields['#nr-body'].value='城市书展报名120人 https://news.example/20250101';
  r.fields['#nr-target'].value='r1';
  await r.click('review');
  assert.doesNotMatch(r.modal.innerHTML,/采用摘录中的/);
  field.value='20241227';
  await r.click('save');
  assert.equal(JSON.parse(r.saved.get(key)).topics[0].stories[0].publishedOn,'2024-12-27');
  assert.deepEqual(r.requests.map(x=>x.action),['takeSharedNews']);
});

test('local context ranks and pins a later-collected original, keeping the pin if either date changes',()=>{
  const tracker=require('../desktop/ui/radar.js');
  const context=require('../android/src/main/assets/context.js');
  const window={NewsRadarTracker:tracker,NewsPrior:require('../android/src/main/assets/prior-evidence.js').create(context,tracker)};
  let click,html,saved;
  const field={addEventListener(){}},area={addEventListener:(_,fn)=>click=fn,scrollIntoView(){}};
  const search={querySelector:()=>field,querySelectorAll:()=>[]};
  const document={querySelector:q=>q.includes('past-compare')?area:search,querySelectorAll:()=>[]};
  vm.runInNewContext(fs.readFileSync('android/src/main/assets/context-ui.js','utf8'),{window,document});
  const app=tracker.create({},data=>saved=structuredClone(data));
  const url='https://news.example/report',at=Date.parse('2025-01-01T22:00:00+08:00');
  const t=app.start('书展',{platform:'manual',title:'书展报名修订为120人',url,at,publishedOn:'2024-12-27'});
  app.action(t.id,'attach',{platform:'manual',title:'书展报名100人',url,at:at+86400000,publishedOn:'2024-01-17'});
  function show(topic,article){
    window.newsContextUI({article,options:{topic,keep:row=>app.action(t.id,'reference',{seq:article.seq,row})},
      sheet:(_,body)=>html=body,api:assert.fail,esc:String,sites:[],brands:{},hidden:()=>false,evidence:()=>[]});
    return html;
  }
  const [early,later]=t.stories;
  assert.match(show(t,early),/本机暂无更早的相关报道/);
  assert.match(show(t,later),/发布日期 2024-12-27 · 收录于 2025.01.01[\s\S]*前情线索[\s\S]*发布日期 2024-01-17 · 收录于 2025.01.02/);
  click({target:{closest:q=>q==='[data-past-keep]'?{dataset:{pastKeep:'0'}}:null}});
  assert.equal(later.reference.at,early.at);
  assert.equal(later.reference.publishedOn,'2024-01-17');
  app.action(t.id,'publication',{seq:early.seq,publishedOn:'2024-12-28'});
  const again=tracker.create(saved).get(t.id);
  assert.match(show(again,again.stories[1]),/已保留的参考[\s\S]*发布日期 2024-12-28/);
  assert.doesNotMatch(html,/已保留的前情|2024-01-17/);
});

test('two legacy manual clippings can be dated in place and shared in publication order across midnight',async()=>{
  const key='newsradar.tracking.v1',saved=new Map();
  const app=require('../desktop/ui/radar.js').create({},data=>saved.set(key,JSON.stringify(data)));
  const at=Date.parse('2024-12-31T23:59:00+08:00');
  const t=app.start('国内生产总值',{platform:'manual',title:'2023年国内生产总值修订为1294272亿元',at,url:'https://news.example/final'});
  app.action(t.id,'attach',{platform:'manual',title:'2023年国内生产总值为1260582亿元',at:at+60000,url:'https://news.example/first'});
  const r=reader(saved);
  await r.click('show',t.id);
  assert.match(r.ui.page(),/分析依据<\/summary><button [^>]*>补发布日期/);
  await r.click('share','1');
  assert.match(r.modal.innerHTML,/先后待核实/);
  assert.doesNotMatch(r.modal.innerHTML,/较晚记录|后续报道|发布日期 /);
  for(const [id,value] of [['2','2024-01-17'],['1','2024-12-27']]){
    await r.click('edit-date',id);
    assert.match(r.modal.innerHTML,/原文发布日期/);
    r.fields['#nr-published']={value};
    await r.click('save-date',id);
  }
  const copy=reader(saved);
  await copy.click('show',t.id);
  const page=copy.ui.page();
  assert.match(page,/发布日期 2024-01-17 · 收录于 2025-01-01 00:00/);
  assert.match(page,/发布日期 2024-12-27 · 收录于 2024-12-31 23:59/);
  assert.match(page,/2 条记录 · 1 条未读/);
  await copy.click('share','2');
  assert.match(copy.modal.innerHTML,/所选报道[\s\S]*2024-01-17[\s\S]*较晚记录[\s\S]*2024-12-27/);
  await copy.click('paired','2-1');
  assert.match(copy.modal.innerHTML,/发布日期 2024-01-17/);
  assert.match(copy.modal.innerHTML,/发布日期 2024-12-27/);
  assert.doesNotMatch(copy.modal.innerHTML,/收录于|2025-01-01|2024-12-31|23:59|00:00/);
  await copy.click('share','1');
  assert.doesNotMatch(copy.modal.innerHTML,/较晚记录|后续报道/);
  assert.match(copy.modal.innerHTML,/1260582亿元 → 1294272亿元/);
  await copy.click('edit-date','1');
  assert.match(copy.modal.innerHTML,/value="2024-12-27"/);
  copy.fields['#nr-published']={value:'2024-12-27'};
  await copy.click('clear-date');
  await copy.click('save-date','1');
  assert.equal(JSON.parse(saved.get(key)).topics[0].stories[1].publishedOn,undefined);
  assert.equal(copy.requests.length+r.requests.length,0);
});

function digest(r,lines,kind='digest'){
  const buttons=[],nodes=lines.map(([tagName,textContent,href,className])=>{
    const link=href&&{textContent,getAttribute:()=>href};
    return {tagName,textContent,className,querySelector:()=>link,querySelectorAll:()=>link?[link]:[],
      after:button=>buttons.push(button)};
  });
  nodes.forEach((node,i)=>node.nextElementSibling=nodes[i+1]);
  r.state.page='digest';
  r.state.digest={id:'issue'};
  r.state.history=[{id:'issue',kind,time:'2025-01-01T00:00:00Z'}];
  r.fields['#nr-query']={focus(){},select(){}};
  r.ui.digest({querySelectorAll:selector=>{
    assert.equal(selector,':scope > h3');
    return nodes.filter(row=>row.tagName==='H3');
  }});
  return buttons;
}

test('one Android digest action per cited report, with optional edits and no automatic tracking',async()=>{
  const r=reader(),buttons=digest(r,[
    ['H1','每日简报'],['H2','重点'],['H3','无出处的说明'],['P','普通段落'],
    ['H3','【城市书展】开幕 <img src=x>'],['P','首日客流100人次'],
    ['P','微博 1 · 相关搜索 · 8 分','https://s.weibo.com/weibo?q=book&token=hidden','citation'],
    ['P','微博 2 · 原文','https://weibo.com/1#private','citation'],
    ['P','新华社 · 原文','https://news.cn/2?token=hidden','citation'],
    ['H3','临时活动'],['P','微博 · 原文','https://weibo.com/3','citation']
  ]);
  assert.equal(buttons.length,2);
  assert.equal(buttons[0].dataset.radar,'digest');
  await r.ui.click(buttons[1]);
  assert.match(r.modal.innerHTML,/临时活动/);
  assert.match(r.modal.innerHTML,/data-act="close"/);
  r.modal.innerHTML='';
  await r.ui.click(buttons[0]);
  assert.match(r.modal.innerHTML,/value="城市书展"/);
  assert.match(r.modal.innerHTML,/简报摘录 · 微博、新华社/);
  assert.doesNotMatch(r.modal.innerHTML,/<img|hidden|private/);
  assert.equal(r.saved.size,0);
  r.fields['#nr-query'].value='书展客流';
  await r.click('save');
  const [topic]=JSON.parse(r.saved.get('newsradar.tracking.v1')).topics;
  assert.equal(topic.query,'书展客流');
  assert.equal(topic.stories.length,1);
  const [item]=topic.stories;
  assert.equal(item.at,Date.parse(r.state.history[0].time));
  assert.equal(item.detail,'首日客流100人次');
  assert.equal(item.url,'https://weibo.com/1');
  assert.deepEqual(item.sources.map(s=>s.url),['https://news.cn/2','https://s.weibo.com/weibo?q=book']);
  assert.match(r.ui.page(),/1 条记录 · 0 条未读/);
  const again=reader(r.saved);
  await again.click('show',topic.id);
  assert.match(again.ui.page(),/微博 · 简报摘录/);
  await again.click('share','1');
  assert.match(again.modal.innerHTML,/微博 · 简报摘录/);
  assert.equal(again.requests.length,0);
  assert.equal(r.requests.length,0);
});

test('desktop title links and archived local editions use only the report citation',async()=>{
  const r=reader(),url='https://weibo.com/a?id=11',title='城市书展首日';
  const lines=[
    ['P','目录','#item-book-1'],['H3',title,url+'&token=hidden'],['P','weibo · 微博 #1 · 讨论','https://example.org/comments'],
    ['DETAILS','参考资料'],['UL','新华社 · 原文','https://example.org/extra'],['HR',''],
    ['H3','晨报报道'],['UL','微博 · 快照 · 原文','https://weibo.com/b'],
    ['H3','无效出处'],['UL','微博 · 原文','https://user:pass@example.org/'],
    ['H3','[旧存档](https://weibo.com/c?extra=hidden&amp;id=3) ⭐️ 7/10'],['P','weibo · 微博 #2']
  ];
  assert.equal(digest(r,lines,'quick').length,0);
  const buttons=digest(r,lines);
  assert.equal(buttons.length,3);
  for(const button of buttons){
    await r.ui.click(button);
    r.fields['#nr-query'].value='城市书展';
    await r.click('save');
  }
  const topics=JSON.parse(r.saved.get('newsradar.tracking.v1')).topics;
  assert.equal(topics.length,1);
  assert.deepEqual(topics[0].stories.map(s=>[s.title,s.url,s.detail]),[
    ['旧存档','https://weibo.com/c?id=3',''],['晨报报道','https://weibo.com/b',''],[title,url,'']
  ]);
  assert.equal(r.requests.length,0);
});

test('system share is transient until confirmation, additions compare against the reading cursor',async()=>{
  const r=reader(),text='【城市书展】今天客流量100人次。 <img src=x> https://news.example/article?token=hidden';
  await r.share(text);
  assert.match(r.modal.innerHTML,/收录分享/);
  assert.doesNotMatch(r.modal.innerHTML,/<img/);
  assert.equal(r.saved.size,0);
  r.fields['#nr-body']={value:text};r.fields['#nr-target']={value:''};
  await r.click('review');
  assert.equal(r.saved.size,0);
  assert.doesNotMatch(r.modal.innerHTML,/hidden/);
  r.fields['#nr-query']={value:'城市书展'};
  await r.click('save');
  assert.match(r.ui.page(),/1 条记录 · 0 条未读/);
  const meta=()=>({public:true,id:'one'});
  r.ui.ingest([{title:'城市书展公布客流量150人次',platform:'weibo',url:'https://weibo.com/a'}],[],meta);
  assert.match(r.ui.page(),/2 条记录 · 1 条未读/);
  await r.click('share','2');
  assert.match(r.modal.innerHTML,/进展卡预览/);
  assert.deepEqual(r.requests.map(r=>r.action),['takeSharedNews']);
  await r.click('read');
  const again=reader(r.saved);
  await again.click('show','r1');
  assert.match(again.ui.page(),/2 条记录 · 0 条未读/);
  assert.doesNotMatch(again.ui.page(),/hidden/);
});

test('Android commits the cursor and pinned source before a cold restart, after one legacy import',async()=>{
  const key='newsradar.tracking.v1',at=Date.now()-10000;
  const source={title:'前次通报',platform:'weibo',url:'https://weibo.com/a',at};
  const legacy=JSON.stringify({topics:[{id:'r5',query:'书展',read:1,stories:[
    {...source,seq:1},{title:'书展通报',seq:2,at:at+1000,reference:source}]}]});
  const saved=new Map([[key,legacy]]);
  let disk='',writes=0,accept=false;
  const bridge={loadTracking:()=>disk,saveTracking:value=>{writes++;if(accept)disk=value;return accept;}};
  assert.match(reader(saved,bridge).ui.page(),/当前窗口/);
  assert.equal(saved.get(key),legacy);
  accept=true;
  const r=reader(saved,bridge);
  assert.equal(saved.has(key),false);
  assert.equal(disk,legacy);
  await r.click('show','r5');
  await r.click('read');
  const snapshot=JSON.parse(disk).topics[0];
  assert.equal(snapshot.read,2);
  assert.equal(snapshot.stories[0].reference.title,'前次通报');
  saved.set(key,legacy);
  const restored=reader(saved,bridge);
  await restored.click('show','r5');
  assert.match(restored.ui.page(),/2 条记录 · 0 条未读/);
  assert.equal(writes,3);
  bridge.loadTracking=()=>null;
  assert.match(reader(saved,bridge).ui.page(),/读取失败/);
  assert.equal(writes,3);
});

test('offline replay uses the same quantity comparison without writing to personal history',async()=>{
  const r=reader();
  await r.click('example');
  const html=r.ui.page();
  assert.match(html,/8\.88亿人次/);
  assert.match(html,/日均人次约增加6\.3%/);
  assert.doesNotMatch(html,/预告<\/span>/);
  assert.equal(r.saved.size,0);
  assert.equal(r.requests.length,0);
});

test('identical news is compared to the selected reading position without a network request',async()=>{
  const r=reader();
  for(const [period,n,value] of [['jul',2,'1000'],['oct',1,'1500']]){
    await r.click('parcel',period);
    const html=r.ui.page();
    assert.ok(html.includes(n+' 条未读'));
    assert.ok(html.includes('上次已读'));
    assert.equal(html.match(/nr-story /g).length,3);
    const first=html.split('nr-story ')[1];
    assert.ok(first.includes(value+'亿件'),first.slice(0,450));
    assert.ok(first.includes('1800亿件'));
    assert.ok(html.includes('20251012/d19e8dc076a5451bb615dea263ebb04c'));
  }
  assert.equal(r.saved.size,0);
  assert.equal(r.requests.length,0);
});

test('a reader can supply a missing article link without creating a duplicate or changing reading position',async()=>{
  const store=new Map(),key='newsradar.tracking.v1';
  const api=require('../desktop/ui/radar.js').create({},o=>store.set(key,JSON.stringify(o)));
  const t=api.start('沿线车站',{title:'全线开通运营，车站分批开放',platform:'manual',at:1000});
  const r=reader(store);
  await r.click('show',t.id);
  assert.match(r.ui.page(),/补原文链接/);
  await r.click('edit-link','1');
  assert.match(r.modal.innerHTML,/原文出处/);
  const field=r.fields['#nr-source-link']={value:'https://www.baidu.com/s?wd=rail',defaultValue:''};
  await assert.rejects(r.click('save-link','1'),/报道原文链接/);
  field.value='https://example.org/article/17?ref=foo';
  await r.click('save-link','1');
  const changed=JSON.parse(store.get(key)).topics[0];
  assert.equal(changed.stories[0].url,'https://example.org/article/17');
  assert.equal(changed.read,t.read);
  assert.equal(changed.stories.length,1);
  assert.deepEqual(r.requests,[]);
});

test('an unreadable store is never overwritten by a new topic',async()=>{
  const key='newsradar.tracking.v1',r=reader(new Map([[key,'{']]));
  r.fields['#nr-query']={value:'城市书展'};
  await r.click('save');
  assert.match(r.ui.page(),/已保留原数据/);
  assert.equal(r.saved.get(key),'{');
});

test('confirmed chronology opens the last public source from the original, even with no unread items',async()=>{
  const r=reader();
  await r.click('trace-demo');
  assert.match(r.modal.innerHTML,/事件脉络/);
  assert.equal((r.modal.innerHTML.match(/nr-trace-node/g)||[]).length,3);
  assert.match(r.modal.innerHTML,/2025-11-04[\s\S]*2025-11-05[\s\S]*2025-11-14/);
  await r.click('share','1');
  assert.match(r.modal.innerHTML,/已关联的后续报道/);
  assert.doesNotMatch(r.modal.innerHTML,/系统建议/);
  await r.click('paired','1-3');
  assert.match(r.modal.innerHTML,/de80c3[\s\S]*ARTIrdb/);
  assert.doesNotMatch(r.modal.innerHTML,/data-radar="(send|copy)"|2d994f7/);
  assert.equal(r.saved.size,0);
  assert.equal(r.requests.length,0);
});

test('a revision rehearsal retains both public sources and cannot send or save personal content',async()=>{
  const r=reader();
  await r.click('revision');
  assert.match(r.modal.innerHTML,/分享前核对/);
  assert.match(r.modal.innerHTML,/系统建议[\s\S]*修订或澄清/);
  await r.click('paired','1-2');
  assert.match(r.modal.innerHTML,/data-link="https:[^"]+1946639.html"[^<]*>.*所选报道 · 来源/);
  assert.match(r.modal.innerHTML,/data-link="https:[^"]+1957915.html"[^<]*>.*较晚记录 · 来源/);
  for(const value of ['1260582亿元','1294272亿元','1946639.html','1957915.html'])
    assert.ok(r.modal.innerHTML.includes(value));
  assert.doesNotMatch(r.modal.innerHTML,/data-radar="(send|copy)"/);
  await r.click('send');
  assert.equal(r.saved.size,0);
  assert.equal(r.requests.length,0);
});

test('review before sharing uses the selected report, never swaps in the reading cursor silently',async()=>{
  const store=new Map(),key='newsradar.tracking.v1';
  const data=require('../desktop/ui/radar.js').create({},s=>store.set(key,JSON.stringify(s)));
  const t=data.start('客流量',{platform:'weibo',title:'客流量100人次',at:1000,url:'https://example.org/one'});
  data.action(t.id,'attach',{platform:'weibo',title:'客流量120人次',at:2000,url:'https://example.org/two'});
  data.action(t.id,'read');
  data.action(t.id,'attach',{platform:'weibo',title:'客流量150人次',at:3000,url:'https://example.org/three'});
  const r=reader(store);
  await r.click('show',t.id);
  await r.click('share','1');
  assert.match(r.modal.innerHTML,/分享前核对/);
  assert.match(r.modal.innerHTML,/100人次/);
  assert.match(r.modal.innerHTML,/150人次/);
  assert.doesNotMatch(r.modal.innerHTML,/120人次/);
  await r.click('single','1');
  assert.doesNotMatch(r.modal.innerHTML,/150人次/);
  await r.click('paired','1-3');
  assert.match(r.modal.innerHTML,/预览/);
  assert.match(r.modal.innerHTML,/100人次/);
  assert.match(r.modal.innerHTML,/150人次/);
  assert.doesNotMatch(r.modal.innerHTML,/120人次/);
  assert.equal(r.requests.length,0);
});

test('a full topic offers the existing comparison screen without removing a link on open',async()=>{
  const key='newsradar.tracking.v1',at=Date.parse('2025-01-01T00:00:00Z');
  const stories=Array.from({length:24},(_,i)=>({seq:i+1,at:at+i*60000,
    title:'已存报道 '+(i+1),platform:'manual',url:'https://example.org/story/'+i}));
  for(let i=1;i<24;i+=2)stories[i].reference={...stories[i-1],origin:'topic'};
  const raw=JSON.stringify({topics:[{id:'r1',query:'主题',read:24,stories}]});
  const seen=[],store=new Map([[key,raw]]);
  const r=reader(store,null,(row,options)=>seen.push({row,options}));
  assert.match(r.ui.page(),/已满/);
  await r.click('show','r1');
  assert.match(r.ui.page(),/24 条记录均已保留/);
  await r.click('manage-pins');
  assert.equal((r.modal.innerHTML.match(/data-radar="backstory"/g)||[]).length,12);
  await r.click('backstory','2');
  assert.equal(seen[0].row.seq,2);
  assert.equal(store.get(key),raw);
  assert.ok(seen[0].options.keep(null));
  assert.doesNotMatch(r.ui.page(),/24 条记录均已保留/);
  assert.equal(JSON.parse(store.get(key)).topics[0].stories.length,24);
});

test('one-off picks are scoped to live topic articles and rechecked before preview or export',async()=>{
  const key='newsradar.tracking.v1',at=Date.parse('2025-01-10T09:00:00+08:00');
  const row=(seq,title,publishedOn,extra={})=>({seq,title,platform:'manual',at:at+seq*60000,
    url:'https://example.org/item/'+seq+'?token=hidden',publishedOn,...extra});
  const stories=[
    row(1,'首批队员乘船离港','2025-01-02',{at:at+3*60000}),
    row(2,'夜间观测的发现','2025-01-05',{detail:'原文摘录',reference:{origin:'search',title:'私有参考',platform:'manual',url:'https://other.example/ref'}}),
    row(3,'时间未知的记录',undefined,{at:at+5*60000,platform:'weibo'}),
    row(4,'提前发布的消息','2025-01-01'),row(5,'同日记录','2025-01-02'),
    row(6,'已屏蔽的旧闻'),row(7,'排除这篇报道'),row(8,'相同进展',undefined,{sameAs:1}),
    row(9,'检索页',undefined,{url:'https://www.baidu.com/s?wd=test'}),row(10,'无原文',undefined,{url:''})
  ];
  const raw=JSON.stringify({topics:[{id:'r1',query:'海湾',read:1,exclude:'排除',stories},
    {id:'r2',query:'外地',read:1,stories:[row(1,'其他主题甲'),row(2,'其他主题乙')]}]});
  const hidden=new Set([6]),store=new Map([[key,raw]]);
  const r=reader(store,null,null,row=>hidden.has(row.seq));
  await r.click('show','r1');
  await r.click('share','1');
  assert.match(r.modal.innerHTML,/进展卡预览[\s\S]*自选对照/);
  assert.doesNotMatch(r.modal.innerHTML,/夜间观测|时间未知/);
  await r.click('pick-list','r1-1');
  const list=r.modal.innerHTML;
  assert.equal(list.match(/data-radar="pick-later"/g).length,2);
  assert.match(list,/发布日期 2025-01-05[\s\S]*夜间观测[\s\S]*收录于 2025-01-10[\s\S]*时间未知/);
  assert.doesNotMatch(list,/提前发布|同日记录|屏蔽|排除|相同进展|检索页|无原文|其他主题|私有参考/);
  for(const bad of ['r2-1-2','r1-1-6','r1-1-1','r1-1-8','r1-8-2','r1-1-10']){
    await r.click('pick-later',bad);
    assert.equal(r.modal.innerHTML,list);
  }
  await r.click('pick-later','r1-1-2');
  const check=r.modal.innerHTML;
  assert.match(check,/分享前核对[\s\S]*本次自选对照[\s\S]*原文摘录/);
  assert.doesNotMatch(check,/私有参考|时间未知|已关联|hidden|系统分享/);
  hidden.add(2);
  await r.click('pick-paired','r1-1-2');
  assert.equal(r.modal.innerHTML,check);
  await r.click('pick-later','r1-1-3');
  await r.click('pick-paired','r1-1-3');
  assert.match(r.modal.innerHTML,/本次自选对照[\s\S]*发布先后待核实[\s\S]*收录日期 2025-01-10/);
  assert.doesNotMatch(r.modal.innerHTML,/较晚记录|夜间观测|后续报道|记录日期/);
  hidden.add(1);
  r.fields['#nr-card']={value:'测试预览'};
  await r.click('send','r1-1-3');
  assert.equal(r.requests.length,0);
  assert.equal(store.get(key),raw);
});

test('manual comparisons remain available alongside one or several unconfirmed suggestions',async()=>{
  const key='newsradar.tracking.v1',store=new Map();
  const data=require('../desktop/ui/radar.js').create({},saved=>store.set(key,JSON.stringify(saved)));
  const item=(title,n)=>({title,platform:'weibo',url:'https://example.org/report/'+n,at:1000*n});
  const t=data.start('书展',item('书展客流量100人次',1));
  data.action(t.id,'attach',item('路口临时开放',2));
  for(const [n,title,caption] of [[3,'书展客流量120人次','分享前核对'],[4,'书展客流量修订为150人次','选择对照报道']]){
    data.action(t.id,'attach',item(title,n));
    const r=reader(store);
    await r.click('show',t.id);
    await r.click('share','1');
    assert.ok(r.modal.innerHTML.includes(caption));
    assert.match(r.modal.innerHTML,/自选对照/);
    await r.click('pick-list','r1-1');
    await r.click('pick-later','r1-1-2');
    await r.click('pick-paired','r1-1-2');
    assert.match(r.modal.innerHTML,/本次自选对照[\s\S]*100人次[\s\S]*路口临时开放/);
    assert.doesNotMatch(r.modal.innerHTML,/120人次|150人次/);
  }
});
