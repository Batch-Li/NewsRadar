// The public reader stores only the last usable public board for each source.
(() => {
  'use strict';
  const defaults=window.newsDefaultCharts=Object.freeze(['weibo','zhihu','bilibili','douyin','baidu','toutiao']);
  const sources=[...defaults,'twitter','reddit','github','hackernews'];
  const domains={
    weibo:['s.weibo.com'],zhihu:['www.zhihu.com'],bilibili:['www.bilibili.com','search.bilibili.com'],
    douyin:['www.douyin.com'],baidu:['www.baidu.com'],toutiao:['www.toutiao.com'],
    twitter:['x.com'],reddit:['www.reddit.com'],github:['github.com'],hackernews:['news.ycombinator.com']
  };
  const key='newsradar.public.v1';
  const stamp=value=>value.slice(5,16).replace('T',' ');
  const validTime=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$/.test(value)
    &&Date.parse(value)<=Date.now()+300000;
  // Three missed half-hour updates warrant a visible delay indicator.
  const delayedAfter=90*60*1000;
  let previous;
  function validEntry(entry,platform) {
    if(!entry||typeof entry.title!=='string'||!entry.title.trim()||!Number.isInteger(entry.rank)||entry.rank<1)return false;
    try{
      const url=new URL(entry.url);
      if(url.protocol!=='https:'||url.username||url.password||url.port||!domains[platform].includes(url.hostname))return false;
      if(platform==='baidu')return url.pathname==='/s'&&!!url.searchParams.get('wd')?.trim()&&!url.hash;
      if(platform==='toutiao')return /^\/(?:trending|article)\/\d{1,24}\/?$/.test(url.pathname)&&!url.search&&!url.hash;
      return true;
    }catch{return false;}
  }
  function expiresAt(board) {
    let hours=12;
    if(board.platform==='reddit'&&board.snapshot)hours=48;
    return Date.parse(board.time)+hours*3600000;
  }
  function usable(data) {
    if(!validTime(data?.updated)||!Array.isArray(data.boards))return [];
    return data.boards.filter(b=>sources.includes(b?.platform)&&validTime(b.time)&&
      Date.now()<expiresAt(b)&&
      Number.isInteger(b.size)&&b.size>0&&b.size<=50&&typeof b.snapshot==='boolean'&&
      Array.isArray(b.entries)&&b.entries.length>0&&b.entries.length<=50&&
      b.entries.every(entry=>validEntry(entry,b.platform)));
  }
  async function refresh(cacheOnly=false,request){
    if(!previous){
      try{previous=JSON.parse(localStorage.getItem(key));}catch{}
    }
    let data;
    let native=[];
    if(request){
      try{native=usable(await request.load());}catch{}
    }
    const needsPublished=id=>defaults.includes(id)&&!native.some(b=>b.platform===id&&!b.snapshot);
    if(!cacheOnly&&(!request||request.sources.some(needsPublished))){
      const controller=new AbortController();
      const covered=request?.sources.every(id=>native.some(b=>b.platform===id));
      const timeout=setTimeout(()=>controller.abort(),covered?2500:12000);
      try{
        const response=await fetch('./charts.json',{cache:'no-store',signal:controller.signal});
        if(response.ok)data=await response.json();
      }catch{}finally{clearTimeout(timeout);}
    }
    const saved=usable(previous);
    const current=usable(data).filter(b=>defaults.includes(b.platform));
    const items=[],boards=[],health={};
    for(const platform of window.Reader?sources:defaults){
      const direct=native.find(b=>b.platform===platform);
      const published=current.find(b=>b.platform===platform);
      const fresh=direct&&(!published||direct.time>=published.time)?direct:published;
      const prior=saved.find(b=>b.platform===platform);
      const board=prior&&(!fresh||Date.parse(prior.time)>Date.parse(fresh.time))?prior:fresh;
      if(!board){health[platform]={status:'missing'};continue;}
      boards.push(board);
      const {time,size,snapshot}=board;
      const delayed=Date.now()-Date.parse(time)>delayedAfter;
      const status=board===prior?'cached':snapshot?'snapshot':delayed?'delayed':
        request&&board!==direct?'published':'direct';
      health[platform]={status,time:stamp(time),preciseTime:time.slice(5,19).replace('T',' '),
        snapshot,expiresAt:expiresAt(board)};
      for(const {title,rank,url,detail} of board.entries){
        const relative=rank<=size?{place:rank,total:size,basis:`原榜第 ${rank} 名 · 参照前 ${size} 条`}:null;
        const provider=snapshot?'okdata.online':({twitter:'Trends24',reddit:'Reddit Popular',github:'GitHub Trending',hackernews:'Hacker News'})[platform];
        items.push({
          author:provider||'',...(typeof detail==='string'?{detail:detail.slice(0,600)}:{}),
          title,platform,rank,url,relative,comments:[],timestamp:Date.parse(time)/1000,
          metric:stamp(time),time:(snapshot?'快照':'采集')+' · 北京时间',
        });
      }
    }
    if(!items.length)throw new Error('暂无可用榜单，请稍后刷新。');
    const updated=boards.map(board=>board.time).sort().pop();
    if(current.length||native.length){
      previous={updated,boards};
      try{localStorage.setItem(key,JSON.stringify(previous));}catch{}
    }
    const offline=boards.every(b=>health[b.platform].status==='cached');
    return {items,updated:stamp(updated),health,offline};
  }
  window.chartApi=async (action,request)=>{
    if(action==='state')return {prefs:{sources:defaults,limit:6}};
    if(action==='cached')return refresh(true);
    if(action==='refresh')return refresh(false,request);
  };
})();
