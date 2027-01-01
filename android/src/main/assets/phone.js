// Copyright © 2026 Batch-Li
window.phoneLayout=({state,icon,badge,esc,brands,rows,refreshButton,healthLabels,historyRows,translateButton,newFilter,mark,notify})=>{
  const $=selector=>document.querySelector(selector);
  const tabs={overview:'今日',following:'关注',today:'热榜',digest:'简报',me:'我的'};
  function tabbar(){
    const active=({radar:'following',history:'digest',quick:'overview',push:'me',settings:'me',feeds:'me',saved:'me'})[state.page]||state.page;
    return '<nav class="tabbar" aria-label="主导航">'+Object.entries(tabs).map(([key,label])=>
      `<button data-nav="${key}" ${key===active?'aria-current="page"':''}>${icon(key,23)}${label}</button>`).join('')+'</nav>';
  }
  const action=(act,shape,title)=>`<button aria-label="${title}" data-act="${act}">${icon(shape,21)}</button>`;
  function header(){
    return `<header class="phoneTop"><button data-act="about" class="brand"><img src="icon.svg" alt="" width="29" height="29">追闻</button>
      <span class="spacer"></span>${translateButton()}${action('focus-search','search','搜索热点')}${refreshButton()}</header>`;
  }
  function search(){
    $('.phoneTop').innerHTML=`<label class="phoneSearch">${icon('search')}<input type="search" id="query" placeholder="搜索标题、摘要、平台或作者" value="${esc(state.query)}"></label><button data-act="stop-search">取消</button>`;
    $('#query').focus();
  }
  function row(item,label,compare){
    const {index,title,platform,rank,metric,time,author}=item;
    const info=state.health[platform];
    const stale=['partial','cached','snapshot','delayed','published'].includes(info?.status);
    const caption=[brands[platform],stale?healthLabels[info.status]:'',info?.time||time||metric||author].filter(Boolean);
    return `<button class="story" data-item="${index}">
      ${badge(platform)}<span class="storyBody"><span>${esc(title)}</span>${item.excerpt?'<span class="storyExcerpt">'+esc(item.excerpt)+'</span>':''}<small>${mark(item,!compare)}${esc(caption.join('  ·  '))}</small></span>
      ${label?`<span class="position ${compare?'percent':''}">${compare?esc(label):'#'+rank}</span>`:icon('next',15)}
    </button>`;
  }
  function today(){
    const platform=state.source;
    const items=state.items.filter(row=>!platform||platform===row.platform);
    const health=state.health[platform];
    const clock=platform?health?.time:state.updated;
    const status=platform?health?.status:state.latestStatus;
    const labelTime=state.offline||status==='cached'?'缓存':status==='snapshot'?'快照':status==='published'?'已发布榜单':
      status==='delayed'?'更新延迟':clock?'更新':'';
    const label=platform?brands[platform]:'今日热榜';
    const count=state.loading&&!items.length?'正在读取热点…':platform?items.length+' 条动态':new Set(items.map(i=>i.platform)).size+' 个来源 · '+items.length+' 条热点';
    const warn=state.offline||Object.values(state.health).some(r=>['missing','partial','cached','delayed','published'].includes(r.status));
    const list=state.loading&&!items.length?'<div class="loadingRows" role="status" aria-label="更新中">'+'<div></div>'.repeat(5)+'</div>':rows();
    const chips=state.prefs.sources.map(name=>`<button data-source="${name}" aria-pressed="${name===platform}">${brands[name]}</button>`).join('');
    const todayStamp=new Date(Date.now()+8*3600000).toISOString().slice(5,10);
    const shortTime=clock?.startsWith(todayStamp)?clock.slice(6):clock;
    return `<section class="sky">
        <h1>${label}</h1><p>${count}</p>
        <button data-act="platform-health" class="statusLink ${warn?'warn':''}"><i></i>来源状态${shortTime?' · '+esc(shortTime)+' '+labelTime:''}${icon('next',13)}</button>
      </section>
      <div class="switches"><nav class="platforms" aria-label="平台"><button data-nav="today" aria-pressed="${!platform}">全部</button><div class="platformTrack">${chips}</div></nav>
      <div class="sorter">${platform?'<strong>平台原榜</strong>':
        ['rank','feed'].map((key,i)=>`<button data-sort="${key}" aria-pressed="${key===state.sort}">${['相对热度','平台原榜'][i]}</button>`).join('')}
        <span class="spacer"></span>${newFilter()}<button data-act="generate" aria-label="分析当前热榜">${icon('spark',16)}分析</button></div>
      </div><div id="rows">${list}</div>`;
  }
  function emptyDigest(){
    return `<div class="pagehead"><h1>我的简报</h1><button data-nav="history" class="text">${icon('history',18)}历史记录</button></div>
      <section class="firstDigest">${icon('digest',42)}<h2>每日简报</h2>
      <p>合读多方报道，选出想继续追踪的线索。</p>
      <button class="primary" data-act="generate">${icon('spark')}生成简报</button>
      <button class="text" data-radar="thread" data-value="single">体验两条追踪线索</button></section>
      ${state.history.length?`<div class="recent"><h2>最近保存</h2><div class="group">${historyRows(state.history.slice(0,3))}</div></div>`:''}`;
  }
  function analysis(){
    const slot=$('#analysis');
    if(!slot)return;
    const job=state.analysis;
    const active=job?.state==='running';
    slot.hidden=!active;
    if(!active){slot.innerHTML='';return;}
    slot.innerHTML=`<span class="spinner"></span><span>${esc(job.label)}</span><span class="spacer"></span>
      ${job.cancelable?'<button class="text" data-act="stop-analysis">取消</button>':''}`;
  }
  let checking,installing=false;
  function updateBadge(){
    const release=state.release;
    $('.tabbar [data-nav="me"]')?.classList.toggle('hasUpdate',!!release?.available);
    const label=$('[data-update-version]');
    if(label)label.textContent=release?.available?'新版 '+release.version:'v'+state.version;
  }
  function updateSheet(message='',retry=false){
    const release=state.release;
    const available=!!release?.available&&(!message||retry);
    const title=message||(available?'发现新版本':'已是最新版本');
    const size=available?(release.size/1048576).toFixed(1)+' MB':'';
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div>
      <section class="drawer updatePanel" role="dialog" aria-label="软件更新">
        <div class="detailnav"><h2>软件更新</h2>${action('close','x','关闭')}</div>
        <div class="releaseHead"><img src="icon.svg" width="50" height="50" alt="">
          <div><strong>${esc(title)}</strong><small>追闻 ${esc(state.version)}${available?' → '+esc(release.version)+' · '+size:''}</small></div>
        </div>
        ${available&&release.notes?'<p>'+esc(release.notes)+'</p>':''}
        ${available?`<button class="primary" data-act="install-update">${retry?'重新下载':'下载并安装'}</button>
          <button class="secondary" data-link="${esc(release.download)}">浏览器下载正式包 ${icon('open',15)}</button>
          <button class="secondary" data-link="${esc(release.browser)}">备用线路下载 ${icon('open',15)}</button>`:
          message?'<button class="primary" data-act="check-update">重新检查</button>':''}
        ${!available&&message?'<button class="secondary" data-link="https://github.com/Batch-Li/NewsRadar/releases/latest/download/NewsRadar-Android.apk">浏览器下载最新版</button>':''}
        <button class="text" data-act="release-page">查看发布记录 ${icon('open',15)}</button>
      </section>`;
  }
  window.readerUpdateProgress=label=>{
    const button=$('[data-act="install-update"]');
    if(!button)return;
    button.disabled=!!label;
    button.textContent=label||'下载并安装';
  };
  window.readerUpdateFailure=message=>{
    if($('.updatePanel'))updateSheet(message,true);
    else notify(message);
  };
  async function checkUpdate(automatic=false){
    if(installing || (automatic&&checking))return;
    if(!automatic)$('#modal').innerHTML='<div class="shade" data-act="close"></div><section class="prompt" role="status" data-checking><span class="spinner"></span><h2>正在检查更新</h2><button class="text" data-act="close">取消</button></section>';
    if(!checking)checking=window.mobileApi('checkUpdate',{automatic}).finally(()=>{checking=null;});
    try{
      state.release=await checking;
      updateBadge();
      if(!automatic&&$('[data-checking]'))updateSheet();
      else if(automatic&&state.release.available&&!$('#modal').childElementCount&&['today','overview'].includes(state.page)&&!state.busy){
        const seen='newsradar.announced';
        if(localStorage.getItem(seen)!==state.release.version){
          updateSheet();
          localStorage.setItem(seen,state.release.version);
        }
      }
    }catch(error){
      if(!automatic&&$('[data-checking]'))updateSheet(error.message);
    }
  }
  async function installUpdate(){
    if(installing||!state.release?.available)return;
    installing=true;
    const button=$('[data-act="install-update"]');
    button.disabled=true;
    button.textContent='正在下载并校验…';
    try{
      await window.mobileApi('installUpdate',{version:state.release.version});
    }catch(error){
      window.readerUpdateFailure(error.message);
    }finally{
      installing=false;
      button.disabled=false;
      button.textContent='下载并安装';
    }
  }
  function draw(views){
    const page=state.page;
    const extra=page==='settings'?`<h2>更多</h2><div class="group">
      <button class="more" data-nav="push">${icon('push')}消息推送<span class="spacer"></span>${icon('next',15)}</button>
      <button class="more" data-act="check-update">${icon('refresh')}检查更新<span class="spacer"></span><small data-update-version></small>${icon('next',15)}</button>
      <button class="more" data-act="about"><img src="icon.svg" width="24" height="24" alt="">关于追闻<span class="spacer"></span><small>Batch-Li</small>${icon('next',15)}</button></div>`:'';
    $('#root').innerHTML=`<main class="${['feeds','settings','push','history','me'].includes(page)?'grouped':''}">${['today','overview'].includes(page)?header():''}<div class="scroll"><div class="content ${page}">${['feeds','push','settings','history','quick'].includes(page)?`<button class="text" data-nav="${page==='quick'?'overview':page==='history'?'digest':'me'}">‹ 返回</button>`:''}${page==='today'?today():views[page]()}${extra}</div></div></main><div id="analysis" role="status" hidden></div>${tabbar()}<div id="modal"></div>`;
    analysis();
    updateBadge();
    const active=$('.platformTrack [aria-pressed=true]');
    if(active)active.parentElement.scrollLeft=Math.max(0,active.offsetLeft-(active.parentElement.clientWidth-active.offsetWidth)/2);
    if(page==='today'&&state.query)search();
  }
  return {row,draw,search,emptyDigest,analysis,checkUpdate,installUpdate};
};
