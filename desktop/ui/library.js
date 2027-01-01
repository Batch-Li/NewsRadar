// NewsRadar · Copyright © 2026 Batch-Li
// Local reading history. Only projected public fields and explicit bookmarks leave memory.
(() => {
  'use strict';
  const domestic=window.newsDomestic=Object.freeze({
    weibo:'微博',zhihu:'知乎',bilibili:'B 站',douyin:'抖音',baidu:'百度',toutiao:'今日头条'
  });
  const platforms=new Set([...Object.keys(domestic),'twitter','reddit',
    'github','hackernews','rss','telegram','bluesky','mastodon','google_news','gdelt','cctv']);
  const searchSites=Object.freeze(['weibo','zhihu','bilibili','douyin','baidu','toutiao','cctv']);
  window.newsSearchSites=searchSites;
  function permissions(sites){
    // v0.3.1 granted CCTV access only. Never infer consent for a new provider.
    const selected=sites===true?['cctv']:searchSites.filter(id=>Array.isArray(sites)&&sites.includes(id));
    return selected.length?{sites:selected}:{};
  }
  const statuses=new Set(['direct','snapshot','cached','published','delayed','partial']);
  const MAX_RECORDS=1600, MAX_BOOKMARKS=200, MAX_VERSIONS=8, MAX_BYTES=1900000;
  const clean=(s,n=500)=>typeof s==='string'?s.replace(/\s+/g,' ').trim().slice(0,n):'';
  const fold=s=>s.normalize('NFKC').toLowerCase();
  const plain=s=>fold(s).replace(/[^\p{L}\p{N}]/gu,'');
  const descending=(a,b)=>b.updatedAt-a.updatedAt;
  const bytes=value=>JSON.stringify(value).replace(/[^\x00-\x7f]/g,'...').length;
  const validTime=t=>Number.isSafeInteger(t)&&t>=0&&t<8640000000000000;
  const rank=n=>Number.isSafeInteger(n)&&n>0?n:null;
  const normalWord=s=>fold(clean(s,64));
  // Keep a small text projection for offline reading and literal keyword matching.
  function excerpt(title,value){
    let body=clean(value,1600).replace(/https?:\/\/\S+/gi,'').trim();
    if(body.startsWith(title))body=body.slice(title.length).replace(/^[ ：:，,。.!！?？·—-]+/,'');
    if(body.length<8||title.includes(body)||/^\[?comments\]?$/i.test(body))return '';
    const chars=Array.from(body);
    if(chars.length<=120)return body;
    const end=chars.slice(0,120).reduce((last,c,i)=>'。！？'.includes(c)?i:last,-1);
    return end>=60?chars.slice(0,end+1).join(''):chars.slice(0,119).join('').trimEnd()+'…';
  }
  window.newsExcerpt=excerpt;
  const searchable=row=>fold([row.title,row.translated,row.excerpt].join('\n'));
  function publicChart(platform,prefs){
    if(Object.hasOwn(domestic,platform))return true;
    const custom={twitter:prefs.xFeed||prefs.xUsers||prefs.xKeywords,reddit:prefs.reddit||prefs.redditUsers,
      github:prefs.github,hackernews:''};
    return Object.prototype.hasOwnProperty.call(custom,platform)&&
      (Array.isArray(prefs.publicFeeds)?prefs.publicFeeds.includes(platform):!custom[platform]);
  }
  function identity(item,shared,archive=false){
    if(!item||(!archive&&!platforms.has(item.platform))||typeof item.url!=='string'||item.url.length>2048)return '';
    try{
      const url=new URL(item.url);
      if(!['http:','https:'].includes(url.protocol)||url.username||url.password||!url.hostname)return '';
      // Private search bookmarks must contain only the canonical article identifier.
      if(!shared&&item.platform==='baidu'&&!/^https:\/\/baijiahao\.baidu\.com\/s\?id=\d{1,20}$/.test(item.url))return '';
      if(!shared&&item.platform==='toutiao'&&!/^https:\/\/www\.toutiao\.com\/article\/\d{1,20}$/.test(item.url))return '';
      if(shared&&item.platform==='baidu'&&(url.origin!=='https://www.baidu.com'||url.pathname!=='/s'||
        !url.searchParams.get('wd')?.trim()||url.hash))return '';
      if(shared&&item.platform==='toutiao'&&(url.origin!=='https://www.toutiao.com'||url.search||url.hash||
        !/^\/(?:trending|article)\/\d{1,24}\/?$/.test(url.pathname)))return '';
      // Leave application parameters, keywords and fragment routes intact.
      for(const key of [...url.searchParams.keys()]){
        if(/^(utm_\w+|fbclid|gclid|spm|spm_id_from)$/i.test(key))url.searchParams.delete(key);
      }
      url.searchParams.sort();
      return (shared?'public:':'feed:')+(archive?'archive':item.platform)+'|'+url.href;
    }catch{return '';}
  }
  function matches(text,word){
    let from=0;
    while(word&&from<text.length){
      const at=text.indexOf(word,from);
      if(at<0)return false;
      const before=at>0&&/[a-z0-9]/.test(text[at-1])&&/^[a-z0-9]/.test(word);
      const after=/[a-z0-9]/.test(text[at+word.length]||'')&&/[a-z0-9]$/.test(word);
      if(!before&&!after)return true;
      from=at+word.length;
    }
    return false;
  }

  // A common brand or an identical translation is insufficient if the original facts conflict.
  function fingerprint(title){
    const text=fold(title);
    const numbers=(text.match(/\d+(?:[.,]\d+)*(?:%|万|亿|千)?|[零一二三四五六七八九十百千万亿两]+(?=[名人岁天次家辆架场例起项])/g)||[]).join('|');
    const negative=/否认|不实|辟谣|谣言|假消息|并非|未(?!来)|不(?!仅|但)|无|没|取消|澄清|撤回|禁止|暂停|失败|\b(?:not|no|never|denies|denied|false|cancels?|rejects?)\b/.test(text);
    const falling=/下降|下跌|下调|减少|降低|降价|关闭|下架|停售|\b(?:drops?|falls?|down|cuts?)\b/.test(text);
    const compact=plain(text);
    const grams=new Set();
    for(let i=1;i<compact.length;i++)grams.add(compact.slice(i-1,i+1));
    return {compact,grams,guard:numbers+'/'+negative+'/'+falling};
  }
  function similar(a,b){
    if(a.guard!==b.guard||!a.compact||!b.compact)return false;
    if(a.compact===b.compact)return true;
    const n=a.grams.size,m=b.grams.size;
    if(Math.min(n,m)<7||2*Math.min(n,m)<.84*(n+m))return false;
    let common=0;
    for(const gram of a.grams)if(b.grams.has(gram))common++;
    return 2*common>=.84*(n+m);
  }
  function aggregate(rows){
    const groups=[],index=new Map();
    for(const row of rows){
      const signatures=[fingerprint(row.title)];
      if(row.translated)signatures.push(fingerprint(row.translated));
      const link=row.key.slice(row.key.indexOf('|')+1);
      const keys=new Set(['url:'+link]);
      for(const shape of signatures)for(const pair of shape.grams)keys.add(pair);
      const candidates=new Set();
      if(!row.split)for(const key of keys)for(const g of index.get(key)||[])candidates.add(g);
      // Compare against the anchor, never a chain of progressively weaker matches.
      let group;
      for(const g of candidates){
        if(g.shapes[0].guard!==signatures[0].guard)continue;
        if(g.link===link||signatures.some(a=>g.shapes.some(b=>similar(a,b)))){
          group=g;
          break;
        }
      }
      if(!group){
        group={shapes:signatures,link,members:[]};
        groups.push(group);
        if(!row.split)for(const key of keys){
          if(!index.has(key))index.set(key,[]);
          index.get(key).push(group);
        }
      }
      group.members.push(row);
    }
    return groups.map(group=>group.members);
  }

  window.newsLibrary=(saved={},onChange=()=>{})=>{
    const follows=new Map(),rules=new Map(),records=new Map(),byKey=new Map();
    let current=new Map(),prefs={},seq=0;
    const terms=()=>[...follows.values()].map(row=>({...row,...permissions(row.sites)}));
    const filters=()=>[...rules.values()].map(row=>({...row}));
    function remember(row){
      records.set(row.id,row);
      byKey.set(row.key,row);
    }
    const version=row=>({title:row.title,...(row.excerpt?{excerpt:row.excerpt}:{}),translated:row.translated,rank:row.rank,updatedAt:row.updatedAt,status:row.status});
    function validVersion(raw){
      if(!raw||!clean(raw.title)||!validTime(raw.updatedAt)||!statuses.has(raw.status))return null;
      const summary=excerpt(clean(raw.title),raw.excerpt);
      return {title:clean(raw.title),...(summary?{excerpt:summary}:{}),translated:clean(raw.translated),rank:rank(raw.rank),updatedAt:raw.updatedAt,status:raw.status};
    }
    if(saved?.version===1){
      if(Number.isSafeInteger(saved.seq)&&saved.seq>=0&&saved.seq<1e12)seq=saved.seq;
      for(const term of Array.isArray(saved.follows)?saved.follows.slice(0,100):[]){
        const keyword=clean(term?.keyword,64);
        if(keyword)follows.set(fold(keyword),{keyword,category:clean(term.category,32),muted:term.muted===true,...permissions(term.sites===undefined?term.active===true:term.sites)});
      }
      for(const rule of Array.isArray(saved.rules)?saved.rules.slice(0,100):[]){
        const keyword=clean(rule?.keyword,64);
        if(keyword&&['block','reduce'].includes(rule.mode))rules.set(fold(keyword),{keyword,mode:rule.mode});
      }
      let bookmarked=0;
      for(const item of Array.isArray(saved.items)?saved.items.slice(0,MAX_RECORDS):[]){
        const v=validVersion(item);
        if(!v||typeof item.id!=='string'||!/^l[0-9a-z]{1,8}$/.test(item.id)||records.has(item.id))continue;
        const shared=item.public===true&&publicChart(item.platform,{});
        const favorite=item.saved===true;
        // A retired source can only survive as an explicit bookmark.
        const archive=favorite&&!platforms.has(item.platform)&&typeof item.platform==='string'&&!!item.platform;
        const key=identity(item,shared,archive);
        if(!key||byKey.has(key)||(!shared&&!favorite)||!validTime(item.firstSeen)||item.firstSeen>v.updatedAt)continue;
        if(favorite&&++bookmarked>MAX_BOOKMARKS)continue;
        const history=(shared||archive)&&Array.isArray(item.history)?item.history.slice(0,MAX_VERSIONS)
          .map(validVersion).filter(old=>old&&old.updatedAt>=item.firstSeen&&old.updatedAt<=v.updatedAt).sort(descending):[];
        const row={...v,key,id:item.id,platform:archive?'archive':item.platform,url:item.url,firstSeen:item.firstSeen,public:shared,
          remote:!shared&&searchSites.includes(item.platform),analyzed:item.analyzed===true,read:item.read===true,saved:favorite,split:item.split===true,history};
        if(!shared)row.bookmark={...v,url:row.url};
        remember(row);
        seq=Math.max(seq,parseInt(item.id.slice(1),36));
      }
    }

    function flags(row){
      const text=searchable(row);
      let blocked=false,reduced=false;
      const keywords=[];
      for(const [key,term] of follows){
        if(row.remote&&(term.muted||!term.sites?.includes(row.platform)||row.matched&&!row.matched.has(key)))continue;
        if(matches(text,key))keywords.push(term.keyword);
      }
      for(const [key,rule] of rules)if(matches(text,key)){
        if(rule.mode==='block')blocked=true;
        else reduced=true;
      }
      return {keywords,blocked,reduced};
    }
    function priority(row){
      return row.saved?4:current.has(row.id)?3:flags(row).keywords.length?2:1;
    }
    function ordered(){
      return [...records.values()].map(row=>({row,p:priority(row)}))
        .sort((a,b)=>b.p-a.p||descending(a.row,b.row)).map(x=>x.row);
    }
    function backup(){
      const data={version:1,seq,follows:terms(),rules:filters(),items:[]};
      let size=bytes(data);
      const versions=[];
      for(const row of ordered()){
        if(data.items.length>=MAX_RECORDS)break;
        if(!row.public&&!row.saved)continue;
        const item={id:row.id,platform:row.platform,url:row.url,public:row.public,firstSeen:row.firstSeen,
          analyzed:!!row.analyzed,read:row.read,saved:row.saved,split:row.split,...(row.bookmark||version(row))};
        const n=bytes(item)+1;
        if(size+n>MAX_BYTES)continue;
        data.items.push(item);
        size+=n;
        if((row.public||row.platform==='archive')&&row.history.length)versions.push([item,row.history]);
      }
      for(const [item,history] of versions)for(const old of history){
        const n=bytes(old)+(item.history?1:14);
        if(size+n>MAX_BYTES)break;
        (item.history??=[]).push({...old});
        size+=n;
      }
      return data;
    }
    const persist=()=>onChange(backup());

    function ingest(batch,config={},translate=()=>'',now=Date.now()){
      prefs=config;
      current=new Map();
      let dirty=false;
      for(const item of batch.items||[]){
        if(!item||!clean(item.title))continue;
        const remote=item.platform==='cctv'||(item.remote===true&&searchSites.includes(item.platform));
        if(!remote&&prefs.sources&&!prefs.sources.includes(item.platform))continue;
        const shared=!remote&&publicChart(item.platform,prefs);
        const key=identity(item,shared);
        if(!key)continue;
        let row=byKey.get(key);
        if(row&&current.has(row.id))continue;
        const raw=remote?(item.stale?'cached':'direct'):batch.health?.[item.platform]?.status;
        const status=statuses.has(raw)?raw:'cached';
        const title=clean(item.title);
        const summary=excerpt(title,item.detail);
        const translated=remote?'':clean(translate?.(item.title));
        const position=rank(item.rank);
        const direct=status==='direct';
        const observed=Number(item.timestamp)*1000;
        if(!row){
          const at=(!direct||remote)&&validTime(observed)&&observed>0&&observed<now?observed:now;
          row={key,id:'l'+(++seq).toString(36),public:shared,remote,platform:item.platform,url:item.url,
            title,excerpt:summary,translated,rank:position,status,firstSeen:at,updatedAt:at,read:!direct,saved:false,split:false,history:[]};
          remember(row);
          dirty||=shared;
        }else{
          // Failed, cached and older observations never overwrite a confirmed headline or reopen it.
          const changed=title!==row.title&&plain(title)!==plain(row.title);
          if(direct&&now>=row.updatedAt&&(changed||row.status!=='direct')){
            if(changed&&row.status==='direct')row.history=[version(row),...row.history].slice(0,MAX_VERSIONS);
            Object.assign(row,{title,excerpt:changed?summary:summary||row.excerpt,translated,rank:position,status,url:item.url,updatedAt:now,read:false,analyzed:false});
            dirty||=shared;
          }else if(changed&&['snapshot','published'].includes(status)&&row.status!=='direct'&&
                   validTime(observed)&&observed>row.updatedAt&&observed<=now){
            row.history=[version(row),...row.history].slice(0,MAX_VERSIONS);
            Object.assign(row,{title,excerpt:changed?summary:summary||row.excerpt,translated,rank:position,status,url:item.url,updatedAt:observed});
            dirty||=shared;
          }else if(!changed){
            if(summary&&summary!==row.excerpt&&(!row.excerpt||direct&&now>=row.updatedAt)){
              row.excerpt=summary;dirty||=shared;
            }
            if(translated&&translated!==row.translated){row.translated=translated;dirty||=shared;}
            if(direct&&now>=row.updatedAt&&row.rank!==position){row.rank=position;dirty||=shared;}
          }
        }
        if(remote)row.matched=item.matched?new Set(item.matched.map(normalWord)):null;
        current.set(row.id,{status,rank:position});
      }
      for(const row of records.values()){
        if(row.remote&&!row.saved&&!current.has(row.id)){
          records.delete(row.id);
          byKey.delete(row.key);
        }
      }
      if(records.size>MAX_RECORDS){
        // A broad search must not evict the public reading history.
        for(const row of ordered().filter(row=>row.public||row.saved||!row.remote).slice(MAX_RECORDS)){
          if(current.has(row.id)||row.saved)continue;
          records.delete(row.id);
          byKey.delete(row.key);
          dirty||=row.public;
        }
      }
      if(dirty)persist();
    }

    function present(row){
      return {id:row.id,platform:row.platform,url:row.url,firstSeen:row.firstSeen,read:row.read,saved:row.saved,
        analyzed:!!row.analyzed,split:row.split,public:row.public,remote:row.remote,current:current.has(row.id),...version(row),...current.get(row.id),...flags(row)};
    }
    function timeline(rows){
      return rows.flatMap(row=>[present(row),...row.history.map(v=>({
        id:row.id,platform:row.platform,url:row.url,firstSeen:row.firstSeen,...v,read:true,saved:row.saved,
        analyzed:!!row.analyzed,split:row.split,public:row.public,current:false,historical:true
      }))]).sort(descending);
    }
    function meta(item){
      const row=typeof item==='string'?records.get(item):byKey.get(identity(item,!item?.remote&&publicChart(item?.platform,prefs)));
      if(row)return present(row);
      return {id:'',read:false,saved:false,split:false,...flags({title:clean(item?.title),translated:clean(item?.translated)})};
    }
    function get(id){
      const row=records.get(id);
      return row?{...present(row),timeline:timeline([row])}:null;
    }
    // A separate projection for a single, on-demand background lookup. Never reopen
    // a hidden item through one of its older versions, a bookmark, or a search result.
    function evidenceRows(){
      const rows=[];
      for(const row of records.values()){
        if(!row.public||row.remote||row.platform==='archive'||flags(row).blocked)continue;
        if(prefs.sources&&!prefs.sources.includes(row.platform))continue;
        if(!publicChart(row.platform,prefs))continue;
        const base={id:row.id,platform:row.platform,public:true,url:row.url};
        rows.push({...base,...version(row),at:row.updatedAt});
        for(const v of row.history)if(!flags(v).blocked)rows.push({...base,...v,at:v.updatedAt,historical:true});
      }
      return rows;
    }
    function list({view='following',keyword='',category='',query='',source='',current:active=false}={}){
      const selected=normalWord(keyword),search=fold(clean(query));
      const rows=[];
      for(const row of records.values()){
        if(row.platform==='archive'&&view!=='saved')continue;
        if((active&&!current.has(row.id))||(source&&row.platform!==source))continue;
        if(row.remote&&view!=='saved'&&(view!=='following'||!current.has(row.id)))continue;
        if(view==='saved'&&!row.saved)continue;
        if(view==='unread'&&row.read)continue;
        const {keywords,blocked}=flags(row);
        if(blocked&&view!=='saved')continue;
        if(search&&!searchable(row).includes(search))continue;
        if((selected||category||view==='following')&&!keywords.some(word=>{
          const term=follows.get(fold(word));
          return (!selected||selected===fold(word))&&(!category||category===term.category)&&(selected||!term.muted);
        }))continue;
        if(view==='unread'&&!selected&&keywords.length&&keywords.every(word=>follows.get(fold(word)).muted))continue;
        rows.push(row);
      }
      return aggregate(rows.sort(descending)).map(group=>{
        const items=group.map(present);
        return {...items[0],items,timeline:timeline(group),read:items.every(item=>item.read),
          saved:items.some(item=>item.saved),reduced:items.some(item=>item.reduced),
          keywords:[...new Set(items.flatMap(item=>item.keywords))],
          firstSeen:Math.min(...items.map(item=>item.firstSeen))};
      }).sort((a,b)=>Number(a.reduced)-Number(b.reduced)||descending(a,b));
    }
    // Group only approved items. A filtered-out article must not reappear as an excerpt or citation.
    function selectedPublic(ids){
      const rows=[];
      for(const id of new Set(ids)){
        const row=records.get(id);
        if(!row?.public||!current.has(id)||row.remote||flags(row).blocked)continue;
        rows.push(row);
      }
      return aggregate(rows.sort(descending)).map(group=>group.map(present));
    }
    function subscriptions(){
      const termsByKey=new Map(terms().map(term=>[term.keyword,{...term,count:0,unread:0}]));
      for(const row of records.values()){
        const {keywords,blocked}=flags(row);
        if(row.platform==='archive'||blocked||row.remote&&!current.has(row.id))continue;
        for(const word of keywords){
          const term=termsByKey.get(word);
          term.count++;
          if(!row.read)term.unread++;
        }
      }
      return [...termsByKey.values()];
    }
    function follow(value,category='',sites=[]){
      const keyword=clean(value,64),key=fold(keyword);
      if(!key)return false;
      if(!follows.has(key)&&follows.size>=100)throw new Error('最多关注 100 个关键词');
      follows.set(key,{keyword,category:clean(category,32),muted:follows.get(key)?.muted||false,...permissions(sites)});
      persist();
      return true;
    }
    function unfollow(value){
      if(!follows.delete(normalWord(value)))return false;
      persist();
      return true;
    }
    function mute(value,muted=true){
      const term=follows.get(normalWord(value));
      if(!term)return false;
      term.muted=!!muted;
      persist();
      return true;
    }
    function rule(value,mode){
      const keyword=clean(value,64),key=fold(keyword);
      if(!key||!['block','reduce','off'].includes(mode))return false;
      if(mode==='off')rules.delete(key);
      else{
        if(!rules.has(key)&&rules.size>=100)throw new Error('最多设置 100 个过滤词');
        rules.set(key,{keyword,mode});
      }
      persist();
      return true;
    }
    function set(ids,property,value){
      let dirty=false,changed=false;
      const targets=new Set(Array.isArray(ids)?ids:[ids]);
      if(property==='saved'&&value&&[...records.values()].filter(r=>r.saved||targets.has(r.id)).length>MAX_BOOKMARKS)
        throw new Error('最多收藏 200 条，请先整理收藏');
      for(const id of targets){
        const row=records.get(id);
        if(!row||row[property]===!!value)continue;
        if(property==='saved'){
          // Pin only the private version the user chose, never later private updates.
          if(!row.public)row.bookmark=value?{...version(row),url:row.url}:null;
        }
        row[property]=!!value;
        dirty||=row.public||row.saved||property==='saved';
        changed=true;
      }
      if(dirty)persist();
      return changed;
    }
    return {ingest,list,get,meta,selectedPublic,evidenceRows,hidden:row=>flags({...row,excerpt:row.excerpt||row.detail}).blocked,export:backup,active:()=>terms().filter(t=>t.sites&&!t.muted).map(t=>t.keyword),
      searches:()=>terms().filter(t=>!t.muted).flatMap(t=>(t.sites||[]).map(site=>({site,keyword:t.keyword}))),follow,unfollow,mute,follows:subscriptions,rule,rules:filters,
      markAnalyzed:ids=>set(ids,'analyzed',true),markRead:(id,value=true)=>set(id,'read',value),favorite:(id,value=true)=>set(id,'saved',value),
      split:(id,value=true)=>set(id,'split',value)};
  };
})();
