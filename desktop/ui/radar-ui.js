// NewsRadar · Copyright © 2026 Batch-Li
// The comparison screen and incoming shares never call a model service.
window.newsRadarUI=({state,api,mobile,web,esc,brands,badge,icon,draw,navigate,notify,copy,lookup,getStory,recheck,background,hidePast})=>{
  const core=window.NewsRadarTracker;
  const key='newsradar.tracking.v1';
  const $=selector=>document.querySelector(selector);
  const labels={update:'进展线索',correction:'疑似更正',uncertain:'待核实',preview:'预告',other:'相关报道',
    scope:'口径有别',changed:'数值变化',unclear:'口径待核'};
  const outlets={...brands,cctv:'央视网',people:'人民网',rmrb:'人民日报',cctvnews:'央视新闻',mct:'文化和旅游部',stats:'国家统计局',post:'国家邮政局',gxpost:'广西邮政管理局',xinhua:'新华社'};
  const byline=story=>story.platform==='manual'?'手动收录':(outlets[story.platform]||'其他来源')+(story.digest?' · 简报摘录':'');
  const button=(act,title,id='',style='text')=>`<button class="${style}" data-radar="${act}" data-value="${esc(id)}">${title}</button>`;
  const clock=ms=>new Date(ms+28800000).toISOString().slice(0,16).replace('T',' ');
  const label=(kind,corrected=false)=>`<span class="nr-tag nr-${kind}">${corrected?'已标注 · ':''}${labels[kind]}</span>`;
  const details=()=>$('#modal');
  const pending=[];
  let filter='all';
  let active='',replay=null,saving=true,receiving=false,choice='',source=null,locked=false;
  const vault=mobile&&typeof window.Reader?.loadTracking==='function'&&typeof window.Reader?.saveTracking==='function'?window.Reader:null;
  let data={},unreadable=false,legacy=false;
  function persist(raw){
    if(!vault){localStorage.setItem(key,raw);return;}
    if(vault.saveTracking(raw)!==true)throw Error();
    if(legacy){
      try{localStorage.removeItem(key);legacy=false;}catch{}
    }
  }
  try{
    const current=vault?vault.loadTracking():'';
    if(typeof current!=='string')throw Error();
    const raw=current||localStorage.getItem(key);
    if(raw!==null&&raw!==undefined){
      const saved=JSON.parse(raw);
      if(!Array.isArray(saved?.topics))throw Error();
      data=saved;
      if(vault&&!current){
        legacy=true;
        try{persist(raw);}catch{saving=false;}
      }
    }
  }catch{unreadable=true;}
  const tracker=core.create(data,value=>{
    if(unreadable){notify('原追踪记录无法读取，暂仅保留本次会话');return;}
    try{persist(JSON.stringify(value));saving=true;}
    catch{saving=false;notify('未能保存，最新修改仅在当前窗口保留');}
  });
  function ingest(rows,extra,meta) {
    if(!tracker.list().length)return;
    const matches=[];
    for(const r of [...rows,...extra]) {
      const m=meta(r);
      if(!m.id||m.blocked||(!m.public&&!r.remote))continue;
      const status=r.remote?(r.stale?'cached':'direct'):state.health[r.platform]?.status;
      matches.push({title:r.title,detail:r.detail||m.excerpt,url:r.url,platform:r.platform,status,
        at:r.timestamp?Math.trunc(r.timestamp*1000):m.updatedAt});
    }
    tracker.ingest(matches);
  }
  const current=()=>replay||tracker.get(active);
  const waiting=()=>tracker.list().filter(t=>!t.muted).reduce((n,t)=>n+tracker.unread(t),0);
  function strip(word='') {
    const n=waiting(),all=tracker.list().length;
    const hint=pending.length?'有分享待确认':n?n+' 条未读':all?all+' 个话题':'只看后续变化';
    return `<div class="nr-strip"><button data-radar="home">${icon('radar',20)}<b>事件追踪</b><span>${hint}</span>${icon('next',15)}</button>
      ${word?button('create','追踪此词',word):''}</div>`;
  }
  function sheet(title,content,subtitle='') {
    details().innerHTML=`<div class="shade" data-act="close"></div><section class="drawer nr-sheet" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="detailnav"><h2>${esc(title)}</h2>${subtitle?'<small class="nr-return-intro">'+esc(subtitle)+'</small>':''}<button class="bare" data-act="close" aria-label="关闭">${icon('x')}</button></div>${content}</section>`;
  }
  const topicInput=word=>`<label class="readerField"><span>追踪词</span><input id="nr-query" value="${esc(word)}" maxlength="64" placeholder="输入关键词，多个别名用逗号分开"></label>`;
  function focusInput(seed,word='',value=''){
    const hints=seed?core.clues(seed).filter(w=>!word.includes(w)&&w!==value).slice(0,4):[];
    return `<label class="readerField"><span>优先词<small>选填</small></span>
      <input id="nr-focus" value="${esc(value)}" maxlength="64" placeholder="优先看含这个词的后续"></label>
      ${hints.length?`<div class="nr-keywords" aria-label="原文线索">${hints.map(w=>button('clue',esc(w),w)).join('')}</div>`:''}`;
  }
  function newTopic(seed,word=''){
    source=seed;
    choice='';
    const credits=seed?.digest?[...new Set([seed,...seed.sources].map(r=>outlets[r.platform]))].join('、'):'';
    sheet('追踪事件',`${credits?`<p class="readerNote">简报摘录 · ${esc(credits)}</p>`:''}
      ${seed?`<p class="nr-clipping"><b>${esc(seed.title)}</b>${seed.detail?`<span>${esc(seed.detail)}</span>`:''}</p>`:''}${topicInput(word)}
      ${focusInput(seed,word)}
      ${button('save','开始追踪','','primary')}`);
    const input=$('#nr-query');
    if(!seed||!mobile){input.focus();if(seed)input.select();}
  }
  const headline=s=>core.suggest(s.title);
  // Bind only to the rendered report, never to index links, references or the live ranking.
  const digestItems=new WeakMap();
  const platforms=new Map(Object.entries(outlets).flatMap(([id,name])=>[[id,id],[name,id]]));
  // Display only. Never attach a previous report to a clipping, issue or share.
  let digestEvidence;
  function setDigestEvidence(read){digestEvidence=read;}
  function localContext(headings,issued){
    if(!mobile||!background||!digestEvidence||!window.NewsPrior||!window.NewsBrief||
       !Number.isFinite(issued)||!state.digest.markdown?.startsWith('# 本机简报\n'))return;
    const rows=digestEvidence().filter(r=>r.public&&!r.remote&&!r.blocked&&r.at>0&&r.at<=issued)
      .map(r=>({...r,url:core.safeUrl(r.url)}));
    const key=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
    const shown=new Set(headings.map(h=>key(h.textContent)));
    function render({story,bar,button}){
      // A saved issue can be much newer than the items it quotes. Require
      // the actual observation, and respect every source in a merged item.
      const refs=[story,...story.sources];
      const origins=rows.filter(r=>refs.some(s=>s.platform===r.platform&&s.url===r.url));
      const lead=origins.find(r=>r.title===story.title);
      if(!lead||getStory?.(lead.id)?.split||hidePast?.(lead))return;
      const at=Math.min(...origins.filter(r=>!r.historical||r.title===story.title).map(r=>r.at));
      const hits=window.NewsPrior.rank({...story,at},rows,{limit:2});
      if(hits.length!==1||!hits[0].direct)return;
      const past=hits[0].prior,title=key(past.title);
      if(!core.articleLink(past.url)||getStory?.(past.id)?.split||hidePast?.(past)||!title||shown.has(title)||
        key(story.detail).includes(title)||past.title.length>90)return;
      const extra=window.NewsBrief.extract([past],past.title,[story.title,story.detail])[0]?.text;
      const detail=extra&&extra.length+past.title.length<=125?extra:'';
      const status=core.classify(core.content(past)).label;
      if(status==='uncertain'||status==='correction'&&!detail)return;
      const note=document.createElement('div');
      note.className='nr-past-detail';
      note.setAttribute('role','note');
      const stamp=(past.historical?'原文旧版':'较早收录')+' · '+clock(past.at).slice(0,10)+' · '+byline(past);
      note.innerHTML='<b>'+esc(stamp)+'</b><br>'+esc(past.title)+(detail?'<br>'+esc(detail):'');
      bar.before(note);
      shown.add(title);
      button.textContent='对照阅读';
      button.setAttribute('aria-label','对照阅读 · '+story.title);
    }
    // Match just the headings entering the viewport. Do not block the
    // first screen on a full issue multiplied by the entire local library.
    if(!window.IntersectionObserver)return (_,item)=>render(item);
    const pending=new WeakMap();
    const observer=new window.IntersectionObserver(entries=>{
      for(const {target,isIntersecting} of entries){
        if(!isIntersecting)continue;
        observer.unobserve(target);
        if(target.isConnected)render(pending.get(target));
      }
    },{rootMargin:'180px'});
    return (heading,item)=>{pending.set(heading,item);observer.observe(heading);};
  }
  function digest(article) {
    const entry=state.history.find(row=>row.id===state.digest.id);
    if(entry?.kind==='quick')return;
    const at=Date.parse(entry?.time)||Date.now();
    const headings=[...article.querySelectorAll(':scope > h3')];
    const context=localContext(headings,Date.parse(entry?.time));
    for(const heading of headings){
      const link=heading.querySelector('a[href]');
      // Android displays desktop Markdown headings as plain text after a backup import.
      const imported=!link&&heading.textContent.match(/^\[(.+)\]\((https:\/\/\S+)\)\s+⭐️?\s+[\d.?]+\/10$/);
      const title=link?.textContent||(imported?imported[1].replace(/\\(.)/g,'$1'):heading.textContent);
      const citations=new Map();
      let after,detail='';
      function cite(node,name,href){
        const platform=platforms.get(name),url=core.safeUrl(href);
        if(!platform||!url||citations.has(url))return;
        citations.set(url,{platform,url,at});
        after=node;
      }
      for(let p=heading.nextElementSibling;p&&['P','UL'].includes(p.tagName);p=p.nextElementSibling){
        if(link||imported){
          const id=p.textContent.match(/^([a-z_\\]+)\s+·\s+/)?.[1].replaceAll('\\','');
          if(platforms.has(id)){
            cite(p,id,link?link.getAttribute('href'):imported[2].replaceAll('&amp;','&'));
            break;
          }
        }else if(p.tagName==='UL'||p.className==='citation'||p.className==='savedLink'){
          // A merged Android story may have multiple citations, including indexed duplicates.
          for(const a of p.querySelectorAll('a[href]')){
            const label=a.textContent.match(/^(.+?)(?: \d+)?(?: · 快照)? · (?:原文|相关搜索|话题)(?: · \d+ 分)?$/);
            if(label)cite(p,label[1],a.getAttribute('href'));
          }
          continue;
        }
        if(!detail&&!citations.size&&!p.textContent.startsWith('- ['))detail=p.textContent;
      }
      if(!citations.size)continue;
      const text=core.pasted(title+'\n'+detail);
      if(!/[\p{L}\p{N}]/u.test(text.title))continue;
      const refs=[...citations.values()].sort((a,b)=>Number(core.isSearch(a.url))-Number(core.isSearch(b.url)));
      const track=document.createElement('button');
      track.className='nr-digest-track';
      track.dataset.radar='digest';
      track.innerHTML=icon('radar',15)+'追踪事件';
      track.setAttribute('aria-label','追踪事件 · '+text.title);
      digestItems.set(track,{...text,...refs[0],sources:refs.slice(1),digest:true});
      after.after(track);
      if(background){
        const prior=document.createElement('button');
        prior.className='nr-digest-track nr-before';
        prior.dataset.radar='backstory';
        prior.textContent='补前情';
        prior.setAttribute('aria-label','补前情 · '+text.title);
        digestItems.set(prior,digestItems.get(track));
        const bar=document.createElement('div');
        bar.className='nr-brief-bar';
        track.before(bar);
        bar.append(prior,track);
        context?.(heading,{story:digestItems.get(track),bar,button:prior});
      }
    }
  }
  function dateInput(value='',hint=''){
    return `<div class="readerField nr-publication">
      <span class="nr-line"><label for="nr-published">原文发布日期<small>选填</small></label>
        ${button('clear-date','清空','','nr-date-action')}</span>
      <input id="nr-published" type="text" autocomplete="off" inputmode="numeric" value="${esc(value)}" placeholder="YYYY-MM-DD 或 8 位数字">
      ${hint?button('use-date','采用摘录中的 '+esc(hint),hint,'nr-date-action'):''}</div>`;
  }
  function readDate(){
    const field=$('#nr-published');
    const value=field?.value.trim().replace(/^(\d{4})(\d\d)(\d\d)$/,'$1-$2-$3')||'';
    try{return core.checkedDate(value);}
    catch(error){field?.focus?.();throw error;}
  }
  function compose(shared=false,editing=false) {
    locked=shared;
    if(!editing)draftDate='';
    const topics=tracker.list();
    const body=shared?pending[0]:'';
    const item=shared?core.pasted(body):null;
    const matches=item?topics.map(t=>({t,word:core.matchedKeyword(t,item)})).filter(m=>m.word):[];
    const suggestion=matches.length===1&&!matches[0].t.muted?matches[0]:null;
    const selected=shared?suggestion?.t:tracker.get(active);
    sheet(shared?'收录分享':'添加报道',`<label class="readerField"><span>报道摘录</span>
      <textarea id="nr-body" maxlength="8000" rows="5" placeholder="粘贴标题、正文片段和原文链接">${esc(body)}</textarea></label>
      <label class="readerField"><span>加入追踪</span><select id="nr-target">
        <option value="">新建追踪</option>${topics.map(t=>`<option value="${t.id}" ${t.id===selected?.id?'selected':''}>${esc(t.query)}</option>`).join('')}</select></label>
      ${suggestion?`<p class="readerNote">摘录含「${esc(suggestion.word)}」</p>`:
        matches.length>1?'<p class="readerNote">匹配多个追踪，请选择话题</p>':''}
      <p class="readerNote">本机收录 · 最多 1,700 字</p>
      ${button('review','核对摘录','','primary')}${shared?button('skip','放弃这次分享'):''}`);
  }
  function review(){
    if(draft!==$('#nr-body').value)draftDate='';
    draft=$('#nr-body').value;
    source=core.pasted(draft);
    if(!/[\p{L}\p{N}]/u.test(source.title.normalize('NFKC')))throw Error('请补充标题或正文片段');
    if(locked)pending[0]=draft;
    choice=$('#nr-target').value;
    const t=tracker.get(choice);
    const result=core.classify(core.content(source));
    sheet('核对摘录',`${label(result.label)}<p class="nr-clipping">${esc(core.content(source))}</p>
      ${source.url?`<p class="nr-link">${esc(source.url)}</p>`:''}
      ${dateInput(draftDate,core.publicationHint(draft))}
      ${t?`<p>加入「${esc(t.query)}」</p>`:topicInput(headline(source))+focusInput(source,headline(source))}
      ${background?button('check-prior','查找前情','','secondary'):''}
      ${button('save','确认收录','','primary')}${button('reedit','返回修改')}`);
  }
  async function save(){
    if(source?.platform==='manual')source={...source,publishedOn:readDate()};
    const query=choice?'':$('#nr-query').value;
    const focus=choice?'':core.validateFocus($('#nr-focus')?.value);
    const t=choice?tracker.get(choice):tracker.findTopic(query);
    if(t&&source&&!tracker.action(t.id,'attach',source))return notify(source.digest?
      '该追踪已有相同或更新的报道，或已忽略此条':'相同内容已收录或已忽略，请修改摘录或改选话题');
    const selected=t||tracker.start(query,source);
    if(focus)tracker.action(selected.id,'focus',focus);
    const refill=locked&&needPull;
    if(locked)pending.shift();
    locked=false;
    draft='';
    source=null;
    recheck();
    await open(selected.id);
    if(refill)await receiveShare();
  }
  function open(id='',unreadOnly=false){
    active=id;filter=unreadOnly?'unread':'all';
    replay=null;
    return navigate('radar');
  }
  function row(t){
    const top=tracker.pending(t)[0]||t.stories[0],n=tracker.unread(t);
    return `<button class="nr-topic" data-radar="show" data-value="${t.id}">
      <span class="nr-orbit">${icon('radar',22)}</span>
      <span><b>${esc(t.query)}${t.focus?`<em class="nr-priority">${esc(t.focus)}</em>`:''}</b><small>${top?esc(top.title):'刷新后匹配报道'}</small></span>
      <em>${t.muted?'已暂停':core.atCapacity(t)?'已满':n?'<i>'+n+'</i>':t.stories.length+' 条'}</em>${icon('next',16)}</button>`;
  }
  let samples;
  async function sampleDigest(){
    if(!mobile||!window.NewsContinuation)return;
    // This resource is bundled in the APK. No sample is ingested into the reader's library.
    if(!samples){
      const res=await fetch('./public-chains.json');
      if(!res.ok)throw Error('回放材料无法打开');
      const demo=core.create();
      function source(r){
        const sites={'人民日报':'rmrb','新华社':'xinhua','央视网':'cctv','央视新闻':'cctvnews'};
        return {title:r.title,detail:r.detail,platform:sites[r.publisher],url:r.url,
          status:'published',at:Date.parse(r.date+'T00:00:00+08:00')};
      }
      for(const {query,focus,start,relevant,other} of await res.json()){
        const topic=demo.start(query,source(start));
        demo.action(topic.id,'focus',focus);
        demo.ingest([source(relevant),source(other)]);
      }
      samples=demo;
    }
    if(state.page==='radar'&&!current()&&!details().childElementCount)return continuation(samples);
  }
  function continuation(owner=tracker){
    const ranker=window.NewsContinuation;
    if(!ranker)return;
    const demo=owner!==tracker;
    const hidden=demo?undefined:hidePast;
    const list=ranker.build(core,owner,owner.list(),hidden);
    const picks=ranker.select(list);
    const shown=new Set();
    // Summaries are local views. Opening an item never marks it read.
    const entries=picks.map(row=>{
      const {topic,item,status,basis}=row;
      const past=ranker.recap(core,row,window.NewsPrior,hidden),previous=past?.source;
      const key=(demo?'sample.':'')+topic.id+'-'+item.seq;
      const excerptFor=(report)=>{
        if(!report||!window.NewsBrief)return '';
        const clip={...report,detail:core.readingDetail(report)};
        return window.NewsBrief.selectionNote(clip,clip.title,[...shown]);
      };
      const sourceLine=(report,side)=>{
        const url=core.safeUrl(report.url);
        const action=core.isTopic(url)?'查看话题':core.isSearch(url)?'相关搜索':
          core.articleLink(url)?'读原文':'查看来源';
        const label=report.publishedOn?report.publishedOn+' 发布':
          report.at?clock(report.at).slice(0,10)+(demo?' 发布':' 收录'):'';
        const data=[byline(report),label].filter(Boolean).join(' · ');
        return `<div class="nr-cite"><span class="nr-source-date">${esc(data)}</span>
          ${url?`<button class="text" data-link="${esc(url)}" aria-label="${esc(side+' · '+action+' · '+report.title)}">${action} ${icon('open',13)}</button>`:''}</div>`;
      };
      if(previous)shown.add(previous.title);
      const excerpt=excerptFor(item);
      if(excerpt)shown.add(excerpt);
      shown.add(item.title);
      const earlier=excerptFor(previous);
      const context=earlier&&earlier.length<=116?earlier:'';
      if(context)shown.add(context);
      const lead=previous?`<section class="nr-previous">
        <p><b>${esc(past.caption)}</b><span class="nr-source-title">${esc(previous.title)}</span></p>
        ${context?`<span class="nr-past-detail">${esc(context)}</span>`:''}
        ${sourceLine(previous,past.caption)}
      </section>`:'';
      return `<article class="nr-return">
        <div class="nr-return-top"><b>${esc(topic.query)}</b><small>${esc(basis||labels[status])}</small></div>
        ${basis&&['uncertain','preview','correction'].includes(status)?label(status,!!item.tag):''}
        <section class="nr-now">
          <h3 class="nr-source-title">${esc(item.title)}</h3>
          ${excerpt?`<p>${esc(excerpt)}</p>`:''}
          ${sourceLine(item,'本次')}
        </section>
        ${lead}
        <footer>
        ${background?button('continue-past',previous?'对照阅读':'补前情',key):''}
        ${button('continue-story','定位报道'+icon('next',14),key)}</footer>
      </article>`;
    }).join('');
    const priority=new Set(picks);
    const rest=list.filter(row=>!priority.has(row));
    const toggle=picks.length&&rest.length?`<div class="nr-digest-switch" role="group" aria-label="续读范围">
      <button type="button" aria-pressed="true" aria-controls="nr-first" data-radar="digest-tab" data-value="first">优先选读　${picks.length}</button>
      <button type="button" aria-pressed="false" aria-controls="nr-rest" data-radar="digest-tab" data-value="rest">其他待阅　${rest.length}</button>
      </div>`:'';
    const related=()=>rest.map(({topic,item,status})=>{
      const key=(demo?'sample.':'')+topic.id+'-'+item.seq;
      const time=demo?clock(item.at).slice(0,10):leadDate(item);
      return button('continue-story',`<small>${esc(topic.query)} · ${esc(labels[status])}</small>
        <b>${esc(item.title)}</b><small>${esc(byline(item))} · ${esc(time)}</small>${icon('next',15)}`,key,'nr-related-story');
    }).join('');
    const note=(demo?'公开报道转述 · ':'')+list.length+' 条待阅';
    sheet('续读简报',`${toggle}<div id="nr-first">${entries}</div><div id="nr-rest"${toggle?' hidden':''}>${toggle?'':related()}</div>
      <button class="text" data-act="close">全部追踪</button>`,note);
    // A full library can contain hundreds of pending stories. Render the
    // secondary list only on its first tap, with the lifetime of this sheet.
    if(toggle){
      const extra=$('#nr-rest');
      const control=$('[aria-controls="nr-rest"]');
      control.addEventListener('click',()=>{extra.innerHTML=related();},{once:true});
    }
  }
  function landing(){
    const topics=tracker.list().sort((a,b)=>Number(a.muted)-Number(b.muted)||tracker.unread(b)-tracker.unread(a)||(b.stories[0]?.at||0)-(a.stories[0]?.at||0));
    return `<div class="pagehead"><h1>事件追踪</h1><span class="spacer"></span><button data-act="refresh" class="bare" aria-label="刷新追踪">${icon('refresh')}</button></div>
      <section class="nr-hero"><div><small>${topics.length?'跟进中的话题 · '+topics.length:'跨平台 · 本机分析'}</small>
      <h2>${topics.length?(waiting()?waiting()+' 条未读':'已读到最新'):'接着上次读'}</h2>
      </div>
      <div class="nr-actions">${button('create',icon('plus',16)+'新建追踪','','primary')}${button('paste','添加报道','','secondary')}</div></section>
      ${mobile&&window.NewsContinuation&&waiting()?button('continuation',icon('digest',19)+'续读简报<span class="spacer"></span>'+icon('next',15),'','nr-continue'):''}
      ${topics.length?'<div class="nr-list">'+topics.map(row).join('')+'</div>':''}
      <div class="readerHeading"><h2>报道回放</h2><small>公开资料 · 离线示例</small></div>
      <button class="nr-example" data-radar="thread" data-value="single">
        <span class="nr-orbit">${icon('digest',21)}</span>
        <span><b>同一事件，两条线索</b><small>云南亚洲象迁徙 · 切换优先词</small></span>${icon('next',18)}</button>
      ${mobile&&window.NewsContinuation?`<button class="nr-example" data-radar="sample-digest">
        <span class="nr-orbit">${icon('radar',21)}</span>
        <span><b>续读简报</b><small>按个人关注选读，回看前情</small></span>${icon('next',18)}</button>`:''}
      <button class="nr-example" data-radar="trace-demo">
        <span class="nr-orbit">${icon('history',21)}</span>
        <span><b>事件脉络</b><small>神舟二十号乘组返程 · 已关联的前后报道</small></span>${icon('next',18)}</button>
      <button class="nr-example" data-radar="revision">
        <span class="nr-orbit">${icon('share',21)}</span>
        <span><b>分享前核对</b><small>国内生产总值 · 2023 年</small></span>${icon('next',18)}</button>
      <button class="nr-example" data-radar="parcel" data-value="jul">
        <span class="nr-orbit">${icon('radar',21)}</span>
        <span><b>阅读进度对照</b><small>全国快递业务量 · 2025 年</small></span>${icon('next',18)}</button>
      <button class="nr-example" data-radar="example">
        <span class="nr-mini"><i></i><i></i><i></i><i></i></span>
        <span><b>统计口径对照</b><small>国庆出游 · 2025—2026 年</small></span>${icon('next',18)}</button>`;
  }
  // Public facts, paraphrased. Replayed through the same pipeline without changing personal history.
  const trail=[
    ['2021-06-08','people','云南亚洲象迁徙途中，象群暂留晋宁，一头独象离开了队伍。',
      'https://pic.people.com.cn/n1/2021/0608/c1016-32125249-3.html'],
    ['2021-07-07','xinhua','云南亚洲象迁徙中的离群独象已在西双版纳放归。',
      'https://www.xinhuanet.com/2021-07/07/c_1127632682.htm'],
    ['2021-08-11','xinhua','云南亚洲象群在返程中经元江桥抵达南岸。',
      'https://www.xinhuanet.com/politics/2021-08/11/c_1127749498.htm'],
    ['2021-09-11','cctv','云南亚洲象群重返宁洱，进入传统栖息地。',
      'https://news.cctv.com/2021/09/11/ARTItkckoSt5WZbPQye8uNOK210911.shtml']
  ].map(([date,platform,title,url])=>({title,platform,url,status:'direct',at:Date.parse(date+'T00:00:00+08:00')}));
  function thread(spot){
    const demo=core.create();
    const t=demo.start('云南亚洲象',trail[0]);
    demo.ingest(trail.slice(1));
    demo.action(t.id,'focus',spot==='herd'?'象群':'独象');
    filter='unread';replay=t;
    if(state.page!=='radar')return navigate('radar');
    draw();
  }
  function example(){
    const demo=core.create();
    const old={title:'文旅部测算，2025年国庆中秋假期共8天，国内出游合计8.88亿人次。',platform:'mct',
      url:'https://www.mct.gov.cn/whzx/whyw/202510/t20251009_962532.htm',at:Date.parse('2025-10-09T00:00:00+08:00')};
    const later={title:'2026年国庆假期7天，国内出游合计8.26亿人次。文旅部公布的日均出游人次同比增长6.3%。',platform:'mct',
      url:'https://www.mct.gov.cn/whzx/whyw/202610/t20261009_967315.htm',at:Date.parse('2026-10-09T00:00:00+08:00')};
    filter='all';
    replay=demo.start('国庆假期国内出游',old);
    demo.action(replay.id,'attach',later);
    draw();
  }
  const chronology=[
    ['2025-11-04','xinhua','神舟二十号乘组计划于 11 月 5 日返回','两批航天员完成了在轨交接。',
      'https://www.news.cn/20251104/de80c343fdaf40e8b694dacbc30a4eef/c.html'],
    ['2025-11-05','xinhua','原定返程推迟，地面团队评估风险','飞船疑似受到微小空间碎片撞击。',
      'https://www.news.cn/politics/20251105/2d994f7ac8e14350826b8a73cbe7ad5e/c.html'],
    ['2025-11-14','cctv','三名航天员改乘神舟二十一号返回','返回舱于 16 时 40 分在东风着陆场着陆。三名航天员身体状况良好。',
      'https://news.cctv.com/2025/11/14/ARTIrdbhXPRtQKUjqwXhgfct251114.shtml']
  ];
  // Replay two explicit reader confirmations, not inferred matches.
  function traceDemo(){
    const owner=core.create();
    const topic=owner.start('神舟二十号乘组返程');
    for(const [day,platform,title,detail,url] of chronology){
      const previous=topic.stories[0];
      owner.action(topic.id,'attach',{title,platform,detail,url,at:Date.parse(day+'T00:00:00+08:00')});
      if(previous)owner.action(topic.id,'reference',{seq:topic.seq,row:{...previous,origin:'topic'}});
    }
    owner.action(topic.id,'read');
    filter='all';replay=topic;
    draw();
    trace(topic,topic.stories.at(-1));
  }
  function trace(t,selected){
    const {chain,branches}=core.lineage(t,selected,replay?undefined:hidePast);
    if(chain.length<2&&!branches.length)return notify('关联已更新，请重新查看');
    const activeAt=chain.indexOf(selected);
    const used=new Set(chain.map(r=>r.title));
    const cards=chain.map((r,i)=>{
      const title=esc(r.title),visible=i===activeAt;
      const source=replay?stamp(r):r.publishedOn||clock(r.at).slice(0,10)+' 收录';
      const line=window.NewsBrief?.extract([r],r.title,[...used])[0]?.text;
      if(line)used.add(line);
      const text=line||core.readingDetail(r);
      return `<section class="nr-trace-node"${visible?' aria-current="true"':''}>
        <div><small>${esc(source)} · ${esc(byline(r))}</small>${visible?'<b>所选报道</b>':''}</div>
        <h3>${title}</h3>
        ${text&&text.length<=140&&!r.title.includes(text)?'<p>'+esc(text)+'</p>':''}
        ${reference(r)}
      </section>`;
    }).join('');
    const forks=branches.length?`<div class="past-picker"><h3>选择后续</h3>${branches.map(r=>
      button('trace','<b>'+esc(r.title)+'</b>',r.seq)).join('')}</div>`:'';
    sheet('事件脉络',`<div class="nr-trace"><p>${esc(t.query)}</p>${cards}${forks}</div>
      ${activeAt>=0&&activeAt<chain.length-1?button('share','分享前核对',selected.seq,'primary'):''}
      <button class="text" data-act="close">返回时间线</button>`,replay?'公开报道转述 · 已读':'已确认关联');
  }
  function revision(){
    const demo=core.create();
    replay=demo.start('2023 年国内生产总值',{title:'国家统计局初步核算的2023年国内生产总值为1260582亿元。',
      platform:'stats',url:'https://www.stats.gov.cn/xxgk/sjfb/zxfb2020/202401/t20240117_1946639.html',
      at:Date.parse('2024-01-17T00:00:00+08:00')});
    demo.action(replay.id,'attach',{title:'国家统计局结合经济普查结果和核算方法调整，将2023年国内生产总值修订为1294272亿元。',
      platform:'stats',url:'https://www.stats.gov.cn/sj/zxfb/202412/t20241227_1957915.html',
      at:Date.parse('2024-12-27T00:00:00+08:00')});
    filter='all';
    draw();
    preflight(replay,replay.stories[1]);
  }
  // The two October reports contain the same milestone. Standardized paraphrases
  // demonstrate the reading cursor, not similarity between the original headlines.
  const parcels=[
    ['2025-07-10','xinhua','7月9日',1000,'https://www.news.cn/fortune/20250710/39b4c39ba75a4b0db88f0c018adc213a/c.html'],
    ['2025-10-12','post','10月11日',1500,'https://www.spb.gov.cn/gjyzj/c100015/c100016/202510/7c8ef91cbf9947159a16a88c7cb12937.shtml'],
    ['2025-10-12','xinhua','10月11日',1500,'https://www.news.cn/politics/20251012/d19e8dc076a5451bb615dea263ebb04c/c.html'],
    ['2025-12-02','gxpost','11月30日',1800,'https://gx.spb.gov.cn/gxzzyzglj/c106526/c106530/202512/41f23300c8ee4181912d5f8a12473498.shtml']
  ].map(([date,platform,day,total,url])=>({platform,url,at:Date.parse(date+'T00:00:00+08:00'),
    title:`截至2025年${day}，全国快递业务量已突破${total}亿件。`,status:'direct'}));
  function parcel(position){
    const demo=core.create();
    replay=demo.start('全国快递业务量',parcels[0]);
    demo.ingest(parcels.slice(1,3));
    if(position==='oct')demo.action(replay.id,'read');
    demo.ingest(parcels.slice(3));
    filter='all';
    draw();
  }
  function replayPosition(t,unread){
    if(replay&&t.stories.at(-1)?.url===trail[0].url){
      const start=t.stories.at(-1);
      return `<section class="nr-position nr-trail">
        <div class="nr-line"><small>共同起点 · ${stamp(start)}</small>${reference(start)}</div>
        <h2>${esc(start.title)}</h2>
        <div class="nr-line"><b>优先阅读</b><div class="nr-switch">${[['single','独象'],['herd','象群']].map(([id,text])=>
          `<button data-radar="thread" data-value="${id}" aria-pressed="${t.focus===text}">${text}</button>`).join('')}</div></div>
      </section>`;
    }
    if(!replay||t.stories[0]?.url!==parcels[3].url)return '';
    return `<section class="nr-position"><div class="nr-line"><b>上次读到</b>
      <div class="nr-switch">${[['jul','7 月'],['oct','10 月']].map(([id,text])=>
        `<button data-radar="parcel" data-value="${id}" aria-pressed="${(id==='jul')===(t.read===1)}">${text}</button>`).join('')}</div></div>
      <p aria-live="polite">${unread} 条未读 · 10 月两家来源的同一数据已合并</p></section>`;
  }
  const reference=s=>s.url?`<button class="text" data-link="${esc(s.url)}">${core.isTopic(s.url)?'查看话题':core.isSearch(s.url)?'相关搜索':'来源链接'} ${icon('open',13)}</button>`:'';
  const stamp=s=>replay?clock(s.at).slice(0,10):s.platform==='manual'?
    (s.publishedOn?s.publishedOn+' 发布':clock(s.at).slice(0,10)+' 收录'):clock(s.at).slice(5);
  const manualTime=s=>[s.publishedOn?'发布日期 '+s.publishedOn:'',s.at?'收录于 '+clock(s.at):''].filter(Boolean).join(' · ');
  const recordTime=s=>!replay&&s.platform==='manual'?manualTime(s):stamp(s);
  const leadDate=s=>s.publishedOn?'发布日期 '+s.publishedOn:recordTime(s);
  const editDate=(s,id)=>!replay&&s.platform==='manual'?
    button('edit-date',s.publishedOn?'修改发布日期':'补发布日期',id,'nr-date-action'):'';
  const comparisonTitle=(first,second)=>core.uncertainOrder(first,second)?'对照报道':'较晚记录';
  const factReason=(f,uncertain)=>uncertain?f.reason.split('。按天折算')[0]:f.reason;
  function compare(t,s){
    const info=tracker.inspect(t,s);
    if(!info.facts.length){
      const single=window.NewsFacts.changes?.(core.content(s))||[];
      if(single.length)return {...info,baseline:s,facts:single};
    }
    return info;
  }
  function evidence(f,prior,now,t) {
    const single=prior===now;
    const uncertain=!single&&core.uncertainOrder(prior,now);
    const origin=uncertain?'对照':tracker.isUnread(t,now)&&prior.seq===t.read?'上次已读':'此前报道';
    const refs=single?[now]:[prior,now];
    const date=(caption,r)=>esc(caption)+'<time>'+esc(stamp(r))+'</time>';
    return `<section class="nr-fact"><div class="nr-fact-title">${esc(f.metric)} ${label(f.type)}</div>
      <div class="nr-values"><div><small>${single?'调整前':date(origin,prior)}</small><b>${esc(f.before)}</b></div>
      <span>${uncertain?'与':'→'}</span><div><small>${single?'调整后':date('本次报道',now)}</small><b>${esc(f.after)}</b></div></div>
      ${f.type==='changed'&&!f.turn?'':`<p>${esc(factReason(f,uncertain))}</p>`}
      <details><summary>${replay?'核对原句与出处':'核对原句'}</summary>${refs.map((s,i)=>`<blockquote>${esc(i?f.afterQuote:f.beforeQuote)}<br>${reference(s)}</blockquote>`).join('')}</details></section>`;
  }
  function related(t,s,ref){
    if(replay)return '';
    if(s.distinct)return `<div class="nr-line"><small>已分开保留</small>${button('resetReview','撤销',s.seq)}</div>`;
    if(!ref)return '';
    const title=s.sameAs?'已标记为相同进展':'相似报道 · 对照标题';
    return `<section class="nr-similar"><b>${title}</b>
      <p>${esc(ref.title)}</p>
      <small>${esc(byline(ref))} · ${recordTime(ref)}</small> ${reference(ref)}
      <div class="nr-line">${s.sameAs?button('resetReview','撤销标记',s.seq):
        button('same','同一进展，标为已读',s.seq)+button('distinct','分开保留',s.seq)}</div></section>`;
  }
  function item(t,s,index) {
    const info=compare(t,s);
    const displayDetail=core.readingDetail(s);
    const other=(s.sources||[]).map((r,i)=>`<div class="nr-source"><span>${esc(byline(r))}${r.at?' · '+recordTime(r):''}</span>
      ${r.title&&r.title!==s.title?`<p>${esc(r.title)}</p>`:''}${reference(r)}${editDate(r,s.seq+'-'+i)}</div>`).join('');
    const late=s.platform==='manual'?' · 补收记录':tracker.lateCorrection(t,s)?' · 补收修订':' · 早期报道';
    const extra=(s.late?late:'')+(s.also.length?' · 合并 '+s.also.length+' 个来源':'');
    const isNew=tracker.isUnread(t,s);
    const relatedPath=t.stories.some(r=>r.reference?.origin==='topic')&&core.lineage(t,s,replay?undefined:hidePast);
    const traceLink=relatedPath&&(relatedPath.chain.length>1||relatedPath.branches.length)?
      button('trace','事件脉络'+icon('next',14),s.seq,'nr-trace-link'):'';
    const events=info.facts.slice(0,3).map(f=>evidence(f,info.baseline,s,t)).join('');
    const model=info.prediction;
    const explain=model.reasons.length?' 匹配「'+model.reasons.join('」「')+'」':'';
    return `<section data-record="${s.seq}" class="nr-story ${isNew?'nr-unread':''}"><div class="nr-byline">${badge(s.platform)}<span>${esc(byline(s))} · ${leadDate(s)}${extra}</span></div>
      <h3>${esc(s.title)}</h3>${displayDetail?`<p class="nr-detail">${esc(displayDetail)}</p>`:''}
      ${traceLink}${events}${related(t,s,info.related)}
      ${other?`<details class="nr-notes"><summary>合并来源 · ${s.sources.length}</summary>${other}</details>`:''}
      <div class="nr-line">${reference(s)||(!replay&&s.platform==='manual'?button('edit-link','补原文链接',s.seq,'nr-date-action'):'')}${background&&(!replay||t.stories.some(other=>other.at<s.at))?button('backstory',s.reference?'查看前情':'补前情',s.seq):''}<span class="spacer"></span>
        ${button('inspect',label(info.label,!!s.tag)+icon('next',12),s.seq,'nr-reason')}</div>
      ${replay&&s.platform==='stats'&&s.seq===1?button('share','分享前核对',s.seq,'secondary'):''}
      ${!replay?`<div class="nr-line">${button('ignore','不相关',s.seq)}<span class="spacer"></span>${button('share',icon('share',15)+'进展卡',s.seq)}</div>`:''}
      <details class="nr-notes"><summary>分析依据</summary>${editDate(s,s.seq)}${!replay&&s.platform==='manual'&&s.url?button('edit-link','修改出处',s.seq,'nr-date-action'):''}${s.publishedOn?'<p>'+esc(manualTime(s))+'</p>':''}<p>端侧模型 · ${labels[model.label]}${esc(explain)}。${info.check?esc(info.check)+'。':''}</p></details></section>`;
  }
  function detail(t){
    const unread=tracker.unread(t);
    const list=filter==='unread'?tracker.pending(t):t.stories;
    const relevant=filter==='unread'&&t.focus?list.filter(s=>core.focusHit(t,s)).length:0;
    const cursor=list.find(s=>s.seq<=t.read&&!s.sameAs);
    return `<div class="nr-line">${button('home','‹ 全部追踪')}<span class="spacer"></span>
      ${replay?'<small>公开报道转述 · 离线回放</small>':button('manage','管理')}</div>
      <h1>${esc(t.query)}</h1><div class="nr-caption">${replay?(t.focus?'每组按发布日期倒序':'按原文发布日期排列'):(t.muted?'追踪已暂停':t.stories.length+' 条记录 · '+unread+' 条未读')+(t.focus?' · 优先「'+esc(t.focus)+'」':'')+(filter==='all'&&t.stories.some(s=>s.publishedOn)?' · 按记录时间倒序':'')+' · 北京时间'}</div>
      ${replayPosition(t,unread)}
      ${!replay&&core.atCapacity(t)?`<div class="nr-full" role="status"><span>24 条记录均已保留。可取消旧关联，或改选其他主题。</span>${background?button('manage-pins','查看关联'):''}</div>`:''}
      ${replay?'':`<div class="nr-actions">${button('paste',icon('plus',16)+'添加报道','','secondary')}
        ${unread?button('read',icon('check',16)+'读到最新','','primary'):'<button class="primary" data-act="refresh">刷新追踪</button>'}</div>`}
      ${!replay?`<div class="readerTools">${['all','unread'].map(k=>`<button data-radar="filter" data-value="${k}" aria-pressed="${filter===k}">${k==='all'?'完整时间线':'上次之后'}</button>`).join('')}
      <span class="spacer"></span>${web?'':button('lookup','站内检索')}</div>`:''}
      ${list.length?`<div class="nr-timeline">${list.map((s,i)=>
        (relevant&&i===0?`<div class="nr-cursor">优先阅读 · ${relevant} 条</div>`:'')+
        (relevant&&i===relevant?`<div class="nr-cursor">其他待阅 · ${list.length-relevant} 条</div>`:'')+
        ((unread&&s===cursor)?'<div class="nr-cursor">上次读到这里</div>':'')+item(t,s,i)).join('')}</div>`:
        (filter==='unread'?'<div class="nr-empty">已读到最新</div>':'<div class="nr-empty">等待新报道<br>刷新榜单或手动添加报道</div>')}`;
  }
  function page(){
    const t=current();
    return `<div class="nr">${unreadable?'<p role="alert">原追踪记录读取失败，已保留原数据。新记录仅在当前窗口可用。</p>':saving?'':'<p>本次追踪仅在当前窗口保留</p>'}
      ${pending.length?button('incoming','来自其他应用 · '+pending.length+' 条分享待确认','','nr-incoming'):''}
      ${t?detail(t):landing()}</div>`;
  }
  function card(t,s) {
    const info=compare(t,s);
    if(!replay&&info.facts.length&&info.baseline!==s&&(core.excluded(t,info.baseline)||hidePast?.(info.baseline)))
      return selectedQuote(s);
    const uncertain=info.baseline&&info.baseline!==s&&core.uncertainOrder(info.baseline,s);
    return ['【'+t.query+'】',labels[info.label]+(s.tag?' · 手动标注':' · 自动分类'),selectedQuote(s),
      ...info.facts.slice(0,3).map(f=>[f.metric+' '+f.before+(uncertain?' 与 ':' → ')+f.after,f.type==='changed'&&!f.turn?'':factReason(f,uncertain)].filter(Boolean).join('\n')),
      ...(info.facts.length&&s!==info.baseline?['对照报道',selectedQuote(info.baseline)]:[])].join('\n\n');
  }
  const pickDate=r=>r.publishedOn?'发布日期 '+r.publishedOn:'收录于 '+clock(r.at);
  const pickKey=(t,s,row)=>[t.id,s.seq,row?.seq].filter(Boolean).join('-');
  const pickButton=(id,change=false)=>id?button('pick-list',change?'改选对照':'自选对照',id,'nr-pick'):'';
  function picks(t,s,options){
    if(!mobile||replay||!s||options.some(option=>option.linked))return [];
    return tracker.manualOptions(t,s,hidePast).map(row=>({row,manual:true,facts:[],
      reason:'本次自选对照 · '+(s.publishedOn&&row.publishedOn?'两篇报道的关系待核实':'按收录顺序排列，发布先后待核实')}));
  }
  function resolvePick(t,key){
    const [id,from,to]=key.split('-');
    if(replay||!mobile||id!==t?.id)return {};
    const s=t.stories.find(r=>r.seq===Number(from));
    if(!s)return {};
    const options=tracker.followOptions(t,s,hidePast);
    const rows=picks(t,s,options);
    return {s,options,rows,hit:rows.find(item=>item.row.seq===Number(to))};
  }
  function picker(t,s,rows,extra,more=''){
    const manual=rows[0].manual;
    return sheet(manual?'自选对照':'选择对照报道',`
      <div class="nr-compare"><b>所选报道</b>${pickButton(more)}<p>${esc(s.title)}</p>${manual?'<small>'+esc(pickDate(s))+'</small>':''}</div>
      ${manual?'<p class="readerNote">仅用于本次对照，不保存关联。</p>':''}
      <div class="past-picker nr-choose">${rows.map(({row,reason})=>button(manual?'pick-later':'choose-later',
        '<small>'+esc((manual?pickDate(row):leadDate(row))+' · '+byline(row))+'</small><b>'+esc(row.title)+'</b>'+
        (manual?'':'<small>'+esc(reason)+'</small>'),manual?pickKey(t,s,row):s.seq+'-'+row.seq)).join('')}</div>
      ${extra}`);
  }
  function preflight(t,s,target){
    if(!s||!replay&&(core.excluded(t,s)||hidePast?.(s)))return notify('该记录已更新，请重新选择');
    const options=tracker.followOptions(t,s,replay?undefined:hidePast);
    const newer=target?options.find(v=>v.row.seq===target):options.length===1?options[0]:null;
    const shown=newer?[newer]:options;
    const more=picks(t,s,options).some(item=>!shown.some(o=>o.row===item.row))?pickKey(t,s):'';
    if(!newer&&options.length>1)return picker(t,s,options,button('single','仅预览所选报道',s.seq,'secondary'),more);
    if(!newer)return preview(card(t,s),[],{more});
    return reviewPair(t,s,newer,more);
  }
  function reviewPair(t,s,{row,facts,reason,manual,linked},more){
    const source=(r,heading)=>`<section class="nr-compare"><b>${heading}</b>${r===row?pickButton(more,manual):''}
      <p>${esc(core.content({...r,detail:core.readingDetail(r)}))}</p><small>${esc(byline(r))} · ${manual?pickDate(r):r.platform==='manual'?leadDate(r):clock(r.at).slice(0,10)}</small> ${reference(r)}</section>`;
    const note=facts.filter(f=>f.type!=='changed').map(f=>factReason(f,core.uncertainOrder(s,row))).join('。');
    const basis=manual||linked?reason:'系统建议 · '+reason;
    return sheet('分享前核对',`<p class="nr-review-note">${esc(basis)}${replay?' · 公开资料转述':''}</p>
      ${source(s,'所选报道')}${source(row,manual?'自选报道':comparisonTitle(s,row))}
      ${note?`<p class="readerNote">${esc(note)}</p>`:''}
      ${button(manual?'pick-paired':'paired','预览对照稿',manual?pickKey(t,s,row):s.seq+'-'+row.seq,'primary')}
      ${button('single','仅预览所选报道',s.seq,'secondary')}
      <button class="text" data-act="close">返回时间线</button>`);
  }
  function preview(text,records=[],{more='',pair=''}={}){
    const sources=records.map((row,i)=>row.url?
      `<button data-link="${esc(row.url)}">${icon('open',14)}${i?(pair?'自选报道':comparisonTitle(records[0],row)):'所选报道'} · ${core.isSearch(row.url)?'相关搜索':'来源'}</button>`:'').join('');
    const links=sources?`<div class="nr-preview-links">${sources}</div>`:'';
    return sheet('进展卡预览',`${links}<textarea class="editor${records.length?' nr-paired':''}" id="nr-card" aria-label="进展卡正文">${esc(text)}</textarea>
      ${more?`<div id="nr-change">${pickButton(more)}</div><div id="nr-discard" role="alert" hidden>
        <p>改选对照将放弃刚才的编辑。</p>
        ${button('keep-editing','继续编辑','','nr-pick')}${button('discard-edits','放弃修改并改选',more,'nr-pick nr-danger')}</div>`:''}
      ${replay?'<button class="primary" data-act="close">结束预览</button>':
        (mobile?button('send',icon('share',16)+'系统分享',pair,'primary'):'')+button('copy','复制进展卡',pair,'secondary')}`);
  }
  function selectedQuote(row,manual=false){
    const when=replay||row.publishedOn?'发布日期 '+(row.publishedOn||stamp(row)):
      (manual||row.platform==='manual'?'收录日期 ':'记录日期 ')+clock(row.at).slice(0,10)+' 北京时间';
    return [core.content({...row,detail:core.readingDetail(row)}),byline(row)+' · '+when,
      row.url?(core.isSearch(row.url)?'相关搜索 ':'来源 ')+row.url:''].filter(Boolean).join('\n');
  }
  // Keep a wake-up until a slot opens, including intents arriving during the bridge call.
  let needPull=false;
  async function receiveShare(){
    if(!mobile)return;
    needPull=true;
    if(receiving)return;
    receiving=true;
    try{
      while(needPull&&pending.length<8){
        needPull=false;
        const next=await api('takeSharedNews');
        if(next?.text){
          pending.push(next.text);
          if(next.remaining)needPull=true;
        }
      }
    }finally{receiving=false;}
    if(!pending.length)return;
    if(!state.busy&&details()&&!details().childElementCount&&['overview','following','today','radar'].includes(state.page)){
      if(state.page!=='radar')await open();
      else draw();
      compose(true);
    }else notify('分享已收到，前往事件追踪核对');
  }
  function back(){
    if(current()){active='';replay=null;draw();return true;}
    return false;
  }
  let draft='',draftDate='';
  function priorFor(t,s,sample=!!replay,reopen){
    return background?.(s,{topic:t,replay:sample,outlets,reopen,
      keep:sample?null:row=>{
        if(tracker.get(t.id)!==t||!t.stories.includes(s))return false;
        return tracker.action(t.id,'reference',{seq:s.seq,row});
      }});
  }
  async function click(el){
    const {radar:act,value:v}=el.dataset;
    const t=current();
    const s=t?.stories.find(x=>x.seq===Number(v));
    switch(act) {
      case 'home':return open();
      case 'manage-pins':{
        if(!t||replay||!background||!core.atCapacity(t))return draw();
        const links=t.stories.filter(r=>r.reference).reverse();
        return sheet('查看关联',`<p class="readerNote">点选一篇报道，核对前情后可取消关联。</p>
          <div class="past-picker nr-choose">${links.map(r=>button('backstory',
            '<small>'+esc(pickDate(r))+'</small><b>'+esc(r.title)+'</b>',r.seq)).join('')}</div>`);
      }
      case 'continuation':return continuation();
      case 'digest-tab':{
        const drawer=el.closest('.nr-sheet');
        if(!drawer||!['first','rest'].includes(v))return;
        for(const tab of drawer.querySelectorAll('[data-radar="digest-tab"]')){
          const active=tab.dataset.value===v;
          tab.setAttribute('aria-pressed',String(active));
          drawer.querySelector('#nr-'+tab.dataset.value).hidden=!active;
        }
        drawer.scrollTop=0;
        return;
      }
      case 'sample-digest':return sampleDigest();
      case 'continue-past':
      case 'continue-story':{
        const demo=v.startsWith('sample.'),owner=demo?samples:tracker;
        if(!owner)return;
        const [id,seq]=v.replace(/^sample\./,'').split('-'),topic=owner.get(id);
        const row=topic?.stories.find(x=>x.seq===Number(seq));
        if(!row||topic.muted||!owner.isUnread(topic,row)||core.excluded(topic,row)||
           (!demo&&hidePast?.(row)))return continuation(owner);
        if(act==='continue-past')return priorFor(topic,row,demo,()=>continuation(owner));
        if(demo){replay=topic;filter='unread';draw();}
        else await open(id,true);
        const entry=$('.nr-story[data-record="'+row.seq+'"]');
        if(entry){
          entry.setAttribute('tabindex','-1');
          entry.focus({preventScroll:true});
          entry.scrollIntoView({block:'center'});
        }
        return;
      }
      case 'backstory':{
        const clipping=digestItems.get(el);
        if(clipping)return background?.(clipping);
        if(s)return priorFor(t,s);
        return;
      }
      case 'show':{
        const topic=tracker.get(v);
        return open(v,!!topic?.focus&&!!tracker.unread(topic));
      }
      case 'clue':{
        const field=$('#nr-focus');
        if(field){
          field.value=field.value===v?'':v;
          for(const b of details().querySelectorAll('[data-radar="clue"]'))b.setAttribute('aria-pressed',String(b.dataset.value===field.value));
        }
        return;
      }
      case 'filter':filter=v;break;
      case 'lookup':return lookup(t.query.split(/[，,、|]/).map(w=>w.trim()).find(w=>w.length>=2)||t.query);
      case 'example':return example();
      case 'thread':return thread(v);
      case 'trace-demo':return traceDemo();
      case 'trace':if(s)return trace(t,s);return;
      case 'revision':return revision();
      case 'parcel':return parcel(v);
      case 'follows':return navigate('following');
      case 'incoming':draft='';return compose(true);
      case 'skip':pending.shift();locked=false;draft='';source=null;draw();return receiveShare();
      case 'create':locked=false;return newTopic(null,v);
      case 'digest':{
        const item=digestItems.get(el);
        if(!item)return notify('请重新打开简报');
        locked=false;
        return newTopic(item,headline(item));
      }
      case 'track':{
        const item=getStory(v);
        if(!item)return notify('请重新打开报道');
        locked=false;
        return newTopic({title:item.title,detail:item.excerpt,platform:item.platform,url:item.public||item.remote?item.url:'',at:item.updatedAt},
          item.keywords?.[0]||headline(item));
      }
      case 'paste':draft='';return compose();
      case 'review':return review();
      case 'clear-date':case 'use-date':{
        const field=$('#nr-published');
        if(field)field.value=act==='clear-date'?'':core.checkedDate(v);
        return;
      }
      case 'edit-link':case 'save-link':{
        if(replay||s?.platform!=='manual')return notify('该记录已更新，请重新选择');
        if(act==='edit-link')return sheet('原文出处',`<p class="nr-clipping">${esc(s.title)}</p>
          <label class="readerField"><span>原文链接</span>
            <input id="nr-source-link" type="url" autocomplete="off" maxlength="2048"
              placeholder="https://" value="${esc(s.url)}"></label>
          ${button('save-link','保存出处',v,'primary')}`);
        const input=$('#nr-source-link');
        if(!input||!tracker.action(t.id,'sourceLink',{seq:s.seq,url:input.value.trim(),previous:input.defaultValue}))
          return notify('该记录已更新，请重新选择');
        break;
      }
      case 'edit-date':case 'save-date':{
        if(replay||!t)return;
        const [seq,source]=v.split('-').map(Number);
        const owner=t.stories.find(r=>r.seq===seq);
        const row=source===undefined?owner:owner?.sources[source];
        if(row?.platform!=='manual')return notify('该记录已更新，请重新选择');
        if(act==='edit-date'){
          return sheet('原文发布日期',`<p class="nr-clipping">${esc(row.title||owner.title)}</p>
            ${dateInput(row.publishedOn,core.publicationHint(core.content(row)))}
            <p class="readerNote">收录于 ${clock(row.at)} 北京时间 · 修改日期不影响已读状态和收录顺序</p>
            ${button('save-date','保存日期',v,'primary')}`);
        }
        tracker.action(t.id,'publication',{seq,source,publishedOn:readDate()});
        break;
      }
      case 'check-prior':
        if(!source)return;
        return background?.({...source,publishedOn:readDate(),at:Date.now()},
          {topic:tracker.get(choice),draftKeyword:$('#nr-query')?.value,incoming:true,outlets});
      case 'reedit':draftDate=$('#nr-published')?.value||'';compose(locked,true);$('#nr-body').value=draft;$('#nr-target').value=choice;return;
      case 'save':return save();
      case 'manage':
        return sheet('管理追踪',topicInput(t.query)+focusInput(t.stories.at(-1),t.query,t.focus)+
          `<label class="readerField"><span>排除词</span><input id="nr-exclude" value="${esc(t.exclude||'')}" maxlength="64" placeholder="多个词用逗号分隔"></label>
          <p class="readerNote">排除词适用于新增匹配。主动检索在「关注」中单独关闭。</p>`+
          button('rename','保存规则','','primary')+(web?'':button('follows','管理主动检索','','secondary'))+
          button('mute',t.muted?'继续追踪':'暂停追踪','','secondary')+button('end','结束追踪','','text nr-danger'));
      case 'rename':{
        const value=core.validateFocus($('#nr-focus')?.value);
        tracker.action(t.id,'rename',$('#nr-query').value);
        tracker.action(t.id,'focus',value);
        tracker.action(t.id,'exclude',$('#nr-exclude').value);
        recheck();
        if(value&&tracker.unread(t))filter='unread';
        break;
      }
      case 'read':case 'mute':tracker.action(t.id,act);filter='all';break;
      case 'end':return sheet('结束追踪',`<p>移除本机「${esc(t.query)}」及其追踪记录。</p>${button('remove','确认移除','','secondary nr-danger')}`);
      case 'remove':tracker.action(t.id,'end');return open();
      case 'ignore':return sheet('移出此条',`<p>后续忽略相同内容</p>${button('confirmIgnore','确认移出',v,'secondary')}`);
      case 'confirmIgnore':tracker.action(t.id,'ignore',Number(v));break;
      case 'inspect':{
        const info=tracker.inspect(t,s);
        return sheet('报道分类',`<p class="nr-clipping">${esc(s.title)}</p>
          <p>端侧模型 · ${labels[info.prediction.label]}${info.prediction.reasons.length?' · '+esc(info.prediction.reasons.join('、')):''}</p>${info.check?'<p>'+esc(info.check)+'</p>':''}
          ${replay?'':`<h3>调整本条标注</h3><div class="readerTools">
          ${Object.keys(labels).slice(0,5).map(tag=>button('tag',labels[tag],v+'-'+tag,'secondary')).join('')}
          ${button('tag','恢复自动',v+'-reset')}</div>`}`);
      }
      case 'tag':{
        const [seq,tag]=v.split('-');tracker.action(t.id,'tag',{seq:Number(seq),tag});break;
      }
      case 'resetReview':case 'same':case 'distinct':{
        const prior=act==='same'?tracker.inspect(t,s).related:null;
        if(act==='same'&&!prior)return notify('报道已更新，请重新核对');
        tracker.action(t.id,'review',{seq:s.seq,sameAs:prior?.seq,distinct:act==='distinct'});
        if(prior)filter='all';
        break;
      }
      case 'share':return preflight(t,s);
      case 'keep-editing':
        $('#nr-discard').hidden=true;
        $('#nr-change').hidden=false;
        return $('#nr-card').focus();
      case 'discard-edits':case 'pick-list':case 'pick-later':case 'pick-paired':{
        const {s:before,options,rows,hit}=resolvePick(t,v);
        if(!rows?.length||(!hit&&(act==='pick-later'||act==='pick-paired')))return notify('报道已更新，请重新选择');
        if(act==='pick-paired')return preview([hit.reason,'所选报道\n'+selectedQuote(before,true),
          '自选报道\n'+selectedQuote(hit.row,true)].join('\n\n'),[before,hit.row],{pair:v});
        if(act==='pick-later')return reviewPair(t,before,hit,rows.length>1?pickKey(t,before):'');
        const field=$('#nr-card');
        if(act==='pick-list'&&field&&field.value!==field.defaultValue){
          $('#nr-change').hidden=true;
          $('#nr-discard').hidden=false;
          return;
        }
        return picker(t,before,rows,button('share',options.length?'返回建议':'返回预览',before.seq,'secondary'));
      }
      case 'choose-later':{
        const [from,to]=v.split('-').map(Number);
        return preflight(t,t.stories.find(row=>row.seq===from),to);
      }
      case 'single':
        if(!s)return notify('该记录已更新，请重新选择');
        return preview((replay?'公开资料转述\n':'')+selectedQuote(s));
      case 'paired':{
        const [from,to]=v.split('-').map(Number);
        const before=t.stories.find(r=>r.seq===from);
        if(!before)return notify('该记录已更新，请重新选择');
        const newer=tracker.followOptions(t,before,replay?undefined:hidePast).find(v=>v.row.seq===to);
        if(!newer)return preflight(t,before);
        return preview([replay?'公开资料转述':'',newer.reason,'所选报道\n'+selectedQuote(before),
          comparisonTitle(before,newer.row)+'\n'+selectedQuote(newer.row),
          ...newer.facts.filter(f=>f.type!=='changed'||f.turn).map(f=>factReason(f,core.uncertainOrder(before,newer.row)))].filter(Boolean).join('\n\n'),[before,newer.row]);
      }
      case 'send':case 'copy':{
        if(replay)return;
        if(v&&!resolvePick(t,v).hit)return notify('报道已更新，请重新核对');
        const text=$('#nr-card').value.trim();
        if(!text)return notify('请保留分享内容');
        if(act==='send')return api('share',{text});
        return copy(text);
      }
      default:return;
    }
    draw();
  }
  return {page,back,strip,click,digest,setDigestEvidence,ingest,receiveShare,trigger:id=>button('track',icon('radar',15)+'追踪事件',id,'primary')};
};
