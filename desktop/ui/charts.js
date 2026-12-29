// The public reader stores only the last usable public board for each source.
(() => {
  'use strict';
  const sources=['weibo','zhihu','bilibili','douyin','xiaohongshu'];
  const domains={
    weibo:['s.weibo.com'],zhihu:['www.zhihu.com'],bilibili:['www.bilibili.com','search.bilibili.com'],
    douyin:['www.douyin.com'],xiaohongshu:['www.xiaohongshu.com']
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
      return url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&domains[platform].includes(url.hostname);
    }catch{return false;}
  }
  const expiresAt=board=>Date.parse(board.time)+(board.platform==='xiaohongshu'?48:12)*3600000;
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
    if(!cacheOnly&&(!request||request.sources.some(id=>!native.some(b=>b.platform===id&&(!b.snapshot||id==='xiaohongshu'))))){
      const controller=new AbortController();
      const covered=request?.sources.every(id=>native.some(b=>b.platform===id));
      const timeout=setTimeout(()=>controller.abort(),covered?2500:12000);
      try{
        const response=await fetch('./charts.json',{cache:'no-store',signal:controller.signal});
        if(response.ok)data=await response.json();
      }catch{}finally{clearTimeout(timeout);}
    }
    const saved=usable(previous);
    const current=usable(data);
    const items=[],boards=[],health={};
    for(const platform of sources){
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
      for(const {title,rank,url} of board.entries){
        const relative=rank<=size?{place:rank,total:size,basis:`原榜第 ${rank} 名 · 参照前 ${size} 条`}:null;
        items.push({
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
    if(action==='state')return {prefs:{sources,limit:6}};
    if(action==='cached')return refresh(true);
    if(action==='refresh')return refresh(false,request);
  };
})();
