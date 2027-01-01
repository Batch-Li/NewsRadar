'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const core=require('../desktop/ui/radar.js');
const base=require('../android/src/main/assets/context.js');
const prior=require('../android/src/main/assets/prior-evidence.js').create(base,core);
const digest=require('../android/src/main/assets/continuation.js');
const report=(title,seq,url='https://example.org/read/'+seq)=>({
  title,platform:'manual',at:Date.parse('2024-05-15T04:10:00Z')+seq*60000,url
});
const collect=(api,hidden)=>digest.build(core,api,api.list(),hidden);

test('Earlier unread material needs a single strong match and keeps its unread state',()=>{
  const api=core.create(),t=api.start('金湾跨江大桥');
  api.action(t.id,'attach',{...report('金湾跨江大桥开始施工',1),publishedOn:'2024-03-01'});
  api.action(t.id,'attach',{...report('金湾跨江大桥正式通车',2),publishedOn:'2024-05-01'});
  const row=collect(api).find(r=>r.item.seq===2);
  const before=structuredClone(t);
  const result=digest.recap(core,row,prior);
  assert.equal(result?.source.seq,1);
  assert.equal(result.caption,'较早发布');
  assert.deepEqual(t,before);
  assert.equal(api.unread(t),2);
  assert.equal(digest.recap(core,row,prior,r=>r.seq===1),null);
  api.action(t.id,'publication',{seq:1,publishedOn:'2024-05-01'});
  assert.equal(digest.recap(core,row,prior),null);
});

test('Unseen articles with a common folder name do not constitute prior evidence',()=>{
  const api=core.create(),t=api.start('玉泉中学');
  api.action(t.id,'attach',report('玉泉中学组织春季田径会',1));
  api.action(t.id,'attach',report('玉泉中学图书馆施工',2));
  assert.equal(digest.recap(core,collect(api).find(r=>r.item.seq===2),prior),null);
  const other=api.start('滨江大桥');
  api.action(other.id,'attach',{...report('滨江大桥开始施工',1),publishedOn:'2024-03-01'});
  api.action(other.id,'attach',{...report('滨江大桥正式通车',2),publishedOn:'2024-05-01'});
  assert.equal(digest.recap(core,collect(api).find(r=>r.topic===other&&r.item.seq===2),prior),null);
});

test('The full name in a source lead can connect a short headline with an earlier event',()=>{
  const api=core.create(),t=api.start('书展',report('南滨青年书展',1));
  api.action(t.id,'attach',{...report('夜间阅读延长至九点',2),
    detail:'南滨青年书展本周五起增加三场晚间活动，读者可以在入口登记。'});
  api.action(t.id,'attach',{...report('小小作家面对面',3),
    detail:'北港青年书展邀请三名获奖作家到场讲解参赛作品。'});
  const before=structuredClone(t), rows=collect(api);
  assert.match(rows.find(r=>r.item.seq===2).basis,/南滨青年书展/);
  assert.equal(rows.find(r=>r.item.seq===2).status,'preview');
  assert.doesNotMatch(rows.find(r=>r.item.seq===3).basis,/提及已读/);
  assert.equal(digest.select(rows)[0].item.seq,2);
  assert.deepEqual(t,before);
});

test('A lead follows a reader choice, opens a source and leaves every cursor intact',()=>{
  const api=core.create(), t=api.start('青松线',report('青松线磁悬浮列车完成铺轨',1));
  api.action(t.id,'attach',report('青松线磁悬浮列车开始试运行',2));
  api.action(t.id,'attach',report('青松线车站举行启用仪式',3));
  api.action(t.id,'focus','磁悬浮');
  const before=structuredClone(api.list());
  const list=collect(api),picks=digest.select(list);
  assert.equal(list.length,2);
  assert.equal(picks[0].item.seq,2);
  assert.match(picks[0].basis,/磁悬浮/);
  assert.equal(api.pending(t).length,2);
  digest.recap(core,picks[0],prior);
  assert.deepEqual(api.list(),before);
  api.action(t.id,'mute');
  assert.deepEqual(collect(api),[]);
  api.action(t.id,'mute');
  api.action(t.id,'exclude','磁悬浮');
  assert.deepEqual(collect(api).map(r=>r.item.seq),[3]);
  api.action(t.id,'read');
  assert.deepEqual(collect(api),[]);
});

test('Matching a topic never suffices for a recap, and search URLs never count as revisions',()=>{
  const url='https://www.baidu.com/s?wd=aa';
  const api=core.create(), t=api.start('明湖',report('明湖一中校运会开幕',1,url));
  api.action(t.id,'attach',report('明湖二中校舍项目开工',2,url));
  const [row]=collect(api);
  assert.doesNotMatch(row.basis,/原文有更新/);
  assert.equal(digest.recap(core,row,prior),null);
  api.action(t.id,'review',{seq:2,sameAs:1});
  assert.deepEqual(collect(api),[]);
});

test('A permanent article revision can show the last read version only while it is visible',()=>{
  const url='https://example.org/read/17';
  const api=core.create(), t=api.start('江岸',report('江岸公园宣布周六开放',1,url));
  api.action(t.id,'attach',report('江岸公园宣布开放日期延期',2,url));
  const [row]=collect(api);
  assert.equal(digest.recap(core,row,prior).source.seq,1);
  const hidden=r=>r.seq===1;
  assert.equal(digest.recap(core,row,prior,hidden),null);
  assert.doesNotMatch(collect(api,hidden)[0].basis,/原文有更新/);
  assert.equal(collect(api,r=>r.seq===2).length,0);
});

test('Two dates in a specific personal folder retain a reviewable source, without treating it as confirmed',()=>{
  const api=core.create(), t=api.start('嫦娥六号',{...report('嫦娥六号从文昌升空，启程前往月球背面采样',1),publishedOn:'2024-05-03'});
  api.action(t.id,'attach',{...report('嫦娥六号返回器携月背样品着陆',2,''),publishedOn:'2024-06-25'});
  const [row]=collect(api);
  const past=digest.recap(core,row,prior);
  assert.equal(past.source.seq,1);
  assert.equal(past.caption,'该主题已读');
  assert.equal(row.item.reference,undefined);
  api.action(t.id,'exclude','文昌');
  assert.equal(digest.recap(core,row,prior),null);
  api.action(t.id,'exclude','');
  api.action(t.id,'rename','嫦娥');
  assert.equal(digest.recap(core,row,prior),null);
});

test('Pinned dates follow corrections. An undated search result remains a reference',()=>{
  const api=core.create(),t=api.start('书展',{...report('书展场地公布',1),publishedOn:'2024-01-01'});
  api.action(t.id,'attach',{...report('书展临时改至新址',2),publishedOn:'2024-01-05'});
  const [row]=collect(api);
  api.action(t.id,'reference',{seq:2,row:{...t.stories[1],origin:'topic'}});
  assert.equal(digest.recap(core,row,prior).caption,'前情');
  api.action(t.id,'publication',{seq:1,publishedOn:'2024-01-06'});
  assert.equal(digest.recap(core,row,prior).caption,'参考');
  api.action(t.id,'reference',{seq:2,row:null});
  api.action(t.id,'reference',{seq:2,row:{...report('书展主办方公布交通方案',3),at:0,origin:'search'}});
  assert.equal(digest.recap(core,row,prior).caption,'参考');
  assert.equal(digest.recap(core,row,prior,r=>r.origin==='search'),null);
});

test('The same headline across topics occupies one slot and the full list remains reachable',()=>{
  const api=core.create();
  for(let i=0;i<9;i++){
    const t=api.start('科技展'+i,report('展会早期安排'+i,1));
    api.action(t.id,'focus','新区');
    api.action(t.id,'attach',report('新区科技展分会场公布日程'+Math.max(1,i),i+2));
  }
  const rows=collect(api),chosen=digest.select(rows);
  assert.equal(rows.length,9);
  assert.equal(chosen.length,5);
  assert.equal(new Set(chosen.map(c=>c.item.title)).size,5);
  assert.equal(digest.select(rows,9).length,5);
  const last=rows.slice(-2);
  assert.equal(digest.select(last).length,1);
  assert.equal(digest.select(rows,0).length,0);
});
