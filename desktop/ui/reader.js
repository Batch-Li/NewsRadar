// NewsRadar · Copyright © 2026 Batch-Li
window.newsReader=({state:s,radar,api,task,mobile,web,esc,brands,badge,icon,draw,navigate,notify,
                     translate,visibleItems,generate,channels,showSources,healthLabels,field,toggle})=>{

  const $=q=>document.querySelector(q);
  const title=i=>i.translated||i.title;
  const name=i=>i.platform==='cctv'?'央视网':brands[i.platform]||'历史收藏';
  function sourceAction(url,fallback='打开来源'){
    if(/^https:\/\/(?:www\.toutiao\.com\/trending\/|www\.douyin\.com\/hot\/)/.test(url))return '查看话题';
    return /^https:\/\/(?:www\.baidu\.com\/s\?|x\.com\/search\?|www\.reddit\.com\/search\/\?|s\.weibo\.com\/weibo\?|search\.bilibili\.com\/|www\.douyin\.com\/search\/|www\.zhihu\.com\/search\?)/.test(url)?'相关搜索':fallback;
  }
  const time=i=>new Date(i.updatedAt).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  const byId=i=>i.id;
  const btn=(action,label,value='',style='text')=>`<button type="button" class="${style}" data-reader="${action}" data-value="${esc(value)}">${label}</button>`;
  const chip=(action,label,value,active)=>`<button data-reader="${action}" data-value="${esc(value)}" aria-pressed="${active}">${esc(label)}</button>`;
  const input=(id,label,value='',max=64)=>`<label class="readerField"><span>${label}</span><input id="${id}" maxlength="${max}" value="${esc(value)}"></label>`;
  const empty=(head,sub,action)=>`<section class="emptyReader"><h2>${head}</h2><p>${sub}</p>${action}</section>`;

  let lib,writing=Promise.resolve(),keyword='',category='',filter='focus',shown=[],pageSize=35;
  let selected=new Set(),picking=false,scope='all',lastPage='',viewKey='',editing='';
  function sheet(header,html){
    $('#modal').innerHTML=`<div class="shade" data-act="close"></div><section role="dialog" aria-modal="true" aria-label="${esc(header)}" class="drawer">
      <div class="detailnav"><h2>${esc(header)}</h2><button class="bare" data-act="close" aria-label="关闭">${icon('x')}</button></div>${html}</section>`;
  }
  function redraw(){
    const y=$('.scroll')?.scrollTop||0;
    draw();
    $('.scroll').scrollTop=y;
  }
  function save(data){
    if(window.previewApi)return;
    if(web){
      try{localStorage.setItem('newsradar.library.v1',JSON.stringify(data));}catch{notify('本次阅读仅在当前窗口保留');}
      return;
    }
    writing=writing.then(()=>api('readerSave',data)).catch(()=>notify('阅读记录保存失败'));
  }
  // A job belongs to one explicitly enabled (keyword, site) pair.
  const jobs=new Map(),sites=window.newsSearchSites;
  const keyOf=({keyword,site})=>JSON.stringify([keyword,site]);
  const siteLabel=site=>site==='cctv'?'央视网':brands[site];
  const needsAction=['login','verify','restricted','unsupported','timeout','failed'];
  const statusText={login:'需登录',verify:'需验证',restricted:'访问受限',unsupported:'无可读链接',timeout:'连接超时',failed:'未更新'};
  const paths={
    weibo:/^(?:(?:www\.)?weibo\.com\/(?:detail\/\d+|\d+\/[a-zA-Z0-9]+)|m\.weibo\.cn\/(?:detail|status)\/[a-zA-Z0-9]+)$/,
    zhihu:/^(?:www\.zhihu\.com\/question\/\d+(?:\/answer\/\d+)?|zhuanlan\.zhihu\.com\/p\/\d+)$/,
    bilibili:/^(?:www\.)?bilibili\.com\/video\/BV[a-zA-Z0-9]+$/,
    douyin:/^www\.douyin\.com\/(?:video|note)\/\d+$/,
    baidu:/^baijiahao\.baidu\.com\/s\?id=\d{1,20}$/,
    toutiao:/^www\.toutiao\.com\/article\/\d{1,20}$/,
    cctv:/^[a-zA-Z0-9.-]+\.cctv\.com\/[\w/-]+\.shtml$/
  };
  function articles(site,rows){
    const result=new Map();
    for(const row of rows.slice(0,30)){
      if(typeof row?.title!=='string'||!row.title.trim()||typeof row.url!=='string')continue;
      let link;
      try{link=new URL(row.url);}catch{continue;}
      let path=link.hostname+link.pathname.replace(/\/$/,'');
      if(site==='baidu'){
        const ids=link.searchParams.getAll('id');
        if(link.pathname!=='/s'||ids.length!==1)continue;
        path+='?id='+ids[0];
      }
      if(link.protocol!=='https:'||link.port||link.username||link.password||!paths[site].test(path))continue;
      // Tracking parameters stay in the platform web view.
      const url='https://'+path;
      if(result.has(url))continue;
      const timestamp=site==='cctv'?Date.parse((row.published||'').replace(' ','T')+'+08:00')/1000:0;
      result.set(url,{platform:site,remote:true,url,title:row.title.slice(0,500),detail:row.detail,timestamp});
      if(result.size>=10)break;
    }
    if(rows.length&&!result.size)throw new Error('搜索结果格式已变化');
    return [...result.values()];
  }
  function searchRows(){
    const unique=new Map();
    for(const job of jobs.values())for(const row of job.rows){
      let item=unique.get(row.url);
      if(!item){
        item={...row,matched:[],stale:true};
        unique.set(row.url,item);
      }
      item.matched.push(job.keyword);
      if(job.status==='ok')item.stale=false;
    }
    return [...unique.values()];
  }
  let searchSite='',running=0;
  const shownJobs=()=>[...jobs.values()].filter(job=>!keyword||job.keyword===keyword);
  function searchStatus(terms,list){
    if(web)return '';
    const words=new Set(terms.map(t=>t.keyword));
    const visible=shownJobs().filter(job=>words.has(job.keyword));
    if(!visible.length)return '';
    const lines=[];
    for(const site of sites){
      const group=visible.filter(job=>job.site===site);
      if(!group.length)continue;
      const issue=group.find(job=>needsAction.includes(job.status));
      const busy=group.some(job=>job.pending);
      const count=list.filter(g=>g.items.some(i=>i.remote&&i.platform===site)).length;
      const caption=busy?'检索中':issue?statusText[issue.status]:group.every(j=>j.status==='empty')?'暂无结果':count+' 条';
      const action=issue&&!busy?(site==='cctv'?btn('retrySite','重试',site):
        btn('openSite',issue.status==='login'?'登录':issue.status==='verify'?'验证':'打开',site)):'';
      lines.push(`<div><button class="resultSource" data-reader="site" data-value="${site}" aria-pressed="${site===searchSite}">${badge(site)}${siteLabel(site)}<small>${caption}</small></button>${action}</div>`);
    }
    return `<div class="searchStatus">站内检索<span class="spacer"></span>${btn('lookup','重新检索')}</div>
      <section class="resultSites" aria-label="站内检索">${lines.join('')}</section>`;
  }
  function search(only='',target=''){
    if(web)return;
    const enabled=new Map(lib.searches().map(pair=>[keyOf(pair),pair]));
    for(const id of jobs.keys())if(!enabled.has(id))jobs.delete(id);
    for(const [id,pair] of enabled){
      if((only&&pair.keyword!==only)||(target&&pair.site!==target))continue;
      const old=jobs.get(id);
      if(!old?.pending)jobs.set(id,{...pair,id,rows:old?.rows||[],pending:true,status:old?.status});
    }
    if(only)ingest();
    run();
  }
  async function run(){
    if(running>=2)return;
    const busy=new Set([...jobs.values()].filter(j=>j.started&&j.pending).map(j=>j.site));
    const job=[...jobs.values()].find(j=>j.pending&&!j.started&&!busy.has(j.site));
    if(!job)return;
    const {id,site,keyword:word}=job;
    job.started=true;
    running++;
    run();
    try{
      const result=await api('searchNews',{keyword:word,site});
      if(jobs.get(id)!==job)return;
      const data=site==='cctv'?{items:result,status:'ok',query:word}:result;
      if(data.status==='empty'){job.rows=[];job.status='empty';}
      else if(data.status==='ok'&&data.query===word&&Array.isArray(data.items)){
        job.rows=articles(site,data.items);
        job.status='ok';
      }else job.status=needsAction.includes(data.status)?data.status:'failed';
    }catch{job.status='failed';}
    finally{
      running--;
      if(jobs.get(id)===job){
        job.pending=false;
        if(['login','verify','restricted'].includes(job.status)){
          for(const other of jobs.values())if(other.site===site&&other.pending&&!other.started){
            other.pending=false;other.status=job.status;
          }
        }
        ingest();
        if(['following','radar'].includes(s.page)&&!s.busy&&!$('#modal').childElementCount)redraw();
      }
      run();
    }
  }
  async function openSite(site,button){
    const job=shownJobs().find(j=>j.site===site&&needsAction.includes(j.status));
    if(!job||web||site==='cctv')return;
    button.disabled=true;
    try{
      const reply=await api('openSearch',{site,keyword:job.keyword});
      if(jobs.get(job.id)!==job)return;
      if(reply?.status==='retry')search('',site);
      else if(reply?.status!=='cancelled')notify('请稍后重新检索');
      if(['following','radar'].includes(s.page)&&!s.busy&&!$('#modal').childElementCount)redraw();
    }finally{button.disabled=false;}
  }
  function init(data){
    jobs.clear();searchSite='';
    if(web&&!window.previewApi)try{data=JSON.parse(localStorage.getItem('newsradar.library.v1'));}catch{}
    lib=window.newsLibrary(data||{},save);
    if(mobile)radar?.setDigestEvidence?.(()=>lib.evidenceRows());
    ingest();
  }
  function ingest(){
    if(!lib)return;
    const extra=web?[]:searchRows();
    lib.ingest(extra.length?{...s,items:[...s.items,...extra]}:s,s.prefs,translate);
    radar?.ingest(s.items,extra,i=>lib.meta(i));
    const live=new Set(s.items.map(i=>lib.meta(i).id));
    selected=new Set([...selected].filter(id=>live.has(id)));
  }
  function row(g){
    const platforms=[...new Set(g.items.map(name))];
    const source=platforms.slice(0,2).join('、')+(platforms.length>2?' 等':'');
    const status=g.remote?(g.status==='cached'?'上次检索':'站内检索'):g.status!=='direct'?healthLabels[g.status]:platforms.length===1&&g.rank?'第 '+g.rank+' 名':'';
    const label=[source,status,time(g)].filter(Boolean).join(' · ');
    const note=[...g.keywords,g.timeline.length>1?g.timeline.length+' 条记录':'',g.reduced?'减少推荐':''].filter(Boolean).join(' · ');
    const checked=selected.has(g.id);
    return `<div class="eventRow ${g.read?'read':''}">
      <button class="eventMain" data-reader="${picking?'choose':'event'}" data-value="${g.id}">
      <span class="eventMeta">${badge(g.platform)}${esc(label)}</span><strong>${esc(title(g))}</strong>${g.excerpt?'<span class="storyExcerpt">'+esc(g.excerpt)+'</span>':''}${note?'<small>'+esc(note)+'</small>':''}</button>
      <button class="star" aria-label="${picking?'选择':g.saved?'取消收藏':'收藏'}" aria-pressed="${picking?checked:g.saved}" data-reader="${picking?'choose':'star'}" data-value="${g.id}">${icon(picking?(checked?'check':'plus'):'star',20)}</button></div>`;
  }
  function rows(list,none){
    const key=[s.page,keyword,category,searchSite,filter].join('|');
    if(viewKey!==key){viewKey=key;pageSize=35;}
    if(lastPage!==s.page){picking=false;selected.clear();lastPage=s.page;}
    shown=list.slice(0,pageSize);
    return (picking?`<div class="storyActions">${btn('pick','取消','','secondary')}${btn('selection','分析所选 · '+selected.size,'','primary')}</div>`:'')+
      (shown.length?`<div class="eventList">${shown.map(row).join('')}</div>${list.length>pageSize?btn('more','查看更多'):''}`:none);
  }
  function overview(){
    const live=lib.list({view:'all',current:true});
    const unread=lib.list({view:'unread'});
    const followed=lib.list({current:true});
    const weights=new Map(s.items.map(item=>[lib.meta(item).id,item.relative?item.relative.place/item.relative.total:1]));
    const score=g=>Math.min(...g.items.map(i=>weights.get(i.id)??1));
    const priority=new Set(followed.flatMap(g=>g.items.map(byId)));
    const focus=g=>g.items.some(i=>priority.has(i.id));
    live.sort((a,b)=>Number(a.reduced)-Number(b.reduced)||Number(focus(b))-Number(focus(a))||
      Number(a.read)-Number(b.read)||score(a)-score(b)||b.updatedAt-a.updatedAt);
    const data=filter==='unread'?unread:filter==='latest'?lib.list({view:'all',current:true}):live;
    const stamp=s.updated?esc(s.updated)+(s.offline?' · 缓存':''):'';
    const heading=new Date().toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'});
    const failures=Object.values(s.health).filter(x=>x.status!=='direct').length;
    return `<section class="dailyHero"><small>${heading}</small><h1>今日要闻</h1>
      <p>${s.loading&&!live.length?'正在读取榜单':live.length?live.length+' 个事件 · '+unread.length+' 条未读':stamp||'等待更新'}</p>
      <div class="heroActions"><button class="primary" data-nav="quick">${icon('quick',16)}本地速览</button>
        ${web?'<button class="secondary" data-nav="today">查看热榜</button>':'<button class="secondary" data-act="generate">'+icon('spark',16)+'生成简报</button>'}</div></section>
      ${radar?.strip()||''}
      <div class="readerHeading"><h2>阅读动态</h2>${btn('health',failures?failures+' 个来源待更新':'来源状态'+(stamp?' · '+stamp:''))}</div>
      <div class="readerTools">${[['focus','重点'],['latest','最新'],['unread','未读']].map(([v,t])=>chip('filter',t,v,v===filter)).join('')}
      <span class="spacer"></span>${!web&&!picking&&filter!=='unread'?btn('pick','选取分析'):''}${filter==='unread'&&data.length?btn('markPage','本页已读'):''}</div>
      ${rows(data,s.loading?'<div class="loadingRows" role="status"><div></div><div></div><div></div></div>':
        filter==='unread'?empty('已读完','新内容会保留在这里。',btn('filter','查看重点','focus')):empty('暂无内容','刷新榜单后查看今日要闻。','<button data-act="refresh" class="primary">刷新</button>'))}`;
  }
  function following(){
    const follows=lib.follows();
    const cats=[...new Set(follows.map(f=>f.category).filter(Boolean))];
    const terms=follows.filter(f=>!category||f.category===category);
    const matches=lib.list({keyword,category});
    const list=searchSite?matches.filter(g=>g.items.some(i=>i.remote&&i.platform===searchSite)):matches;
    return `<div class="pagehead"><h1>关注</h1><div><button class="text" data-act="refresh" aria-label="刷新关注">${icon('refresh',18)}</button>${btn('manage','管理')}</div></div>
      ${radar?.strip(keyword)||''}
      ${cats.length?'<div class="readerTools">'+['',...cats].map(c=>chip('cat',c||'全部分组',c,category===c)).join('')+'</div>':''}
      <div class="readerTools">${btn('follow','＋ 关注')}${chip('term','全部','',!keyword)}${terms.map(f=>chip('term',f.keyword+(f.muted?' · 静音':f.unread?' · '+f.unread:''),f.keyword,keyword===f.keyword)).join('')}</div>
      ${searchStatus(terms,matches)}
      <div class="readerHeading"><h2>${esc(searchSite?siteLabel(searchSite):keyword||category||'关注动态')}</h2>${list.some(i=>!i.read)?btn('markPage','本页已读'):''}</div>
      ${rows(list,searchSite?empty('暂无匹配','选择其他平台或返回全部动态。',btn('site','全部动态')):empty(follows.length?'暂无新动态':'关注关键词','按人物、产品或话题追踪后续报道。',btn('follow','添加关注','','primary')))}`;
  }
  function saved(){
    return `<div class="pagehead"><h1>收藏</h1><button class="text" data-nav="${web?'overview':'me'}">${web?'返回今日':'返回我的'}</button></div>`+
      rows(lib.list({view:'saved'}),empty('暂无收藏','轻点星标，留待稍后阅读。','<button class="primary" data-nav="overview">浏览今日</button>'));
  }
  function me(){
    const link=(label,ico,attrs,extra='')=>`<button class="more" ${attrs}>${icon(ico)}${label}<span class="spacer"></span>${extra}${icon('next',15)}</button>`;
    return `<div class="pagehead"><h1>我的</h1><button class="text" data-act="about">追闻 ${esc(s.version)}</button></div>
      <div class="accountGrid">
        <button data-nav="saved">${icon('star',22)}<strong>收藏</strong><small>${lib.list({view:'saved'}).length} 个事件</small></button>
        <button data-nav="history">${icon('history',22)}<strong>历史记录</strong><small>${s.history.length} 份简报</small></button>
      </div><h2>阅读偏好</h2><div class="group">
      ${link('信息源','feeds','data-nav="feeds"','<small>'+s.prefs.sources.length+' 个</small>')}
      ${link('关注与过滤','following','data-reader="manage"')}
      ${link('模型与个性化','settings','data-nav="settings"')}
      ${link('用量与定时阅读','history','data-reader="usage"')}
      ${link('消息推送','push','data-nav="push"')}</div>
      <h2>数据与服务</h2><div class="group">${link('来源状态','today','data-reader="health"')}
      ${link('备份与恢复','folder','data-reader="backup"')}${link('凭据管理','key','data-reader="credentials"')}
      ${mobile?link('检查更新','refresh','data-act="check-update"','<small data-update-version></small>'):''}
      ${link('关于追闻','me','data-act="about"','<small>Batch-Li</small>')}</div>`;
  }
  function controls(item){
    const r=lib.meta(item);
    if(!r.id)return '';
    return `<div class="storyActions">${mobile&&window.newsContextUI&&!r.blocked?btn('prior','补前情',r.id,'secondary'):''}${radar?.trigger(r.id)||''}${btn('favorite',r.saved?'取消收藏':'收藏',r.id,'secondary')}
      ${btn('read',r.read?'标为未读':'标为已读',r.id,'secondary')}${btn('follow','关注关键词',r.id,'secondary')}
      ${btn('rule','过滤',r.id,'secondary')}${btn('split',r.split?'恢复合并':'单独显示',r.id,'secondary')}</div>`;
  }
  const hidePast=r=>lib.hidden(r)||(r.origin==='library'&&Array.isArray(s.prefs.sources)&&!s.prefs.sources.includes(r.platform));
  function background(article,options={}){
    if(!article||!mobile||!window.newsContextUI)return;
    const host=$('#modal');
    // Preserve a nested article or unsaved incoming-share form, including its draft.
    const original=host.childElementCount?[...host.children]:[];
    const y=host.querySelector('.drawer')?.scrollTop||0;
    window.newsContextUI({article,options,sheet,api,esc,sites,siteLabel,articles,brands,sourceAction,
      evidence:()=>lib.evidenceRows(),hidden:hidePast,statusText});
    const panel=host.querySelector('.past-panel');
    if(panel&&original.length)panel.returnToArticle=()=>{
      if(options.reopen)options.reopen();
      else host.replaceChildren(...original);
      const drawer=host.querySelector('.drawer');
      if(drawer)drawer.scrollTop=y;
    };
  }
  function event(id){
    const g=shown.find(x=>x.id===id)||lib.get(id);
    if(!g)return;
    lib.markRead(g.items?.map(byId)||id);
    redraw();
    const raw=s.items.find(i=>i.title===g.title&&lib.meta(i).id===id);
    const detail=raw?.detail||g.excerpt;
    sheet('事件详情',`<h2>${esc(title(g))}</h2>${g.translated?'<p>'+esc(g.title)+'</p>':''}
      ${detail?'<p>'+esc(detail)+'</p>':''}${controls(id)}
      <h3>进展与来源</h3><div class="timeline">${g.timeline.map(i=>`<div><small>${esc([time(i),name(i),i.historical?'历史记录':healthLabels[i.status]].filter(Boolean).join(' · '))}</small>
        <p>${esc(title(i))}</p><button class="text" data-link="${esc(i.url)}">${sourceAction(i.url)} ${icon('open',15)}</button>
        ${!i.historical&&g.items?.length>1?btn('split',i.split?'恢复合并':'拆分此条',i.id):''}</div>`).join('')}</div>`);
  }
  function manage(){
    sheet('关注与过滤',`<div class="storyActions">${btn('follow','添加关注','','secondary')}${btn('rule','添加过滤词','','secondary')}</div>
      <div class="compactList">${lib.follows().map(f=>`<div><span>${esc(f.keyword)}<small>${esc([f.category,!web&&f.sites?(f.muted?'检索暂停':f.sites.map(siteLabel).join('、')):''].filter(Boolean).join(' · '))}</small></span>
      ${btn('edit','编辑',f.keyword)}${btn('mute',f.muted?'取消静音':'静音',f.keyword)}${btn('unfollow','取消关注',f.keyword)}</div>`).join('')}
      ${lib.rules().map(f=>`<div><span>${esc(f.keyword)} · ${f.mode==='block'?'屏蔽':'减少推荐'}</span>${btn('off','恢复',f.keyword)}</div>`).join('')}</div>`);
  }
  function preferences(){
    const number=(key,label)=>field(key,label,'0','number').replace('type="number"',`type="number" min="0" step="${key==='dailyCalls'?'1':'any'}"`);
    return `<h2 id="readingSchedule">定时阅读</h2><div class="group">
      ${toggle('morning','晨报')}${field('morningTime','晨报时间','','time')}
      ${toggle('evening','晚报')}${field('eveningTime','晚报时间','','time')}${toggle('alerts','关注热点提醒')}
      <div class="actionrow"><small>${mobile?'由系统安排后台更新':'应用打开时自动更新'}。晨晚报按本地时间整理公开榜单，保存到历史记录。</small></div></div>
      <h2>模型用量</h2><div class="group">
      ${mobile?toggle('includeDetails','分析时附上公开摘要'):''}
      ${number('dailyCalls','每日调用上限')}${number('dailyBudget','每日预算（元）')}${number('inputPrice','输入单价')}${number('outputPrice','输出单价')}
      <div class="actionrow"><small>单价按元 / 百万 Token 填写。上限设为 0 时按需使用。费用按填写的单价估算。</small></div></div>`;
  }
  const targets=()=>[s.prefs.webhook&&channels[s.prefs.platform],s.prefs.email&&s.prefs.recipient,s.prefs.wechat&&'微信'].filter(Boolean);
  function selection(mode){
    const list=mode==='visible'?visibleItems():s.items;
    // The checkbox represents an event, including its other outlets. Never expand
    // into a private feed when the reader checked a public source.
    const ids=mode==='followed'?new Set(lib.list({current:true}).flatMap(g=>g.items.map(byId))):new Set(selected);
    if(mobile&&mode==='selected'){
      for(const event of lib.list({view:'all',current:true})){
        if(event.items.some(i=>selected.has(i.id)&&i.public))
          for(const i of event.items)if(i.public)ids.add(i.id);
      }
    }
    return list.flatMap(i=>{
      const r=lib.meta(i);
      if(r.blocked||!r.id||(['selected','followed'].includes(mode)&&!ids.has(r.id))||
        (mode==='unread'&&r.read)||(mode==='incremental'&&r.analyzed)||(mode==='added'&&!i.added)||(mode==='public'&&!r.public))return [];
      return [{platform:i.platform,url:i.url,title:i.title,translated:translate(i.title)||'',public:r.public}];
    });
  }
  let oneOffDetails=false;
  function plan(mode,withDetails){
    // Only a newly opened sheet inherits the saved preference. Keep this choice
    // when switching through a scope with no public excerpts and no checkbox.
    oneOffDetails=withDetails??!!s.prefs.includeDetails;
    scope=mode||(s.page==='today'&&(s.source||s.onlyNew||s.query)?'visible':'all');
    const modes={all:'全部来源',incremental:'未分析',public:'公开榜单',unread:'本轮未读',followed:'关注',added:'新增'};
    if(s.page==='today')modes.visible='当前筛选';
    if(selected.size)modes.selected='手动选择';
    const picks=selection(scope),custom=picks.filter(i=>!i.public).length;
    const canRun=picks.length||(!mobile&&!s.items.length&&scope==='all'&&!lib.rules().length);
    const count=picks.length-custom;
    const ready=!mobile||s.stored.key;
    const withText=new Set(mobile&&ready?s.items.filter(i=>typeof i.detail==='string'&&i.detail.trim()).map(i=>lib.meta(i).id):[]);
    const detailCount=withText.size?picks.filter(i=>i.public&&withText.has(lib.meta(i).id)).length:0;
    const details=detailCount?toggle('oneOffDetails','本次向模型附上公开摘录 · '+detailCount+' 条',
      oneOffDetails):'';
    const description=picks.length?picks.length+' 条'+(custom?'，含自定义订阅 '+custom+' 条':''):s.items.length?'当前范围暂无内容':'刷新后选择材料';
    const local=mobile&&count?`<button class="${ready?'secondary':'primary'}" data-reader="brief">本机整理 · ${count} 条公开材料</button>`:'';
    const cloud=ready&&canRun?`<button class="primary" data-act="local">${mobile?'后台分析':'生成并保存'}</button>${targets().length?`<button class="secondary" data-act="deliver">生成并推送至 ${targets().map(esc).join(' · ')}</button>`:''}`:'';
    sheet('生成简报',`<div class="readerTools brief-scope">${Object.entries(modes).map(([k,t])=>chip('scope',t,k,scope===k)).join('')}</div>
      <p class="readerNote">${ready?esc(s.prefs.model)+' · ':''}${description}</p>
      ${details}
      ${cloud}
      ${local?' <p class="readerNote">合并同题报道，提取来源摘录，保存在本机。</p>'+local:''}
      ${canRun?'':'<button class="secondary" data-act="refresh">刷新榜单</button>'}
      ${mobile&&!s.items.length?'<button class="secondary" data-radar="thread" data-value="single">体验两条追踪线索</button>':''}
      ${ready?'':'<button class="text" data-act="model-setup">连接模型进行深度归纳</button>'}
      <button class="text" data-act="close">取消</button>`);
  }
  async function makeBrief(){
    if(!mobile||s.busy)return;
    const picks=selection(scope).filter(i=>i.public);
    const groups=lib.selectedPublic(picks.map(i=>lib.meta(i).id));
    const rank=new Map(s.items.map(i=>[lib.meta(i).id,i.relative?i.relative.place/i.relative.total:1]));
    const priority=new Set(lib.list({current:true}).flatMap(g=>g.items.map(byId)));
    const {markdown}=window.NewsBrief.compose(groups,{tracker:window.NewsRadarTracker,
      brands,rank,priority,stamp:s.updated,limit:s.prefs.limit});
    const saved=await task('正在本机整理','saveBrief',{markdown});
    s.history=saved.history;
    s.digest=await api('read',{id:saved.id});
    selected.clear();
    picking=false;
    return navigate('digest');
  }
  let analysisBatch=[];
  function request(){
    const items=selection(scope);
    if(!items.length&&(s.items.length||scope!=='all'||lib.rules().length))throw new Error('请重新选择分析内容');
    analysisBatch=items.map(i=>lib.meta(i)).map(i=>[i.id,i.updatedAt]);
    return items.length?{selection:items,...(mobile?{withDetails:!!$('#modal [name="oneOffDetails"]')?.checked}:{})}:{};
  }
  function analyzed(){
    lib.markAnalyzed(analysisBatch.filter(([id,time])=>lib.get(id)?.updatedAt===time).map(([id])=>id));
    analysisBatch=[];
    selected.clear();picking=false;
  }
  const credentials={key:'模型 API Key',hook:'Webhook 地址',password:'邮箱授权码',apify:'Apify Token'};
  function confirm(label,text,action,value){
    sheet(label,`<p>${esc(text)}</p>${btn(action,'确认'+label,value,'primary')}<button class="text" data-act="close">取消</button>`);
  }
  async function click(el){
    const {reader:a,value:v}=el.dataset;
    const item=lib.get(v);
    switch(a){
      case 'more':pageSize+=35;redraw();return;
      case 'filter':filter=v;picking=false;selected.clear();break;
      case 'cat':category=v;keyword=searchSite='';break;
      case 'term':keyword=v;searchSite='';break;
      case 'site':searchSite=searchSite===v?'':v;pageSize=35;break;
      case 'event':event(v);return;
      case 'prior':return background(item);
      case 'pick':picking=!picking;selected.clear();redraw();return;
      case 'choose':if(selected.has(v))selected.delete(v);else selected.add(v);redraw();return;
      case 'selection':if(!selected.size)return notify('请先选择要分析的事件');return generate(false,'selected');
      case 'scope':plan(v,$('#modal [name="oneOffDetails"]')?.checked??oneOffDetails);return;
      case 'brief':return makeBrief();
      case 'markPage':lib.markRead(shown.flatMap(g=>g.items.map(byId)));break;
      case 'star':{
        const g=shown.find(g=>g.id===v);
        if(g.saved)lib.favorite(g.items.map(byId),false);
        else lib.favorite(v);
        redraw();return;
      }
      case 'favorite':lib.favorite(v,!item.saved);redraw();return;
      case 'read':lib.markRead(v,!item.read);redraw();return;
      case 'split':lib.split(v,!item.split);redraw();return;
      case 'lookup':search(keyword);redraw();return;
      case 'retrySite':search(keyword,v);redraw();return;
      case 'openSite':await openSite(v,el);return;
      case 'manage':manage();return;
      case 'follow':case 'edit':case 'rule':{
        const rule=a==='rule';
        editing=a==='edit'?v:'';
        const term=lib.follows().find(f=>f.keyword===editing);
        const cat=term?.category??category;
        const active=web?'':`<fieldset class="searchOptions"><legend>主动检索</legend>
          <div>${sites.map(site=>`<label>${badge(site)}<span>${siteLabel(site)}</span><input type="checkbox" data-search-site="${site}" ${term?.sites?.includes(site)?'checked':''}>${icon('check',14)}</label>`).join('')}</div>
          <small>保存关注、启动应用、刷新或取消静音时，仅向勾选的平台发送关键词。留空只在本机匹配，静音后暂停检索。</small></fieldset>`;
        sheet(rule?'过滤内容':editing?'编辑关注':'添加关注',`${item?'<p>'+esc(title(item))+'</p>':''}
          ${editing?'<h3>'+esc(editing)+'</h3>':input('keyword','关键词',el.dataset.query||'')}
          ${rule?'<div class="storyActions">'+btn('reduce','减少推荐','','secondary')+btn('block','屏蔽','','secondary')+'</div>':
          input('category','分组（选填）',cat,32)+active+btn('add','保存','','primary')}`);
        ($('#keyword')||$('#category')).focus();return;
      }
      case 'add':case 'reduce':case 'block':{
        const word=editing||$('#keyword').value.trim();
        if(!word)return notify('请填写关键词');
        if(a==='add'){
          const selected=web?[]:sites.filter(site=>$(`[data-search-site="${site}"]`)?.checked);
          lib.follow(word,$('#category').value.trim(),selected);
          search(word.replace(/\s+/g,' '));
        }else lib.rule(word,a);
        category=keyword=searchSite='';
        redraw();notify(a==='add'?'已保存关注':'已应用过滤规则');return;
      }
      case 'mute':case 'off':case 'unfollow':
        if(a==='mute')lib.mute(v,!lib.follows().find(f=>f.keyword===v).muted);
        else if(a==='unfollow')lib.unfollow(v);else lib.rule(v,'off');
        if(a!=='off')search(v);
        category=keyword=searchSite='';redraw();manage();return;
      case 'health':showSources();return;
      case 'usage':{
        const u=await api('usage');
        const stats=[[u.calls,'次调用'],[u.input,'输入 Token'],[u.output,'输出 Token']];
        sheet('用量与定时阅读',`<div class="usageNumbers">${stats.map(([x,t])=>' <div><strong>'+esc(x||0)+'</strong><small>'+t+'</small></div>').join('')}</div>
          <p class="readerNote">${esc(u.date)} · ${s.prefs.inputPrice&&s.prefs.outputPrice?'费用约 ¥'+Number(u.cost||0).toFixed(4):'设置单价后估算费用'}${u.estimated?' · 含预估用量':''}</p>
          <p>晨报 · ${s.prefs.morning?s.prefs.morningTime:'关闭'}　晚报 · ${s.prefs.evening?s.prefs.eveningTime:'关闭'}</p>${btn('schedule','调整时间与用量','','primary')}`);
        return;
      }
      case 'schedule':await navigate('settings');$('#readingSchedule').scrollIntoView();return;
      case 'credentials':{
        const saved=Object.entries(credentials).filter(([k])=>s.stored[k]);
        sheet('凭据管理',`<p class="readerNote">当前模型与推送服务</p><div class="compactList">${saved.map(([k,label])=>`<div><span>${label}</span>${btn('removeSecret','移除',k)}</div>`).join('')||'<p>暂无已保存凭据</p>'}</div>`);
        return;
      }
      case 'removeSecret':confirm('移除','移除当前服务的 '+credentials[v]+' 并关闭相关自动任务。','forget',v);return;
      case 'forget':Object.assign(s,await api('forget',{field:v}));redraw();notify('凭据已移除');return;
      case 'remove':confirm('删除','永久删除当前这份本地简报。','delete',s.digest.id);return;
      case 'delete':s.history=await api('removeEntry',{id:v});s.digest=null;await navigate('history');return;
      case 'backup':sheet('备份与恢复',`<p class="readerNote">备份包含阅读记录、关注、收藏、过滤规则、阅读偏好和本地简报。请妥善保管文件。事件追踪记录、密钥和订阅配置仅保留在本机。</p>${btn('export','导出备份','','primary')}${btn('restore','恢复备份','','secondary')}`);return;
      case 'restore':confirm('恢复','用备份替换阅读记录和阅读偏好，合并简报历史。保留本机账号、模型和推送设置。恢复后需重新开启主动检索。','import','');return;
      case 'import':case 'export':{
        await writing;
        const result=await api(a==='import'?'readerImport':'readerExport');
        if(!result)return;
        if(a==='import'){
          const next=await api('state');
          Object.assign(s,{history:next.history,prefs:next.prefs});
          init(await api('readerLoad'));save(lib.export());s.digest=null;
        }
        redraw();notify(a==='import'?'备份已恢复':'备份已导出');return;
      }
      case 'preview':sheet('推送预览',`<p class="readerNote">${targets().map(esc).join(' · ')||'选择推送渠道'}</p><textarea class="editor" id="pushText" maxlength="100000" aria-label="推送正文">${esc(s.digest.markdown)}</textarea>
        ${targets().length?btn('send','确认推送','','primary'):'<button class="primary" data-nav="push">设置推送</button>'}`);return;
      case 'send':{
        const text=$('#pushText').value.trim();
        if(!text)return notify('请填写推送正文');
        el.disabled=true;
        try{const msg=await api('deliver',{text});redraw();notify(msg||'推送完成');}finally{el.disabled=false;}
        return;
      }
    }
    draw();
  }
  return {init,ingest,search,click,overview,following,me,saved,controls,plan,request,analyzed,preferences,redraw,sourceAction,
    getStory:id=>lib.get(id),background,hidePast,
    lookup:query=>click({dataset:{reader:lib.follows().some(f=>f.keyword===query)?'edit':'follow',value:query,query}}),
    mark:item=>lib.markRead(lib.meta(item).id),blocked:item=>!!lib?.meta(item).blocked,
    issueTools:()=>`<div class="readerTools">${btn('preview','预览推送')}<span class="spacer"></span>${s.digest.id?btn('remove','删除此份'):''}</div>`};
};
