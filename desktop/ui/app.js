// NewsRadar · Copyright © 2026 Batch-Li
(() => {
  'use strict';
  const demo = !!window.previewApi;
  const mobile = !!window.mobileApi;
  const charts = !!window.chartApi&&!mobile;
  const web = demo || charts;
  const $ = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const brands = {
    ...window.newsDomestic,
    twitter:'X', reddit:'Reddit', github:'GitHub',
    hackernews:'Hacker News', rss:'RSS', telegram:'Telegram',
    bluesky:'Bluesky', mastodon:'Mastodon', google_news:'Google News',gdelt:'GDELT'
  };
  const paths = {
    radar:'M20.5 9A9 9 0 1 1 15 3.5M16.8 11A5 5 0 1 1 13 7.2M12 12l9-9M12 12h.01',
    overview:'M3 12 12 3l9 9M5 10v11h5v-7h4v7h5V10',
    following:'M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-5-7 5z',
    star:'M12 2 15 9l7 .5-5.5 5 2 7L12 18l-6.5 3.5 2-7-5.5-5L9 9z',
    me:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
    plus:'M4 12h16M12 4v16',
    languages:'M3 5h12M9 3v2M12 5c-1 6-4 9-9 12m2-9c1 4 4 7 7 8m0 5 5-12 5 12m-8-4h6',
    share:'M12 14V2m-4 4 4-4 4 4M8 9H4v12h16V9h-4',
    quick:'M13 2 4 14h7l-1 8 10-13h-8z',
    today:'M4 4h16v16H4z M8 8h8M8 12h3m3 0h2M8 16h8',
    digest:'M12 6c-3-2-7-2-10-1v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1zm0 0v14',
    history:'M3 5v5h5M3 10a9 9 0 1 1 1 7m8-10v6l4 2',
    feeds:'M4 7h9m4 0h3M4 17h3m4 0h9M17 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    push:'M18 8a6 6 0 0 0-12 0c0 5-2 7-3 9h18c-1-2-3-4-3-9M10 21h4',
    settings:'M10 2h4l.6 2.3 2 .9 2.2-1.1 2.8 3-1.4 2.1.7 1.9 2.1.6v3l-2.5.8-.8 1.7.7 2.1-2.5 2.1-2.1-1.1-1.8.5-.9 2H9.7l-.8-2.4-1.9-.9-2 .8-2.2-2.8 1.1-2-.6-1.8-2-.9V10l2.5-.9.9-1.9-.9-2 2.6-2 2 1 1.6-.5zM15.6 12a3.6 3.6 0 1 0-7.2 0 3.6 3.6 0 1 0 7.2 0',
    search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',refresh:'M20 6v5h-5M20 11a8 8 0 1 0-1 5',
    next:'M9 6l6 6-6 6',x:'M6 6l12 12M6 18 18 6',check:'M4 12l5 5L20 6',menu:'M4 6h16M4 12h16M4 18h16',
    open:'M10 5H5v14h14v-5M13 4h7v7m0-7-10 10',chat:'M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-9l-5 3v-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z',
    spark:'M10 3c0 6 3 9 8 9-5 0-8 3-8 9 0-6-3-9-8-9 5 0 8-3 8-9zM19 2v6m-3-3h6',
    copy:'M8 8h12v13H8zM15 4V3H4v13h1',folder:'M3 6h7l2 2h9v12H3z', key:'M14 14a6 6 0 1 0-4-4l-7 7v4h4v-3h3zm3-7h.1'
  };
  const icon = (name,size=18) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
  function badge(id) {
    if(id==='cctv')return icon('search',16);
    return Object.hasOwn(brands,id)?`<span class="badge ${id}" aria-hidden="true"></span>`:'';
  }
  const globalCharts={twitter:'全球趋势',reddit:'热门帖子',github:'每日趋势',hackernews:'首页热门'};
  const domestic=Object.keys(window.newsDomestic);
  const overseasIds=mobile?[...Object.keys(globalCharts),'rss']:Object.keys(brands).filter(id=>!domestic.includes(id));
  const ids=[...domestic,...overseasIds];
  let translation=web?null:window.newsTranslations();
  let autoDue=false,autoBusy=false,autoSource='';
  const overseas=id=>overseasIds.includes(id);
  let showChinese=false, translationPlan;
  const displayText=(item,text)=>showChinese&&overseas(item.platform)?translation.read(text)||text:text;
  function translateButton(){
    if(web||!state.prefs.sources.some(overseas)||(state.source&&!overseas(state.source)))return '';
    return `<button class="bare language" data-act="translate" aria-label="海外翻译" title="海外翻译" aria-busy="${autoBusy}" aria-pressed="${showChinese}">${icon('languages',21)}</button>`;
  }
  const volumes={'精简':[10,3],'标准':[30,6],'扩展':[50,12]};
  const pages={radar:'事件追踪',overview:'今日',following:'关注',me:'我的',saved:'收藏',today:'热榜',quick:'本地速览',digest:'我的简报',history:'历史记录',feeds:'信息源',push:'消息推送',settings:'偏好设置'};
  const presets={
    'DeepSeek':['https://api.deepseek.com','deepseek-flash'],
    'OpenAI':['https://api.openai.com/v1','gpt-4.1-mini'],
    '通义千问':['https://dashscope.aliyuncs.com/compatible-mode/v1','qwen-plus'],
    '自定义':['','']
  };
  const channels={feishu:'飞书',wecom:'企业微信',dingtalk:'钉钉',lark:'Lark',slack:'Slack',discord:'Discord',generic:'通用 Webhook'};
  const state={version:$('meta[name=application-version]')?.content,page:web?'today':'overview',source:'',sort:'rank',query:'',items:[],updated:'',digest:null,history:[],prefs:{},stored:{},busy:false,
    health:{},offline:false,quickText:'',onlyNew:false,compared:false};
  const storyId=item=>item.platform+'|'+item.url;
  let changes,fullListPlace,setupOrigin;
  function startComparison(){
    if(demo){changes=window.newsBoardChanges();return;}
    const key='newsradar.changes.v1';
    let saved=state.boardHistory,writing=Promise.resolve();
    if(mobile||charts){
      try{saved=JSON.parse(localStorage.getItem(key));}catch{}
    }
    changes=window.newsBoardChanges(saved,data=>{
      if(mobile||charts){
        try{localStorage.setItem(key,JSON.stringify(data));}catch{}
      }else{
        writing=writing.then(()=>api('rememberBoards',data)).catch(()=>notify('本次榜单变化仅在当前窗口保留'));
      }
    });
    changes.configure(state.prefs);
  }
  function receive(result,source=''){
    if(source)Object.assign(state,changes.replaceSource(state,source,result));
    else Object.assign(state,result,changes.update(result,state.prefs));
    reader.ingest();
    autoSource=source;
    autoDue=!web&&(!source||overseas(source));
  }
  const dateLabel = (d,week=true)=> d.toLocaleDateString('zh-CN',{month:'long',day:'numeric',...(week?{weekday:'long'}:{})});
  let timer, noticeTimer;
  function notify(text) {
    const feedback=$('.sourceFeedback');
    if(feedback){feedback.textContent=text;return;}
    $('#toast').textContent=text;
    $('#toast').classList.add('show');
    clearTimeout(noticeTimer);
    noticeTimer=setTimeout(()=>$('#toast').classList.remove('show'),4000);
  }
  async function api(action,data={}) {
    if(mobile) return window.mobileApi(action,data);
    if(charts) return window.chartApi(action,data);
    if(demo) return window.previewApi(action,data);
    const res=await window.pywebview.api.invoke(action,data);
    if(!res.ok) throw new Error(res.error);
    const result=res.value;
    if(Array.isArray(result?.prefs?.sources))result.prefs.sources=result.prefs.sources.filter(id=>ids.includes(id));
    if(Array.isArray(result?.items)&&['state','refresh','generate'].includes(action))
      result.items=result.items.filter(item=>ids.includes(item.platform));
    return result;
  }
  function nav(id) {
    const active=state.page===id && !state.source;
    return `<button data-nav="${id}" ${active?'aria-current="page"':''}>${icon(id,19)}${pages[id]}</button>`;
  }
  function side() {
    const sources = list=> list.map(id=>{
      const count=state.items.filter(i=>i.platform===id).length;
      return `<button data-source="${id}" ${state.source===id?'aria-current="page"':''}>${badge(id)}${brands[id]}<small>${charts?count:state.prefs.sources.includes(id)?(count||''): '+'}</small></button>`;
    }).join('');
    const about=`<button class="about" data-act="about" aria-label="关于追闻">追闻 ${esc(state.version)} · Batch-Li</button>`;
    const logo='<div class="wordmark"><img src="icon.svg" alt="" width="34" height="34">追闻</div>';
    if(charts)return `${logo}<div class="side-scroll">${nav('overview')}${nav('following')}${nav('radar')}${nav('today')}${nav('quick')}${nav('saved')}
      <h3>国内平台</h3>${sources(state.prefs.sources)}</div>
      <div class="bottom"><button data-act="demo">${icon('digest')}功能演示</button>
      <button data-act="repo">${icon('open')}GitHub</button>${about}</div>`;
    return `${logo}<div class="side-scroll">${(demo?['today','digest','history']:['overview','following','radar','today','digest','me']).map(nav).join('')}
    <h3>国内平台</h3>${sources(domestic)}
    <h3>海外与订阅</h3>${sources(overseasIds.filter(id=>globalCharts[id]||state.prefs.sources.includes(id)))}</div>
    <div class="bottom">${['feeds','push','settings'].map(nav).join('')}${about}</div>`;
  }
  function refreshButton(source=state.source,inline=false){
    const label=source?'刷新'+brands[source]:'刷新全部';
    return `<button class="${inline?'sourceRefresh':'bare'}" title="${label}" aria-label="${label}" data-act="refresh"
      data-refresh="${source||'all'}">${icon('refresh',inline?17:20)}</button>`;
  }
  function toolbar() {
    return `<header><button class="mobile bare" data-act="menu" aria-label="侧边栏">${icon('menu')}</button>
      <b>${dateLabel(new Date())}</b>
      ${demo?'<button class="demo" data-act="charts">返回热榜 '+icon('open',13)+'</button>':charts?'<button class="demo" data-act="repo">GitHub '+icon('open',13)+'</button>':''}
      <span class="spacer"></span>
      ${['today','overview'].includes(state.page)?translateButton():''}${state.page==='overview'?refreshButton():''}
      ${state.page==='today'?`<label class="search">${icon('search',16)}<input type="search" id="query" aria-label="搜索热点" placeholder="搜索热点" value="${esc(state.query)}"></label>
      ${refreshButton()}`:''}
    </header>`;
  }
  function home() {
    const platform = state.source;
    const enabled=state.prefs.sources.includes(platform);
    const current=state.items.filter(i=>!platform||i.platform===platform);
    const title=platform?brands[platform]:charts?'公开热榜':'今日热榜';
    const stamp=platform&&!demo?state.health[platform]?.time:state.updated;
    const sub=platform?`${current.length} 条动态`:`${new Set(current.map(i=>i.platform)).size} 个来源　·　${current.length} 条热点`;
    return `<section class="banner">
       <h1>${title}</h1>
       <div>${sub}${demo?'　·　示例数据':charts?'　·　北京时间':''}</div>
       ${demo?`<button class="primary" data-act="digest">${icon('digest')}阅读简报</button>`:
         `<section class="actions"><button class="primary" data-nav="quick">${icon('quick')}本地速览</button>
          ${charts?'<button class="secondary" data-act="demo">功能演示</button>':
            `<button class="secondary" data-act="generate">${icon('spark',16)}AI 简报</button>`}</section>`}
      </section>
      ${sourceStatus()}
      <div class="listbar"><h2>${platform?'平台动态':'热点一览'}</h2><span class="muted">${stamp?esc(stamp)+(platform?' 采集':' 更新'):''}</span>${newFilter()}
      ${platform?'<button class="text spacer-left" data-nav="today">全部热点</button>':`<div class="segments" role="group" aria-label="排序"><button data-sort="rank" aria-pressed="${state.sort==='rank'}">相对热度</button><button data-sort="feed" aria-pressed="${state.sort==='feed'}">平台原榜</button></div>`}</div>
      <div id="rows">${platform&&!enabled?blank('feeds','添加订阅','feeds','配置信息源'):rows()}</div>`;
  }
  const healthLabels={direct:'已采集',published:'已发布榜单',delayed:'更新延迟',snapshot:'榜单快照',cached:'本地缓存',partial:'部分更新',empty:'暂无新内容',missing:'未获取',credentials:'凭据不可用'};
  function sourceStatus(panel=false) {
    if(demo||!state.prefs.sources.length)return '';
    const names=state.source&&!panel?[state.source]:state.prefs.sources;
    const counts={};
    const body=names.map(name=>{
      const info=state.health[name]||{};
      const status=info.status||'missing';
      counts[status]=(counts[status]||0)+1;
      const count=state.items.filter(item=>item.platform===name).length;
      return `<div class="statusline"><span class="source">${badge(name)}${brands[name]}</span>
        <small>${count} 条</small><span class="state-${status}">${healthLabels[status]}</span>
        <small class="sourceTime">${esc(info.preciseTime||info.time||'')}</small>${refreshButton(name,true)}</div>`;
    }).join('');
    if(panel)return `<div class="health">${body}</div>`;
    const attention=counts.cached||counts.published||counts.delayed||counts.partial||counts.missing||counts.credentials||state.offline;
    const summary=Object.keys(healthLabels).filter(k=>counts[k]).map(k=>healthLabels[k]+' '+counts[k]).join(' · ');
    return `<details class="health${attention?' attention':''}"><summary>
      ${icon('next',14)}<strong>${state.offline?'上次保存的榜单':'来源状态'}</strong>
      <small>${esc(summary)}</small></summary>${body}</details>`;
  }
  function showSources(scrollTop=0){
    clearTimeout(noticeTimer);
    $('#toast').classList.remove('show');
    const list=sourceStatus(true);
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div>
      <section class="drawer sourcesPanel" role="dialog" aria-label="来源状态" aria-modal="true">
        <div class="detailnav"><h2>来源状态</h2><button class="bare" data-act="close" aria-label="关闭">${icon('x')}</button></div>
        <div class="sourceFeedback" role="status"></div>
        ${list||'<p>请先选择信息源</p>'}
        <button class="primary" data-act="refresh" data-refresh="all" ${list?'':'disabled'}>${icon('refresh')}刷新全部</button>
      </section>`;
    $('.sourcesPanel').scrollTop=scrollTop;
  }
  function readerActions() {
    if(mobile)return `<button class="secondary" data-act="copy" aria-label="复制">${icon('copy',20)}</button>
      <button class="secondary" data-act="share" aria-label="分享">${icon('share',20)}</button>`;
    return `<button class="secondary" data-act="copy">${icon('copy',16)}复制 Markdown</button>`;
  }
  function quickView() {
    if(!state.items.length)return blank('refresh','暂无可读内容','refresh','刷新热榜');
    const limit=state.prefs.limit;
    const seen=new Set(), blocks=[], markdown=[];
    let total=0;
    const order=(a,b)=>a.rank&&b.rank?a.rank-b.rank:a.rank?-1:b.rank?1:b.timestamp-a.timestamp;
    const mdText=value=>String(value).replace(/\s+/g,' ').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/[\\[\]*_`~]/g,'\\$&');
    for(const name of state.prefs.sources){
      const rows=[];
      for(const item of state.items.filter(row=>row.platform===name&&!reader.blocked(row)).sort(order)){
        if(rows.length>=limit)break;
        let url;
        try{url=new URL(item.url);}catch{continue;}
        if(!['http:','https:'].includes(url.protocol)||url.username||url.password||seen.has(url.href))continue;
        seen.add(url.href);
        rows.push({item,url:url.href});
      }
      if(!rows.length)continue;
      const title=brands[name], info=state.health[name];
      const stamp=info?.time?[healthLabels[info.status],info.time].join(' · '):'';
      total+=rows.length;
      const heading=[title,stamp].filter(Boolean).join(' · ');
      markdown.push('## '+heading,'');
      const links=rows.map(({item,url})=>{
        const safe=url.replaceAll('(','%28').replaceAll(')','%29');
        const title=displayText(item,item.title);
        markdown.push('- ['+mdText(title)+']('+safe+')');
        const summary=snippet(item);
        if(summary)markdown.push('  '+mdText(summary));
        return `<li><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title)}${summary?'<span class="storyExcerpt">'+esc(summary)+'</span>':''}</a></li>`;
      }).join('');
      markdown.push('');
      blocks.push(`<h2>${badge(name)}${title}<small>${esc(stamp)}</small></h2><ul>${links}</ul>`);
    }
    if(!total)return blank('refresh','暂无原文链接','refresh','刷新热榜');
    const info=`${blocks.length} 个来源 · ${total} 条 · ${state.updated}${charts?' 北京时间':''}`;
    state.quickText=['# 本地速览','', '> '+info,'',...markdown].join('\n');
    return `<div class="readingtop">${mobile?'<h1>本地速览</h1>':`<button class="text" data-nav="today">${icon('today')}返回热榜</button>`}<span class="spacer"></span>
      ${readerActions()}
      ${charts?'':'<button class="primary" data-act="archive">保存到历史</button>'}</div>
      <article>${mobile?'':'<h1>本地速览</h1>'}<blockquote>${esc(info)}</blockquote>${blocks.join('')}</article>`;
  }
  function blank(symbol,title,action,button) {
    return `<section class="empty">${icon(symbol,40)}<h2>${title}</h2><button class="primary" data-act="${action}">${button}</button></section>`;
  }
  function percentile(relative) {
    return `前 ${Math.ceil(relative.place * 100 / relative.total)}%`;
  }
  const snippet=item=>window.newsExcerpt(item.title,item.detail?displayText(item,item.detail):'');
  function matchingItems(){
    const query=state.query.trim().toLowerCase();
    return state.items.map((item,i)=>({...item,index:i})).filter(item=>
      !reader.blocked(item)&&(!state.source||item.platform===state.source) &&
      [item.title,snippet(item),overseas(item.platform)&&translation?.read(item.title)||'',item.author,brands[item.platform],item.metric].join(' ').toLowerCase().includes(query));
  }
  function visibleItems(){
    return matchingItems().filter(item=>!state.onlyNew||item.added);
  }
  function newFilter(){
    if(demo)return '';
    const n=matchingItems().filter(item=>item.added).length;
    const active=state.onlyNew;
    const known=state.source?state.comparedSources?.includes(state.source):state.compared;
    return `<button class="newFilter" data-act="only-new" aria-pressed="${active}" aria-label="只看新增，共 ${n} 条"
      title="与上次有效榜单相比，新上榜的内容" ${!active&&!known?'hidden':''} ${!active&&!n?'disabled':''}>
      <span>${active?icon('check',15):''}新增 ${n}</span></button>`;
  }
  function mark(item,showMove){
    if(item.added)return '<span class="newMark">新上榜</span>';
    if(!showMove||!item.move)return '';
    const up=item.move>0;
    return `<span class="rankMove" aria-label="${up?'上升':'下降'} ${Math.abs(item.move)} 位">${up?'↑':'↓'} ${Math.abs(item.move)} 位</span>`;
  }
  function rows() {
    const query=state.query.trim();
    const items=visibleItems().map(item=>({...item,title:displayText(item,item.title),excerpt:snippet(item)}));
    if(!items.length&&state.onlyNew)return blank('today',query?'没有匹配的新增热点':'暂无新增热点','only-new','查看全部');
    if(!items.length) return query?blank('search','没有匹配的热点','clear','清空搜索'):blank('refresh','暂无动态','refresh','刷新热榜');
    const compare=!state.source && state.sort==='rank';
    const share=item=>item.relative?item.relative.place/item.relative.total:2;
    const latest=(a,b)=>b.timestamp-a.timestamp;
    const original=(a,b)=>ids.indexOf(a.platform)-ids.indexOf(b.platform) ||
      (a.rank&&b.rank ? a.rank-b.rank : latest(a,b));
    items.sort(compare?(a,b)=>share(a)-share(b)||(a.relative?original(a,b):latest(a,b)):original);
    return items.map(({index,rank,relative,platform,title,metric,comments},i)=>{
      let section='';
      if(compare&&!relative&&(!i||items[i-1].relative))section='<h3 class="divider">最新动态</h3>';
      if(!compare&&!state.source&&(!i||items[i-1].platform!==platform))section=`<h3 class="divider">${brands[platform]}</h3>`;
      const label=compare&&relative?percentile(relative):rank;
      if(mobile)return section+phone.row(items[i],label,compare);
      return section+`<button class="row ${compare&&relative?'ratio':''}" data-item="${index}">
       <span class="num ${compare&&relative?(share(items[i])<=0.1?'hot':''):rank&&rank<=3?'top':''}">${label||icon('history',15)}</span>
       <span class="source">${badge(platform)}<span>${brands[platform]}</span></span>
       <span class="headline">${mark(items[i],!compare)}${esc(title)}${items[i].excerpt?'<span class="storyExcerpt">'+esc(items[i].excerpt)+'</span>':''}</span>
       ${comments.length?`<span class="comment">${icon('chat',14)}${comments.length}</span>`:''}
       <span class="metric">${esc(metric)}</span>${icon('next',15)}
      </button>`;
    }).join('');
  }
  function detail(index) {
    const item=state.items[index];
    if(!demo)reader.mark(item);
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section role="dialog" aria-modal="true" aria-label="热点详情" class="drawer">
      <div class="detailnav"><span class="source">${badge(item.platform)}${brands[item.platform]}</span><button class="bare" aria-label="关闭" data-act="close">${icon('x')}</button></div>
      <h2>${esc(displayText(item,item.title))}</h2>
      ${!web&&overseas(item.platform)?`<button class="text" data-act="translate" data-index="${index}">${icon('languages',17)} ${showChinese&&translation.read(item.title)?'译文与原文':'译为中文'}</button>`:''}
      <div class="muted">${mark(item,true)}${[item.rank?'第 '+item.rank+' 名':'',item.author,item.metric,item.time].filter(Boolean).map(esc).join('　·　')}</div>
      ${item.relative?`<div class="basis"><strong>${percentile(item.relative)}</strong><span>${esc(item.relative.basis)}</span></div>`:''}
      ${item.detail?`<p>${esc(displayText(item,item.detail))}</p>`:''}
      ${demo?'':`<button class="text" data-link="${esc(item.url)}">${reader.sourceAction(item.url,charts?'打开来源':'查看原文')} ${icon('open',16)}</button>`}
      ${demo?'':reader.controls(item)}
      ${item.comments.length?`<h3>评论摘选</h3>${item.comments.map(c=>`<blockquote>${esc(c.text)}<small>${c.likes!=null?esc(c.likes)+' 赞':''}</small></blockquote>`).join('')}
      ${item.discussion&&!demo?`<button class="text" data-link="${esc(item.discussion)}">查看讨论 ${icon('open',16)}</button>`:''}`:''}
    </section>`;
    $('#modal button').focus();
  }
  function historyPage() {
    if(!state.history.length) return blank('history','暂无历史简报','generate','生成简报');
    return `<div class="pagehead"><h1>历史记录</h1>${web||mobile?'':`<button class="secondary" data-act="folder">${icon('folder')}打开文件夹</button>`}</div>
      ${demo?'':`<label class="search archive-search">${icon('search',16)}<input type="search" id="archiveQuery" maxlength="200" aria-label="搜索历史记录" placeholder="搜索正文、日期或简报类型"></label>`}
      <div class="group" id="archiveRows">${historyRows(state.history)}</div>`;
  }
  function historyRows(entries) {
    if(!entries.length)return '<div class="actionrow">没有匹配的简报</div>';
    return entries.map(entry=>{
        const date=new Date(entry.time);
        return `<button class="issue" data-read="${esc(entry.id)}">${icon(entry.kind==='quick'?'quick':'digest',22)}<span>${esc(entry.title||dateLabel(date)+' 每日简报')}<small>${date.toLocaleString('zh-CN',{hour12:false})}</small></span>${icon('next',16)}</button>`;
      }).join('');
  }
  function reading() {
    const issue=state.digest;
    if(!issue) return mobile?phone.emptyDigest():blank('digest','第一份简报','generate',state.stored.key?'生成简报':'连接模型');
    return `<div class="readingtop"><button class="text" data-nav="history">${icon('history')}历史记录</button><span class="spacer"></span>
      ${readerActions()}
      ${demo?'':`<button class="primary" data-act="generate">${icon('spark',16)}${mobile&&state.stored.key?'后台分析':'生成简报'}</button>`}</div>
      ${web?'':reader.issueTools()}
      ${issue.selection?`<p class="selection">${esc(issue.selection)}</p>`:''}
      <article>${issue.html}</article>`;
  }
  function options(choices,value) {
    return Object.entries(choices).map(([key,label])=>`<option value="${esc(key)}" ${key===value?'selected':''}>${esc(label)}</option>`).join('');
  }
  function field(key,label,placeholder='',type='text') {
    const secret=type==='password';
    const hint=secret?(demo?'示例模式':state.stored[key]?'已保存，输入可更新':placeholder):placeholder;
    const attrs=`name="${key}" autocomplete="off" spellcheck="false" placeholder="${esc(hint)}"`;
    return `<label class="field"><span>${label}</span>${type==='area'?`<textarea ${attrs}>${esc(state.prefs[key])}</textarea>`:
    `<input ${attrs} type="${type}" ${secret&&demo?'disabled':''} value="${secret?'':esc(state.prefs[key])}">`}</label>`;
  }
  function toggle(key,label,checked=state.prefs[key]) {
    return `<label class="toggle">${label}<input type="checkbox" name="${key}" role="switch" ${checked?'checked':''}></label>`;
  }
  function slider(key,label,min,max) {
    const value=state.prefs[key];
    return `<label class="field range"><span>${label}</span><input type="range" name="${key}" min="${min}" max="${max}" value="${value}"><output>${value}</output></label>`;
  }
  function select(key,label,choices,value) {
    return `<label class="field"><span>${label}</span><select name="${key}">${options(choices,value)}</select></label>`;
  }
  function preferences() {
    const p=state.prefs;
    const preset=Object.keys(presets).find(k=>presets[k][0]===p.endpoint)||'自定义';
    return `<h2>模型服务</h2><div class="group">
      ${select('preset','服务预设',Object.fromEntries(Object.keys(presets).map(k=>[k,k])),preset)}
      ${field('endpoint','Base URL','https://api.example.com/v1')}
      ${field('model','模型名称','模型 ID')}
      ${field('key','API Key','粘贴密钥','password')}
      <div class="actionrow"><small>OpenAI 兼容接口</small>${demo?'':`<button type="button" data-act="test" class="secondary">测试连接</button>`}</div></div>
    ${web?'':`<h2>海外翻译</h2><div class="group">
      ${select('autoTranslate','公开榜单',{ask:'首次确认',on:'自动翻译',off:'手动翻译'},p.autoTranslate||'ask')}
      <div class="actionrow"><small>自动翻译将新标题发送至所选模型，按接口用量计费。自定义订阅由你手动翻译。</small></div></div>`}
    <h2>个性化</h2><div class="group">
    <div class="actionrow">内容量<div class="segments" role="group" aria-label="内容量">
    ${Object.entries(volumes).map(([name,[take,limit]])=>
      `<button type="button" data-volume="${name}" aria-pressed="${take===p.take&&limit===p.limit}">${name}</button>`).join('')}
    </div></div>
    ${slider('take','每个来源读取上限',1,50)}${slider('limit','每个来源入选上限',1,20)}${slider('threshold','最低评分',0,10)}
    ${mobile?'':toggle('comments','B 站与 Reddit 评论')}</div>${web?'':reader.preferences()}`;
  }
  function feeds() {
    const p=state.prefs;
    const extras={
      twitter:()=>field('xUsers','账号','多个账号用逗号分隔')+field('xKeywords','关键词','多个关键词用逗号分隔')+field('apify','Apify Token','采集凭据','password')+toggle('xReplies','采集热门回复')+'<small>启用后，刷新将按 Apify 用量计费。</small>',
      reddit:()=>field('reddit','版块','technology, LocalLLaMA')+field('redditUsers','用户','用户名，逗号分隔'),
      github:()=>field('github','仓库发布','owner/repo'),
      rss:()=>field('rss','订阅地址','每行一个地址，默认 BBC World','area'),
      telegram:()=>field('telegram','公开频道','默认 telegram'),bluesky:()=>field('bluesky','账号','默认 bsky.app'),
      mastodon:()=>field('mastodon','账号','user@mastodon.social'),google_news:()=>field('google','关键词'),gdelt:()=>field('gdelt','关键词')
    };
    if(mobile){
      extras.twitter=()=>field('xFeed','公开 RSS 地址','https://');
      extras.reddit=()=>field('reddit','版块','多个版块用逗号分隔');
      extras.github=()=>field('github','仓库发布','owner/repo');
    }
    function choices(id){
      if(!globalCharts[id])return extras[id]?.()||'';
      if(id==='hackernews'&&mobile)return '';
      const saved={twitter:mobile?p.xFeed:p.xUsers||p.xKeywords,reddit:p.reddit||p.redditUsers,github:p.github};
      const custom={twitter:mobile?'自定义 RSS':'账号与关键词',reddit:mobile?'指定版块':'版块与用户',github:'仓库发布',hackernews:'热门与评论'};
      const standard=p.publicFeeds?p.publicFeeds.includes(id):!saved[id]||!p.sources.includes(id);
      return select('mode-'+id,'内容',{public:globalCharts[id],custom:custom[id]},standard?'public':'custom')+
        `<div class="customSource" ${standard?'hidden':''}>${extras[id]?.()||''}</div>`;
    }
    function group(list) {
      return `<div class="group">${list.map(id=>`<div id="feed-${id}" class="feed">${toggle('feed-'+id,`<span class="source">${badge(id)}${brands[id]}</span>`,p.sources.includes(id))}
        <div class="sub">${choices(id)}</div></div>`).join('')}</div>`;
    }
    return '<h2>国内平台</h2>'+group(domestic)+
      '<h2 class="international">海外与订阅<button type="button" class="text" data-act="enable-global">开启四个热榜</button></h2>'+group(overseasIds);
  }
  function syncGlobal(){
    const button=$('[data-act="enable-global"]');
    if(!button)return;
    const enabled=Object.keys(globalCharts).every(id=>
      $('[name=feed-'+id+']').checked&&$('[name=mode-'+id+']')?.value!=='custom');
    button.disabled=enabled;
    button.textContent=enabled?'已全选':'开启四个热榜';
  }
  function delivery() {
    if(mobile)return `<h2>群机器人</h2><div class="group">${toggle('webhook','Webhook')}
      ${select('platform','平台',channels,state.prefs.platform)}${field('hook','Webhook URL','粘贴机器人地址','password')}</div>
      <h2>系统分享</h2><div class="group"><div class="actionrow">在速览或简报中点击「分享」，选择接收应用。</div></div>`;
    return `<h2>群机器人</h2><div class="group">${toggle('webhook','Webhook')}
      ${select('platform','平台',channels,state.prefs.platform)}${field('hook','Webhook URL','粘贴机器人地址','password')}</div>
      <h2>邮件</h2><div class="group">${toggle('email','邮件推送')}${field('smtp','SMTP 服务器')}${field('port','端口','','number')}${field('sender','发件人','邮箱地址','email')}${field('password','邮箱授权码','粘贴授权码','password')}${field('recipient','收件人','邮箱地址','email')}</div>
      <h2>微信</h2><div class="group">${toggle('wechat','微信推送')}<div class="actionrow"><small>${state.connected?'微信已连接':'iLink 机器人'}</small>${demo?'':`<button type="button" class="secondary" data-act="connect">${state.connected?'重新连接':'扫码连接'}</button>`}</div></div>`;
  }
  function formPage() {
    const back=setupOrigin?`<button type="button" data-act="back-to-task" class="text backTask">${icon('next',17)}${setupOrigin.intent==='translate'?'返回翻译':'返回简报'}</button>`:'';
    return `<form id="prefs"><div class="pagehead">${back||'<h1>'+pages[state.page]+'</h1>'}<button class="primary" type="submit">${demo?'应用预览':'保存设置'}</button></div>
      ${{settings:preferences,feeds,push:delivery}[state.page]()}</form>`;
  }
  function formData() {
    const prefs={...state.prefs}, secrets={};
    all('#prefs input, #prefs select, #prefs textarea').forEach(input=>{
      const key=input.name;
      if(input.type==='password') { if(input.value&&!demo) secrets[key]=input.value; }
      else if(key in prefs) prefs[key]=input.type==='checkbox'?input.checked:['number','range'].includes(input.type)?Number(input.value):input.value.trim();
    });
    if(state.page==='feeds') {
      prefs.sources=ids.filter(id=>$(`[name=feed-${id}]`).checked);
      prefs.publicFeeds=Object.keys(globalCharts).filter(id=>$('[name=mode-'+id+']')?.value!=='custom');
      if(prefs.publicFeeds.includes('twitter')||!prefs.sources.includes('twitter'))delete secrets.apify;
      if(prefs.sources.includes('github')&&!prefs.publicFeeds.includes('github')&&!prefs.github?.trim())throw new Error('请填写仓库名。');
      if(!prefs.sources.length) throw new Error('请至少选择一个信息源。');
    }
    if(state.page==='settings'&&!web&&prefs.autoTranslate==='on'&&
        (prefs.endpoint!==state.prefs.endpoint||prefs.model!==state.prefs.model)&&state.prefs.autoTranslate==='on'){
      prefs.autoTranslate='ask';
    }
    return {prefs,secrets};
  }
  const radar=window.newsRadarUI({state,api,mobile,web,esc,brands,badge,icon,draw,navigate,notify,copy,
    background:mobile&&window.newsContextUI?(...args)=>reader.background(...args):null,
    hidePast:item=>reader.hidePast(item),
    lookup:query=>reader.lookup(query),getStory:id=>reader.getStory(id),recheck:()=>reader.ingest()});
  const reader=window.newsReader({radar,state,api,task,mobile,web,esc,brands,badge,icon,draw,navigate,notify,
    translate:text=>translation?.read(text),visibleItems,generate,channels,showSources,healthLabels,field,toggle});
  const phone=mobile?window.phoneLayout({state,icon,badge,esc,brands,rows,refreshButton,healthLabels,historyRows,translateButton,newFilter,mark,notify}):null;
  function draw() {
    const views={radar:radar.page,overview:reader.overview,following:reader.following,me:reader.me,saved:reader.saved,today:home,quick:quickView,digest:reading,history:historyPage,settings:formPage,feeds:formPage,push:formPage};
    if(mobile)phone.draw(views);
    else $('#root').innerHTML=`<aside>${side()}</aside><div class="veil" data-act="menu"></div><main>${toolbar()}<div class="scroll"><div class="content ${state.page}">${views[state.page]()}</div></div></main><div id="modal"></div>`;
    if(!web&&state.page==='digest'&&state.digest)radar.digest($('.digest article'));
    if(state.page==='feeds')syncGlobal();
    if(autoDue)queueMicrotask(maybeTranslate);
  }
  function progress(info) {
    if(!state.busy) return;
    const modal=$('#modal');
    const key=JSON.stringify(info);
    if(modal.dataset.key===key) return;
    modal.dataset.key=key;
    modal.innerHTML=`<div class="shade"></div><section class="prompt" role="dialog" aria-modal="true">
     ${info.qr?`<img width="220" height="220" alt="微信登录二维码" src="${esc(info.qr)}">`:info.verify?'':'<span class="spinner"></span>'}
     <h2>${esc(info.label)}</h2>
     ${info.verify?'<input id="verify" aria-label="微信验证码" inputmode="numeric"><button class="primary" data-act="code">确认</button>':''}
     ${info.publishing||web?'':'<button class="text" data-act="cancel">取消</button>'}</section>`;
  }
  async function task(label,name,data) {
    if(state.busy) throw new Error('正在处理上一项任务');
    state.busy=true;
    progress({label});
    if(!web) timer=setInterval(async()=>{
      try{const info=await api('progress'); if(info.label)progress(info);}catch{}
    },450);
    try {return await api(name,data);}
    finally {
      clearInterval(timer);state.busy=false;$('#modal').innerHTML='';$('#modal').dataset.key='';
      if(mobile&&pendingNotification)setTimeout(()=>openNotification(),0);
    }
  }
  // Anchor to a story, not its index. A refresh can reorder every row.
  function readingPlace(){
    const scroll=$('.scroll');
    if(state.page!=='today'||!scroll?.scrollTop)return null;
    const top=scroll.getBoundingClientRect().top+($('.switches')?.offsetHeight||0);
    const nodes=all('#rows [data-item]');
    const index=nodes.findIndex(el=>el.getBoundingClientRect().bottom>top);
    if(index<0)return null;
    const keys=nodes.map(el=>storyId(state.items[el.dataset.item]));
    return {keys,index,offset:nodes[index].getBoundingClientRect().top-top,scroll:scroll.scrollTop};
  }
  function restorePlace(place){
    if(!place||state.page!=='today')return;
    const scroll=$('.scroll');
    const targets=new Map(all('#rows [data-item]').map(el=>[storyId(state.items[el.dataset.item]),el]));
    const {keys,index,offset}=place;
    for(let n=0;n<keys.length;n++){
      const el=targets.get(keys[index+n])||targets.get(keys[index-n]);
      if(!el)continue;
      const top=scroll.getBoundingClientRect().top+($('.switches')?.offsetHeight||0);
      const shift=n?0:Math.max(offset,1-el.offsetHeight);
      scroll.scrollTop+=el.getBoundingClientRect().top-top-shift;
      return;
    }
    scroll.scrollTop=place.scroll;
  }
  function toggleNew(){
    if(!state.onlyNew)fullListPlace=readingPlace();
    state.onlyNew=!state.onlyNew;
    draw();
    if(!state.onlyNew){restorePlace(fullListPlace);fullListPlace=null;}
    if(!mobile)$('.newFilter')?.focus({preventScroll:true});
  }
  let pendingCharts;
  const translationKey='newsradar.publicTranslations.v1';
  function restoreTranslations(){
    if(web||state.prefs.autoTranslate!=='on')return;
    let saved=state.publicTranslations;
    if(mobile){try{saved=JSON.parse(localStorage.getItem(translationKey));}catch{}}
    const age=Date.now()-saved?.at;
    if(age>=0&&age<86400000)translation.restore(saved.rows);
    showChinese=true;
  }
  function saveTranslations(titles){
    const rows=titles.filter(t=>translation.read(t)).slice(-200).map(t=>[t,translation.read(t)]);
    if(mobile){
      try{localStorage.setItem(translationKey,JSON.stringify({rows,at:Date.now()}));}catch{}
    }else api('rememberTranslations',{rows}).catch(()=>{});
  }
  function updateTitles(){
    reader.ingest();
    if(['overview','following','saved'].includes(state.page)&&!state.busy&&!$('#modal').childElementCount){reader.redraw();return;}
    if(state.page==='today'&&$('#rows')){
      const place=readingPlace();
      $('#rows').innerHTML=rows();
      const filter=$('.newFilter');
      if(filter)filter.outerHTML=newFilter();
      restorePlace(place);
    }else if(state.page==='quick'&&!state.busy&&!$('#modal').childElementCount&&
        !$('[data-act="archive"]')?.disabled){
      const scroll=$('.scroll').scrollTop;
      $('.content.quick').innerHTML=quickView();
      $('.scroll').scrollTop=scroll;
    }
  }
  async function maybeTranslate(){
    if(!autoDue||autoBusy||state.busy||web||!state.stored.key||state.offline)return;
    const p=state.prefs;
    if(p.autoTranslate==='off')return;
    const engine=translation;
    const titles=engine.publicTitles(state.items,p,state.health,changes.publicChart);
    const pending=autoSource?engine.publicTitles(state.items.filter(i=>i.platform===autoSource),p,state.health,changes.publicChart):titles;
    const groups=engine.batches(pending);
    if(!groups.length){autoDue=false;return;}
    if(p.autoTranslate!=='on'){
      if(!['today','overview'].includes(state.page)||$('#modal').childElementCount||$('.phoneSearch'))return;
      autoDue=false;
      $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section class="prompt consent" role="dialog" aria-modal="true" aria-label="海外热榜自动翻译">
        ${icon('languages',28)}<h2>海外热榜自动翻译</h2>
        <p>每次刷新，将海外公开榜单的新标题发给 ${esc(p.model)} 翻译成中文，按接口用量计费。自定义订阅保留手动翻译。</p>
        <button class="primary" data-act="auto-on">开启自动翻译</button>
        <button class="secondary" data-act="auto-off">保持手动翻译</button></section>`;
      return;
    }
    autoDue=false;
    autoBusy=true;
    $('.language')?.setAttribute('aria-busy','true');
    try{
      for(const group of groups){
        if(translation!==engine||autoDue||state.prefs.autoTranslate!=='on')break;
        await engine.translate([group],data=>api('autoTranslate',{...data,model:p.model,endpoint:p.endpoint}));
        if(translation!==engine)break;
        saveTranslations(titles);
        if(showChinese)updateTitles();
      }
    }catch{
      if(translation===engine)notify('自动翻译未完成，可在海外翻译中重试');
    }finally{
      autoBusy=false;
      $('.language')?.setAttribute('aria-busy','false');
      if($('.translationMenu')){
        if(translationPlan.key)reopenStory(translationPlan.key,translationMenu);
        else translationMenu(null);
      }
      if(autoDue)queueMicrotask(maybeTranslate);
    }
  }
  async function chooseAuto(mode){
    if(!$('.consent'))return;
    const prefs={...state.prefs,autoTranslate:mode};
    Object.assign(state,await task('正在保存偏好','save',{prefs,secrets:{}}));
    showChinese=mode==='on';
    autoDue=showChinese;
    const place=readingPlace();
    draw();
    restorePlace(place);
  }
  function translationMenu(index){
    const single=Number.isInteger(index);
    const item=single?state.items[index]:null;
    const selection=single?[item]:visibleItems().filter(i=>overseas(i.platform));
    const texts=single?[item.title,item.detail].filter(Boolean):selection.map(i=>i.title);
    if(!texts.length){notify('当前没有海外标题');return;}
    const groups=translation.batches(texts);
    const count=groups.reduce((n,g)=>n+g.length,0);
    translationPlan={groups,index,key:single?storyId(item):null};
    const cached=texts.some(t=>translation.read(t));
    const label=single?'翻译本条':'翻译 '+count+' 条标题';
    const custom=new Set(selection.filter(i=>!changes.publicChart(i.platform,state.prefs)&&!translation.read(i.title)).map(i=>i.title));
    const info=single?(item.detail&&!translation.read(item.detail)?(translation.read(item.title)?'摘要':'标题和摘要'):'标题'):
      (custom.size?'海外标题（含自定义订阅 '+custom.size+' 条）':'海外公开标题');
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section class="prompt translationMenu" role="dialog" aria-modal="true" aria-label="海外翻译">
      ${icon('languages',28)}<h2>海外翻译</h2>
      ${cached?`<button class="secondary" data-act="translation-toggle">${showChinese?'查看原文':'显示译文'}</button>`:''}
      ${count&&autoBusy?'<p>正在翻译海外热榜</p>':count&&state.stored.key?`<p>将${info}发送至 ${esc(state.prefs.model)} · ${groups.length} 批</p><button class="primary" data-act="translation-start">${label}</button>`:''}
      ${count&&!state.stored.key?'<button class="primary" data-act="translation-settings">连接模型翻译</button>':''}
      ${single?`<button class="secondary" data-act="translation-web">用 Google 翻译标题 ${icon('open',14)}</button>`:''}
      ${!single&&!state.stored.key?'<small>单条标题可在详情中使用网页翻译</small>':''}
      <button class="text" data-act="translation-close">关闭</button></section>`;
  }
  function showTranslation(value){
    const place=readingPlace();
    const key=translationPlan?.key;
    showChinese=value;
    reader.ingest();
    applyCharts();
    draw();
    restorePlace(place);
    if(key)reopenStory(key,detail);
  }
  function reopenStory(key,open){
    const index=state.items.findIndex(item=>storyId(item)===key);
    if(index<0){notify('该条目已离榜');return;}
    open(index);
  }
  async function translateSelection(){
    const {groups}=translationPlan;
    let batch=0;
    try{
      await translation.translate(groups,data=>task('正在翻译 '+(++batch)+' / '+groups.length,'translate',data));
      showTranslation(true);
    }catch(error){
      showTranslation(showChinese||batch>1);
      throw error;
    }
  }
  function applyCharts(){
    if(!pendingCharts)return;
    receive(pendingCharts);
    pendingCharts=null;
  }
  function closeModal(){
    const prior=$('.past-panel');
    if(prior?.returnToArticle){prior.returnToArticle();return;}
    if($('.translationMenu')){showTranslation(showChinese);return;}
    $('#modal').innerHTML='';
    if(state.page==='following'||state.page==='radar')reader.redraw();
    if(autoDue)queueMicrotask(maybeTranslate);
    if(pendingCharts&&['today','overview','following','radar'].includes(state.page)){
      const place=readingPlace();
      applyCharts();
      draw();
      restorePlace(place);
    }
  }
  async function navigate(page,source='',origin=null) {
    applyCharts();
    setupOrigin=origin;
    state.page=page;state.source=source;state.query='';
    state.onlyNew=false;
    fullListPlace=null;
    document.body.classList.remove('expanded');
    if(page==='history'&&!web)state.history=await api('history');
    if(page==='digest'&&!state.digest){
      const entry=state.history.find(e=>e.kind!=='quick');
      if(entry)state.digest=await api('read',{id:entry.id});
    }
    draw();
  }
  async function setupModel(intent){
    const origin={intent,source:state.source,query:state.query,onlyNew:state.onlyNew,
      place:readingPlace(),fullListPlace,key:intent==='translate'?translationPlan.key:null};
    await navigate('settings','',origin);
    $('[name=key]').focus();
  }
  async function resumeTask(){
    const origin=setupOrigin;
    if(origin.intent==='digest'){await navigate('digest');return;}
    setupOrigin=null;
    applyCharts();
    Object.assign(state,{page:'today',source:origin.source,query:origin.query,onlyNew:origin.onlyNew});
    fullListPlace=origin.fullListPlace;
    draw();
    if(!state.items.length)await refresh();
    restorePlace(origin.place);
    if(origin.key)reopenStory(origin.key,translationMenu);
    else translationMenu(null);
  }
  async function refresh(source='') {
    if(source&&!state.prefs.sources.includes(source))throw new Error('请选择已启用的信息源');
    const place=readingPlace();
    const expanded=$('details.health')?.open;
    const scroll=$('.scroll')?.scrollTop||0;
    applyCharts();
    reader.search('',source);
    try{
      const result=await task(source?'正在刷新'+brands[source]:'正在读取热点','refresh',source?{source}:{});
      receive(result,source);
      if(!source&&!web&&!mobile)state.offline=false;
    }catch(error){
      if(error.message==='操作已取消')throw error;
      if(source){
        Object.assign(state,changes.replaceSource(state,source,null));
        reader.ingest();
        throw new Error(brands[source]+' · '+error.message);
      }
      if((charts||mobile)&&!state.items.length){
        state.updated='';
        state.health=Object.fromEntries(state.prefs.sources.map(name=>[name,{status:'missing'}]));
      }else if(!demo){
        state.health=Object.fromEntries(state.prefs.sources.map(name=>[name,{
          ...state.health[name],status:state.items.some(row=>row.platform===name)?'cached':'missing'
        }]));
      }
      state.offline=!!state.items.length;
      state.items=state.items.map(item=>({...item,added:false,move:0}));
      state.compared=false;state.comparedSources=[];
      reader.ingest();
      throw error;
    }finally{
      draw();
      if(expanded&&$('details.health'))$('details.health').open=true;
      if(place&&!expanded)restorePlace(place);
      else if(scroll)$('.scroll').scrollTop=scroll;
    }
  }
  async function generate(deliver=false,mode) {
    if(demo) return navigate('digest');
    if(mobile&&state.analysis?.state==='running'){notify('已有简报正在分析');return;}
    if(!state.stored.key&&(!mobile||deliver))return setupModel('digest');
    if(!state.items.length&&!mobile)await refresh();
    if(!deliver)return reader.plan(mode);
    await runDigest(true);
  }
  let monitor,notificationReady=false,pendingNotification=null,notificationDigest='';
  function watchAnalysis(){
    clearTimeout(monitor);
    phone.analysis();
    if(state.analysis?.state!=='running')return;
    monitor=setTimeout(async()=>{
      try{
        const job=await api('analysis');
        if(job.id!==state.analysis?.id)return;
        if(job.state==='running'){
          state.analysis=job;
          watchAnalysis();
          return;
        }
        const history=await api('history',{query:''});
        state.analysis=job;
        state.history=history;
        phone.analysis();
        if(job.state==='done'){
          reader.analyzed();
          const keep=state.page==='digest'&&(pendingNotification||state.digest?.id===notificationDigest);
          if(!keep)state.digest=null;
          if(state.page==='digest'&&!keep&&!state.busy&&!$('#modal').childElementCount)await navigate('digest');
          else if(state.page==='history'&&!$('#archiveQuery')?.value)draw();
        }
        notify(job.label);
      }catch(error){warn(error);watchAnalysis();}
    },1200);
  }
  // Keep the last tap through startup and foreground tasks. Older asynchronous reads
  // cannot replace a newer notification, even if they finish out of order.
  async function openNotification(target=pendingNotification){
    if(!target)return;
    pendingNotification=target;
    if(!notificationReady||state.busy||target.opening)return;
    target.opening=true;
    try{
      if(target.follows)return await navigate('following');
      const history=await api('history',{query:''});
      if(state.busy||pendingNotification!==target)return;
      const entry=history.find(e=>e.kind!=='quick'&&(!target.id||e.id===target.id));
      if(target.id&&!entry){
        await navigate('history');
        notify('这份简报已不在历史记录中');
        return;
      }
      const digest=entry?await api('read',{id:entry.id}):null;
      if(state.busy||pendingNotification!==target)return;
      state.history=history;
      state.digest=digest;
      notificationDigest=digest?.id||'';
      await navigate('digest');
    }catch(error){if(pendingNotification===target)warn(error);}
    finally{
      target.opening=false;
      if(!state.busy&&pendingNotification===target)pendingNotification=null;
    }
  }
  async function runDigest(deliver) {
    const result=await task('正在准备简报','generate',{deliver,...reader.request()});
    pendingCharts=null;
    if(mobile){
      notificationDigest='';
      const place=readingPlace();
      receive(result);
      draw();
      restorePlace(place);
      watchAnalysis();
      return;
    }
    reader.analyzed();
    result.digest.selection=result.selection;
    receive(result);
    state.offline=false;
    await navigate('digest');
    if(result.delivery)notify(result.delivery);
  }
  async function submit(event) {
    event.preventDefault();
    const data=formData();
    const page=state.page;
    const reload=page==='feeds'||data.prefs.take!==state.prefs.take||data.prefs.comments!==state.prefs.comments;
    const modelChange=state.prefs.endpoint!==data.prefs.endpoint||state.prefs.model!==data.prefs.model;
    const modeChange=state.prefs.autoTranslate!==data.prefs.autoTranslate;
    Object.assign(state,await api('save',data));
    if(!web&&(modelChange||modeChange||page==='feeds')){
      translation=window.newsTranslations();
      if(modelChange||modeChange)saveTranslations([]);
      else restoreTranslations();
      showChinese=state.prefs.autoTranslate==='on';
    }
    if(!web&&page==='settings'&&!setupOrigin){autoSource='';autoDue=true;}
    if(reload){
      changes?.configure(state.prefs,page==='feeds');
      pendingCharts=null;state.items=[];state.updated='';state.health={};state.offline=false;state.compared=false;
    }
    if(setupOrigin){
      notify('模型设置已保存');
      await resumeTask();
      return;
    }
    if(page!=='push'){
      await navigate('today');
      if(!state.items.length)await refresh();
    }else draw();
    notify(demo?'预览已更新':'设置已保存');
  }
  async function copy(value) {
    const text=value??(state.page==='quick'?state.quickText:state.digest.markdown);
    if(mobile){await api('copy',{text});notify('已复制');return;}
    try{await navigator.clipboard.writeText(text);}
    catch{
      const input=document.createElement('textarea');
      input.value=text;document.body.append(input);input.select();
      const ok=document.execCommand('copy');input.remove();
      if(!ok)throw new Error('请在正文中选择文本并复制。');
    }
    notify(value==null?'已复制 Markdown':'已复制');
  }
  async function click(e) {
    const el=e.target.closest('button,a,[data-act]');
    if(!el) return;
    if(el.matches('button[type=submit]'))return;
    e.preventDefault();
    const d=el.dataset;
    if(state.busy&&!['cancel','code'].includes(d.act))return;
    if(d.radar)return radar.click(el);
    if(d.reader)return reader.click(el);
    if(el.matches('article a')){
      const href=el.getAttribute('href')||'';
      if(href.startsWith('#'))document.getElementById(href.slice(1))?.scrollIntoView();
      else if(/^https?:\/\//.test(href)&&!demo){
        if(charts)window.open(href,'_blank','noopener,noreferrer');
        else await api('open',{url:href});
      }
    }else if(d.link&&charts){
      if(/^https:\/\//.test(d.link))window.open(d.link,'_blank','noopener,noreferrer');
    }else if(d.link) await api('open',{url:d.link});
    else if(d.nav){
      if(d.nav==='digest')state.digest=null;
      await navigate(d.nav);
    }
    else if(d.source){
      if(state.prefs.sources.includes(d.source))await navigate('today',d.source);
      else {await navigate('feeds');const row=$('#feed-'+d.source);row.scrollIntoView({block:'center'});row.querySelector('input').focus();}
    }else if(d.sort){state.sort=d.sort;draw();}
    else if(d.volume){
      const [take,limit]=volumes[d.volume];
      $('[name=take]').value=take;
      $('[name=limit]').value=limit;
      syncVolume();
    }
    else if(d.item!==undefined)detail(Number(d.item));
    else if(d.read){state.digest=await api('read',{id:d.read});await navigate('digest');}
    else switch(d.act){
      case 'translate': translationMenu(d.index===undefined?null:Number(d.index));break;
      case 'auto-on': await chooseAuto('on');break;
      case 'auto-off': await chooseAuto('off');break;
      case 'translation-close': showTranslation(showChinese);break;
      case 'translation-start': await translateSelection();break;
      case 'translation-toggle': showTranslation(!showChinese);break;
      case 'translation-settings': await setupModel('translate');break;
      case 'back-to-task': await resumeTask();break;
      case 'only-new': toggleNew();break;
      case 'translation-web':{
        const title=state.items[translationPlan.index].title;
        await api('open',{url:'https://translate.google.com/?sl=auto&tl=zh-CN&op=translate&text='+encodeURIComponent(title)});
        showTranslation(showChinese);
        break;
      }
      case 'enable-global':
        for(const id of Object.keys(globalCharts)){
          const mode=$('[name=mode-'+id+']');
          $('[name=feed-'+id+']').checked=true;
          if(mode){mode.value='public';mode.dispatchEvent(new Event('change',{bubbles:true}));}
        }
        notify('已选中四个公开热榜，保存后生效');
        break;
      case 'platform-health': showSources();break;
      case 'check-update': await phone.checkUpdate();break;
      case 'install-update': await phone.installUpdate();break;
      case 'release-page': await api('open',{url:'https://github.com/Batch-Li/NewsRadar/releases/latest'});break;
      case 'stop-analysis':
        await api('stopAnalysis',{id:state.analysis.id});
        state.analysis=await api('analysis');
        if(state.analysis.state!=='running')notify(state.analysis.label);
        watchAnalysis();
        break;
      case 'focus-search':if(state.page!=='today')await navigate('today');phone.search();break;
      case 'stop-search':applyCharts();state.query='';draw();break;
      case 'menu': document.body.classList.toggle('expanded');break;
      case 'refresh':{
        if(mobile&&state.loading){notify('正在读取最新榜单');break;}
        const source=d.refresh==='all'?'':d.refresh||state.source;
        const panel=el.closest('.sourcesPanel');
        const offset=panel?.scrollTop;
        const scopedItems=()=>source?state.items.filter(i=>i.platform===source):state.items;
        const previous=new Map(scopedItems().map(i=>[storyId(i),i]));
        try{await refresh(source);}finally{if(panel)showSources(offset);}
        if(demo){notify('示例已刷新');break;}
        let added=0,changed=0;
        for(const item of scopedItems()){
          const before=previous.get(storyId(item));
          if(!before)added++;
          else if(before.rank!==item.rank||before.title!==item.title||before.detail!==item.detail)changed++;
          previous.delete(storyId(item));
        }
        const message=added?'新增 '+added+' 条':changed?changed+' 条有变化':previous.size?'榜单已更新':'榜单未变';
        if(source){
          const status=state.health[source]?.status;
          const feedback=['cached','empty','missing','credentials'].includes(status)?healthLabels[status]:
            status&&status!=='direct'?message+' · '+healthLabels[status]:message;
          notify(brands[source]+' · '+feedback);
          break;
        }
        const statuses=Object.values(state.health).map(info=>info.status);
        const fallbacks=statuses.filter(s=>['cached','delayed','snapshot','partial','missing','credentials'].includes(s)).length;
        notify(state.offline?'已显示本地缓存':fallbacks===statuses.length&&fallbacks?'来源未更新，请查看来源状态':
          message+(fallbacks?' · '+fallbacks+' 个来源未更新':''));
        break;
      }
      case 'archive':
        if(!web&&state.page==='quick'&&state.quickText){
          state.history=await task('正在保存速览','archive',{markdown:state.quickText});
          el.disabled=true;el.textContent='已保存';state.digest=null;notify('速览已保存至历史记录');
        }
        break;
      case 'close': closeModal();break;
      case 'cancel': await api('cancel');break;
      case 'demo': location.assign('./demo/');break;
      case 'charts': location.assign('../');break;
      case 'about':
        document.body.classList.remove('expanded');
        $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section class="prompt" role="dialog" aria-modal="true">
          <img width="60" height="60" src="icon.svg" alt=""><h2>追闻 ${esc(state.version)}</h2>
          <p>© 2026 Batch-Li</p>
          ${mobile?'<button class="secondary" data-act="check-update">检查更新</button>':''}
          <button class="secondary" data-act="repo">GitHub · Batch-Li/NewsRadar</button>
          <button class="text" data-act="license">版权与第三方许可</button>
          <button class="primary" data-act="close">完成</button></section>`;
        break;
      case 'license':case 'repo':{
        const url='https://github.com/Batch-Li/NewsRadar'+(d.act==='license'?'/blob/main/COPYRIGHT.md':'');
        if(web)window.open(url,'_blank','noopener,noreferrer');
        else await api('open',{url});
        break;
      }
      case 'share': if(mobile)await api('share',{text:state.page==='quick'?state.quickText:state.digest.markdown});break;
      case 'code': await api('code',{code:$('#verify').value});break;
      case 'folder': await api('folder');break;
      case 'copy': await copy();break;
      case 'digest': state.digest=null;await navigate('digest');break;
      case 'feeds': await navigate('feeds');break;
      case 'generate': await generate();break;
      case 'model-setup':await setupModel('digest');break;
      case 'deliver': await generate(true);break;
      case 'local': await runDigest(false);break;
      case 'clear':state.query='';draw();break;
      case 'connect':state.connected=await task('正在获取二维码','connect');$('[name=wechat]').checked=true;notify('微信已连接，请保存设置。');break;
      case 'test':{
        const data=formData();
        notify(await task('正在测试连接','test',{prefs:data.prefs,key:data.secrets.key}));
        break;
      }
    }
  }
  function change(e) {
    const input=e.target;
    if(input.name?.startsWith('feed-')||input.name?.startsWith('mode-'))syncGlobal();
    if(input.name?.startsWith('mode-')){
      input.closest('.feed').querySelector('.customSource').hidden=input.value==='public';
    }
    if(input.name==='preset'){
      const [endpoint,model]=presets[input.value];
      $('[name=endpoint]').value=endpoint;$('[name=model]').value=model;
      $('[name=key]').value='';
      $('[name=key]').placeholder=demo?'示例模式':endpoint===state.prefs.endpoint&&state.stored.key?'已保存，输入可更新':'粘贴密钥';
    }
    if(['endpoint','smtp','sender','port','platform'].includes(input.name)){
      const key={endpoint:'key',platform:'hook'}[input.name]||'password';
      const secret=$(`[name=${key}]`);
      secret.value='';secret.placeholder=demo?'示例模式':'填写对应凭据';
    }
  }
  function syncVolume() {
    const take=$('[name=take]'), limit=$('[name=limit]');
    for(const slider of [take,limit])slider.nextElementSibling.textContent=slider.value;
    for(const button of all('[data-volume]')){
      const [size,cap]=volumes[button.dataset.volume];
      button.setAttribute('aria-pressed',size===Number(take.value)&&cap===Number(limit.value));
    }
  }
  let archiveTimer;
  function input(e) {
    if(e.target.id==='archiveQuery'){
      const field=e.target,query=field.value;
      clearTimeout(archiveTimer);
      archiveTimer=setTimeout(async()=>{
        if(!field.isConnected)return;
        try{
          const entries=query.trim()?await api('history',{query}):state.history;
          if(field.isConnected&&query===field.value)$('#archiveRows').innerHTML=historyRows(entries);
        }catch(error){warn(error);}
      },220);
    }
    if(e.target.id==='query'){
      state.query=e.target.value;
      if(!state.onlyNew)fullListPlace=null;
      $('#rows').innerHTML=rows();
      const filter=$('.newFilter');
      if(filter)filter.outerHTML=newFilter();
      $('.scroll').scrollTop=0;
    }
    if(['take','limit'].includes(e.target.name))syncVolume();
    else if(e.target.type==='range')e.target.nextElementSibling.textContent=e.target.value;
  }
  function warn(error) {notify(error.message||'操作未完成');}
  async function start() {
    document.addEventListener('click',e=>click(e).catch(warn));
    document.addEventListener('submit',e=>submit(e).catch(warn));
    document.addEventListener('change',change);
    document.addEventListener('input',input);
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape'&&!state.busy){
        if($('#modal')?.childElementCount)closeModal();
        else if(document.body.classList.contains('expanded'))document.body.classList.remove('expanded');
        else if(setupOrigin)resumeTask().catch(warn);
        else if(state.onlyNew)toggleNew();
      }
    });
    try { Object.assign(state,await api('state')); }
    catch(error) {
      $('#root').innerHTML='<section class="empty" style="width:100%"><h2>追闻</h2><p>'+esc(error.message)+'</p><button class="primary" id="retry">重新载入</button></section>';
      $('#retry').onclick=()=>location.reload();
      return;
    }
    window.newsNotice=message=>{
      notify(message);
      api('history').then(entries=>{
        state.history=entries;
        if(state.page==='history'&&!$('#archiveQuery')?.value&&!$('#modal')?.childElementCount)draw();
      }).catch(warn);
    };
    startComparison();
    restoreTranslations();
    reader.init(web?{}:await api('readerLoad').catch(()=>({})));
    state.loading=mobile;
    draw();
    if(window.pendingNotice)window.newsNotice(window.pendingNotice);
    if(state.warning)notify(state.warning);
    if(!mobile)return refresh();
    window.onSharedNews=()=>radar.receiveShare().catch(warn);
    await radar.receiveShare().catch(warn);
    reader.search();
    notificationReady=true;
    await openNotification(pendingNotification||(state.openDigest?{id:state.digestId}:state.openFollows?{follows:true}:null));
    watchAnalysis();
    phone.checkUpdate(true);
    document.addEventListener('visibilitychange',()=>{
      if(!document.hidden)phone.checkUpdate(true);
    });
    try{
      pendingCharts=await api('initial');
    }catch(error){
      if(error.message!=='操作已取消')warn(error);
    }finally{
      state.loading=false;
      const panel=$('.sourcesPanel');
      if(!state.busy&&(!$('#modal').childElementCount||panel)&&
         (['today','overview','following','radar'].includes(state.page)||(state.page==='quick'&&!$('article')))){
        const place=readingPlace();
        const searching=!!$('.phoneSearch');
        applyCharts();
        draw();
        if(searching&&!$('.phoneSearch'))phone.search();
        restorePlace(place);
        if(panel)showSources(panel.scrollTop);
      }
    }
  }
  if(mobile){
    document.body.classList.add('android');
    window.openFollows=()=>openNotification({follows:true});
    window.openLatestDigest=id=>openNotification({id});
    window.mobileBack=()=>{
      if(state.busy){api('cancel');return true;}
      if($('#modal')?.childElementCount){closeModal();return true;}
      if(setupOrigin){resumeTask().catch(warn);return true;}
      if(document.body.classList.contains('expanded')){document.body.classList.remove('expanded');return true;}
      if(document.querySelector('.phoneSearch')){applyCharts();state.query='';draw();return true;}
      if(state.onlyNew){toggleNew();return true;}
      if(state.page==='radar'&&radar.back())return true;
      if(state.page==='push'){navigate('settings');return true;}
      if(state.page==='history'){navigate('digest');return true;}
      if(['settings','feeds','saved'].includes(state.page)){navigate('me');return true;}
      if(state.source||state.query){navigate('today');return true;}
      if(state.page!=='overview'){navigate('overview');return true;}
      return false;
    };
  }
  if(web||mobile)start().catch(warn);
  else window.addEventListener('pywebviewready',()=>start().catch(warn),{once:true});
})();
