// Android frontend regression checks. The only inputs are local assets and synthetic fixtures.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const root=path.resolve(__dirname,'..');
const dirs = ['android/src/main/assets', 'desktop/ui'].map(dir=>path.join(root,dir));
const stamp = '2026-06-01T09:30:00+08:00';
const title = '澄明湖天文台首次开放公众观测';
const excerpt = '参观者可以通过主望远镜观测土星的光环。';
const custom = '合成订阅标题';
const privateDetail = '仅限本地的订阅摘录标记甲乙丙。';
const lead = '青松线磁悬浮列车获批建设';
const libraryTime = Date.parse(stamp)-3600000;
const libraryRow = {id:'l1',platform:'zhihu',public:true,title:'青松线磁悬浮列车完成线路铺设',
  url:'https://www.zhihu.com/question/999100003',firstSeen:libraryTime,updatedAt:libraryTime,status:'direct'};
const privateRow = {...libraryRow,id:'l2',platform:'rss',public:false,saved:true,url:'https://feed.invalid/hidden',
  title:'青松线磁悬浮列车首次公开展览'};
const shareTitle = '青松线【磁悬浮】列车进入试验阶段';
const shareDetail = '合成分享原文标记丁戊己，不得自动检索。';
const shared = [shareTitle,shareDetail,'https://share.invalid/article?tracking=synthetic'].join('\n');
const charts = {updated:stamp,boards:[{platform:'zhihu',time:stamp,size:1,snapshot:false,
  entries:[{rank:1,title,url:'https://www.zhihu.com/question/999100001',detail:excerpt}]}]};
const feed = '<rss><channel><title>合成订阅</title><item><title>'+custom+
  '</title><description>'+privateDetail+'</description><link>https://feed.invalid/local</link></item></channel></rss>';
const online = ['searchNews','openSearch','model','translate','autoTranslate','startAnalysis','deliver','share','open'];
const readTopic = p=>p.evaluate(()=>JSON.parse(localStorage.getItem('newsradar.tracking.v1'))?.topics[0] || null);
const calls = (p,actions=online)=>p.evaluate(actions=>window.fixtureCalls.filter(r=>actions.includes(r.action)),actions);
const tap = (p,selector)=>p.locator(selector).tap();
const radar = (p,a)=>tap(p,'[data-radar="'+a+'"]');
const plan = p=>tap(p,'.dailyHero [data-act="generate"]');
const scope = (p,v)=>tap(p,'[data-reader="scope"][data-value="'+v+'"]');
const toggle = '[name="oneOffDetails"]';

async function scenario(browser,{key=false,incoming=false,includeDetails=false,tracked=false,prior=false}={},run) {
  const context=await browser.newContext({viewport:{width:412,height:915},isMobile:true,hasTouch:true,
    timezoneId:'Asia/Shanghai',locale:'zh-CN',serviceWorkers:'block'});
  const errors=[];
  try {
    const p=await context.newPage();
    p.setDefaultTimeout(3500);
    p.on('pageerror',err=>errors.push(err.message));
    await p.clock.setFixedTime(new Date(stamp));
    await context.route('**/*',route=>{
      const url=new URL(route.request().url());
      const name=url.pathname.slice('/assets/'.length);
      if(url.href==='https://mobile.invalid/assets/public-chains.json'){
        return route.fulfill({path:path.join(root,'desktop/ui/public-chains.json')});
      }
      if(url.origin==='https://mobile.invalid' && url.pathname.startsWith('/assets/') &&
          /^(?:brands\/)?[\w.-]+\.(?:js|css|svg|png|html)$/.test(name)){
        const file=dirs.map(dir=>path.join(dir,name)).find(file=>fs.existsSync(file));
        if(file)return route.fulfill({path:file});
      }
      errors.push('Unexpected resource '+url.origin+url.pathname);
      return route.abort();
    });
    await p.addInitScript(cfg=>{
      const {charts,feed,shared,stamp,incoming,key,includeDetails,tracked}=cfg;
      const prefs={sources:['zhihu','rss'],take:10,limit:6,autoTranslate:'off',
        rss:'https://feed.invalid/index.xml',includeDetails,model:'synthetic-only'};
      const state={prefs,history:[],stored:{key},connected:false,version:'fixture'};
      let offer=incoming,markdown='';
      if((tracked||cfg.prior)&&!localStorage.getItem('newsradar.tracking.v1'))localStorage.setItem('newsradar.tracking.v1',JSON.stringify({topics:[
        {id:'r1',query:'青松线',read:1,stories:[{seq:1,title:cfg.prior?cfg.lead:cfg.shareTitle,detail:cfg.prior?'':cfg.shareDetail,
          url:cfg.prior?'https://share.invalid/earlier':'',at:Date.parse(stamp)-86400000}]}
      ]}));
      window.fixtureCalls=[];
      window.fixtureShare=()=>{offer=true;return window.onSharedNews();};
      window.Reader={request(id,action,body){
        const args=JSON.parse(body);
        window.fixtureCalls.push({action,args});
        const reply=value=>queueMicrotask(()=>window.readerReply(id,{value}));
        switch(action){
          case 'state':return reply(state);
          case 'readerLoad':return reply(cfg.prior==='multiple'?{version:1,items:[cfg.libraryRow,cfg.privateRow]}:{});
          case 'readerSave':return reply(true);
          case 'takeSharedNews':{
            const next=offer?{text:shared,remaining:0}:null;
            offer=false;return reply(next);
          }
          case 'checkUpdate':return reply({available:false});
          case 'charts':return reply(charts);
          case 'feed':return reply(feed);
          case 'searchNews':{
            const answer={status:'ok',query:args.keyword,items:[{title:'合成检索结果',
              url:'https://www.zhihu.com/question/999100002'}]};
            window.releaseSearch=()=>reply(answer);
            return;
          }
          case 'saveBrief':{
            markdown=args.markdown;
            const id=Date.parse(stamp)+'-ai';
            state.history=[{id,kind:'ai',time:stamp}];
            return reply({id,history:state.history});
          }
          case 'read':return reply(markdown);
          case 'history':return reply(state.history);
          case 'startAnalysis':return reply({id:1,state:'done',label:'模拟完成'});
          default:throw Error('Unexpected bridge method '+action);
        }
      }};
    },{charts,feed,stamp,shared,incoming,key,includeDetails,tracked,prior,lead,shareTitle,shareDetail,libraryRow,privateRow});
    await p.goto('https://mobile.invalid/assets/index.html');
    await p.locator(incoming?'#nr-body':'.eventMain').first().waitFor();
    await run(p);
    assert.deepEqual(errors,[]);
  } finally {await context.close();}
}

async function oneSearch(p) {
  await p.locator('.past-empty').waitFor();
  assert.equal(await p.locator('.past-search').getAttribute('open'),'');
  await tap(p,'[data-past-site="zhihu"]');
  assert.match(await p.locator('[data-past-ask]').innerText(),/知乎/);
  await p.fill('#past-query','https://share.invalid/article');
  await tap(p,'[data-past-ask]');
  assert.match(await p.locator('.past-hits').innerText(),/检索词/);
  await p.fill('#past-query','青松线');
  assert.deepEqual(await calls(p),[]);
  await tap(p,'[data-past-ask]');
  assert.ok(await p.locator('[data-past-ask]').isDisabled());
  assert.ok(await p.locator('#past-query').isDisabled());
  assert.ok(await p.locator('[data-past-site="weibo"]').isDisabled());
  await p.evaluate(()=>window.releaseSearch());
  await p.locator('.past-hits .past-note').waitFor();
  assert.match(await p.locator('.past-hits').innerText(),/合成检索结果/);
  assert.equal(await p.locator('.past-compare .past-note').count(),0);
  await tap(p,'#modal .detailnav [data-act="close"]');
  assert.deepEqual(await calls(p),[{action:'searchNews',args:{site:'zhihu',keyword:'青松线'}}]);
}
async function incoming(p) {
  assert.equal(await p.locator('#nr-body').inputValue(),shared);
  await radar(p,'review');
  await p.fill('#nr-query','青松线');
  await p.fill('#nr-focus','试验阶段');
  for(const close of ['button','back']){
    await radar(p,'check-prior');
    assert.match(await p.locator('.past-panel').innerText(),/待收录/);
    assert.equal(await p.locator('.past-search').getAttribute('open'),null);
    assert.equal(await p.locator('#past-query').inputValue(),'青松线');
    assert.equal(await p.locator('#past-query').isVisible(),false);
    if(close==='back')assert.equal(await p.evaluate(()=>window.mobileBack()),true);
    else await tap(p,'.past-panel [data-act="close"]');
    assert.equal(await p.locator('#nr-query').inputValue(),'青松线');
    assert.equal(await p.locator('#nr-focus').inputValue(),'试验阶段');
    assert.ok((await p.locator('.nr-clipping').innerText()).includes(shareDetail));
  }
  assert.deepEqual(await calls(p),[]);
  assert.equal(await readTopic(p),null);
  await p.fill('#nr-focus','');
  await radar(p,'save');
  await p.locator('.nr-story').waitFor();
  const topic=await readTopic(p);
  assert.equal(topic.stories.length,1);
  assert.equal(topic.stories[0].detail,shareDetail);
  assert.equal(topic.stories[0].url,'https://share.invalid/article');
  assert.equal(await p.locator('[data-radar="incoming"]').count(),0);
  await radar(p,'backstory');
  assert.equal(await p.locator('#past-query').inputValue(),'青松线');
  await oneSearch(p);
  assert.deepEqual(await readTopic(p),topic);
  return topic;
}

async function focus(p){
  await radar(p,'home');
  await radar(p,'show');
  const older='青松线磁悬浮列车公布调试进度';
  const newer='青松线北站完成主体施工';
  for(const [offset,story] of [[1,older],[2,newer]]){
    await p.clock.setFixedTime(new Date(Date.parse(stamp)+offset*60000));
    await radar(p,'paste');
    await p.fill('#nr-body',story);
    await radar(p,'review');
    await radar(p,'save');
    await p.locator('.nr-story h3').filter({hasText:story}).waitFor();
  }
  const list=()=>p.locator('.nr-story h3').allTextContents();
  await tap(p,'[data-radar="filter"][data-value="unread"]');
  assert.deepEqual(await list(),[newer,older]);
  const before=await readTopic(p);
  assert.equal(before.read,1);
  await radar(p,'manage');
  await tap(p,'[data-radar="clue"][data-value="磁悬浮"]');
  assert.equal(await p.locator('#nr-focus').inputValue(),'磁悬浮');
  await radar(p,'rename');
  assert.deepEqual(await list(),[older,newer]);
  const after=await readTopic(p);
  assert.equal(after.focus,'磁悬浮');
  assert.deepEqual(after,{...before,focus:'磁悬浮'});
  await radar(p,'home');
  await radar(p,'continuation');
  assert.match(await p.locator('.nr-return-intro').innerText(),/2 条待阅/);
  const first=p.locator('.nr-return').first();
  assert.match(await first.innerText(),/优先词「磁悬浮」/);
  assert.match(await first.innerText(),new RegExp(older));
  await first.locator('[data-radar="continue-past"]').tap();
  await p.locator('.past-panel').waitFor();
  await tap(p,'#modal .detailnav [data-act="close"]');
  await first.locator('[data-radar="continue-story"]').tap();
  assert.equal(await p.locator('.nr-story:focus h3').innerText(),older);
  assert.deepEqual(await readTopic(p),after);
  await tap(p,'[data-radar="filter"][data-value="all"]');
  assert.deepEqual(await list(),[newer,older,shareTitle]);
  assert.deepEqual(await calls(p),[]);
  return {readCursor:after.read,unread:after.seq-after.read,storedTimesUnchanged:true};
}

async function local(p){
  await plan(p);
  assert.equal(await p.locator('[data-act="local"], [data-act="deliver"], '+toggle).count(),0);
  assert.match(await p.locator('[data-reader="brief"]').innerText(),/1 条公开材料/);
  const before=await calls(p,['charts','feed','checkUpdate']);
  await tap(p,'[data-reader="brief"]');
  await p.locator('.digest article [data-radar="digest"]').waitFor();
  const stored=await calls(p,['saveBrief']);
  assert.equal(stored.length,1);
  const markdown=stored[0].args.markdown;
  assert.ok(markdown.startsWith('# 本机简报\n'));
  for(const value of [title,excerpt,charts.boards[0].entries[0].url])assert.ok(markdown.includes(value));
  for(const value of [custom,privateDetail,'feed.invalid',shareTitle,shareDetail])assert.ok(!markdown.includes(value));
  assert.ok((await p.locator('.digest article').innerText()).includes(excerpt));
  assert.deepEqual(await calls(p),[]);
  assert.deepEqual(await calls(p,['charts','feed','checkUpdate']),before);
  return {saved:stored.length,onlineCalls:0,privateExcerpts:0};
}

async function manual(p,defaultOn,withDetails,publicOnly){
  await plan(p);
  assert.match(await p.locator('#modal').innerText(),/自定义订阅 1 条/);
  assert.equal(await p.locator(toggle).isChecked(),defaultOn);
  if(defaultOn!==withDetails)await tap(p,toggle);
  if(publicOnly)await scope(p,'public');
  assert.equal(await p.locator(toggle).isChecked(),withDetails);
  assert.deepEqual(await calls(p),[]);
  await tap(p,'[data-act="local"]');
  await p.waitForFunction(()=>window.fixtureCalls.some(r=>r.action==='startAnalysis'));
  const jobs=await calls(p);
  assert.deepEqual(jobs.map(j=>j.action),['startAnalysis']);
  const {items,deliver}=jobs[0].args;
  assert.equal(deliver,false);
  assert.equal(items.length,publicOnly?1:2);
  assert.equal(items.find(i=>i.title===title).detail,withDetails?excerpt:'');
  if(!publicOnly)assert.equal(items.find(i=>i.title===custom).detail,'');
  for(const value of [privateDetail,shareTitle,shareDetail,'share.invalid','index.xml'])
    assert.ok(!JSON.stringify(jobs).includes(value));
  if(publicOnly)assert.ok(!JSON.stringify(jobs).includes('feed.invalid'));
  return {defaultOn,withDetails,publicOnly,items:items.length,publicDetails:items.filter(i=>i.detail).length};
}

async function selectLead(p){
  const option=p.locator('[data-past-select]').filter({hasText:lead});
  if(await option.count())await option.tap();
  assert.equal(await p.locator('.past-compare .past-note h3').innerText(),lead);
}
async function knownPrior(p){
  await p.evaluate(()=>window.fixtureShare());
  assert.equal(await p.locator('#nr-target').inputValue(),'r1');
  await radar(p,'review');
  await radar(p,'check-prior');
  await selectLead(p);
  assert.equal(await p.locator('.past-search').getAttribute('open'),null);
  assert.equal(await p.getByRole('button',{name:/保留为前情|保留作参考/}).count(),0);
  await tap(p,'#modal .detailnav [data-act="close"]');
  await radar(p,'save');
  await p.locator('.nr-story').first().waitFor();
  const topic=await readTopic(p);
  assert.equal(topic.id,'r1');
  assert.deepEqual(topic.stories.map(i=>i.title),[shareTitle,lead]);
  assert.equal(topic.read,1);
  assert.deepEqual(await calls(p),[]);
  return topic;
}

async function association(p,mode){
  const replace=mode==='replacement',library=mode==='library',search=replace||mode==='search';
  const topic=await knownPrior(p),owner=topic.stories[0],other=topic.stories[1];
  const open=seq=>tap(p,'[data-radar="backstory"][data-value="'+seq+'"]');
  const close=()=>tap(p,'#modal .detailnav [data-act="close"]');
  const action=name=>p.locator('.past-panel').getByRole('button',{name});
  const restore=async()=>{
    await p.reload();
    await p.locator('.eventMain').first().waitFor();
    await radar(p,'home');
    await radar(p,'show');
    assert.equal(await p.locator('.nr-story.nr-unread').count(),1);
  };
  await open(owner.seq);
  if(library){
    const picks=p.locator('.past-picker [data-past-select]');
    assert.equal(await picks.count(),2);
    assert.equal(await picks.filter({hasText:privateRow.title}).count(),0);
    await picks.filter({hasText:libraryRow.title}).tap();
    assert.equal(await p.locator('.past-compare .past-note h3').innerText(),libraryRow.title);
  }else if(!search||replace)await selectLead(p);
  if(replace)await action(/保留为前情/).tap();
  if(search){
    await tap(p,'.past-search summary');
    await tap(p,'[data-past-site="zhihu"]');
    await tap(p,'[data-past-ask]');
    await p.evaluate(()=>window.releaseSearch());
    await p.locator('.past-hits .past-note').waitFor();
    if(replace){
      assert.equal(await action(/保留作参考/).count(),0);
      await action(/取消关联/).tap();
      assert.equal(await p.locator('.past-hits .past-note').count(),1);
      assert.equal(await action(/保留作参考/).count(),1,'A displayed search result must be reusable after unlink');
    }
  }
  assert.deepEqual(await readTopic(p),topic);
  await action(search?/保留作参考/:/保留为前情/).tap();
  const linked=await readTopic(p);
  const ref=linked.stories[0].reference;
  assert.ok(ref);
  const target=library?libraryRow:other;
  assert.equal(ref.origin,search?'search':mode);
  assert.equal(ref.title,search?'合成检索结果':target.title);
  assert.equal(ref.url,search?'https://www.zhihu.com/question/999100002':target.url);
  assert.equal(ref.at,search?0:target.at||target.updatedAt);
  assert.deepEqual(linked,{...topic,stories:[{...owner,reference:ref},other]});
  assert.deepEqual(await calls(p),search?[{action:'searchNews',args:{site:'zhihu',keyword:'青松线'}}]:[]);
  await restore();
  await open(other.seq);
  assert.equal(await action(/取消关联/).count(),0);
  await close();
  await open(owner.seq);
  const retained=await p.locator('.past-compare').innerText();
  assert.ok(retained.includes(ref.title));
  assert.match(retained,search?/已保留的参考/:/已保留的前情/);
  if(search)assert.match(retained,/未标注日期/);
  await action(/取消关联/).tap();
  assert.deepEqual(await readTopic(p),topic);
  assert.deepEqual(await calls(p),[]);
  await restore();
  await open(owner.seq);
  assert.equal(await action(/取消关联/).count(),0);
  assert.deepEqual(await calls(p),[]);
  return {origin:ref.origin,reopened:true,removed:true,readCursor:topic.read};
}

async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||undefined,args:[
    '--disable-background-networking','--disable-sync','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND']});
  let failed=0,ran=0;
  async function test(name,options,fn){
    if(process.argv[2]&&!name.includes(process.argv[2]))return;
    try{
      ran++;
      let result;
      await scenario(browser,options,async p=>{result=await fn(p);});
      console.log('PASS',name,JSON.stringify(result));
    }catch(err){failed++;console.error('FAIL',name,err.stack);}
  }
  try{
    await test('incoming → local review → save → one search',{incoming:true},async p=>{
      const topic=await incoming(p);return {saved:topic.stories.length,searches:1};
    });
    await test('unsaved draft → optional keyword lookup → original form',{incoming:true},async p=>{
      await radar(p,'review');
      await p.fill('#nr-query','临时主题');
      await p.fill('#nr-focus','试验阶段');
      await p.fill('#nr-published','2024-05-08');
      await radar(p,'check-prior');
      await tap(p,'.past-search summary');
      assert.equal(await p.inputValue('#past-query'),'临时主题');
      await p.press('#past-query','Enter');
      assert.deepEqual(await calls(p),[]);
      await oneSearch(p);
      assert.equal(await p.inputValue('#nr-query'),'临时主题');
      assert.equal(await p.inputValue('#nr-focus'),'试验阶段');
      assert.equal(await p.inputValue('#nr-published'),'2024-05-08');
      assert.ok((await p.locator('.nr-clipping').innerText()).includes(shareDetail));
      assert.equal(await readTopic(p),null);
      return {saved:0,searches:1};
    });
    await test('foreground share → known prior → save to existing topic',{prior:true},async p=>{
      const topic=await knownPrior(p);
      return {priorMatches:1,total:topic.stories.length,searches:0};
    });
    await test('chart → one search → article',{},async p=>{
      await tap(p,'nav.tabbar [data-nav="today"]');
      await tap(p,'#rows [data-item="0"]');
      await tap(p,'[data-reader="prior"]');
      await oneSearch(p);
      assert.equal(await p.locator('[data-reader="prior"]').count(),1);
      return {searches:1};
    });
    await test('offline brief',{tracked:true},local);
    for(const [defaultOn,withDetails,publicOnly] of [[false,false,false],[false,true,false],[true,false,true],[false,true,true]]){
      await test('manual analysis',{key:true,includeDetails:defaultOn,tracked:true},p=>manual(p,defaultOn,withDetails,publicOnly));
    }
    await test('priority preserves read cursor and timestamps',{tracked:true},focus);
    await test('offline reading replay isolates sample topics from personal records',{tracked:true},async p=>{
      const before=await readTopic(p);
      await radar(p,'home');
      await radar(p,'sample-digest');
      await p.locator('.nr-return-intro').waitFor();
      assert.match(await p.locator('.nr-return-intro').innerText(),/公开报道转述 · 8 条待阅/);
      const rows=p.locator('.nr-return');
      assert.equal(await rows.count(),4);
      assert.equal(await rows.locator('.nr-previous').count(),4);
      assert.equal(await rows.locator('.nr-past-detail').count(),4);
      for(const pair of await rows.all()){
        const titles=await pair.locator('.nr-source-title').allTextContents();
        const citations=await pair.locator('button[data-link]').evaluateAll(els=>els.map(e=>e.dataset.link));
        assert.equal(new Set(citations).size,2);
        assert.ok(citations.every(url=>url.startsWith('https://')));
        assert.equal(titles[0],await pair.locator('.nr-now h3').innerText());
        assert.equal(titles[1],await pair.locator('.nr-previous .nr-source-title').innerText());
        assert.equal((await pair.locator('.nr-source-date').allTextContents()).filter(s=>s.includes('发布')).length,2);
      }
      assert.equal(await p.locator('#nr-rest .nr-related-story').count(),0);
      await tap(p,'[data-radar="digest-tab"][data-value="rest"]');
      assert.equal(await p.locator('#nr-rest .nr-related-story').count(),4);
      assert.ok(!await rows.first().isVisible());
      assert.ok(await p.locator('#nr-rest .nr-related-story').first().isVisible());
      await tap(p,'[data-radar="digest-tab"][data-value="first"]');
      assert.ok(await rows.first().isVisible());
      const sample=rows.filter({hasText:'郑钦文'});
      await sample.locator('[data-radar="continue-past"]').tap();
      await p.locator('.past-demo').waitFor();
      assert.equal(await p.locator('[data-past-keep], [data-past-ask]').count(),0);
      assert.doesNotMatch(await p.locator('.past-panel').innerText(),/青松线/);
      await tap(p,'#modal .detailnav [data-act="close"]');
      await sample.locator('[data-radar="continue-story"]').tap();
      assert.match(await p.locator('.nr-story:focus h3').innerText(),/郑钦文/);
      await radar(p,'home');
      assert.deepEqual(await readTopic(p),before);
      assert.deepEqual(await calls(p),[]);
      return {selected:4,prior:4,onlineCalls:0};
    });
    await test('manual antecedents survive a restart and ambiguous branches require a choice',{},async p=>{
      const slot='newsradar.tracking.v1';
      await p.evaluate(slot=>{
        const record=(title,n)=>({title,url:'https://example.org/item/'+n,seq:n,at:Date.UTC(2025,9,n),
          platform:'manual',publishedOn:'2025-10-0'+n});
        const stories=[record('小志愿者拍到了照片',3),record('夜间观测的发现',2),record('首批队员乘船离港',1)];
        localStorage.setItem(slot,JSON.stringify({topics:[{id:'r1',query:'海湾',focus:'本地优先词',read:3,stories}]}));
      },slot);
      const reopen=async()=>{
        await p.reload();
        await p.locator('.eventMain').first().waitFor();
        await radar(p,'home');await radar(p,'show');
      };
      const close=()=>tap(p,'#modal .detailnav [data-act="close"]');
      await reopen();
      const before=await readTopic(p);
      await tap(p,'[data-radar="share"][data-value="1"]');
      const card=p.locator('#nr-card');
      assert.doesNotMatch(await card.inputValue(),/夜间观测|拍到了照片/);
      await card.fill('尚未转述的手改稿');
      await radar(p,'pick-list');
      await radar(p,'keep-editing');
      assert.equal(await card.inputValue(),'尚未转述的手改稿');
      await radar(p,'pick-list');
      await radar(p,'discard-edits');
      await p.locator('[data-radar="pick-later"]').filter({hasText:'拍到了照片'}).tap();
      assert.match(await p.locator('#modal').innerText(),/本次自选对照[\s\S]*乘船离港[\s\S]*拍到了照片/);
      assert.equal(await p.locator('#modal [data-link]').count(),2);
      assert.equal(await p.locator('[data-radar="send"]').count(),0);
      await radar(p,'pick-paired');
      const preview=await card.inputValue();
      assert.match(preview,/本次自选对照[\s\S]*乘船离港[\s\S]*item\/1[\s\S]*拍到了照片[\s\S]*item\/3/);
      assert.doesNotMatch(preview,/已关联|夜间观测|本地优先词|手改稿/);
      assert.deepEqual(await readTopic(p),before);
      assert.deepEqual(await calls(p),[]);
      await close();
      for(const id of [2,3]){
        await tap(p,'[data-radar="backstory"][data-value="'+id+'"]');
        await tap(p,'.past-compare .past-rest summary');
        await p.locator('[data-past-pick]').filter({hasText:'乘船离港'}).tap();
        await tap(p,'[data-past-manual]');
        assert.ok((await p.locator('[data-past-unlink]').count())===1);
        await close();
      }
      await reopen();
      await tap(p,'[data-radar="share"][data-value="1"]');
      assert.equal(await p.locator('[data-radar="choose-later"]').count(),2);
      assert.equal(await p.locator('[data-radar="pick-list"]').count(),0);
      await tap(p,'[data-radar="choose-later"][data-value="1-2"]');
      await radar(p,'paired');
      const text=await p.locator('#nr-card').inputValue();
      assert.match(text,/乘船离港[\s\S]*夜间观测/);
      assert.doesNotMatch(text,/拍到了照片/);
      assert.equal((await readTopic(p)).read,3);
      assert.deepEqual(await calls(p),[]);
      return {branches:2,unread:0,onlineCalls:0};
    });
    await test('explicit opt-out across empty scope',{key:true,includeDetails:true},async p=>{
      await plan(p);
      assert.equal(await p.locator(toggle).isChecked(),true);
      await tap(p,toggle);
      assert.equal(await p.locator(toggle).isChecked(),false);
      await scope(p,'followed');
      assert.equal(await p.locator(toggle).count(),0);
      assert.equal(await p.locator('#modal [data-act="local"]').count(),0);
      await scope(p,'public');
      const checked=await p.locator(toggle).isChecked();
      await tap(p,'[data-act="local"]');
      await p.waitForFunction(()=>window.fixtureCalls.some(r=>r.action==='startAnalysis'));
      const [job]=await calls(p);
      assert.deepEqual({checked,publicDetailSent:!!job.args.items[0].detail},{checked:false,publicDetailSent:false});
      return {checked};
    });
    for(const mode of ['topic','library','search','replacement'])
      await test('association '+mode,{prior:mode==='library'?'multiple':true},p=>association(p,mode));
  }finally{await browser.close();}
  if(!ran)throw Error('No matching test');
  if(failed)process.exitCode=1;
}
if(require.main===module)main().catch(err=>{console.error(err);process.exitCode=1;});
module.exports={scenario};
