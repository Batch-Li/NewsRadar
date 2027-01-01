// NewsRadar · Copyright © 2026 Batch-Li
// Runs in the platform page, without access to the reader bridge or native settings.
(function readSearchPage(site){
  const host=location.hostname, path=location.pathname;
  const state=status=>({status,items:[]});
  const sites={
    weibo:['s.weibo.com','/weibo','q'],
    zhihu:['www.zhihu.com','/search','q'],
    bilibili:['search.bilibili.com','/all','keyword'],
    douyin:['www.douyin.com','/search/',null],
    baidu:['www.baidu.com','/s','word'],
    toutiao:['so.toutiao.com','/search','keyword']
  };
  if(!Object.hasOwn(sites,site))return state('restricted');
  const [domain,route,param]=sites[site];
  if(location.protocol!=='https:')return state('wait');
  if(location.port)return state('restricted');
  const news=site==='baidu'||site==='toutiao';
  if(news&&host.endsWith('.'+site+'.com')&&
     (/^(?:captcha|verify)\./.test(host)||/\/(?:captcha|verify)(?:\.|\/|$)/i.test(path)))return state('verify');
  if(/^(?:passport|login)\./.test(host)||/^\/(?:signin|login|passport)\b/.test(path))return state('login');
  if(host!==domain)return state('wait');
  const text=(document.body?.innerText||'').slice(0,2400);
  const message=document.title+'\n'+text;
  if(/安全限制|当前网络存在风险|访问过于频繁|请求过于频繁/.test(message))return state('restricted');
  const login=/请您?登录后|登录后查看|登录后继续|请先登录|扫码登录|扫描二维码登录|立即登录\/注册/.test(message);
  if(login&&text.length<120)return state('login');
  if(/安全验证|验证码中间页|请完成验证|请输入验证码|拖动.*滑块|访问验证/.test(message))return state('verify');
  if(news?path!==route:!path.startsWith(route))return state('wait');
  const params=new URLSearchParams(location.search);
  if(site==='baidu'&&params.get('tn')!=='news')return state('wait');
  const query=param?params.get(param):decodeURIComponent(path.slice(route.length));
  if(!query)return state('wait');

  const items=[],seen=new Set();
  const clean=value=>(value||'').replace(/\s+/g,' ').trim();
  const read=(node,selector)=>clean(node.querySelector(selector)?.textContent);
  function parse(value){
    try{
      const url=new URL(value,location.href);
      if(!url.username&&!url.password&&!url.port)return url;
    }catch{}
  }
  function baiduArticle(href){
    const url=parse(href);
    if(url?.origin!=='https://baijiahao.baidu.com'||url.pathname!=='/s')return '';
    const ids=url.searchParams.getAll('id');
    return ids.length===1&&/^\d{1,20}$/.test(ids[0])?'https://baijiahao.baidu.com/s?id='+ids[0]:'';
  }
  function toutiaoArticle(href){
    let url=parse(href);
    if(url?.protocol!=='https:')return '';
    // PC headlines can carry two nested jump URLs. Read the embedded ID without visiting either URL.
    for(let depth=0;depth<2&&['https://so.toutiao.com','https://sou.toutiao.com'].includes(url.origin)&&
        url.pathname==='/search/jump';depth++){
      const targets=url.searchParams.getAll('url');
      if(targets.length!==1||!(url=parse(targets[0])))return '';
    }
    if(!['www.toutiao.com','toutiao.com','m.toutiao.com'].includes(url.hostname))return '';
    // The legacy /aID/ inside an HTTPS jump sometimes uses http. Only construct an HTTPS article.
    if(url.protocol!=='https:'&&!(url.protocol==='http:'&&/^\/a\d+\/?$/.test(url.pathname)))return '';
    const id=url.pathname.match(/^\/(?:article\/|group\/|a)(\d{1,20})\/?$/)?.[1];
    return id?'https://www.toutiao.com/article/'+id:'';
  }
  let foundCards=false;
  function add(href,title,detail=''){
    if(!clean(title)||!href||items.length>=10)return;
    const link=parse(href);
    if(!link)return;
    const url=news?link.href:'https://'+link.hostname+link.pathname.replace(/\/$/,'');
    if(seen.has(url))return;
    seen.add(url);
    items.push({url,title:clean(title).slice(0,480),detail:clean(detail).slice(0,400)});
  }
  if(site==='baidu'){
    for(const a of document.querySelectorAll('#content_left h3 a[href],.result h3 a[href],.result-op h3 a[href],a[class*="news-title-font"]')){
      foundCards=true;
      const card=a.closest('.result,.result-op,.c-container,[mu]')||a.parentElement;
      const url=baiduArticle(a.href)||baiduArticle(a.getAttribute('data-landurl'))||baiduArticle(card.getAttribute('mu'));
      add(url,a.textContent||a.getAttribute('aria-label')||a.title,read(card,'.c-abstract,[class*="news-content"],.c-line-clamp3,.c-color-text'));
    }
  }else if(site==='toutiao'){
    for(const a of document.querySelectorAll('.cs-header a[href],a.l-card-title[href],a.l-header[href],a[href*="toutiao.com/article/"]')){
      foundCards=true;
      const card=a.closest('.cs-card,.l-card,.result-content')||a.parentElement;
      add(toutiaoArticle(a.href),a.textContent||a.title,read(card,'.cs-text:not(.cs-header) .text-underline-hover,.cs-summary,.l-abstract,.l-content'));
    }
  }else if(site==='weibo'){
    for(const card of document.querySelectorAll('.card-wrap[mid],.card-wrap[action-type="feed_list_item"]')){
      const body=read(card,'[node-type="feed_list_content_full"]')||read(card,'[node-type="feed_list_content"],.txt');
      const id=card.getAttribute('mid');
      const link=/^\d+$/.test(id)?'https://weibo.com/detail/'+id:card.querySelector('.from a[href]')?.href;
      add(link,body);
    }
  }else if(site==='zhihu'){
    for(const a of document.querySelectorAll('.SearchResult-Card h2 a[href],.ContentItem-title a[href],.List-item h2 a[href]')){
      const card=a.closest('.ContentItem,.SearchResult-Card,.List-item')||a.parentElement;
      add(a.href,a.textContent,read(card,'.RichText,.RichContent-inner,.RichContent'));
    }
  }else if(site==='bilibili'){
    for(const a of document.querySelectorAll('a[href*="/video/BV"]')){
      const title=a.querySelector('h3')||a.closest('h3')||a.closest('.bili-video-card')?.querySelector('h3');
      add(a.href,title?.title||title?.textContent||a.title);
    }
  }else if(site==='douyin'){
    for(const a of document.querySelectorAll('a[href*="/video/"],a[href*="/note/"]')){
      const card=a.closest('li,[data-e2e="search-result-card"]')||a;
      const title=read(card,'[data-e2e="video-desc"],[data-e2e="search-card-desc"],[class*="videoTitle"]')||
        a.title||a.querySelector('img[alt]')?.alt||[...(card.innerText||'').split('\n')].map(clean)
          .filter(t=>!/^@|^[\d:.,万亿]+$/.test(t)).sort((a,b)=>b.length-a.length)[0];
      add(a.href,title);
    }
  }
  if(items.length)return {status:'ok',query,items};
  if(login)return state('login');
  if(/暂无搜索结果|暂无相关(?:内容|资讯|结果)|(?:没有找到|未找到|未搜索到)与?.{0,80}相关|没有搜到|搜索结果为空/.test(text))return state('empty');
  if(document.querySelector('.login-container,.login-modal,[class*="login-mask"],.signFlowModal'))return state('login');
  if(foundCards&&document.readyState==='complete')return state('unsupported');
  return state('wait');
})
