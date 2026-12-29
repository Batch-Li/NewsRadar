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
  let previous;
  function validEntry(entry,platform) {
    if(!entry||typeof entry.title!=='string'||!entry.title.trim()||!Number.isInteger(entry.rank)||entry.rank<1)return false;
    try{
      const url=new URL(entry.url);
      return url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&domains[platform].includes(url.hostname);
    }catch{return false;}
  }
  function usable(data) {
    if(!validTime(data?.updated)||!Array.isArray(data.boards))return [];
    return data.boards.filter(b=>sources.includes(b?.platform)&&validTime(b.time)&&
      Date.now()-Date.parse(b.time)<=(b.platform==='xiaohongshu'?48:12)*3600000&&
      Number.isInteger(b.size)&&b.size>0&&b.size<=50&&typeof b.snapshot==='boolean'&&
      Array.isArray(b.entries)&&b.entries.length>0&&b.entries.length<=50&&
      b.entries.every(entry=>validEntry(entry,b.platform)));
  }
  async function refresh(cacheOnly=false){
    if(!previous){
      try{previous=JSON.parse(localStorage.getItem(key));}catch{}
    }
    const saved=usable(previous);
    let data;
    if(!cacheOnly){
      const controller=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),12000);
      try{
        const response=await fetch('./charts.json',{cache:'no-store',signal:controller.signal});
        if(response.ok)data=await response.json();
      }catch{}finally{clearTimeout(timeout);}
    }
    const current=usable(data);
    const items=[],boards=[],health={};
    for(const platform of sources){
      const fresh=current.find(b=>b.platform===platform);
      const prior=saved.find(b=>b.platform===platform);
      const board=prior&&(!fresh||Date.parse(prior.time)>Date.parse(fresh.time))?prior:fresh;
      if(!board){health[platform]={status:'missing'};continue;}
      boards.push(board);
      const {time,size,snapshot}=board;
      const status=board===prior?'cached':snapshot?'snapshot':'direct';
      health[platform]={status,time:stamp(time),snapshot};
      for(const {title,rank,url} of board.entries){
        const relative=rank<=size?{place:rank,total:size,basis:`原榜第 ${rank} 名 · 参照前 ${size} 条`}:null;
        items.push({
          title,platform,rank,url,relative,comments:[],timestamp:Date.parse(time)/1000,
          metric:stamp(time),time:(snapshot?'快照':'采集')+' · 北京时间',
        });
      }
    }
    if(!items.length)throw new Error('暂无可用榜单，请稍后刷新。');
    const updated=current.length?data.updated:previous.updated;
    if(current.length){
      previous={updated,boards};
      try{localStorage.setItem(key,JSON.stringify(previous));}catch{}
    }
    return {items,updated:stamp(updated),health,offline:!current.length};
  }
  window.chartApi=async action=>{
    if(action==='state')return {prefs:{sources,limit:6}};
    if(action==='cached')return refresh(true);
    if(action==='refresh')return refresh();
  };
})();
