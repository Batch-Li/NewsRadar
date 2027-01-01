// NewsRadar · Copyright © 2026 Batch-Li
// Keep one bounded comparison per source. Private feeds live only in this session.
window.newsBoardChanges=(saved={},persist=()=>{})=>{
  const boards=new Map();
  const day=24*60*60*1000;
  function publicChart(id,p){
    if(['weibo','zhihu','bilibili','douyin','baidu','toutiao'].includes(id))return true;
    const custom={twitter:p.xFeed||p.xUsers||p.xKeywords,reddit:p.reddit||p.redditUsers,github:p.github,hackernews:''};
    return Object.prototype.hasOwnProperty.call(custom,id)&&(p.publicFeeds?p.publicFeeds.includes(id):!custom[id]);
  }
  for(const [id,board] of Object.entries(saved||{})){
    if(Array.isArray(board?.rows)&&board.rows.length<=50&&Number.isFinite(board.at)&&
      board.rows.every(r=>Array.isArray(r)&&typeof r[0]==='string'&&Number.isInteger(r[1])&&
        typeof r[2]==='boolean'&&Number.isInteger(r[3])))boards.set(id,{...board,public:true});
  }
  function write(){
    const data={};
    for(const [id,{at,take,rows,public:shared}] of boards)if(shared)data[id]={at,take,rows};
    persist(data);
  }
  function configure(prefs,resetCustom=false){
    let dirty=false;
    for(const [id,b] of boards){
      if(!prefs.sources.includes(id)||b.take!==(prefs.take||50)||
        b.public!==publicChart(id,prefs)||(resetCustom&&!b.public)){
        boards.delete(id);
        dirty||=b.public;
      }
    }
    if(dirty)write();
  }
  function update({items,health={}},prefs,now=Date.now()){
    configure(prefs);
    const marks=new Map();
    let dirty=false,compared=false;
    const comparedSources=[];
    for(const id of prefs.sources){
      const info=health[id];
      if(info?.status!=='direct')continue;
      const group=items.filter(item=>item.platform===id&&item.url);
      if(!group.length)continue;
      const board=boards.get(id);
      const previous=board&&now>=board.at&&now-board.at<day?board:null;
      const old=new Map(previous?.rows.map(row=>[row[0],row]));
      const current=new Map(group.map(item=>[item.boardId||item.url,item.rank||0]));
      const membership=old.size!==current.size||[...current.keys()].some(key=>!old.has(key));
      const reordered=membership||[...current].some(([key,rank])=>old.get(key)[1]!==rank);
      const rows=[];
      for(const [key,rank] of current){
        const before=old.get(key);
        const added=membership?!!previous&&!before:before[2];
        const move=reordered?(before?.[1]&&rank?before[1]-rank:0):before[3];
        rows.push([key,rank,added,move]);
      }
      const shared=publicChart(id,prefs);
      const next={at:membership?now:previous.at,take:prefs.take||50,rows,public:shared};
      boards.set(id,next);
      dirty||=shared&&reordered;
      compared||=!!previous;
      if(previous)comparedSources.push(id);
      const byKey=new Map(rows.map(row=>[row[0],row]));
      for(const item of group){
        const key=item.boardId||item.url;
        const row=byKey.get(key);
        if(!row)continue;
        marks.set(item,{added:row[2],move:row[3]});
        byKey.delete(key);
      }
    }
    if(dirty)write();
    return {compared,comparedSources,items:items.map(item=>({...item,added:false,move:0,...marks.get(item)}))};
  }
  // A single board must not advance the comparison baseline of its neighbours.
  function replaceSource(current,source,result){
    const {prefs}=current;
    if(!prefs.sources.includes(source))throw new Error('请选择已启用的信息源');
    const info=result?.health?.[source];
    const rows=result?.items?.filter(row=>row.platform===source)||[];
    const before=current.items.filter(row=>row.platform===source);
    const health={...current.health};
    const cached=info?.status==='cached'&&before.length;
    const patch={health};
    if(!rows.length||cached||['missing','empty','credentials'].includes(info?.status)){
      const status=before.length?'cached':['empty','credentials'].includes(info?.status)?info.status:'missing';
      health[source]={...health[source],status};
    }else{
      if(info)health[source]=info;
      const next=update({items:rows,health:{[source]:info}},prefs);
      const compared=new Set(current.comparedSources);
      if(next.compared)compared.add(source);
      else compared.delete(source);
      patch.comparedSources=[...compared];
      patch.compared=compared.size>0;
      patch.items=prefs.sources.flatMap(id=>id===source?next.items:current.items.filter(row=>row.platform===id));
      if(!current.updated||current.offline||prefs.sources.length===1){
        patch.updated=result.updated;
        patch.latestStatus=info?.status;
        patch.delayed=info?.status==='delayed';
      }
    }
    const items=patch.items||current.items;
    patch.offline=items.length>0&&items.every(row=>health[row.platform]?.status==='cached');
    return patch;
  }
  return {configure,update,replaceSource,publicChart};
};
