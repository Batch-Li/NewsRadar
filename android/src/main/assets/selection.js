// NewsRadar · Copyright © 2026 Batch-Li
// Local, read-only results first. A separate, confirmed search uses a visible keyword only.
(function(root){
  'use strict';
  const captions={correction:'更正线索',preview:'预告线索',uncertain:'待核实',update:'进展线索'};
  const day=n=>new Date(n+28800000).toISOString().slice(0,10);
  const brief=(s,n)=>s.length>n?s.slice(0,n).replace(/[\uD800-\uDBFF]$/,'')+'…':s;
  // Only a unique complete headline can open a reader-confirmed path. A
  // similar sentence, a note attached to a search hit or a second version
  // with the same title must never be allowed to stand in for that source.
  function associated(selection,topics,blocked,clock,core){
    const key=s=>s.normalize('NFKC').replace(/\s+/gu,' ').trim();
    const title=key(selection.title);
    if(title.length>490||title.replace(/[^\p{L}\p{N}]/gu,'').length<8)return;
    const hidden=r=>blocked.has(r.url)||r.at>clock||r.at<=0;
    let anchor;
    for(const topic of topics){
      if(topic.muted)continue;
      for(const row of topic.stories){
        if(hidden(row)||row.sameAs||key(row.title)!==title||!core.articleLink(row.url))continue;
        if(selection.url&&selection.url!==row.url)continue;
        if(selection.publishedOn&&selection.publishedOn!==row.publishedOn)continue;
        if(anchor)return;
        anchor={topic,row};
      }
    }
    if(!anchor)return;
    const {topic,row}=anchor;
    const {chain,branches}=core.lineage(topic,row,hidden);
    const pos=chain.indexOf(row);
    if(pos<0||chain.length+branches.length<2)return;
    // The most recent confirmed link comes first. Parallel continuations
    // stay side by side, with no implied ordering between their endpoints.
    const related=[];
    const add=(item,label)=>{
      const dated=item.publishedOn&&row.publishedOn;
      related.push({item,label:dated?label:'关联报道'});
    };
    if(pos<chain.length-1)add(chain[chain.length-1],'关联后续');
    for(const item of branches)add(item,'关联分支');
    if(pos>0)add(chain[pos-1],'关联前情');
    for(const item of chain){
      if(item!==row&&!related.some(entry=>entry.item===item))add(item,chain.indexOf(item)<pos?'此前报道':'中间进展');
    }
    return {row,related};
  }
  function present(raw,tracking,library,clock=Date.now(),env=root){
    const core=env.NewsRadarTracker,prior=env.NewsPrior;
    const text=String(raw||'').trim();
    const selection={...core.pasted(text),at:clock};
    const result={text:brief(selection.title||text,180),status:'',matches:[]};
    if(!selection.title||!library||!Array.isArray(library.rules))return result;
    const lookup=env.newsLibrary({version:1,rules:library.rules,items:library.records,follows:[]});
    lookup.ingest({items:[]},library.prefs||{sources:[]});
    const reported=core.publicationHint(text,clock);
    if(reported)selection.publishedOn=reported;
    if(selection.title.length>=6){
      const guess=core.classify(core.content(selection));
      result.status=captions[guess.label]||'';
      result.cue=guess.check||guess.prediction.reasons?.slice(0,2).join('、')||'';
    }
    // The first line is the actual selection, even if it was never a headline.
    const available=[],blocked=new Set();
    const topics=core.create(tracking||{}).list();
    for(const topic of topics){
      for(const story of topic.stories){
        if(!story.url)continue;
        if(topic.muted||core.excluded(topic,story)||story.sameAs||lookup.hidden(story)){
          blocked.add(story.url);
          continue;
        }
        available.push({...story,tracked:true,trackingTitle:topic.query});
      }
    }
    const selected=associated(selection,topics,blocked,clock,core);
    if(selected){
      const stamp=row=>row.publishedOn?row.publishedOn+' 发布':day(row.at)+' 收录';
      const host=row=>new URL(row.url).hostname.replace(/^www\./,'');
      result.linked={stamp:stamp(selected.row),host:host(selected.row)};
      result.matches=selected.related.map(({item,label})=>({
        title:item.title,label,stamp:stamp(item),host:host(item),source:host(item),
        basis:'本机已关联',full:core.readingDetail(item),
        excerpt:env.NewsBrief.selectionNote({...item,detail:core.readingDetail(item)},item.title,[result.text])
      }));
      return result;
    }
    // If the selection is dated, use calendar days rather than its arrival time.
    const axis=Date.parse('0001-01-01');
    function project(row){
      if(!reported)return row;
      const at=row.publishedOn?Date.parse(row.publishedOn):Date.parse(day(row.at));
      return {...row,at:at-axis+1};
    }
    const rows=[...available,...lookup.evidenceRows()].filter(r=>!blocked.has(r.url)&&
      r.at>0&&r.at<=clock&&core.articleLink(r.url));
    const projected=rows.map((r,index)=>({...project(r),index}));
    let hits=prior.rank(project(selection),projected,{limit:2});
    // An unlabelled selection has an arrival time only. Offer older manually
    // filed sources separately; never promote them to chronological evidence.
    if(!reported&&!hits.length){
      const dated=projected.filter(r=>r.tracked&&r.platform==='manual'&&r.publishedOn);
      if(dated.length)hits=prior.rank(selection,dated,{archive:true,limit:2})
        .map(hit=>({...hit,direct:false,fromArchive:true}));
    }
    if(prior.selectPassage)hits=prior.selectPassage(project(selection),projected,hits);
    const names={...env.newsDomestic,manual:'手动收录',cctv:'央视网',twitter:'X',
      github:'GitHub',hackernews:'Hacker News',reddit:'Reddit',rss:'订阅'};
    for(const hit of hits){
      const rawRow=rows[hit.prior.index];
      if(!rawRow)continue;
      const source=names[rawRow.platform]||'本机记录';
      const stamp=rawRow.publishedOn?rawRow.publishedOn+' 发布':day(rawRow.at)+' 收录';
      const host=new URL(hit.prior.url).hostname.replace(/^www\./,'');
      // A reader may have pasted a metadata line together with an excerpt.
      // Its date already appears above the article when it has been confirmed.
      const full=core.readingDetail(hit.prior);
      const evidence=env.NewsBrief.selectionNote({...hit.prior,detail:full},hit.prior.title,[result.text]);
      const target=hit.fromArchive?(result.archive??=[]):result.matches;
      // Collection order helps retrieve material but cannot establish publication order.
      const eligible=!!hit.direct;
      const earlier=!!(reported&&rawRow.publishedOn&&rawRow.publishedOn<reported);
      const direct=eligible&&hits.length===1&&earlier;
      const label=hit.lexical?'同词材料':direct?'前情线索':'相关材料';
      target.push({eligible,direct,label,title:hit.prior.title,source,stamp,host,
        basis:hit.basis,excerpt:evidence,full});
    }
    return result;
  }
  function validQuery(s){
    return /^[\p{L}\p{N} ·-]{2,24}$/u.test(s)&&/\p{L}/u.test(s)&&!/\p{N}{7}/u.test(s);
  }
  function topicWord(head,env){
    const input=String(head||'').trim();
    if(!input||/[\/@\\]|\p{N}{7}/u.test(input))return '';
    const words=[env.NewsContext?.keyword({title:input}),env.NewsRadarTracker.suggest(input)]
      .filter(v=>v&&validQuery(v)&&input.includes(v)&&(v!==input||v.length<=8));
    return words.sort((a,b)=>a.length-b.length)[0]||'';
  }
  function visibleReports(rows,site,library,core,selected){
    const seen=new Set(),out=[];
    for(const [index,row] of rows.slice(0,10).entries()){
      if(typeof row?.title!=='string'||typeof row?.url!=='string')continue;
      const title=row.title.trim().slice(0,500),url=core.safeUrl(row.url);
      if(!title||title===selected||seen.has(url)||!core.articleLink(url))continue;
      const host=new URL(url).hostname;
      if(host!==site+'.com'&&!host.endsWith('.'+site+'.com')&&!(site==='weibo'&&host==='m.weibo.cn'))continue;
      const detail=typeof row.detail==='string'?row.detail.trim().slice(0,360):'';
      if(library.hidden({title,detail,url,platform:site}))continue;
      const stamp=site==='cctv'?core.publicationDate(String(row.published||'').slice(0,10)):'';
      seen.add(url);
      out.push({title,detail,host:host.replace(/^www\./,''),index,stamp});
    }
    return out;
  }
  if(typeof module==='object'&&module.exports){module.exports={present,validQuery,topicWord,visibleReports};return;}
  const bridge=root.SelectionReader,$=id=>document.getElementById(id);
  function node(parent,tag,text,cls){
    const el=document.createElement(tag);
    if(cls)el.className=cls;
    if(text)el.textContent=text;
    parent.append(el);
    return el;
  }
  // Opening the sheet never starts a request. The reader chooses a site
  // here and confirms the single visible term in Android's native dialog.
  function publicLookup(data,library){
    if(data.linked||typeof bridge.ask!=='function')return;
    const lookup=root.newsLibrary({version:1,rules:library.rules,items:[],follows:[]});
    const platforms={...root.newsDomestic,cctv:'央视网'};
    const details=$('public-lookup'),input=$('term'),sites=$('sites');
    const output=$('lookup-output');
    const hasLocal=!!(data.matches.length||data.archive?.length);
    const ready=()=>input.value.trim();
    let job=null;
    details.hidden=false;
    details.open=!hasLocal;
    $('lookup-label').textContent=hasLocal?'查找其他报道':'查找公开报道';
    const buttons=root.newsSearchSites.map(id=>{
      const button=node(sites,'button',platforms[id]);
      button.type='button';
      button.setAttribute('aria-label','在'+platforms[id]+'检索一次');
      button.onclick=()=>start(id);
      return button;
    });
    input.value=topicWord(data.text,root);
    function lock(pending){
      job=pending;
      input.disabled=!!pending;
      for(const b of buttons)b.disabled=!!pending;
    }
    function finish(message){
      lock(null);
      output.replaceChildren();
      if(message){
        const state=node(output,'p',message,'query-state');
        if(details.open)state.scrollIntoView({block:'nearest'});
      }
    }
    function markInvalid(bad){
      input.setAttribute('aria-invalid',bad?'true':'false');
      $('term-hint').hidden=!bad;
    }
    input.oninput=()=>{
      markInvalid(!!ready()&&!validQuery(ready()));
      output.replaceChildren();
    };
    function change(){
      $('mode').textContent=details.open?'追闻 · 单次查找':'追闻 · 本机查阅';
      if(hasLocal&&details.open)details.scrollIntoView({block:'nearest'});
    }
    details.ontoggle=change;
    change();
    function start(site){
      if(job)return;
      const word=ready();
      if(!validQuery(word)){markInvalid(true);input.focus();return;}
      input.blur();
      lock({site,word});
      output.replaceChildren();
      node(output,'p','查找'+platforms[site]+'的公开报道…','query-state');
      try{bridge.ask(site,word);}catch{finish('未能开始查找，请重试');}
    }
    root.onLookup=reply=>{
      if(!job)return;
      const {site,word}=job;
      if(reply?.status==='cancelled'){finish('');return;}
      const messages={login:'该平台需登录，可换个来源',verify:'该平台需验证，可换个来源',
        restricted:'该平台访问受限，可换个来源',empty:'未找到其他相关报道',timeout:'查找超时，请重试'};
      if(reply?.status!=='ok'||reply.site!==site||reply.query!==word||!Array.isArray(reply.items)){
        finish(messages[reply?.status]||'查找未完成，请重试');
        return;
      }
      finish('');
      const rows=visibleReports(reply.items,site,lookup,root.NewsRadarTracker,data.text);
      if(!rows.length){finish(messages.empty);return;}
      for(const {title,detail,host,index,stamp} of rows){
        const box=node(output,'section'),meta=node(box,'div','','meta');
        node(meta,'b','相关报道');
        node(meta,'span',[platforms[site],stamp].filter(Boolean).join(' · '));
        node(box,'h3',title);
        if(detail)node(box,'p',detail);
        const open=node(box,'button',host+'   查看原文','open-report');
        open.onclick=()=>{if(output.contains(box)&&!job)bridge.openReport(index);};
      }
      if(details.open)output.scrollIntoView({block:'start'});
    };
  }
  for(const id of ['close','dismiss','shade'])$(id).onclick=()=>bridge.close();
  $('collect').onclick=()=>bridge.collect();
  function draw(){
    const selected=bridge.text();
    if(!selected){bridge.close();return;}
    $('excerpt').textContent=brief(selected,180);
    $('collect').disabled=false;
    const area=$('matches');
    const saved=bridge.library();
    if(!saved){node(area,'p','本机资料暂时无法读取','empty');return;}
    const library=JSON.parse(saved);
    const payload=present(selected,JSON.parse(bridge.tracking()||'{}'),library);
    $('excerpt').textContent=payload.text;
    if(payload.linked){
      $('name').textContent='前后报道';
      $('what').textContent='所选标题';
      $('classification').textContent=payload.linked.host+' · '+payload.linked.stamp;
      $('collect').textContent='另行收录';
    }else $('classification').textContent=payload.status;
    if(!payload.matches.length&&!payload.archive?.length)node(area,'p','本机暂无相符的报道','empty');
    let panel=area;
    if(payload.archive?.length){
      panel=node(area,'details','','archives');
      node(panel,'summary','追踪存档 · '+payload.archive.length+' 条相关材料');
    }
    for(const item of payload.archive||payload.matches){
      const section=node(panel,'section');
      const meta=node(section,'div','','meta');
      node(meta,'b',item.label);
      node(meta,'span',item.source+' · '+item.stamp);
      node(section,'h3',item.title);
      if(item.excerpt)node(section,'p',item.excerpt);
      if(payload.linked){
        const more=item.full&&item.full!==item.excerpt;
        if(!more){node(section,'small',item.basis);continue;}
        const info=node(section,'details');
        node(info,'summary',item.basis+' · 查看摘录');
        node(info,'p',item.full);
        continue;
      }
      const about=node(section,'details');
      node(about,'summary',item.basis);
      node(about,'p','出处 · '+item.host);
      if(item.full&&item.full!==item.excerpt)node(about,'p',item.full);
      if(payload.status&&payload.cue)node(about,'p','选文标注依据 · '+payload.cue);
    }
    publicLookup(payload,library);
  }
  try{draw();}catch{
    $('matches').replaceChildren();
    node($('matches'),'p','本机资料暂时无法读取','empty');
  }
})(globalThis);
