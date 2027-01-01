'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

function inbox(){
  const queue=[],notices=[],fields={},window={};
  const modal=fields['#modal']={innerHTML:'',get childElementCount(){return Number(!!this.innerHTML);}};
  const state={page:'overview'};
  let stored,hold;
  const env=vm.createContext({window,URL,document:{querySelector:key=>fields[key]},
    localStorage:{getItem:()=>null,setItem:(_,json)=>{stored=JSON.parse(json);}}});
  env.globalThis=window;
  for(const file of ['signal-model','signal-facts','signal-event','signal-links','radar','radar-ui']){
    vm.runInContext(fs.readFileSync('desktop/ui/'+file+'.js','utf8'),env);
  }
  const draw=()=>{modal.innerHTML='';};
  const ui=window.newsRadarUI({
    state,mobile:true,web:false,brands:{},icon:()=>'',badge:()=>'',esc:String,draw,recheck:()=>{},
    navigate:page=>{state.page=page;draw();},notify:text=>notices.push(text),
    api:async action=>{
      assert.equal(action,'takeSharedNews');
      const reply={text:queue.shift(),remaining:queue.length};
      if(hold)await hold;
      return reply;
    }
  });
  const click=(radar,value='')=>ui.click({dataset:{radar,value}});
  return {queue,modal,ui,fields,notices,click,stored:()=>stored,
    share:text=>{queue.push(text);return ui.receiveShare();},
    holdReply:()=>{let resume;hold=new Promise(resolve=>{resume=resolve;});return resume;},
    save:async(text,query,target='')=>{
      fields['#nr-body']={value:text};fields['#nr-target']={value:target};
      await click('review');
      fields['#nr-query']={value:query};
      await click('save');
    }};
}

test('confirming a full inbox drains later shares in arrival order without a new intent',async()=>{
  const r=inbox();
  for(let i=1;i<=9;i++)await r.share('车展第'+i+'天');
  assert.equal(r.queue.length,1);
  for(let i=1;i<=9;i++){
    if(!r.modal.innerHTML)await r.click('incoming');
    assert.ok(r.modal.innerHTML.includes('车展第'+i+'天'));
    await r.save('车展第'+i+'天','车展',i===1?'':'r1');
  }
  assert.equal(r.queue.length,0);
  assert.equal(r.stored().topics[0].stories.length,9);
  assert.doesNotMatch(r.ui.page(),/分享待确认/);
});

test('a share arriving after the native queue snapshot triggers a second read',async()=>{
  const r=inbox(),resume=r.holdReply();
  const first=r.share('第一条分享');
  const second=r.share('第二条分享');
  resume();
  await Promise.all([first,second]);
  assert.match(r.ui.page(),/2 条分享待确认/);
  assert.match(r.modal.innerHTML,/第一条分享/);
  await r.click('skip');
  assert.match(r.modal.innerHTML,/第二条分享/);
});

test('reusing a topic cannot consume a rejected share or discard the edited draft',async()=>{
  const r=inbox(),text='车展今日观众100人';
  await r.share(text);
  await r.save(text,'车展');
  assert.match(r.ui.page(),/1 条记录 · 0 条未读/);
  await r.click('confirmIgnore','1');
  await r.share('原始摘录');
  await r.save(text,'车 展');
  assert.match(r.ui.page(),/1 条分享待确认/);
  assert.match(r.notices.at(-1),/忽略/);
  assert.match(r.modal.innerHTML,/返回修改/);
  r.fields['#nr-body'].value='';
  await r.click('reedit');
  assert.equal(r.fields['#nr-body'].value,text);
  await r.save('车展今日观众200人','车 展');
  assert.doesNotMatch(r.ui.page(),/分享待确认/);
  assert.equal(r.stored().topics.length,1);
  assert.equal(r.stored().topics[0].stories[0].title,'车展今日观众200人');
});

test('an invalid edit cannot erase the pending share or create an empty topic',async()=>{
  const r=inbox();
  await r.share('原始报道');
  await assert.rejects(r.save('‼️','活动通知'),/补充标题/);
  assert.equal(r.stored(),undefined);
  await r.click('incoming');
  assert.match(r.modal.innerHTML,/原始报道/);
});

test('one matching alias suggests a topic without writing and the reader may override it',async()=>{
  const r=inbox();
  await r.share('展览本周开幕');
  await r.save('展览本周开幕','汽车展,车展');
  await r.share('地铁运营时间');
  await r.save('地铁运营时间','地铁');
  const before=r.stored(),text='交通通知\n车展期间将开通临时专线';
  await r.share(text);
  assert.match(r.modal.innerHTML,/<option value="r1" selected>/);
  assert.match(r.modal.innerHTML,/摘录含「车展」/);
  assert.equal(r.stored(),before);
  await r.save(text,'','r2');
  assert.equal(r.stored().topics.find(t=>t.id==='r1').stories.length,1);
  assert.equal(r.stored().topics.find(t=>t.id==='r2').stories.length,2);
});

test('ambiguous, unrelated and paused topics are not preselected even while open',async()=>{
  const r=inbox();
  for(const word of ['车展','地铁']){
    await r.share(word+'公告');
    await r.save(word+'公告',word);
  }
  await r.share('地铁增开车展专线');
  assert.match(r.modal.innerHTML,/匹配多个追踪/);
  assert.doesNotMatch(r.modal.innerHTML,/ selected>/);
  await r.click('skip');
  await r.share('图书馆延长开放时间');
  assert.doesNotMatch(r.modal.innerHTML,/ selected>/);
  await r.click('skip');
  await r.click('mute');
  await r.share('地铁增开末班车');
  assert.doesNotMatch(r.modal.innerHTML,/ selected>/);
});
