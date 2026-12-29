(() => {
  'use strict';
  const demo = !!window.previewApi;
  const charts = !!window.chartApi;
  const web = demo || charts;
  const $ = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const brands = {
    weibo:['微博','#ea483c','微'], zhihu:['知乎','#1675ef','知'], bilibili:['B 站','#f2709a','▣'],
    douyin:['抖音','#17181c','♪'], xiaohongshu:['小红书','#ff2846','小红书'],
    twitter:['X','#111216','𝕏'], reddit:['Reddit','#ff5700','r'], github:['GitHub','#282a31','GH'],
    hackernews:['Hacker News','#f56d16','Y'], rss:['RSS','#f79320','◔'], telegram:['Telegram','#24a7e7','➤'],
    bluesky:['Bluesky','#1586fa','B'], mastodon:['Mastodon','#655ee7','m'], google_news:['Google News','#457df4','G'],gdelt:['GDELT','#408a88','D']
  };
  const paths = {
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
  const marks = {
    bilibili:'<path d="M8 5l3 3h2l3-3M5 9h14v10H5zM9 13v2m6-2v2"/>',
    weibo:'<path d="M5 12q4-8 8-6l-.5 3q7-2 6 5c0 6-15 8-15 1q0-2 1-3M16 4q5 0 5 5"/><ellipse cx="11" cy="14.5" rx="3.5" ry="2.5"/>',
    reddit:'<ellipse cx="12" cy="14" rx="8.5" ry="6"/><path d="M12 8l2-5 4 1M8.5 13h.5m6 0h.5M10 16q2 1.5 4 0"/><circle cx="19" cy="4" r="1"/>',
    rss:'<path d="M5 5a14 14 0 0 1 14 14M5 11a8 8 0 0 1 8 8M6 18h.1"/>',
    twitter:'<path d="M5 5h4l10 14h-4zM5 19l6-7m3-2 5-5"/>',
    douyin:'<path stroke-width="3" d="M13 5v11a3.6 3.6 0 1 1-4-3.6M13 4q.6 5 6 5"/>'
  };
  function badge(id) {
    const [,color,initials]=brands[id];
    const mark=marks[id]?`<svg width="95%" height="95%" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${marks[id]}</svg>`:initials;
    return `<span class="badge ${id}" style="background:${color}" aria-hidden="true">${mark}</span>`;
  }
  const ids=Object.keys(brands);
  const volumes={'精简':[10,3],'标准':[30,6],'扩展':[50,12]};
  const pages={today:'今日热榜',digest:'我的简报',history:'历史记录',feeds:'信息源',push:'消息推送',settings:'偏好设置'};
  const presets={
    'DeepSeek':['https://api.deepseek.com','deepseek-flash'],
    'OpenAI':['https://api.openai.com/v1','gpt-4.1-mini'],
    '通义千问':['https://dashscope.aliyuncs.com/compatible-mode/v1','qwen-plus'],
    '自定义':['','']
  };
  const channels={feishu:'飞书',wecom:'企业微信',dingtalk:'钉钉',lark:'Lark',slack:'Slack',discord:'Discord',generic:'通用 Webhook'};
  const state={page:'today',source:'',sort:'rank',query:'',items:[],updated:'',digest:null,history:[],prefs:{},stored:{},busy:false};
  const dateLabel = (d,week=true)=> d.toLocaleDateString('zh-CN',{month:'long',day:'numeric',...(week?{weekday:'long'}:{})});
  let timer, noticeTimer;
  function notify(text) {
    $('#toast').textContent=text;
    $('#toast').classList.add('show');
    clearTimeout(noticeTimer);
    noticeTimer=setTimeout(()=>$('#toast').classList.remove('show'),4000);
  }
  async function api(action,data={}) {
    if(charts) return window.chartApi(action);
    if(demo) return window.previewApi(action,data);
    const res=await window.pywebview.api.invoke(action,data);
    if(!res.ok) throw new Error(res.error);
    return res.value;
  }
  function nav(id) {
    const active=state.page===id && !state.source;
    return `<button data-nav="${id}" ${active?'aria-current="page"':''}>${icon(id,19)}${pages[id]}</button>`;
  }
  function side() {
    const sources = list=> list.map(id=>{
      const count=state.items.filter(i=>i.platform===id).length;
      return `<button data-source="${id}" ${state.source===id?'aria-current="page"':''}>${badge(id)}${brands[id][0]}<small>${charts?count:state.prefs.sources.includes(id)?(count||''): '+'}</small></button>`;
    }).join('');
    const logo='<div class="wordmark"><img src="icon.svg" alt="" width="34" height="34">NewsRadar</div>';
    if(charts)return `${logo}<div class="side-scroll">${nav('today')}
      <h3>国内平台</h3>${sources(state.prefs.sources)}</div>
      <div class="bottom"><button data-act="demo">${icon('digest')}功能演示</button>
      <button data-act="repo">${icon('open')}GitHub</button></div>`;
    return `${logo}<div class="side-scroll">${['today','digest','history'].map(nav).join('')}
    <h3>国内平台</h3>${sources(ids.slice(0,5))}
    <h3>海外与订阅</h3>${sources(ids.slice(5,9))}${sources(ids.slice(9).filter(id=>state.prefs.sources.includes(id)))}</div>
    <div class="bottom">${['feeds','push','settings'].map(nav).join('')}</div>`;
  }
  function toolbar() {
    return `<header><button class="mobile bare" data-act="menu" aria-label="侧边栏">${icon('menu')}</button>
      <b>${dateLabel(new Date())}</b>
      ${demo?'<button class="demo" data-act="charts">返回热榜 '+icon('open',13)+'</button>':charts?'<button class="demo" data-act="repo">GitHub '+icon('open',13)+'</button>':''}
      <span class="spacer"></span>
      ${state.page==='today'?`<label class="search">${icon('search',16)}<input type="search" id="query" aria-label="搜索热点" placeholder="搜索热点" value="${esc(state.query)}"></label>
      <button class="bare" title="刷新热榜" aria-label="刷新热榜" data-act="refresh">${icon('refresh',20)}</button>`:''}
    </header>`;
  }
  function home() {
    const platform = state.source;
    const enabled=state.prefs.sources.includes(platform);
    const current=state.items.filter(i=>!platform||i.platform===platform);
    const title=platform?brands[platform][0]:charts?'公开热榜':'今日热榜';
    const sub=platform?`${current.length} 条动态`:`${new Set(current.map(i=>i.platform)).size} 个来源　·　${current.length} 条热点`;
    return `<section class="banner">
       <h1>${title}</h1>
       <div>${sub}${demo?'　·　示例数据':charts?'　·　北京时间':''}</div>
       ${charts?`<button class="primary" data-act="demo">${icon('digest')}功能演示</button>`:
         `<button class="primary" data-act="${demo?'digest':'generate'}">${icon(demo?'digest':'spark')}${demo?'阅读简报':'生成简报'}</button>`}
      </section>
      ${!web&&!state.stored.key?`<button class="keyline" data-nav="settings">${icon('key')}连接模型<span>填写 API Key</span>${icon('next',16)}</button>`:''}
      <div class="listbar"><h2>${platform?'平台动态':'热点一览'}</h2><span class="muted">${charts&&platform&&current.length?esc(current[0].metric)+' 榜单':state.updated?esc(state.updated)+' 更新':''}</span>
      ${platform?'<button class="text spacer-left" data-nav="today">全部热点</button>':`<div class="segments" role="group" aria-label="排序"><button data-sort="rank" aria-pressed="${state.sort==='rank'}">相对热度</button><button data-sort="feed" aria-pressed="${state.sort==='feed'}">平台原榜</button></div>`}</div>
      <div id="rows">${platform&&!enabled?blank('feeds','添加订阅','feeds','配置信息源'):rows()}</div>`;
  }
  function blank(symbol,title,action,button) {
    return `<section class="empty">${icon(symbol,40)}<h2>${title}</h2><button class="primary" data-act="${action}">${button}</button></section>`;
  }
  function percentile(relative) {
    return `前 ${Math.ceil(relative.place * 100 / relative.total)}%`;
  }
  function rows() {
    const query=state.query.trim().toLowerCase();
    const items=state.items.map((item,i)=>({...item,index:i})).filter(item=>
      (!state.source||item.platform===state.source) &&
      [item.title,item.author,brands[item.platform][0],item.metric].join(' ').toLowerCase().includes(query));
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
      if(!compare&&!state.source&&(!i||items[i-1].platform!==platform))section=`<h3 class="divider">${brands[platform][0]}</h3>`;
      const label=compare&&relative?percentile(relative):rank;
      return section+`<button class="row ${compare&&relative?'ratio':''}" data-item="${index}">
       <span class="num ${compare&&relative?(share(items[i])<=0.1?'hot':''):rank&&rank<=3?'top':''}">${label||icon('history',15)}</span>
       <span class="source">${badge(platform)}<span>${brands[platform][0]}</span></span>
       <span class="headline">${esc(title)}</span>
       ${comments.length?`<span class="comment">${icon('chat',14)}${comments.length}</span>`:''}
       <span class="metric">${esc(metric)}</span>${icon('next',15)}
      </button>`;
    }).join('');
  }
  function detail(index) {
    const item=state.items[index];
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section role="dialog" aria-modal="true" aria-label="热点详情" class="drawer">
      <div class="detailnav"><span class="source">${badge(item.platform)}${brands[item.platform][0]}</span><button class="bare" aria-label="关闭" data-act="close">${icon('x')}</button></div>
      <h2>${esc(item.title)}</h2>
      <div class="muted">${[item.rank?'第 '+item.rank+' 名':'',item.author,item.metric,item.time].filter(Boolean).map(esc).join('　·　')}</div>
      ${item.relative?`<div class="basis"><strong>${percentile(item.relative)}</strong><span>${esc(item.relative.basis)}</span></div>`:''}
      ${item.detail?`<p>${esc(item.detail)}</p>`:''}
      ${demo?'':`<button class="text" data-link="${esc(item.url)}">${charts?'打开来源':'查看原文'} ${icon('open',16)}</button>`}
      ${item.comments.length?`<h3>评论摘选</h3>${item.comments.map(c=>`<blockquote>${esc(c.text)}<small>${c.likes!=null?esc(c.likes)+' 赞':''}</small></blockquote>`).join('')}
      ${item.discussion&&!demo?`<button class="text" data-link="${esc(item.discussion)}">查看讨论 ${icon('open',16)}</button>`:''}`:''}
    </section>`;
    $('#modal button').focus();
  }
  function historyPage() {
    if(!state.history.length) return blank('history','暂无历史简报','generate','生成简报');
    return `<div class="pagehead"><h1>历史记录</h1>${demo?'':`<button class="secondary" data-act="folder">${icon('folder')}打开文件夹</button>`}</div>
      <div class="group">${state.history.map(entry=>{
        const date=new Date(entry.time);
        return `<button class="issue" data-read="${esc(entry.id)}">${icon('digest',22)}<span>${esc(entry.title||dateLabel(date)+' 每日简报')}<small>${date.toLocaleString('zh-CN',{hour12:false})}</small></span>${icon('next',16)}</button>`;
      }).join('')}</div>`;
  }
  function reading() {
    const issue=state.digest;
    if(!issue) return blank('digest','第一份简报','generate','生成简报');
    return `<div class="readingtop"><button class="text" data-nav="history">${icon('history')}历史记录</button><span class="spacer"></span>
      <button class="secondary" data-act="copy">${icon('copy',16)}复制 Markdown</button>
      ${demo?'':`<button class="primary" data-act="generate">${icon('spark',16)}生成简报</button>`}</div>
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
    <h2>个性化</h2><div class="group">
    <div class="actionrow">内容量<div class="segments" role="group" aria-label="内容量">
    ${Object.entries(volumes).map(([name,[take,limit]])=>
      `<button type="button" data-volume="${name}" aria-pressed="${take===p.take&&limit===p.limit}">${name}</button>`).join('')}
    </div></div>
    ${slider('take','每个来源读取上限',1,50)}${slider('limit','每个来源入选上限',1,20)}${slider('threshold','最低评分',0,10)}
    ${toggle('comments','B 站与 Reddit 评论')}</div>`;
  }
  function feeds() {
    const p=state.prefs;
    const extras={
      twitter:()=>field('xUsers','账号','多个账号用逗号分隔')+field('xKeywords','关键词','多个关键词用逗号分隔')+field('apify','Apify Token','采集凭据','password')+toggle('xReplies','采集热门回复')+'<small>启用后，刷新将按 Apify 用量计费。</small>',
      reddit:()=>field('reddit','版块','technology, LocalLLaMA')+field('redditUsers','用户','用户名，逗号分隔'),
      github:()=>field('github','仓库发布','留空使用 Trending，或填 owner/repo'),
      rss:()=>field('rss','订阅地址','每行一个公开地址','area'),
      telegram:()=>field('telegram','公开频道','频道用户名'),bluesky:()=>field('bluesky','账号','name.bsky.social'),
      mastodon:()=>field('mastodon','账号','user@mastodon.social'),google_news:()=>field('google','关键词'),gdelt:()=>field('gdelt','关键词')
    };
    function group(list) {
      return `<div class="group">${list.map(id=>`<div id="feed-${id}" class="feed">${toggle('feed-'+id,`<span class="source">${badge(id)}${brands[id][0]}</span>`,p.sources.includes(id))}
        ${extras[id]?`<div class="sub">${extras[id]()}</div>`:''}</div>`).join('')}</div>`;
    }
    return '<h2>国内平台</h2>'+group(ids.slice(0,5))+'<h2>海外与订阅</h2>'+group(ids.slice(5));
  }
  function delivery() {
    return `<h2>群机器人</h2><div class="group">${toggle('webhook','Webhook')}
      ${select('platform','平台',channels,state.prefs.platform)}${field('hook','Webhook URL','粘贴机器人地址','password')}</div>
      <h2>邮件</h2><div class="group">${toggle('email','邮件推送')}${field('smtp','SMTP 服务器')}${field('port','端口','','number')}${field('sender','发件人','邮箱地址','email')}${field('password','邮箱授权码','粘贴授权码','password')}${field('recipient','收件人','邮箱地址','email')}</div>
      <h2>微信</h2><div class="group">${toggle('wechat','微信推送')}<div class="actionrow"><small>${state.connected?'微信已连接':'iLink 机器人'}</small>${demo?'':`<button type="button" class="secondary" data-act="connect">${state.connected?'重新连接':'扫码连接'}</button>`}</div></div>`;
  }
  function formPage() {
    return `<form id="prefs"><div class="pagehead"><h1>${pages[state.page]}</h1><button class="primary" type="submit">${demo?'应用预览':'保存设置'}</button></div>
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
      if(!prefs.sources.length) throw new Error('请至少选择一个信息源。');
    }
    return {prefs,secrets};
  }
  function draw() {
    const views={today:home,digest:reading,history:historyPage,settings:formPage,feeds:formPage,push:formPage};
    $('#root').innerHTML=`<aside>${side()}</aside><div class="veil" data-act="menu"></div><main>${toolbar()}<div class="scroll"><div class="content ${state.page}">${views[state.page]()}</div></div></main><div id="modal"></div>`;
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
    finally {clearInterval(timer);state.busy=false;$('#modal').innerHTML='';$('#modal').dataset.key='';}
  }
  async function navigate(page,source='') {
    state.page=page;state.source=source;state.query='';
    document.body.classList.remove('expanded');
    if(page==='digest'&&!state.digest&&state.history.length)state.digest=await api('read',{id:state.history[0].id});
    draw();
  }
  async function refresh() {
    const result=await task('正在读取热点','refresh');
    Object.assign(state,result);
    draw();
  }
  async function generate(deliver=false) {
    if(demo) return navigate('digest');
    if(!state.stored.key) {await navigate('settings');$('[name=key]').focus();return;}
    const p=state.prefs;
    const targets=[p.webhook&&channels[p.platform],p.email&&p.recipient,p.wechat&&'微信'].filter(Boolean);
    if(targets.length&&!deliver) {
      $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section class="prompt"><h2>生成简报</h2><p>${targets.map(esc).join(' · ')}</p>
      <button class="primary" data-act="deliver">生成并推送</button><button class="secondary" data-act="local">仅保存到本地</button><button class="text" data-act="close">取消</button></section>`;
      return;
    }
    await runDigest(deliver);
  }
  async function runDigest(deliver) {
    const result=await task('正在准备简报','generate',{deliver});
    Object.assign(state,result);
    await navigate('digest');
    if(result.delivery)notify(result.delivery);
  }
  async function submit(event) {
    event.preventDefault();
    const data=formData();
    const page=state.page;
    const reload=page==='feeds'||data.prefs.take!==state.prefs.take||data.prefs.comments!==state.prefs.comments;
    Object.assign(state,await api('save',data));
    if(reload) {state.items=[];state.updated='';}
    if(page!=='push'){
      await navigate('today');
      if(!state.items.length)await refresh();
    }else draw();
    notify(demo?'预览已更新':'设置已保存');
  }
  async function copy() {
    const text=state.digest.markdown;
    try{await navigator.clipboard.writeText(text);}
    catch{
      const input=document.createElement('textarea');
      input.value=text;document.body.append(input);input.select();
      const ok=document.execCommand('copy');input.remove();
      if(!ok)throw new Error('请在正文中选择文本并复制。');
    }
    notify('已复制 Markdown');
  }
  async function click(e) {
    const el=e.target.closest('button,a,[data-act]');
    if(!el) return;
    if(el.matches('button[type=submit]'))return;
    e.preventDefault();
    const d=el.dataset;
    if(state.busy&&!['cancel','code'].includes(d.act))return;
    if(el.matches('article a')){
      const href=el.getAttribute('href')||'';
      if(href.startsWith('#'))document.getElementById(href.slice(1))?.scrollIntoView();
      else if(/^https?:\/\//.test(href)&&!demo)await api('open',{url:href});
    }else if(d.link&&charts){
      if(/^https:\/\//.test(d.link))window.open(d.link,'_blank','noopener,noreferrer');
    }else if(d.link) await api('open',{url:d.link});
    else if(d.nav)await navigate(d.nav);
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
      case 'menu': document.body.classList.toggle('expanded');break;
      case 'refresh': await refresh();notify(demo?'示例已刷新':'热榜已更新');break;
      case 'close': $('#modal').innerHTML=''; break;
      case 'cancel': await api('cancel');break;
      case 'demo': location.assign('./demo/');break;
      case 'charts': location.assign('../');break;
      case 'repo': window.open('https://github.com/Batch-Li/NewsRadar','_blank','noopener,noreferrer');break;
      case 'code': await api('code',{code:$('#verify').value});break;
      case 'folder': await api('folder');break;
      case 'copy': await copy();break;
      case 'digest': state.digest=null;await navigate('digest');break;
      case 'feeds': await navigate('feeds');break;
      case 'generate': await generate();break;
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
  function input(e) {
    if(e.target.id==='query'){state.query=e.target.value;$('#rows').innerHTML=rows();}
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
      if(e.key==='Escape'&&!state.busy){$('#modal').innerHTML='';document.body.classList.remove('expanded');}
    });
    try { Object.assign(state,await api('state')); }
    catch(error) {
      $('#root').innerHTML='<section class="empty" style="width:100%"><h2>NewsRadar</h2><p>'+esc(error.message)+'</p><button class="primary" id="retry">重新载入</button></section>';
      $('#retry').onclick=()=>location.reload();
      return;
    }
    draw();
    if(state.warning)notify(state.warning);
    await refresh();
  }
  if(web)start().catch(warn);
  else window.addEventListener('pywebviewready',()=>start().catch(warn),{once:true});
})();
