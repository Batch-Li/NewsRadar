// NewsRadar · Copyright © 2026 Batch-Li
'use strict';
// Local lookup first. A search is a one-off operation scoped to the visible sheet.
window.newsContextUI=({article,options={},sheet,api,esc,sites,siteLabel,articles,brands,sourceAction,evidence,hidden,statusText})=>{
  const {topic,replay=false,incoming=false,outlets={}}=options;
  const editable=!!topic&&!replay&&!incoming&&typeof options.keep==='function';
  const tracker=window.NewsRadarTracker,ctx=window.NewsPrior||window.NewsContext;
  const source=r=>incoming&&r===story?'':r.platform==='manual'?'手动收录':outlets[r.platform]||brands[r.platform]||siteLabel(r.platform)||'本机记录';
  const date=value=>Number.isSafeInteger(value)&&value>0&&value<8640000000000000?
    new Date(value+28800000).toISOString().slice(0,10).replaceAll('-','.'):'';
  const rows=replay?[]:evidence();
  const story={...article,url:tracker.safeUrl(article.url),at:article.at||article.updatedAt};
  if(story.digest){
    // An issue can be produced well after its headlines were collected.
    const refs=new Set([story.url,...(story.sources||[]).map(r=>r.url)].filter(Boolean));
    for(const r of rows)if(refs.has(r.url)&&r.at<story.at&&!r.historical)story.at=r.at;
  }
  const prior=topic?topic.stories.filter(s=>s!==article&&!s.sameAs&&(replay||!hidden(s)))
    .map(s=>({...s,tracked:true,trackingTitle:topic.query})):[];
  // Rank copies on a calendar axis only when the reader has dated the current
  // article. Restore the collection time before displaying or pinning any hit.
  const collected=Symbol('collected'),firstDay=Date.parse('0001-01-01');
  function calendar(r){
    if(!story.publishedOn||replay)return r;
    const at=r.at||r.updatedAt;
    if(!Number.isSafeInteger(at)||at<=0)return r;
    const day=r.publishedOn?Date.parse(r.publishedOn):at+28800000;
    return {...r,at:day-firstDay+1,[collected]:at};
  }
  const choices=ctx.rank(calendar(story),[...prior,...rows].map(calendar),{focus:topic?.focus,limit:3,
    exclude:r=>!!topic&&tracker.excluded?.(topic,r)});
  for(const candidate of choices){
    const r=candidate.prior;
    if(r[collected]){
      r.at=r[collected];
      delete r[collected];
    }
    if(topic&&r.tracked&&tracker.hasAlternatives?.(topic,r,story,hidden))candidate.direct=false;
  }
  const link=r=>{
    const url=tracker.safeUrl(r.url);
    if(!url)return '';
    const label=tracker.isSearch(url)?sourceAction(url,'相关搜索'):r.historical?'查看来源':'读原文';
    return '<button class="past-link" data-link="'+esc(url)+'">'+label+'</button>';
  };
  const card=(r,tag,when,hint='')=>{
    const detail=ctx.excerpt(r);
    const stamp=[source(r),when,r.status&&!['direct','published'].includes(r.status)?'快照':''].filter(Boolean).join(' · ');
    return '<section class="past-note"><div class="past-meta"><strong>'+esc(tag)+'</strong><small>'+esc(stamp)+'</small></div>'+
      '<h3>'+esc(r.title)+'</h3>'+(detail?'<p>'+esc(detail)+'</p>':'')+
      '<footer><span>'+esc(hint)+'</span>'+link(r)+'</footer></section>';
  };
  function stamp(r){
    const publication=r.publishedOn?'发布日期 '+r.publishedOn:'';
    if(incoming&&r===story)return publication||'本次分享';
    if(!replay&&r.platform==='manual')return [publication,'收录于 '+date(r.at)].filter(Boolean).join(' · ');
    return [date(r.at),replay?'发布':topic||r.digest?'记录':'收录'].filter(Boolean).join(' ');
  }
  const orderNote=r=>tracker.uncertainOrder(story,r)?'按收录时间对照':'';
  const phrases=[...new Set((topic?.query||options.draftKeyword||'').split(/[，,、|]/).map(w=>w.trim()).filter(Boolean))];
  // Before saving, offer only the topic visible in the review form. Never
  // fall back to sending the shared passage, its URL or its annotations.
  const guess=incoming?(/^[\p{L}\p{N} ·-]{2,24}$/u.test(phrases[0]||'')?phrases[0]:''):phrases[0]||ctx.keyword(story);
  // A reader can recognise continuity even when the subjects have different
  // names. Offer a separate list, without presenting the rest as matches.
  const manual=editable?prior.filter(r=>tracker.articleLink(r.url)&&!tracker.excluded(topic,r)&&
    (r.publishedOn&&story.publishedOn?r.publishedOn<story.publishedOn:r.at<story.at)&&
    !choices.some(c=>c.prior.url===r.url&&c.prior.at===r.at&&c.prior.title===r.title)):[];
  const oneTime=replay?'':'<details class="past-search"'+(choices.length||manual.length||incoming?'':' open')+'>'+
    '<summary>'+(incoming?'按关键词查找公开报道':'查找相关报道')+'</summary><label class="readerField"><span>'+(incoming?'发给所选平台的检索词':'检索词')+'</span>'+
    '<input id="past-query" type="search" maxlength="64" autocomplete="off" value="'+esc(guess)+'"></label>'+
    '<div class="readerTools" aria-label="检索来源">'+sites.map(id=>'<button type="button" data-past-site="'+id+'" aria-pressed="'+(id==='cctv')+'">'+esc(siteLabel(id))+'</button>').join('')+'</div>'+
    '<button type="button" class="primary" data-past-ask>在央视网检索一次</button>'+
    '<div class="past-hits" aria-live="polite"></div></details>';
  function retain(index,search=false,alternative=false){
    if(!editable)return '';
    return '<button type="button" class="past-keep"'+(article.reference?' hidden':'')+' data-past-'+(alternative?'manual':search?'ref':'keep')+'="'+index+'">'+
      (search?'保留作参考':'保留为前情')+'</button>';
  }
  function priorView(i){
    const {prior:r,basis}=choices[i];
    return card(r,'前情线索',stamp(r),[basis,orderNote(r)].filter(Boolean).join(' · '))+retain(i);
  }
  // Multiple matches are leads. The reader chooses a single reference to compare.
  const picker=choices.length>1||choices[0]?.direct===false?'<div class="past-picker"><h3>早期报道 · 选择对照</h3>'+
    choices.map(({prior:r,basis},i)=>'<button data-past-select="'+i+'"><small>'+
      esc([r.platform==='manual'?stamp(r):date(r.at),source(r),basis].join(' · '))+'</small><b>'+esc(r.title)+'</b></button>').join('')+'</div>':'';
  function local(){
    if(editable&&article.reference){
      const pinned=article.reference;
      const original=pinned.origin==='topic'&&pinned.platform==='manual'&&topic.stories.find(s=>
        s.platform===pinned.platform&&s.at===pinned.at&&s.url===pinned.url&&s.title===pinned.title);
      const r=original?{...pinned,publishedOn:original.publishedOn}:pinned;
      const remove='<button type="button" class="past-link" data-past-unlink>取消关联</button>';
      if(hidden(r)||tracker.excluded(topic,r))return '<p class="past-empty">已保留的材料已被过滤</p>'+remove;
      const search=r.origin==='search';
      const dated=story.publishedOn&&r.publishedOn;
      const earlier=dated?r.publishedOn<story.publishedOn:r.at<story.at;
      const note=dated&&r.publishedOn>story.publishedOn?'原文发布日期晚于当前报道':'原文发布先后待核实';
      return card(r,search||!earlier?'已保留的参考':'已保留的前情',
        search?(r.at?date(r.at)+' 发布':'未标注日期'):stamp(r),
        search?'仅关联当前报道':!earlier?note:orderNote(r)||'仅关联当前报道')+remove;
    }
    const more=manual.length?'<details class="past-rest"><summary>从本主题补选 · '+manual.length+'</summary>'+
      '<div class="past-picker">'+manual.map((r,i)=>'<button type="button" data-past-pick="'+i+'"><small>'+
        esc([stamp(r),source(r)].join(' · '))+'</small><b>'+esc(r.title)+'</b></button>').join('')+'</div></details>':'';
    return (picker||(choices.length?priorView(0):manual.length?'':'<p class="past-empty">本机暂无更早的相关报道</p>'))+more;
  }
  const other=(story.sources||[]).filter(r=>tracker.safeUrl(r.url)).map(r=>'<div class="past-more">'+esc(source(r))+link(r)+'</div>').join('');
  sheet('前情与进展','<div class="past-panel">'+(replay?'<div class="past-demo">公开报道转述 · 按发布日期回放</div>':'')+
    card(story,incoming?'待收录':'当前报道',stamp(story))+other+'<div class="past-compare">'+local()+'</div>'+
    oneTime+(incoming?'<button data-act="close" class="primary">返回核对摘录</button>':'')+'</div>');
  function change(row){
    if(!editable)return;
    const area=document.querySelector('#modal .past-compare');
    if(!area)return;
    if(!options.keep(row)){
      let hint=area.querySelector('[role="status"]');
      if(!hint){
        hint=document.createElement('p');hint.setAttribute('role','status');area.append(hint);
      }
      hint.textContent='请重新打开报道，检查当前主题和过滤条件';
    }else{
      area.innerHTML=local();
      document.querySelectorAll('#modal .past-hits .past-keep').forEach(button=>button.hidden=!!row);
    }
    area.scrollIntoView({block:'nearest'});
  }
  if(picker||editable){
    const area=document.querySelector('#modal .past-compare');
    area.addEventListener('click',e=>{
      if(e.target.closest('[data-past-unlink]'))return change(null);
      const back='<button type="button" class="past-link" data-past-select="-1">返回线索</button>';
      const pick=e.target.closest('[data-past-pick]');
      if(pick){
        const index=Number(pick.dataset.pastPick),r=manual[index];
        if(r)area.innerHTML=card(r,'手动选择',stamp(r),orderNote(r))+retain(index,false,true)+back;
        return;
      }
      const manualPin=e.target.closest('[data-past-manual]');
      if(manualPin){
        const row=manual[Number(manualPin.dataset.pastManual)];
        if(row&&!hidden(row))change({...row,origin:'topic'});
        return;
      }
      const pin=e.target.closest('[data-past-keep]');
      if(pin){
        const hit=choices[Number(pin.dataset.pastKeep)]?.prior;
        if(hit)change({...hit,origin:hit.tracked?'topic':'library'});
        return;
      }
      const button=e.target.closest('[data-past-select]');
      if(!button)return;
      const index=Number(button.dataset.pastSelect);
      if(index===-1){area.innerHTML=local();return;}
      if(!choices[index])return;
      area.innerHTML=priorView(index)+back;
    });
  }
  if(replay)return;
  const view=document.querySelector('#modal .past-search');
  const query=view.querySelector('#past-query'),results=view.querySelector('.past-hits'),ask=view.querySelector('[data-past-ask]');
  const chips=[...view.querySelectorAll('[data-past-site]')];
  let site='cctv',busy=false;
  function caption(){ask.textContent='在'+siteLabel(site)+'检索一次';}
  function controls(locked){
    busy=locked;
    query.disabled=ask.disabled=locked;
    chips.forEach(b=>b.disabled=locked);
  }
  function status(message){results.textContent=message;}
  async function run(interactive=false){
    if(busy||!view.isConnected)return;
    const keyword=query.value.trim();
    if(keyword.length<2||keyword.length>64||/https?:\/\/|\p{Cc}/iu.test(keyword)){
      status('请填写 2 到 64 字的检索词');query.focus();return;
    }
    controls(true);
    status(interactive?'等待平台确认':'正在检索'+siteLabel(site));
    try{
      const response=await api(interactive?'openSearch':'searchNews',{site,keyword});
      if(!view.isConnected)return;
      if(interactive&&response?.status==='retry'){status('已返回，点击上方按钮重新检索');return;}
      if(response?.status==='cancelled'){status('本次检索已取消');return;}
      const result=site==='cctv'?{items:response,query:keyword,status:'ok'}:response;
      if(result?.status==='empty'){status('未找到相关报道');return;}
      if(result?.status!=='ok'||result.query!==keyword||!Array.isArray(result.items)){
        const retry=site!=='cctv'&&['login','verify','restricted'].includes(result?.status);
        status(statusText[result?.status]||'本次未取得结果');
        if(retry){
          const proceed=document.createElement('button');
          proceed.type='button';
          proceed.className='past-link';
          proceed.textContent='打开'+siteLabel(site)+'验证';
          proceed.addEventListener('click',()=>run(true));
          results.append(proceed);
        }
        return;
      }
      const reports=articles(site,result.items).filter(r=>!hidden(r)&&r.url!==story.url&&r.title!==story.title&&
        (!topic||!tracker.excluded(topic,r)));
      if(!reports.length){status('未找到其他相关报道');return;}
      // Undated and later results stay under related articles, never in the earlier history.
      results.innerHTML=reports.map((r,i)=>card(r,'相关报道',r.timestamp?date(r.timestamp*1000)+' 发布':'')+retain(i,true)).join('');
      results.querySelectorAll('[data-past-ref]').forEach(button=>button.addEventListener('click',()=>{
        const r=reports[Number(button.dataset.pastRef)];
        if(r)change({...r,origin:'search',at:r.timestamp?Math.floor(r.timestamp*1000):0});
      }));
      results.scrollIntoView({block:'nearest'});
    }catch{if(view.isConnected)status('检索未完成，可更换来源');}
    finally{controls(false);}
  }
  chips.forEach(b=>b.addEventListener('click',()=>{
    if(busy||!sites.includes(b.dataset.pastSite))return;
    site=b.dataset.pastSite;
    chips.forEach(el=>el.setAttribute('aria-pressed',String(el===b)));
    status('');caption();
  }));
  query.addEventListener('input',()=>status(''));
  ask.addEventListener('click',()=>run());
  query.addEventListener('keydown',e=>{
    if(e.key!=='Enter'||e.isComposing)return;
    e.preventDefault();
    if(incoming)query.blur();
    else run();
  });
};
