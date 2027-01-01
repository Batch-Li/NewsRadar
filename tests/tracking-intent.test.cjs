'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const entry = require.resolve('../desktop/ui/signal-model.js');
const model = require(entry);

test('Chinese title signals preserve evidence in browser and CommonJS', () => {
  const browser = vm.createContext({});
  vm.runInContext(fs.readFileSync(entry,'utf8'), browser);
  for (const [text,label] of [
    ['机器人大赛正式发布赛程','update'],
    ['夜间公交将停运？公交公司辟谣','correction'],
    ['网友称新款设备已开卖，此消息尚未核实','uncertain'],
    ['市政服务系统将于今晚开放预约','preview'],
    ['关于海洋世界的观察笔记','other']
  ]) {
    const result = model.predict(text);
    assert.deepEqual(result, JSON.parse(JSON.stringify(browser.NewsSignal.predict(text))));
    assert.equal(result.label,label);
    assert.ok(result.score > 0 && result.score <= 1);
    assert.ok(result.reasons.length > 0 && result.reasons.length <= 3);
    assert.ok(result.reasons.every(piece => text.includes(piece)));
  }
});

test('No title evidence means no progress signal, repetition does not inflate the score', () => {
  for (const input of [undefined,null,42,'', '123','未', '☆', 'x'.repeat(512)+'官方辟谣']) {
    assert.deepEqual(model.predict(input), {label:'other', score:0, reasons:[]});
  }
  const title = '机器人大赛正式发布赛程';
  assert.deepEqual(model.predict(title), model.predict((title+'！').repeat(6)));
});

// Run the Android notification callbacks against the actual navigation and task code.
const morning='1800000000001-ai',evening='1800000000002-ai';
const settled=()=>new Promise(resolve=>setImmediate(resolve));
function phone(launch={},bridge={}){
  const reads=[],toast={classList:{add(){},remove(){}}},modal={dataset:{},childElementCount:0};
  const history=[{kind:'quick',id:'1800000000003-quick'},...[evening,morning].map(id=>({id,kind:'digest'}))];
  let reader,poll;
  const document={body:{classList:{add(){},remove(){}}},addEventListener(){},
    querySelector:key=>({'#modal':modal,'#toast':toast})[key]};
  const window={
    newsDomestic:{},newsTranslations:()=>({}),newsBoardChanges:()=>({configure(){},update(){}}),
    newsRadarUI:()=>({async receiveShare(){},digest(){}}),
    newsReader:options=>{reader=options;return {init(){},search(){},ingest(){},analyzed(){}};},
    phoneLayout:()=>new Proxy({},{get:()=>()=>{}}),
    async mobileApi(action,args){
      if(action==='read')reads.push(args.id);
      if(bridge[action])return bridge[action](args);
      if(action==='state')return {prefs:{sources:[]},history,...launch};
      if(action==='history')return history;
      if(action==='read')return {id:args.id};
      if(action==='readerLoad'||action==='initial')return {};
      throw Error('Unexpected action '+action);
    }
  };
  vm.runInNewContext(fs.readFileSync(require.resolve('../desktop/ui/app.js'),'utf8'),{
    window,document,queueMicrotask,setInterval(){},clearInterval(){},clearTimeout(){},
    setTimeout(fn,ms){if(!ms)setImmediate(fn);else if(ms===1200)poll=fn;}
  });
  return {window,reads,toast,poll:()=>poll(),state:reader.state,task:reader.task};
}

test('Cold and warm taps open the archived edition. Only older notifications use the latest digest',async()=>{
  const p=phone({openDigest:true,digestId:morning});
  await settled();
  assert.equal(p.state.page,'digest');
  assert.equal(p.state.digest.id,morning);
  await p.window.openLatestDigest(evening);
  await p.window.openLatestDigest(morning);
  await p.window.openLatestDigest();
  assert.deepEqual(p.reads,[morning,evening,morning,evening]);
  await p.window.openLatestDigest('1800000000000-ai');
  assert.equal(p.state.page,'history');
  assert.match(p.toast.textContent,/不在历史记录中/);
  assert.equal(p.reads.length,4);
});

test('A tap during startup supersedes the launch intent. Busy tasks defer the last tap',async()=>{
  let release;
  const p=phone({openDigest:true,digestId:evening},{refresh:()=>new Promise(resolve=>{release=resolve;})});
  await p.window.openLatestDigest(morning);
  await settled();
  assert.deepEqual(p.reads,[morning]);
  const busy=p.task('刷新','refresh');
  await p.window.openFollows();
  await p.window.openLatestDigest(evening);
  assert.deepEqual(p.reads,[morning]);
  release();
  await busy;
  await settled();
  assert.equal(p.state.digest.id,evening);
  await p.window.openFollows();
  assert.equal(p.state.page,'following');
});

test('A late archive response and analysis completion keep the most recently tapped edition visible',async()=>{
  let resolveRead;
  const p=phone({analysis:{id:8,state:'running'}},{
    read:({id})=>id===evening?new Promise(resolve=>{resolveRead=resolve;}):{id},
    analysis:()=>({id:8,state:'done',label:'已生成'})
  });
  await settled();
  const late=p.window.openLatestDigest(evening);
  await settled();
  await p.window.openLatestDigest(morning);
  resolveRead({id:evening});
  await late;
  await p.poll();
  assert.equal(p.state.page,'digest');
  assert.equal(p.state.digest.id,morning);
});
