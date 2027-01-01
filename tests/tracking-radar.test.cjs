const {test}=require('node:test');
const assert=require('node:assert/strict');
const radar=require('../desktop/ui/radar.js');
const row=(title,at=1100,url='https://news.example/a')=>({title,at,url,status:'direct',platform:'weibo'});

test('reader-checked paths are reversible, use live dates and never turn into unread articles',()=>{
  let archive;
  const save=x=>archive=JSON.stringify(x);
  let app=radar.create({},save);
  const part=(title,n)=>({platform:'manual',title,url:'https://example.org/path/'+n,
    publishedOn:'2025-07-0'+n,at:Date.UTC(2025,6,10,1,9-n)});
  let t=app.start('海湾观察',part('候鸟离开北方',1));
  app.action(t.id,'attach',part('首批记录传到观测站',2));
  app.action(t.id,'attach',part('南岸志愿者拍下新照片',3));
  const get=seq=>t.stories.find(r=>r.seq===seq);
  const pin=(n,previous)=>app.action(t.id,'reference',{seq:n,row:previous?{...get(previous),origin:'topic'}:null});
  assert.ok(pin(2,1)&&pin(3,2));
  app.action(t.id,'read');
  app=radar.create(JSON.parse(archive),save);
  t=app.list()[0];
  const saved=structuredClone(t);
  assert.deepEqual(radar.lineage(t,get(2)).chain.map(i=>i.seq),[1,2,3]);
  assert.equal(app.followUp(t,get(1)).row,get(3));
  assert.equal(app.followUp(t,get(3)),undefined);
  assert.equal(app.followUp(t,get(1),r=>r.seq===2),undefined);
  assert.equal(app.unread(t),0);
  assert.deepEqual(t,saved);
  app.action(t.id,'exclude','观测站');
  assert.equal(app.followUp(t,get(1)),undefined);
  app.action(t.id,'exclude','');
  app.action(t.id,'publication',{seq:2,publishedOn:'2025-06-30'});
  assert.equal(app.followUp(t,get(1)),undefined);
  assert.ok(pin(2,null));
  app.action(t.id,'publication',{seq:2,publishedOn:'2025-07-02'});
  assert.equal(app.followUp(t,get(1)),undefined);
  pin(2,1);
  app.action(t.id,'attach',part('东方滩涂另有一次观察',4));
  pin(4,1);
  assert.equal(app.followUp(t,get(1)),undefined);
  assert.deepEqual(radar.lineage(t,get(1)).branches.map(r=>r.seq),[2,4]);
  app.action(t.id,'ignore',4);
  assert.equal(app.followUp(t,get(1)).row,get(3));
  pin(2,null);
  app.action(t.id,'reference',{seq:2,row:{...get(1),origin:'search'}});
  assert.equal(app.followUp(t,get(1)),undefined);
});

test('publication suggestions require one labelled date outside links and a valid calendar day',()=>{
  const beforeMidnight=Date.parse('2024-12-31T15:59:59.999Z');
  for(const [text,expected] of [
    ['2023年国内生产总值\n发布时间：2024年1月17日 10:00','2024-01-17'],
    ['发布于 2024/2/29','2024-02-29'],['发布日期: 2024-12-27','2024-12-27'],
    ['发布时间：２０２４．１２．２７','2024-12-27'],
    ['2024年1月17日公布2023年统计结果',''],['发布日期 2024年',''],
    ['https://news.example/发布于2024-12-27',''],['https://news.example/20241227?id=7',''],
    ['example.org/发布日期:2024-12-27',''],['新款耳机发布日期 2024-01-17',''],
    ['发布日期 2024-01-17，更新于 2024年12月27日',''],
    ['发布时间 2024-01-17\n发布于 2024-12-27',''],['发布于 2024-01/17',''],
    ['发布时间 2024-01-17-03',''],['发布于 2024-01-170',''],['发布于 2025-01-01','']
  ])assert.equal(radar.publicationHint(text,beforeMidnight),expected,text);
  for(const day of ['1900-02-29','2024-02-30','2023-02-29','2024-04-31','2024-00-01','2024-12-00',
    '0000-01-01','2024-1-2','2024-12-27T00:00Z','2025-01-01',true,20241227])
    assert.equal(radar.publicationDate(day,beforeMidnight),'',String(day));
  assert.equal(radar.publicationDate('2000-02-29',beforeMidnight),'2000-02-29');
  assert.equal(radar.publicationDate('2025-01-01',beforeMidnight+1),'2025-01-01');
});

test('publication order governs follow-ups and numbers without moving a cursor, pin or collection time',()=>{
  let saved;
  const app=radar.create({},data=>saved=structuredClone(data));
  const first={platform:'manual',url:'https://news.example/a',title:'书展客流量100人次',
    at:Date.parse('2025-01-02T00:03:00+08:00'),publishedOn:'2024-12-31'};
  const later={...first,title:'书展客流量修订为120人次',url:'https://news.example/b',
    at:first.at-360000,publishedOn:'2025-01-01'};
  assert.throws(()=>app.start('书展',{...first,publishedOn:'2024-13-01'}),/发布日期/);
  assert.deepEqual(app.list(),[]);
  const t=app.start('书展',later);
  app.action(t.id,'attach',first);
  const [early,revision]=t.stories;
  assert.equal(app.followUp(t,revision),undefined);
  assert.equal(app.followUp(t,early).row,revision);
  assert.equal(app.inspect(t,early).facts.length,0);
  assert.equal(app.inspect(t,revision).facts[0].before,'100人次');
  assert.equal(app.action(t.id,'reference',{seq:early.seq,row:{...revision,origin:'topic'}}),false);
  assert.equal(app.action(t.id,'reference',{seq:revision.seq,row:{...early,origin:'topic'}}),true);
  const pinned=structuredClone(revision.reference);
  const setDate=publishedOn=>app.action(t.id,'publication',{seq:revision.seq,publishedOn});
  assert.throws(()=>setDate('2025-02-29'),/发布日期/);
  assert.equal(revision.publishedOn,later.publishedOn);
  setDate('2024-01-01');
  assert.equal(app.followUp(t,early),undefined);
  setDate('');
  const again=radar.create(saved),back=again.get(t.id);
  assert.equal(back.stories[1].publishedOn,undefined);
  assert.deepEqual(back.stories[1].reference,pinned);
  assert.deepEqual(back.stories.map(r=>[r.seq,r.at]),[[2,first.at],[1,later.at]]);
  assert.equal(back.read,1);
  assert.equal(again.unread(back),1);
  assert.match(again.followUp(back,back.stories[1]).reason,/先后待核实/);
  setDate(first.publishedOn);
  assert.match(app.followUp(t,revision).reason,/同日发布/);
  assert.equal(app.unread(t),1);
});

test('bad stored dates are dropped, and manual reprints keep separate, editable dates',()=>{
  const app=radar.create(),t=app.start('书展',row('书展登记100人'));
  assert.equal(app.action(t.id,'publication',{seq:1,publishedOn:'2024-12-27'}),false);
  app.action(t.id,'attach',{title:'书展登记100人',platform:'manual',url:'https://news.example/m',publishedOn:'2024-12-27'});
  assert.equal(t.stories[0].sources[0].publishedOn,'2024-12-27');
  assert.equal(app.action(t.id,'publication',{seq:1,source:0,publishedOn:'2024-12-26'}),true);
  assert.equal(t.stories[0].publishedOn,undefined);
  const manual=app.start('展会',{title:'展会延期',platform:'manual'});
  manual.stories[0].publishedOn='2024-02-31';
  const restored=radar.create({topics:app.list()});
  assert.equal(restored.get(t.id).stories[0].sources[0].publishedOn,'2024-12-26');
  assert.equal(restored.get(manual.id).stories[0].publishedOn,undefined);
});

test('a late correction of a known article is visible once, even after restart',()=>{
  let saved;
  const app=radar.create({},value=>{saved=JSON.parse(JSON.stringify(value));});
  const t=app.start('书展',row('书展主会场暂停开放',1000));
  const old=t.stories[0];
  app.ingest([row('书展分会场活动公布',3000,'https://news.example/b')],4000);
  app.action(t.id,'read');
  const correction=row('书展主会场更正为照常开放',2000);
  app.ingest([correction],4000);
  assert.equal(app.unread(t),1);
  assert.equal(t.stories[1].at,2000);
  assert.equal(app.lateCorrection(t,t.stories[1]),true);
  const again=radar.create(saved),copy=again.get(t.id);
  assert.equal(again.unread(copy),1);
  again.action(t.id,'read');
  again.ingest([correction],5000);
  assert.equal(again.unread(copy),0);
  const source=copy.stories.find(s=>s.seq===old.seq);
  assert.equal(again.followUp(copy,source).row.at,2000);
});

test('a late reprint, another outlet or an unconfirmed correction stays in history',()=>{
  for(const candidate of [
    row('书展主会场暂停开放',2000,'https://news.example/c'),
    row('书展主会场更正为照常开放',2000,'https://news.example/c'),
    row('书展主会场更正消息尚未证实',2000),
    row('书展主会场发布排队指南',2000)
  ]){
    const app=radar.create();
    const t=app.start('书展',row('书展主会场暂停开放',1000));
    app.ingest([row('书展分会场活动公布',3000,'https://news.example/b')],4000);
    app.action(t.id,'read');
    app.ingest([candidate],4000);
    assert.equal(app.unread(t),0);
  }
});

test('Baidu queries and Toutiao topics retain their destination but do not identify revisions',()=>{
  const baidu=radar.safeUrl('https://www.baidu.com/s?wd=NewsRadar&extra=track');
  assert.equal(baidu,'https://www.baidu.com/s?wd=NewsRadar');
  for(const url of [baidu,'https://www.toutiao.com/trending/123456/']){
    assert.equal(radar.isSearch(url),true);
    const app=radar.create();
    const t=app.start('书展',row('书展主会场暂停开放',1000,url));
    app.ingest([row('书展主会场更正为照常开放',2000,url)],4000);
    assert.equal(app.followUp(t,t.stories[1]),undefined);
  }
  assert.equal(radar.isSearch('https://baijiahao.baidu.com/s?id=1234'),false);
  assert.equal(radar.isSearch('https://www.toutiao.com/article/1234'),false);
});

test('reading cursor survives large refreshes and restarts, with no rank-only update',()=>{
  let store;
  const app=radar.create({},x=>{store=JSON.parse(JSON.stringify(x));});
  const t=app.start('书展');
  const rows=Array.from({length:80},(_,i)=>row('书展第'+(i+1)+'场',1010+i,'https://news.example/'+i));
  app.ingest(rows,1200);
  assert.equal(t.stories.length,24);
  app.action(t.id,'read');
  const second=radar.create(store);
  second.ingest(rows.map(r=>({...r,at:r.at+1000,rank:1})),2300);
  assert.equal(second.unread(second.get(t.id)),0);
  assert.equal(second.get(t.id).seq,80);
});

test('older reports supplement history without alerting or reversing a comparison',()=>{
  const app=radar.create();
  const t=app.start('接待游客',row('接待游客120万人次',5000));
  app.ingest([row('接待游客110万人次',2000,'https://other.example/b')],6000);
  assert.equal(app.unread(t),0);
  assert.equal(t.stories[0].at,5000);
  assert.equal(t.stories[1].late,true);
  const info=app.inspect(t,t.stories[0]);
  assert.equal(info.facts[0].before,'110万人次');
  assert.equal(info.facts[0].after,'120万人次');
  assert.equal(app.inspect(t,t.stories[1]).facts.length,0);
});

test('adding earlier reports explicitly cannot move the newest item or reading cursor',()=>{
  const app=radar.create(),t=app.start('校园巴士',row('校园巴士恢复',3000));
  app.start('校园巴士',row('校园巴士暂停',1000,'https://news.example/b'));
  app.action(t.id,'attach',row('校园巴士调整',2000,'https://news.example/c'));
  assert.deepEqual(t.stories.map(s=>s.at),[3000,2000,1000]);
  assert.equal(app.unread(t),0);
  assert.equal(t.read,1);
  const legacy=t.stories.map(s=>({...s,late:false})).reverse();
  const restarted=radar.create({topics:[{...t,stories:legacy}]});
  assert.equal(restarted.get(t.id).stories[0].at,3000);
  assert.equal(restarted.unread(restarted.get(t.id)),0);
});

test('a long unread run keeps the last read reference until the reader advances',()=>{
  const app=radar.create(),t=app.start('书展',row('书展报名100人',1000));
  app.ingest(Array.from({length:24},(_,i)=>row('书展报名'+(101+i)+'人',1100+i)));
  const next=radar.create({topics:[t]}),back=next.get(t.id);
  assert.equal(back.stories.length,24);
  assert.equal(next.unread(back),23);
  assert.equal(next.inspect(back,back.stories[0]).facts[0].before,'100人');
  next.action(t.id,'read');
  next.ingest([row('书展报名125人',1200)]);
  assert.equal(next.inspect(back,back.stories[0]).facts[0].before,'124人');
  assert.equal(back.stories.some(s=>s.at===1000),false);
});

const session=n=>row('书展第'+n+'场',1000+n,'https://news.example/session/'+n);
const bySeq=(topic,seq)=>topic.stories.find(r=>r.seq===seq);
const link=(app,t,seq,parent)=>app.action(t.id,'reference',{
  seq,row:parent?{...bySeq(t,parent),origin:'topic'}:null
});

test('the 25th report and later refreshes preserve every confirmed branch and the last read report',()=>{
  let archive;
  const save=data=>archive=JSON.stringify(data);
  const app=radar.create({},save),t=app.start('书展',session(1));
  for(let i=2;i<=5;i++)app.action(t.id,'attach',session(i));
  assert.ok(link(app,t,2,1)&&link(app,t,3,2)&&link(app,t,4,1));
  app.action(t.id,'read');
  app.ingest(Array.from({length:19},(_,i)=>session(i+6)));
  assert.equal(radar.atCapacity(t),false);
  assert.ok(app.action(t.id,'attach',session(25)));
  assert.equal(t.stories.length,24);
  assert.equal(bySeq(t,6),undefined);
  assert.equal(t.read,5);
  assert.equal(app.unread(t),19);
  app.action(t.id,'exclude','第2场');
  app.ingest(Array.from({length:25},(_,i)=>session(i+26)));
  assert.deepEqual(radar.lineage(t,bySeq(t,1)).chain.map(r=>r.seq),[1,4]);
  app.action(t.id,'exclude','');
  const restored=radar.create(JSON.parse(archive),save),back=restored.get(t.id);
  assert.equal(back.stories.length,24);
  assert.deepEqual(back.stories.slice(-5).map(s=>s.seq),[5,4,3,2,1]);
  assert.deepEqual(radar.lineage(back,bySeq(back,1)).branches.map(r=>r.seq),[4,2]);
  assert.deepEqual(radar.lineage(back,bySeq(back,3)).chain.map(r=>r.seq),[1,2,3]);
  assert.equal(restored.followUp(back,bySeq(back,2)).row,bySeq(back,3));
  assert.equal(restored.unread(back),19);
  assert.ok(link(restored,back,4,null));
  assert.equal(restored.followUp(back,bySeq(back,1)).row,bySeq(back,3));
  restored.ingest([session(51)]);
  assert.equal(bySeq(back,4),undefined);
  assert.equal(bySeq(back,5).seq,back.read);
});

test('a fully linked timeline rejects manual writes atomically and retries automatic additions after unlinking',()=>{
  let archive,writes=0;
  const save=data=>{archive=JSON.stringify(data);writes++;};
  const app=radar.create({},save),t=app.start('书展',session(1));
  const other=app.start('第25场');
  for(let i=2;i<=24;i++){
    app.action(t.id,'attach',session(i));
    assert.ok(link(app,t,i,i-1));
  }
  app.action(t.id,'read');
  assert.ok(radar.atCapacity(t));
  const before=structuredClone(t),stored=archive,n=writes;
  for(const fn of [()=>app.action(t.id,'attach',session(25)),()=>app.start('书展',session(25))]){
    assert.throws(fn,/24 条.*查看关联.*取消旧关联/);
  }
  app.ingest([session(26)]);
  assert.equal(writes,n);
  assert.equal(archive,stored);
  assert.deepEqual(t,before);
  app.ingest([session(25)]);
  assert.deepEqual(t,before);
  assert.equal(other.stories[0].title,session(25).title);
  assert.ok(app.action(t.id,'attach',{...session(24),platform:'zhihu'}));
  assert.deepEqual(t.stories[0].also,['zhihu']);
  assert.equal(t.seq,24);
  const next=radar.create(JSON.parse(archive),save),back=next.get(t.id);
  assert.ok(radar.atCapacity(back));
  assert.ok(link(next,back,2,null));
  assert.equal(radar.atCapacity(back),false);
  next.action(back.id,'mute');
  next.ingest([session(25)]);
  next.action(back.id,'mute');
  next.action(back.id,'exclude','第25场');
  next.ingest([session(25)]);
  assert.equal(back.seq,24);
  next.action(back.id,'exclude','');
  next.ingest([session(25)]);
  assert.equal(back.stories.length,24);
  assert.equal(bySeq(back,1),undefined);
  assert.equal(bySeq(back,25).title,session(25).title);
  assert.equal(next.unread(back),1);
  assert.equal(next.followUp(back,bySeq(back,2)).row,bySeq(back,24));
  assert.equal(bySeq(back,2).reference,undefined);
});

test('an older manual addition survives a full timeline and an older automatic result cannot displace it',()=>{
  const app=radar.create(),t=app.start('书展');
  app.ingest(Array.from({length:24},(_,i)=>session(i+1)));
  assert.ok(app.action(t.id,'reference',{seq:2,row:{...session(1),origin:'library'}}));
  assert.ok(app.action(t.id,'reference',{seq:3,row:{...session(1),origin:'search'}}));
  assert.ok(app.action(t.id,'attach',session(0)));
  assert.equal(bySeq(t,1),undefined);
  assert.equal(t.stories.at(-1).seq,25);
  assert.equal(t.stories.at(-1).late,true);
  assert.equal(t.stories.length,24);
  const before=structuredClone(t);
  app.ingest([{...session(26),at:900}]);
  assert.deepEqual(t,before);
  app.ingest([session(27),session(28)]);
  assert.equal(bySeq(t,2).reference.origin,'library');
  assert.equal(bySeq(t,3).reference.origin,'search');
  assert.equal(bySeq(t,4),undefined);
});

test('opposite service changes and genuine reversions survive deduplication',()=>{
  const line='校园巴士今日起恢复运营，首末班时间和线路维持原有安排';
  assert.equal(radar.repeated(row(line),row(line.replace('恢复','暂停'))),false);
  const app=radar.create(),t=app.start('书展',row('书展报名100人',1000));
  app.ingest([row('书展报名50人',2000)]);
  app.action(t.id,'read');
  app.ingest([row('书展报名100人',3000)]);
  app.ingest([row('书展报名50人',2000),row('书展报名100人',4000)]);
  assert.deepEqual(t.stories.map(s=>s.at),[3000,2000,1000]);
  assert.equal(app.inspect(t,t.stories[0]).facts[0].before,'50人');
  assert.equal(app.unread(t),1);
});

test('reprints merge without discarding numerical and modality changes',()=>{
  const app=radar.create(),prefix='交通运输部门发布客流监测简报，沿线各站';
  const original=prefix+'上半年客流量达到1.2万人次，服务保障平稳有序。';
  const t=app.start('客流量',row(original));
  app.ingest([{...row(original),platform:'zhihu'}]);
  assert.deepEqual(t.stories[0].also,['zhihu']);
  for(const [a,b] of [['1.2','1.3'],['万人次','亿人次'],['万人次','万人'],['上半年','下半年'],['达到','未达到']])
    assert.equal(radar.repeated(row(original),row(original.replace(a,b))),false);
  assert.equal(app.unread(t),0);
});

test('merged sources keep safe references and follow only their own article revisions',()=>{
  let saved;
  const save=s=>{saved=JSON.parse(JSON.stringify(s));};
  const app=radar.create({},save),t=app.start('校园巴士',row('校园巴士暂停',1000));
  const url='https://news.example/b?id=2',search='https://news.example/search?q=bus';
  const second=(title,at)=>({...row(title,at,url),platform:'zhihu'});
  app.ingest([{...second('校园巴士暂停',2000),url:url+'&token=hidden#private'},row('校园巴士暂停',2100,search)]);
  assert.deepEqual(t.stories[0].sources[0],{platform:'zhihu',url,title:'校园巴士暂停',at:2000});
  assert.doesNotMatch(JSON.stringify(saved),/hidden|private/);
  saved.topics[0].stories[0].sources[0].url+='&token=hidden#private';
  const next=radar.create(saved,save),back=next.get(t.id);
  assert.equal(back.stories[0].sources[0].url,url);
  next.ingest([second('校园巴士旧通报',1500),row('不同平台',2200,url),row('无关搜索',2300,search)]);
  assert.equal(back.stories.length,1);
  next.ingest([second('现已恢复运营',2500)]);
  assert.equal(back.stories[0].title,'现已恢复运营');
  assert.equal(next.unread(back),1);
  next.action(t.id,'end');
  assert.deepEqual(saved,{topics:[]});
});

test('legacy source names gain links on a later matching reprint',()=>{
  const app=radar.create({topics:[{id:'r1',query:'书展',stories:[{...row('书展开始'),seq:1,also:['zhihu']}]}]});
  const story=app.get('r1').stories[0];
  assert.equal(story.sources[0].url,'');
  app.ingest([{...row('书展开始'),platform:'zhihu'}]);
  assert.equal(story.sources.length,1);
  assert.equal(story.sources[0].url,story.url);
});

test('exclusions filter only automatic additions, including revisions and body matches',()=>{
  const app=radar.create(),t=app.start('书展，展览',row('书展直播',1000));
  app.action(t.id,'exclude','直播, 广告，VIP');
  const next=radar.create({topics:[t]}),back=next.findTopic('书展，展览');
  assert.equal(radar.matchedKeyword(back,row('今日展览')),'展览');
  assert.equal(radar.matchedKeyword(back,row('展览 vip 专场')),'');
  next.ingest([row('广告更新',1100),{...row('展览开幕',1200,'https://news.example/b'),detail:'直播预告'}]);
  assert.equal(back.stories.length,1);
  assert.equal(next.unread(back),0);
  assert.equal(next.action(t.id,'attach',row('展览直播回顾',1300)),true);
  next.action(t.id,'exclude','');
  next.ingest([row('展览直播结束',1400)]);
  assert.equal(next.unread(back),2);
});

test('muting, consent, evidence and corrections respect local choices',()=>{
  let saved;
  const app=radar.create({},s=>{saved=JSON.parse(JSON.stringify(s));});
  const t=app.start('展览，书展',row('书展报名100人'));
  const news=row('展览报名150人',1600);
  for(const status of ['cached','snapshot','delayed','missing','partial'])app.ingest([{...news,status}]);
  assert.equal(t.stories.length,1);
  app.action(t.id,'mute');app.ingest([news]);
  assert.equal(app.unread(t),0);
  app.action(t.id,'mute');app.ingest([news]);
  assert.equal(app.unread(t),1);
  app.action(t.id,'tag',{seq:2,tag:'preview'});
  const reloaded=radar.create(saved),back=reloaded.get(t.id);
  assert.equal(reloaded.inspect(back,back.stories[0]).label,'preview');
  app.action(t.id,'ignore',2);app.ingest([news]);
  assert.equal(app.unread(t),0);
  app.action(t.id,'end');
  assert.equal(saved.topics.length,0);
});

test('a suggested topic drops a single result or itinerary without splitting a name',()=>{
  assert.equal(radar.suggest('飞鹤二号从西昌升空，进入预定轨道'),'飞鹤二号');
  assert.equal(radar.suggest('青山队晋级女篮决赛'),'青山队');
  assert.equal(radar.suggest('从化区公布慢行计划'),'从化区');
  assert.equal(radar.suggest('【夏季巡演】团队从成都出发'),'夏季巡演');
});

test('shared snippets remove URL credentials and speculative wording is kept visible',()=>{
  const s=radar.pasted('【城市书展】网传主办方临时调整场馆，尚未证实 https://example.org/info?id=21&token=hidden#personal');
  assert.equal(radar.suggest(s.title),'城市书展');
  assert.equal(radar.classify(s.title).label,'uncertain');
  assert.equal(s.url,'https://example.org/info?id=21');
  assert.doesNotMatch(JSON.stringify(s),/hidden|personal/);
  assert.equal(radar.safeUrl('https://a:b@example.org/'),'');
  assert.equal(radar.safeUrl('javascript:alert(1)'),'');
  assert.equal(radar.isSearch('https://www.baidu.com/s?word=travel'),true);
  assert.notEqual(radar.classify('国家统计局公布了去年出行人数的实际统计结果').label,'preview');
});

test('uncertainty cues stay visible until a report actually rebuts the claim',()=>{
  const pending=radar.classify('体育馆已全面开放？校方消息仍待进一步确认');
  assert.equal(pending.label,'uncertain');
  assert.match(pending.check,/待进一步确认/);
  assert.equal(radar.classify('网传校车已经停运，学校尚未澄清').label,'uncertain');
  assert.equal(radar.classify('网传校车已经停运，学校辟谣').label,'correction');
  assert.notEqual(radar.classify('传统工艺展将于下月开幕').label,'uncertain');
  assert.equal(radar.repeated(row('北区体育馆已全面开放，所有场地恢复使用，校方消息待确认'),
    row('北区体育馆已全面开放，所有场地恢复使用，校方消息已确认')),false);
});

test('a preview does not need a calendar keyword when its wording signals a plan',()=>{
  const decision=radar.classify('《山海来信》定档暑期，首场放映安排在海边');
  assert.equal(decision.label,'preview');
});
