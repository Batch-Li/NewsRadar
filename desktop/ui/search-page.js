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
    xiaohongshu:['www.xiaohongshu.com','/search_result','keyword']
  };
  const [domain,route,param]=sites[site];
  if(location.protocol!=='https:')return state('wait');
  if(/^(?:passport|login)\./.test(host)||/^\/(?:signin|login|passport)\b/.test(path))return state('login');
  if(host!==domain)return state('wait');
  const text=(document.body?.innerText||'').slice(0,2400);
  const message=document.title+'\n'+text;
  if(/安全限制|当前网络存在风险|访问过于频繁|请求过于频繁/.test(message))return state('restricted');
  const login=/请您?登录后|登录后查看|登录后继续|请先登录|扫码登录|扫描二维码登录|立即登录\/注册/.test(message);
  if(login&&text.length<120)return state('login');
  if(/安全验证|验证码中间页|请完成验证|拖动.*滑块|访问验证/.test(message))return state('verify');
  if(!path.startsWith(route))return state('wait');
  const query=param?new URLSearchParams(location.search).get(param):decodeURIComponent(path.slice(route.length));
  if(!query)return state('wait');

  const items=[],seen=new Set();
  const clean=value=>(value||'').replace(/\s+/g,' ').trim();
  const read=(node,selector)=>clean(node.querySelector(selector)?.textContent);
  function add(href,title,detail=''){
    if(!title||!href||items.length>=10)return;
    let link;
    try{link=new URL(href,location.href);}catch{return;}
    const url='https://'+link.hostname+link.pathname.replace(/\/$/,'');
    if(seen.has(url))return;
    seen.add(url);
    items.push({url,title:clean(title).slice(0,480),detail:clean(detail).slice(0,400)});
  }
  if(site==='weibo'){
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
  }else if(site==='xiaohongshu'){
    for(const a of document.querySelectorAll('a[href*="/search_result/"],a[href*="/explore/"]')){
      const card=a.closest('section,.note-item')||a.parentElement;
      add(a.href,read(card,'.title,.note-title')||a.title||a.querySelector('img[alt]')?.alt);
    }
  }
  if(items.length)return {status:'ok',query,items};
  if(login)return state('login');
  if(/暂无搜索结果|暂无相关内容|没有找到相关|未找到相关|没有搜到|搜索结果为空/.test(text))return state('empty');
  if(document.querySelector('.login-container,.login-modal,[class*="login-mask"],.signFlowModal'))return state('login');
  return state('wait');
})
