// Public board timestamps use Beijing time, as supplied by the chart collector.
(() => {
  'use strict';
  const sources=['weibo','zhihu','bilibili','douyin','xiaohongshu'];
  const stamp=value=>value.slice(5,16).replace('T',' ');
  async function refresh(){
    const response=await fetch('./charts.json',{cache:'no-store'});
    if(!response.ok)throw new Error('热榜读取失败，请重新刷新。');
    const {updated,boards}=await response.json();
    const items=[];
    for(const board of boards){
      if(!sources.includes(board.platform))continue;
      const {platform,time,size,snapshot}=board;
      for(const {title,rank,url} of board.entries){
        const relative=rank>0&&rank<=size?
          {place:rank,total:size,basis:`原榜第 ${rank} 名 · 参照前 ${size} 条`}:null;
        items.push({
          title,platform,rank,url,relative,comments:[],timestamp:Date.parse(time)/1000,
          metric:stamp(time),time:(snapshot?'快照':'采集')+' · 北京时间',
        });
      }
    }
    if(!items.length)throw new Error('暂时没有榜单，请稍后刷新。');
    return {items,updated:stamp(updated)};
  }
  window.chartApi=async action=>{
    if(action==='state')return {prefs:{sources}};
    if(action==='refresh')return refresh();
  };
})();
