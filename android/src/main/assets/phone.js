// Copyright © 2026 Batch-Li
window.phoneLayout=({state,icon,badge,esc,brands,rows,sourceStatus,healthLabels,historyRows})=>{
  const $=selector=>document.querySelector(selector);
  const tabs={today:'热榜',quick:'速览',digest:'简报',feeds:'订阅',settings:'设置'};
  function tabbar(){
    const active=({history:'digest',push:'settings'})[state.page]||state.page;
    return '<nav class="tabbar" aria-label="主导航">'+Object.entries(tabs).map(([key,label])=>
      `<button data-nav="${key}" ${key===active?'aria-current="page"':''}>${icon(key,23)}${label}</button>`).join('')+'</nav>';
  }
  const action=(act,shape,title)=>`<button aria-label="${title}" data-act="${act}">${icon(shape,21)}</button>`;
  function header(){
    return `<header class="phoneTop"><button data-act="about" class="brand"><img src="icon.svg" alt="" width="29" height="29">NewsRadar</button>
      <span class="spacer"></span>${action('focus-search','search','搜索热点')}${action('refresh','refresh','刷新热榜')}</header>`;
  }
  function search(){
    $('.phoneTop').innerHTML=`<label class="phoneSearch">${icon('search')}<input type="search" id="query" placeholder="搜索标题、平台或作者" value="${esc(state.query)}"></label><button data-act="stop-search">取消</button>`;
    $('#query').focus();
  }
  function health(){
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section class="drawer" role="dialog" aria-label="来源状态">
       <div class="detailnav"><h2>来源状态</h2>${action('close','x','关闭')}</div>
       ${sourceStatus()||'<p>正在读取榜单</p>'}
       <button class="primary" data-act="refresh">${icon('refresh')}刷新热榜</button></section>`;
    const details=$('.drawer details');
    if(details)details.open=true;
  }
  function row({index,title,platform,rank,metric,time,author},label,compare){
    const info=state.health[platform];
    const stale=['partial','cached','snapshot'].includes(info?.status);
    const caption=[brands[platform][0],stale?healthLabels[info.status]:'',info?.time||time||metric||author].filter(Boolean);
    return `<button class="story" data-item="${index}">
      ${badge(platform)}<span class="storyBody"><span>${esc(title)}</span><small>${esc(caption.join('  ·  '))}</small></span>
      ${label?`<span class="position ${compare?'percent':''}">${compare?esc(label):'#'+rank}</span>`:icon('next',15)}
    </button>`;
  }
  function today(){
    const platform=state.source;
    const items=state.items.filter(row=>!platform||platform===row.platform);
    const health=state.health[platform];
    const clock=health?.time||state.updated;
    const label=platform?brands[platform][0]:'今日热榜';
    const count=state.loading&&!items.length?'正在读取热点…':platform?items.length+' 条动态':new Set(items.map(i=>i.platform)).size+' 个来源 · '+items.length+' 条热点';
    const warn=state.offline||Object.values(state.health).some(r=>['missing','partial','cached'].includes(r.status));
    const list=state.loading&&!items.length?'<div class="loadingRows" role="status" aria-label="更新中">'+'<div></div>'.repeat(5)+'</div>':rows();
    const chips=['',...state.prefs.sources].map(name=>`<button ${name?'data-source="'+name+'"':'data-nav="today"'} aria-pressed="${name===platform}">${name?brands[name][0]:'全部'}</button>`).join('');
    return `<section class="sky">
        <h1>${label}</h1><p>${count}</p>
        <button data-act="platform-health" class="${warn?'warn':''}">${icon('history',14)}${clock?esc(clock):'来源状态'} ${state.offline||health?.status==='cached'?'缓存':health?.status==='snapshot'?'快照':clock?'更新':''}${icon('next',13)}</button>
      </section>
      <div class="switches"><nav class="platforms" aria-label="平台">${chips}</nav>
      <div class="sorter">${platform?'<strong>平台原榜</strong>':
        ['rank','feed'].map((key,i)=>`<button data-sort="${key}" aria-pressed="${key===state.sort}">${['相对热度','平台原榜'][i]}</button>`).join('')}
        <span class="spacer"></span><button class="statusLink ${warn?'warn':''}" data-act="platform-health"><i></i>来源状态</button></div>
      </div><div id="rows">${list}</div>`;
  }
  function emptyDigest(){
    return `<div class="pagehead"><h1>我的简报</h1><button data-nav="history" class="text">${icon('history',18)}历史记录</button></div>
      <section class="firstDigest">${icon('digest',42)}<h2>每日简报</h2>
      <p>按订阅和评分筛选热点，合并话题并生成摘要。</p>
      <button class="primary" data-act="generate">${icon('spark')}${state.stored.key?'生成简报':'连接模型'}</button>
      <button class="text" data-nav="quick">阅读本地速览</button></section>
      ${state.history.length?`<div class="recent"><h2>最近保存</h2><div class="group">${historyRows(state.history.slice(0,3))}</div></div>`:''}`;
  }
  function draw(views){
    const page=state.page;
    const extra=page==='settings'?`<h2>更多</h2><div class="group">
      <button class="more" data-nav="push">${icon('push')}消息推送<span class="spacer"></span>${icon('next',15)}</button>
      <button class="more" data-act="about"><img src="icon.svg" width="24" height="24" alt="">关于 NewsRadar<span class="spacer"></span><small>Batch-Li</small>${icon('next',15)}</button></div>`:'';
    $('#root').innerHTML=`<main class="${['feeds','settings','push','history'].includes(page)?'grouped':''}">${page==='today'?header():''}<div class="scroll"><div class="content ${page}">${page==='today'?today():views[page]()}${extra}</div></div></main>${tabbar()}<div id="modal"></div>`;
    const active=$('.platforms [aria-pressed=true]');
    if(active)active.parentElement.scrollLeft=Math.max(0,active.offsetLeft-(active.parentElement.clientWidth-active.offsetWidth)/2);
    if(page==='today'&&state.query)search();
  }
  return {row,draw,search,health,emptyDigest};
};
