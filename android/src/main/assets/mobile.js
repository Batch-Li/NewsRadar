// NewsRadar · Copyright © 2026 Batch-Li
(() => {
  'use strict';
  const pending=new Map();
  let serial=0, generation=0, progress={}, last=null;
  let prefs;
  const batchLifetime=5*60*1000;
  // Subscription addresses may contain private tokens. Keep this cache in memory only.
  const feeds=new Map();
  const feedLifetime=12*60*60*1000;
  const feedTime=ms=>new Date(ms+8*3600000).toISOString().slice(5,19).replace('T',' ');
  const domestic=window.newsDefaultCharts;
  const overseas=['twitter','reddit','github','hackernews'];
  const defaults={sources:[...domestic,...overseas],endpoint:'https://api.deepseek.com',model:'deepseek-flash',autoTranslate:'ask',
    morning:false,evening:false,alerts:false,includeDetails:false,morningTime:'08:00',eveningTime:'18:00',
    dailyCalls:0,dailyBudget:0,inputPrice:0,outputPrice:0,
    take:30,limit:6,threshold:5,webhook:false,platform:'feishu',xFeed:'',rss:'https://feeds.bbci.co.uk/news/world/rss.xml',reddit:'',github:''};
  const isChart=(name,p)=>domestic.includes(name)||name==='hackernews'||(overseas.includes(name)&&
    (p.publicFeeds?p.publicFeeds.includes(name):!p[name==='twitter'?'xFeed':name]?.trim()));
  const labels={weibo:'微博',zhihu:'知乎',bilibili:'B 站',douyin:'抖音',baidu:'百度',toutiao:'今日头条',
    twitter:'X',reddit:'Reddit',github:'GitHub',hackernews:'Hacker News',rss:'RSS'};
  function settings(saved){
    const p={...defaults,...saved};
    const ids=Array.isArray(p.sources)?p.sources:[];
    const selected=[...new Set(ids.filter(id=>typeof id==='string'&&Object.hasOwn(labels,id)))];
    const original=['weibo','zhihu','bilibili','douyin',...overseas];
    p.sources=ids.length===9&&selected.length===8&&ids.some(id=>!selected.includes(id))&&original.every(id=>selected.includes(id))
      ?defaults.sources:selected;
    if(Array.isArray(p.publicFeeds))p.publicFeeds=p.publicFeeds.filter(id=>overseas.includes(id));
    return p;
  }
  function call(action,args={}){
    return new Promise((resolve,reject)=>{
      const id=++serial;
      pending.set(id,{resolve,reject});
      window.Reader.request(id,action,JSON.stringify(args));
    });
  }
  window.readerReply=(id,result)=>{
    const entry=pending.get(id);
    if(!entry)return;
    pending.delete(id);
    if(result.error)entry.reject(new Error(result.error));
    else entry.resolve(result.value);
  };
  function ensure(token){
    if(generation!==token)throw new Error('操作已取消');
  }
  function feedUrls(name,p){
    const parts=v=>v.split(/[,，\n]+/).map(x=>x.trim()).filter(Boolean);
    switch(name){
      case 'hackernews':return ['https://news.ycombinator.com/rss'];
      case 'twitter':return [p.xFeed];
      case 'reddit':return parts(p.reddit).map(x=>'https://www.reddit.com/r/'+encodeURIComponent(x.replace(/^r\//,''))+'/.rss');
      case 'github':return parts(p.github).map(x=>{
        if(!/^[\w.-]+\/[\w.-]+$/.test(x))throw new Error('仓库名称应为 owner/repo。');
        return 'https://github.com/'+x+'/releases.atom';
      });
      case 'rss':return (p.rss.trim()||defaults.rss).split('\n').map(v=>v.trim()).filter(Boolean);
      default:return [];
    }
  }
  function safeUrl(text){
    try{
      const u=new URL(text);
      return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';
    }catch{return '';}
  }
  function parseFeed(platform,xml){
    if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw new Error('订阅格式不可用');
    const doc=new DOMParser().parseFromString(xml,'application/xml');
    if(doc.querySelector('parsererror')||!doc.querySelector('feed,rss,channel'))throw new Error('订阅格式不可用');
    const name=(doc.querySelector('channel > title,feed > title')?.textContent||labels[platform]).slice(0,80);
    const items=[];
    for(const node of doc.querySelectorAll('entry,item')){
      const title=node.querySelector('title')?.textContent.trim().slice(0,500);
      const link=node.querySelector('link[rel="alternate"],link:not([rel])');
      const url=safeUrl(link?.getAttribute('href')||link?.textContent);
      if(!title||!url)continue;
      const ts=Date.parse(node.querySelector('published,pubDate,updated')?.textContent)||0;
      const detail=(node.querySelector('description,summary,content')?.textContent||'').slice(0,4000)
        .replace(/<(script|style|noscript|iframe|form)\b[^>]*>[\s\S]*?<\/\1>/gi,' ')
        .replace(/<[^>]*>/g,' ').replace(/&nbsp;|&#160;/gi,' ').replace(/&amp;/gi,'&')
        .replace(/https?:\/\/\S+/gi,' ').replace(/\s+/g,' ').trim().slice(0,600);
      items.push({title,url,platform,detail,author:name,metric:name,rank:null,timestamp:ts/1000,
        time:ts?new Date(ts).toLocaleString('zh-CN'):'',comments:[]});
      if(items.length>=prefs.take)break;
    }
    return items;
  }
  function batch(boards){
    const items=[],health={};
    let newest;
    for(const [name,board] of Object.entries(boards)){
      items.push(...board.items);
      health[name]=board.health;
      if(board.items.length&&(!newest||board.at>newest.at))newest=board;
    }
    const latest=newest?.health;
    return {items,health,updated:newest?.updated||latest?.time||'',latestStatus:latest?.status||'',
      delayed:latest?.status==='delayed',offline:!!items.length&&items.every(i=>health[i.platform].status==='cached')};
  }
  async function refresh(token,cacheOnly=false,request={}){
    const single=request&&Object.hasOwn(request,'source');
    if(single&&!prefs?.sources.includes(request.source))throw new Error('请在“信息源”中选择要刷新的平台。');
    const selected=single?[request.source]:prefs.sources;
    const boards={};
    if(!cacheOnly&&!prefs.sources.length)throw new Error('请在“信息源”中选择要阅读的平台。');
    if(!cacheOnly&&!single)last=null;
    const names=selected.filter(n=>isChart(n,prefs));
    if(names.length){
      try{
        const charts=await window.chartApi(cacheOnly?'cached':'refresh',cacheOnly?null:{
          ...(single?{source:request.source}:{}),
          sources:names,load:()=>call('charts',{sources:names}),ensure:()=>ensure(token)
        });
        ensure(token);
        for(const name of names){
          const items=charts.items.filter(r=>r.platform===name).slice(0,prefs.take);
          boards[name]={items,health:charts.health[name],at:items.length?items[0].timestamp*1000:0};
        }
      }catch{
        ensure(token);
        for(const name of names)boards[name]={items:[],health:{status:'missing'}};
      }
    }
    if(cacheOnly)return batch(boards);
    const refreshedFeeds=new Map();
    for(const platform of selected.filter(n=>!isChart(n,prefs))){
      const items=[];
      let failures=0,fetched=0,latest=0,expiresAt=Infinity;
      for(const url of feedUrls(platform,prefs)){
        ensure(token);
        progress={label:'正在读取 '+labels[platform]};
        const key=platform+'|'+url;
        let feed;
        try{
          const rows=parseFeed(platform,await call('feed',{url}));
          ensure(token);
          feed={rows,time:Date.now()};
          refreshedFeeds.set(key,feed);
          fetched+=rows.length;
        }catch{
          ensure(token);
          failures++;
          feed=feeds.get(key);
        }
        if(!feed?.rows.length||Date.now()>=feed.time+feedLifetime)continue;
        items.push(...feed.rows);
        latest=Math.max(latest,feed.time);
        expiresAt=Math.min(expiresAt,feed.time+feedLifetime);
      }
      const status=fetched?(failures?'partial':'direct'):items.length?'cached':failures?'missing':'empty';
      const preciseTime=latest?feedTime(latest):'';
      boards[platform]={items:items.sort((a,b)=>b.timestamp-a.timestamp).slice(0,prefs.take),at:latest,
        updated:preciseTime,health:{status,time:preciseTime.slice(0,11),preciseTime,expiresAt}};
    }
    ensure(token);
    const result=batch(boards);
    if(!result.items.length)throw new Error('未获取到榜单，请检查网络或订阅设置。');
    for(const [key,feed] of refreshedFeeds)feeds.set(key,feed);
    const until=Math.min(Date.now()+batchLifetime,...Object.values(result.health).map(info=>info.expiresAt??Infinity));
    // Only a complete batch can start a new digest cache lifetime.
    if(!single||prefs.sources.length===1)last={boards,until};
    else if(last&&Date.now()<last.until)last={boards:{...last.boards,...boards},until:Math.min(last.until,until)};
    return result;
  }
  const esc=text=>String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function read(markdown){
    const html=markdown.split('\n').map(line=>{
      const link=line.match(/^- \[(.*)\]\((https:\/\/.+)\)$/);
      if(link&&safeUrl(link[2]))return '<p class="'+(/^# (?:每日简报|本机简报|晨报|晚报)/.test(markdown)?'citation':'savedLink')+'"><a href="'+esc(link[2])+'">'+esc(link[1].replace(/\\(.)/g,'$1'))+'</a></p>';
      const match=line.match(/^(#{1,3}|>) (.+)$/);
      if(!match)return line?'<p>'+esc(line)+'</p>':'';
      const tag=match[1]==='>'?'blockquote':'h'+match[1].length;
      return '<'+tag+'>'+esc(match[2])+'</'+tag+'>';
    }).join('');
    return {html,markdown};
  }
  async function generate({deliver,selection,withDetails},token){
    const allowed=selection&&new Map(selection.map(i=>[i.platform+'|'+i.url,i]));
    const batchData=last&&Date.now()<last.until?batch(last.boards):await refresh(token);
    ensure(token);
    const status=batchData.offline?'本地缓存':batchData.delayed?'更新延迟':'';
    const stamp=[batchData.updated,status].filter(Boolean).join(' · ');
    const groups=prefs.sources.map(name=>batchData.items.filter(item=>item.platform===name));
    const items=[];
    for(let i=0;i<prefs.take;i++){
      for(const group of groups){
        const item=group[i];
        if(!item||!safeUrl(item.url))continue;
        const pick=allowed?.get(item.platform+'|'+item.url);
        if(allowed&&pick?.title!==item.title)continue;
        items.push({title:item.title,url:item.url,source:labels[item.platform],translated:pick?.translated||'',
          detail:(withDetails??prefs.includeDetails)&&isChart(item.platform,prefs)&&pick?.public!==false?item.detail||'':''});
      }
    }
    if(!items.length||(allowed&&items.length!==allowed.size))throw new Error('所选内容已变化，请刷新后重新选择');
    const analysis=await call('startAnalysis',{items,stamp,threshold:prefs.threshold,limit:prefs.limit,deliver});
    return {...batchData,analysis};
  }
  window.mobileApi=async(action,data={})=>{
    const token=generation;
    switch(action){
      case 'progress':return progress;
      case 'cancel':
        if(!progress.publishing){generation++;progress={};window.Reader.cancel();}
        return;
      case 'state':case 'save':{
        if(action==='save'){
          const p=settings(data.prefs);
          data={...data,prefs:p};
          for(const name of p.sources.filter(n=>!isChart(n,p))){
            const urls=feedUrls(name,p);
            if(!urls.length||urls.some(url=>!safeUrl(url)))throw new Error('请检查 '+labels[name]+' 的订阅设置。');
          }
        }
        const state=await call(action,data);
        if(action==='save'){generation++;last=null;feeds.clear();}
        prefs=state.prefs=settings(state.prefs);
        if(action==='state')Object.assign(state,await refresh(generation,true));
        return state;
      }
      case 'read':return {...read(await call('read',data)),id:data.id};
      case 'forget':{
        const next=await call(action,data);
        prefs=next.prefs=settings(next.prefs);
        return next;
      }
      case 'test':
        await call('model',{test:true,prefs:data.prefs,key:data.key});
        ensure(token);
        return '连接成功';
      case 'initial':
        try{return await refresh(token);}finally{if(generation===token)progress={};}
      case 'refresh':
        progress={label:'正在读取热榜'};
        try{return await refresh(token,false,data);}finally{if(generation===token)progress={};}
      case 'generate':
        try{return await generate(data,++generation);}finally{progress={};}
      default:return call(action,data);
    }
  };
})();
