'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const pick=require('../android/src/main/assets/selection.js');
const core=require('../desktop/ui/radar.js');
const ns={};
const script=fs.readFileSync(require.resolve('../desktop/ui/library.js'),'utf8');
vm.runInNewContext(script,{window:ns,URL,TextEncoder,TextDecoder});
const env={...ns,NewsRadarTracker:core,
  NewsPrior:require('../android/src/main/assets/prior-evidence.js').create(require('../android/src/main/assets/context.js'),core),
  NewsBrief:require('../android/src/main/assets/brief.js')};
const example=require('../desktop/ui/public-chains.json')[0];
const at=Date.parse('2026-12-31T04:00:00Z');
const initial={...example.start,at:at-360000,platform:'manual',publishedOn:example.start.date,
  detail:example.start.detail+'\n原文发布日期：'+example.start.date};
const text='嫦娥六号返回器携月背样品着陆';
const bundle={rules:[],records:[],prefs:{sources:['zhihu']}};
const archive={...initial,title:initial.title,platform:'zhihu',id:'l1',firstSeen:initial.at,updatedAt:initial.at,rank:1,status:'direct',
  public:true,url:'https://www.zhihu.com/question/987650001',excerpt:initial.detail};

test('An external reading selection can recover a dated source without saving a new record',()=>{
  const app=core.create(),t=app.start('嫦娥六号',initial),saved={topics:app.list()};
  const before=structuredClone(saved);
  const output=pick.present(text,saved,bundle,at,env);
  assert.equal(output.matches.length,1);
  assert.equal(output.matches[0].title,initial.title);
  assert.equal(output.matches[0].excerpt,example.start.detail);
  assert.equal(output.matches[0].full,example.start.detail);
  assert.equal(env.NewsPrior.excerpt(initial),example.start.detail);
  assert.equal(core.readingDetail({...initial,publishedOn:'2024-05-09'}),initial.detail);
  assert.match(output.matches[0].stamp,/2024-05-03 发布/);
  assert.match(output.matches[0].basis,/嫦娥六号/);
  assert.equal(output.status,'进展线索');
  assert.deepEqual(saved,before);
  assert.equal(pick.present(text,saved,{...bundle,rules:[{keyword:'文昌',mode:'block'}]},at,env).matches.length,0);
  app.action(t.id,'mute');
  assert.equal(pick.present(text,saved,bundle,at,env).matches.length,0);
});

test('Publication metadata cannot replace an event date or an explicit change of plans',()=>{
  const extract=detail=>env.NewsBrief.extract([{detail}],'城市书展举办地点公布');
  assert.deepEqual(extract('发布时间：2025-09-01 10:30'),[]);
  const sentence='城市书展原定于9月开放，现因场地施工延期至10月。';
  assert.equal(extract('发布日期：2025年9月1日\n'+sentence)[0].text,sentence);
});

test('Public recall respects source choices, private subscriptions and word filters',()=>{
  const find=(records,prefs=bundle.prefs,rules=[])=>pick.present(text,{},{records,prefs,rules},at,env).matches.length;
  assert.equal(find([archive]),1);
  assert.equal(find([archive],{sources:[]}),0);
  assert.equal(find([archive],undefined,[{keyword:'文昌',mode:'block'}]),0);
  assert.equal(find([{...archive,public:false,saved:true}]),0);
  assert.equal(find([{...archive,platform:'rss',public:false,saved:true}],{sources:['rss']}),0);
  assert.equal(find([{...archive,updatedAt:at+1}]),0);
});

test('Do not infer chronology backwards or promote an unrelated article as background',()=>{
  const app=core.create();
  app.start('嫦娥六号',initial);
  const find=raw=>pick.present(raw,{topics:app.list()},bundle,at,env);
  assert.equal(find(text+'\n发布日期 2024-04-30').matches.length,0);
  assert.equal(find('月球车竞赛在新校区举行').matches.length,0);
  assert.equal(find('https://example.org/read/1').matches.length,0);
  assert.equal(find('网传嫦娥六号返回器携月背样品着陆，尚未证实').status,'待核实');
});

test('Only one strong candidate with a strictly earlier publication date is labeled as background',()=>{
  const early={title:'滨江新区跨河大桥开始施工',detail:'滨江新区跨河大桥正在进行施工准备。',
    platform:'manual',at:Date.parse('2025-05-03T04:00:00Z'),publishedOn:'2025-05-03',url:'https://example.org/news/1111111'};
  const title='滨江新区跨河大桥正式通车',later=title+'\n发布日期 2025-05-05';
  const find=(query,...rows)=>{
    const api=core.create();
    for(const row of rows)api.start('大桥',row);
    return pick.present(query,{topics:api.list()},bundle,Date.parse('2025-05-06T04:00:00Z'),env).matches;
  };
  const [dated]=find(later,early);
  assert.equal(dated.direct,true);
  assert.equal(dated.label,'前情线索');
  const [weak]=find(later,{...early,title:'滨江新区跨河大桥完成桥面铺装'});
  assert.equal(weak.eligible,false);
  assert.equal(weak.direct,false);
  assert.equal(weak.label,'相关材料');
  assert.equal(find(title+'\n发布日期 2025-05-03',early).length,0);
  assert.equal(find(title+'\n发布日期 2025-05-02',early).length,0);
  for(const [candidate] of [find(title,early),find(title+'\n发布日期 2025-02-30',early),
    find(later,{...early,publishedOn:''})]){
    assert.equal(candidate.eligible,true);
    assert.equal(candidate.direct,false);
    assert.equal(candidate.label,'相关材料');
    assert.equal(candidate.title,dated.title);
    assert.equal(candidate.full,dated.full);
  }
  const multiple=find(later,early,{...early,title:'滨江新区跨河大桥进入试运行',detail:'试运行期间限制大型车辆上桥。',
    url:'https://example.org/news/2222222',publishedOn:'2025-05-04',at:early.at+86400000});
  assert.equal(multiple.length,2);
  assert.ok(multiple.some(card=>card.eligible));
  assert.ok(multiple.every(card=>!card.direct&&card.label==='相关材料'));
});

const follow={title:text,at:at-120000,platform:'manual',publishedOn:example.relevant.date,
  url:example.relevant.url,detail:example.relevant.detail};
function filed(){
  const api=core.create(),t=api.start('月背采样',initial);
  api.action(t.id,'attach',follow);
  const pin=(seq,parent)=>api.action(t.id,'reference',{seq,row:{...t.stories.find(r=>r.seq===parent),origin:'topic'}});
  const find=(query,rules=[])=>pick.present(query,{topics:api.list()},{...bundle,rules},at,env);
  return {api,t,pin,find};
}
test('Reselecting a filed title works both ways after reading and reopening, without saving the selection',()=>{
  const {api,t,pin,find}=filed();
  assert.equal(find(initial.title).linked,undefined);
  assert.ok(pin(2,1));
  api.action(t.id,'read');
  assert.throws(()=>api.action(t.id,'sourceLink',{seq:1,previous:t.stories[1].url,url:'https://example.org/new'}),/解除相应关联/);
  const before=structuredClone(t);
  const older=find(initial.title),newer=find(follow.title);
  assert.equal(older.matches.length,1);
  assert.equal(older.matches[0].label,'关联后续');
  assert.equal(older.matches[0].title,follow.title);
  assert.equal(newer.matches[0].label,'关联前情');
  assert.equal(newer.matches[0].title,initial.title);
  assert.equal(newer.matches[0].full,example.start.detail);
  assert.equal(api.unread(t),0);
  assert.deepEqual(t,before);
  assert.ok(api.action(t.id,'reference',{seq:2,row:null}));
  assert.equal(find(initial.title).linked,undefined);
});
test('An opted-out, ambiguous, partial or contradictory title cannot expose the association',()=>{
  const {api,t,pin,find}=filed();
  assert.ok(pin(2,1));
  assert.equal(find(initial.title.slice(0,-1)).linked,undefined);
  assert.equal(find(initial.title+'\n'+follow.url).linked,undefined);
  assert.equal(find(initial.title+'\n发布日期 2024-06-25').linked,undefined);
  assert.equal(find(initial.title,[{keyword:'返回器',mode:'block'}]).linked,undefined);
  api.start('另一主题',{...initial,url:'https://example.org/another'});
  assert.equal(find(initial.title).linked,undefined);
  assert.ok(find(initial.title+'\n'+initial.url).linked);
  api.action(t.id,'mute');
  assert.equal(find(initial.title+'\n'+initial.url).linked,undefined);
});
test('Confirmed parallel follow-ups remain separate and date edits invalidate reversed relationships',()=>{
  const {api,t,pin,find}=filed();
  const extra={...follow,title:'嫦娥六号月球样品正式移交',publishedOn:'2024-06-28',url:'https://example.org/another'};
  api.action(t.id,'attach',extra);
  assert.ok(pin(2,1)&&pin(3,1));
  assert.deepEqual(find(initial.title).matches.map(r=>r.label),['关联分支','关联分支']);
  api.action(t.id,'publication',{seq:1,publishedOn:'2024-07-02'});
  assert.equal(find(initial.title).linked,undefined);
});

test('A publisher article key survives while tracking parameters are removed',()=>{
  const source='https://app.xinhuanet.com/news/article.html?articleId=bdc60b640eac0a93bea936d5c7e59af4';
  assert.equal(core.safeUrl(source+'&campaign=1'),source);
  assert.ok(core.articleLink(source));
  assert.equal(core.articleLink(source+'&articleId=missing'),false);
  assert.equal(core.articleLink(source.replace('app.xinhuanet.com','example.org')),false);
});

test('Publisher-specific article directories remain distinct from section and search pages',()=>{
  for(const url of [
    'https://app.www.gov.cn/govdata/gov/202109/15/475868/article.html',
    'https://lyt.ln.gov.cn/lyt/index/snzx/2023051910034418129/index.shtml',
    'https://www.forestry.gov.cn/search/25818'
  ]){
    assert.ok(core.articleLink(url));
    assert.equal(core.isSearch(url),false);
    assert.equal(core.articleLink(url+'?q=other'),false);
    assert.equal(core.articleLink(url.replace(/https:\/\/[^/]+/,'https://example.org')),false);
  }
  for(const url of ['https://www.forestry.gov.cn/search/','https://www.forestry.gov.cn/search/earth',
    'https://lyt.ln.gov.cn/lyt/index/snzx/index.shtml','https://app.www.gov.cn/govdata/gov/article.html'])
    assert.equal(core.articleLink(url),false);
});

test('An optional lookup projects only a visible phrase and leaves unrelated or hidden links out',()=>{
  const ctx={...env,NewsContext:require('../android/src/main/assets/context.js')};
  assert.equal(pick.topicWord('城市图书馆宣布开放夜间自习室',ctx),'城市图书馆');
  for(const bad of ['https://example.org/1','a@b.example','热线 12345678','20','地址\n附注'])
    assert.equal(pick.validQuery(bad),false);
  const lib=env.newsLibrary({version:1,rules:[{keyword:'记者会',mode:'block'}],items:[]});
  const rows=['本次选择','记者会','实地探访','其他来源'].map((title,i)=>({title,
    url:'https://www.zhihu.com/question/'+(38972010+i)}));
  rows[3].url='https://example.org/article/19';
  const results=pick.visibleReports(rows,'zhihu',lib,core,'本次选择');
  assert.deepEqual(results.map(r=>r.index),[2]);
  assert.equal(results[0].title,'实地探访');
});
