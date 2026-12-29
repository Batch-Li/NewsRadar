// NewsRadar · Copyright © 2026 Batch-Li
(() => {
  'use strict';
  const pending=new Map();
  let serial=0, generation=0, progress={}, last=null;
  let prefs;
  const domestic=['weibo','zhihu','bilibili','douyin','xiaohongshu'];
  const defaults={sources:domestic,endpoint:'https://api.deepseek.com',model:'deepseek-flash',
    take:30,limit:6,threshold:5,webhook:false,platform:'feishu',xFeed:'',rss:'',reddit:'technology',github:''};
  const labels={weibo:'微博',zhihu:'知乎',bilibili:'B 站',douyin:'抖音',xiaohongshu:'小红书',
    twitter:'X',reddit:'Reddit',github:'GitHub',hackernews:'Hacker News',rss:'RSS'};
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
      case 'rss':return p.rss.split('\n').map(v=>v.trim()).filter(Boolean);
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
      items.push({title,url,platform,author:name,metric:name,rank:null,timestamp:ts/1000,
        time:ts?new Date(ts).toLocaleString('zh-CN'):'',comments:[]});
      if(items.length>=prefs.take)break;
    }
    return items;
  }
  async function refresh(token,cacheOnly=false){
    const result={items:[],health:{},updated:'',offline:false};
    const names=prefs.sources.filter(n=>domestic.includes(n));
    if(names.length){
      try{
        const charts=await window.chartApi(cacheOnly?'cached':'refresh');
        result.updated=charts.updated;
        result.offline=charts.offline;
        for(const name of names){
          result.items.push(...charts.items.filter(r=>r.platform===name).slice(0,prefs.take));
          result.health[name]=charts.health[name];
        }
      }catch{for(const name of names)result.health[name]={status:'missing'};}
    }
    if(cacheOnly)return result;
    for(const platform of prefs.sources.filter(n=>!domestic.includes(n))){
      const items=[];
      let failures=0;
      for(const url of feedUrls(platform,prefs)){
        ensure(token);
        progress={label:'正在读取 '+labels[platform]};
        try{items.push(...parseFeed(platform,await call('feed',{url})));}catch{failures++;}
      }
      result.items.push(...items.sort((a,b)=>b.timestamp-a.timestamp).slice(0,prefs.take));
      result.health[platform]={status:items.length?(failures?'partial':'direct'):failures?'missing':'empty'};
    }
    ensure(token);
    if(!result.items.length)throw new Error('未获取到榜单，请检查网络或订阅设置。');
    if(!result.updated)result.updated=new Date().toLocaleString('zh-CN',{hour12:false});
    last=result;
    return result;
  }
  const esc=text=>String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const plain=text=>String(text).replace(/\s+/g,' ').replace(/[<>[\]`*\\]/g,'').trim();
  function read(markdown){
    const html=markdown.split('\n').map(line=>{
      const link=line.match(/^- \[(.*)\]\((https:\/\/.+)\)$/);
      if(link&&safeUrl(link[2]))return '<p><a href="'+esc(link[2])+'">'+esc(link[1].replace(/\\(.)/g,'$1'))+'</a></p>';
      const match=line.match(/^(#{1,3}|>) (.+)$/);
      if(!match)return line?'<p>'+esc(line)+'</p>':'';
      const tag=match[1]==='>'?'blockquote':'h'+match[1].length;
      return '<'+tag+'>'+esc(match[2])+'</'+tag+'>';
    }).join('');
    return {html,markdown};
  }
  async function generate(deliver,token){
    const {items}=last||await refresh(token);
    const unique=Array.from(new Map(items.map(item=>[item.url,item])).values());
    const ranked=[];
    for(let start=0;start<unique.length;start+=30){
      ensure(token);
      progress={label:'正在分析 '+Math.min(start+30,unique.length)+' / '+unique.length};
      const batch=unique.slice(start,start+30).map((item,i)=>({id:i,title:item.title,source:labels[item.platform]}));
      const response=await call('model',{items:batch});
      ensure(token);
      let parsed;
      try{parsed=JSON.parse(response.slice(response.indexOf('{'),response.lastIndexOf('}')+1));}catch{}
      if(!Array.isArray(parsed?.items))throw new Error('未收到结构化摘要，请检查模型设置。');
      for(const r of parsed.items){
        if(!Number.isInteger(r?.id)||!batch[r.id]||typeof r.summary!=='string'||!r.summary.trim()||
           !Number.isFinite(r.score)||r.score<prefs.threshold||r.score>10)continue;
        ranked.push({...unique[start+r.id],score:r.score,summary:plain(r.summary).slice(0,420)});
      }
    }
    const counts={},seen=new Set(),lines=[];
    for(const row of ranked.sort((a,b)=>b.score-a.score)){
      const key=row.title.replace(/\s+/g,'').toLowerCase();
      if(seen.has(key)||(counts[row.platform]||0)>=prefs.limit)continue;
      counts[row.platform]=(counts[row.platform]||0)+1;
      seen.add(key);
      lines.push('## '+plain(row.title),'',row.summary,'',
        '- ['+labels[row.platform]+' · '+row.score+' 分]('+row.url.replaceAll('(','%28').replaceAll(')','%29')+')','');
    }
    if(!seen.size)throw new Error('本次没有入选条目，可调整最低评分。');
    const selection='采集 '+items.length+' · 入选 '+seen.size;
    const markdown=['# 每日简报','', '> '+selection,'',...lines].join('\n');
    progress={label:'正在保存简报',publishing:true};
    const history=await call('archive',{markdown,ai:true});
    let delivery='';
    if(deliver){
      progress={label:'正在推送',publishing:true};
      try{delivery=await call('push',{text:markdown});}catch{delivery='简报已保存，请检查推送设置。';}
    }
    return {digest:read(markdown),history,delivery,selection};
  }
  window.mobileApi=async(action,data={})=>{
    const token=generation;
    switch(action){
      case 'progress':return progress;
      case 'cancel':
        if(!progress.publishing){generation++;window.Reader.cancel();}
        return;
      case 'state':case 'save':{
        if(action==='save'){
          const p=data.prefs;
          for(const name of p.sources.filter(n=>!domestic.includes(n))){
            const urls=feedUrls(name,p);
            if(!urls.length||urls.some(url=>!safeUrl(url)))throw new Error('请检查 '+labels[name]+' 的订阅设置。');
          }
        }
        const state=await call(action,data);
        if(action==='save'){generation++;last=null;}
        prefs=state.prefs={...defaults,...state.prefs};
        if(action==='state')Object.assign(state,await refresh(generation,true));
        return state;
      }
      case 'read':return read(await call('read',data));
      case 'test':
        await call('model',{test:true,prefs:data.prefs,key:data.key});
        ensure(token);
        return '连接成功';
      case 'initial':return refresh(token);
      case 'refresh':
        progress={label:'正在读取热榜'};
        try{return await refresh(token);}finally{progress={};}
      case 'generate':
        try{return await generate(data.deliver,++generation);}finally{progress={};}
      default:return call(action,data);
    }
  };
})();
