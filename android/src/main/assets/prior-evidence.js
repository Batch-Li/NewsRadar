// NewsRadar · Copyright © 2026 Batch-Li
// Verify subjects on the same local projection used for time and privacy checks.
(function(root){
  'use strict';
  const clean=s=>String(s||'').normalize('NFKC').toLowerCase();
  const flat=s=>clean(s).replace(/[^\p{L}\p{N}]/gu,'');
  const title=r=>String(r.title||'').slice(0,500);
  const excerpt=r=>String(r.detail||r.excerpt||'').slice(0,230);
  // First make ordinal spellings comparable, preserving all displayed source text.
  function decimal(s){
    let n=0,t=0;
    for(const c of s){
      if(c==='十'||c==='百'){n+=(t||1)*(c==='十'?10:100);t=0}
      else t=t*10+'零一二三四五六七八九'.indexOf(c.replace('〇','零').replace('两','二'));
    }
    return String(n+t);
  }
  const ordinal=s=>s.replace(/第([零〇一二两三四五六七八九十百]{1,6})(届|季|期|部|代|轮)/gu,
    (_,n,u)=>'第'+decimal(n)+u);
  function codes(s){
    const out=new Set();
    for(const [,prefix,id] of s.matchAll(/(?:^|[^a-z0-9])([a-z]{1,18})[ -]?(\d{1,4}[a-z]?)(?![a-z0-9])/g)){
      if(!/^(?:on|in|the|at|day|to|of|by|for|and|from|is|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)$/.test(prefix))out.add(prefix+id);
    }
    return out;
  }
  const common=(a,b)=>[...a].filter(x=>b.has(x));
  function lead(s){
    const start=s.replace(/^(?:当地时间|记者|快讯|最新消息|近日|今日|中国|全球|新款|官方|全国|第\d+届|首届)+/u,'');
    return start.match(/^[a-z][a-z0-9]+/)?.[0]||start.slice(0,2);
  }
  const stop=/^(?:今天|今日|昨日|今年|目前|通过|正式|中国|国际|全国|全球|世界|工作|人员|近日|比赛|记者|已经|参加|首次|首批|发布|启动|开始|成功|完成|推出|开幕|闭幕|宣布|公布|举行|获奖|新增|系列|最新|开放|建设|开通|时间|表示|预计|现场|消息|计划|进行|截至|本届|相关|根据|此前|实现|超过|以及|第[一二三四五六七八九十]|the|and|for|from|this)$/u;
  // Match complete Latin tokens, never a fragment inside a longer acronym.
  function words(s){
    const out=new Set();
    for(const [token] of s.matchAll(/[\u3400-\u9fff\u3040-\u30ff]+|[a-z][a-z0-9]+/gu)){
      if(/^[a-z]/.test(token)){if(token.length>=3&&!stop.test(token))out.add(token);continue}
      for(let i=1;i<token.length;i++){
        const g=token.slice(i-1,i+1);
        if(!stop.test(g))out.add(g);
      }
    }
    return out;
  }
  const formula=/你(?:又)?(?:觉得|认为|知道)|如何(?:评价|看待|理解|解读|看)|怎样(?:评价|看待|理解|看)|为什么|怎么看(?:待)?|有何(?:影响|看法)|有什么(?:不同|区别|意义)|有哪些|这意味着什么|大家都在|引发(?:热议|关注)|何以|能否|一图读懂|你最期待|在现场|消息人士|分享一下|最值得|给大家|怎么回事|记者报道|一句话|新闻发布会|top\s*\d+/gu;
  function view(r){
    const h=ordinal(clean(title(r))).replace(formula,' '),body=clean(excerpt(r)).replace(formula,' '),all=h+'。'+body;
    return {h,all,head:words(h),body:words(body),full:words(all),ids:codes(h),idsAll:codes(all),
      quotes:[...h.matchAll(/[《「“]([^》」”]{3,28})[》」”]/gu)].map(m=>m[1])};
  }
  function evidence(x,y){
    const tt=common(x.head,y.head),cross=common(x.head,y.body).concat(common(y.head,x.body));
    const extra=new Set(cross.filter(w=>!tt.includes(w)));
    const hits=common(x.ids,y.idsAll).concat(common(y.ids,x.idsAll));
    const name=x.quotes.some(q=>y.all.includes(q))||y.quotes.some(q=>x.all.includes(q));
    const editions=h=>new Set(h.match(/第\d+(?:届|代|部|季|期|轮)|\d+号线/gu)||[]);
    const serial=common(editions(x.h),editions(y.h))[0];
    const starts=Number(tt.includes(lead(x.h)))+Number(tt.includes(lead(y.h)));
    return {tt,hits,name,serial,lead:starts,extra};
  }
  function incompatible(x,y){
    if(x.ids.size&&y.ids.size&&!common(x.ids,y.ids).length)return true;
    const stations=s=>new Set([...s.matchAll(/([\u3400-\u9fff]{2}卫视|央视|中央广播电视总台)/gu)]
      .map(m=>m[1].replace('中央广播电视总台','央视')));
    const s=stations(x.h),t=stations(y.h);
    if(s.size&&t.size&&!common(s,t).length)return true;
    // Tournament and division changes break apparent continuity for the same team.
    const kinds=s=>new Set(s.replace(/世锦赛/g,'锦标赛').replace(/奥运会/g,'运动会').match(/联赛|锦标赛|公开赛|运动会|杯|大师赛/gu)||[]);
    const a=kinds(x.h),b=kinds(y.h);
    if(a.size&&b.size&&!common(a,b).length)return true;
    const mode=/([一二三四五六七八九十\d]+人(?:制)?)?([男女])(?:子)?(冰球|水球|手球|曲棍球|乒乓球|羽毛球|[篮足排网棒]球?|单|双)/gu;
    const divisions=s=>new Map([...s.matchAll(mode)].map(([,n,g,sport])=>[sport.replace(/球$/,''),String(n||'').replace(/[一二三四五六七八九十]+/g,decimal).replace('制','')+g]));
    const u=divisions(x.h),v=divisions(y.h);
    for(const [sport,id] of u)if(v.has(sport)&&v.get(sport)!==id)return true;
    return false;
  }
  // A venue or a participant alone does not identify an event. Require a shared
  // subject, a title-to-extract cue, or independent corroboration in both extracts.
  function venueOnly(x,y){
    if(![x,y].every(v=>/(?<!发)展(?!望)|演出|论坛|讲座|赛事/u.test(v.h)))return false;
    for(const m of x.h.matchAll(/馆|院|场|厅|中心/gu)){
      const end=m.index+m[0].length;
      let i=end;
      while(i>0&&y.h.includes(x.h.slice(i-1,end)))i--;
      if(end-i<3)continue;
      const rest=v=>words(v.h.replace(x.h.slice(i,end),' '));
      if(!common(rest(x),rest(y)).length)return true;
    }
    return false;
  }
  function supported(x,y,e){
    if(e.hits.length||e.name)return true;
    if(x.ids.size||y.ids.size)return false;
    if(!e.extra.size&&venueOnly(x,y))return false;
    if(!e.extra.size&&!e.tt.length)return false;
    // Shared interviewees or a generic question frame are insufficient on their own.
    const speech=h=>h.match(/^([^，。！？：:\s]{2,12})(?:表示|称|说|回应|：|:|谈)/u);
    const px=speech(x.h),py=speech(y.h);
    if(px&&py&&!e.extra.size&&common(words(x.h.slice(px[0].length)),words(y.h.slice(py[0].length))).length<2)return false;
    const templates=/^(?:回应|调查|报道|官方|现场|发布|一份|回应称|声明|记者|新闻|今年|全球|国际|工作|人员|举办|活动|首个|情况|直播|top)$/u;
    if(!e.extra.size&&e.tt.filter(w=>!templates.test(w)).length<2&&!e.serial)return false;
    const embedded=(a,b)=>[...a.head].some(w=>/^[a-z]{3,}$/.test(w)&&b.h.includes(w)&&!b.head.has(w));
    if(!e.tt.some(w=>/^[a-z]/.test(w))&&(embedded(x,y)||embedded(y,x)))return false;
    const body=common(x.body,y.body).filter(w=>!e.tt.includes(w)&&!e.extra.has(w));
    if(!e.lead&&!e.extra.size){
      // Count separate cues, not every overlapping bigram of one shared phrase.
      let span=body[0]||'';
      for(const w of body.slice(1)){
        const next=span+w.slice(1);
        if(!span.endsWith(w[0])||!x.all.includes(next)||!y.all.includes(next))return true;
        span=next;
      }
      return false;
    }
    return e.lead===2||e.tt.length>=3||e.extra.size+body.length>=2;
  }
  // A long common name is one cue. Connect overlapping bigrams in either
  // text and adjacent title matches unless the other headline reorders them.
  function anchors(x,y,e){
    const groups=new Map(common(x.full,y.full).map(w=>[w,new Set([w])]));
    const head=new Set(e.tt);
    for(const [v,other] of [[x,y],[y,x]]){
      let last='',end=-1;
      const s=v.all;
      for(const m of s.matchAll(/(?=([\u3400-\u9fff\u3040-\u30ff]{2}))|[a-z][a-z0-9]+/gu)){
        const word=m[1]||m[0],next=groups.get(word);
        if(!next)continue;
        const prior=groups.get(last);
        const attached=m.index>=end&&m.index<v.h.length&&/^[\s·-]*$/u.test(s.slice(end,m.index))&&head.has(word)&&head.has(last)&&
          other.h.indexOf(last)<other.h.indexOf(word);
        if(prior&&prior!==next&&(m.index<end||attached)){
          const [big,small]=prior.size>next.size?[prior,next]:[next,prior];
          for(const w of small){big.add(w);groups.set(w,big)}
        }
        last=word;end=m.index+word.length;
      }
    }
    // Generic frames and grammatical fragments cannot constitute a second cue.
    const weak=/^(?:视频|报道|官方|回应|情况|活动|新闻|网友|评论|直播|官宣|节目|事件|问题|热议|有人|一个|没有|可以|这个|哪些|怎样|如何|为何|什么|怎么|大家|一起|[在从对等到及的是为与将有也已都或让被向按].|.[为将的在有了与被已对以等向及于])$/u;
    return [...new Set(groups.values())].map(group=>{
      let title=0,cross=0,full=0;
      for(const w of group){
        if(weak.test(w))continue;
        const n=/^[a-z]/.test(w)?2:1; // A whole Latin token or one CJK bigram.
        if(head.has(w))title+=n;
        if(head.has(w)||e.extra.has(w))cross+=n;
        full+=n;
      }
      return {title,cross,full};
    }).filter(g=>g.full);
  }
  // The stage belongs to the subject immediately before it. A shared venue
  // can introduce different facilities, even ones with similar names.
  const transitions=[
    [/通车|开通|投用|启用|开诊/,/施工|建设|试飞|校飞|试运行|铺装|启用/],
    [/开课|开班|开学/,/报名|招生/],
    [/停运|停航|停业|闭馆/,/开通|开航|营业|开馆/]
  ];
  function stageSubject(h,at){
    const clause=h.slice(0,at).split(/[,。!?:;]/u).at(-1);
    return flat(clause.replace(/(?:\s|已经?|将于?|即将|正式|开始|进入|启动|完成|进行|全面|顺利|[今昨明近]日|(?:周|星期)[一二三四五六日天]|\d+[年月日])+$/u,''));
  }
  // A numbered event needs the matching name as well as the ordinal. A model
  // needs compatible release stages or additional subject evidence.
  function direct(x,y){
    const e=evidence(x,y),groups=anchors(x,y,e);
    const titles=groups.filter(g=>g.title);
    if(!titles.length)return false;
    if(e.serial&&/^第\d+届$/.test(e.serial)){
      const name=x.h.split(e.serial)[1]?.match(/^[\u3400-\u9fff]{2,14}?(?:会|节|展|赛|奖|杯|论坛)/u)?.[0];
      if(name&&y.h.includes(e.serial+name))return true;
    }
    const stages=(now,then)=>now.test(x.h)&&then.test(y.h);
    if(e.hits.length&&stages(/开售|开卖|上市|销量|发布|推出|发售/,/预售|预购|预览|发布|发售|开发|展示|公布/))return true;
    for(const [now,then] of transitions){
      const i=x.h.search(now),j=y.h.search(then);
      if(i<0||j<0)continue;
      const a=stageSubject(x.h,i),b=stageSubject(y.h,j);
      if(Math.min(a.length,b.length)<2||!(a.endsWith(b)||b.endsWith(a)))return false;
      if(titles.some(g=>g.title>=4))return true;
      break;
    }
    // A known transition may be just one character. Otherwise a bare title
    // must add some detail beyond restating the shared names.
    if(!y.body.size){
      const added=y.h.replace(/[a-z][a-z0-9]+|[\p{L}\p{N}]/gu,w=>x.all.includes(w)?' ':w);
      if(!/[\p{L}\p{N}]{3}/u.test(added))return false;
    }
    if(e.name&&groups.filter(g=>g.cross).length>=3)return true;
    // Require two separate title cues, or one title cue corroborated in
    // the other extract. Extract-only evidence must be more specific.
    if(titles.some(g=>g.title>=3)&&groups.filter(g=>g.full>=2).length>=3)return true;
    return titles.some(a=>groups.some(b=>a!==b&&(
      (b.title&&a.title+b.title>=3)||(b.cross&&a.cross+b.cross>=4)||(a.title>=3&&b.full>=4)
    )));
  }
  function create(base,tracker,check=supported){
    if(!base?.rank||!tracker?.safeUrl)throw Error('Load radar.js and context.js first');
    function rank(current,history,opt={}){
      const limit=opt.limit??2;
      if(limit<=0||!current?.title)return [];
      const x=view(current),source=Symbol('headline');
      function project(r){
        if(!r||r.remote||r.public===false||r.blocked||r.sameAs||r.excluded||!r.title)return r;
        const h=ordinal(title(r));
        return h===r.title?r:{...r,title:h,[source]:r.title};
      }
      function restore(p){
        if(!p[source])return p;
        const {[source]:original,...row}=p;
        return {...row,title:String(original).slice(0,500)};
      }
      // Reuse the matcher for all chronology, privacy, digest and exclusion rules.
      // Exact model IDs can bridge a headline and an earlier extract.
      const code=opt.focus?'':([...x.ids][0]||'');
      const refs=new Set([current,...(current.sources||[])].map(s=>tracker.safeUrl(s.url)).filter(Boolean));
      const story={...current,title:title(current),detail:String(current.detail||current.excerpt||'').slice(0,1200)};
      function exclude(p){
        const prior=restore(p);
        if(opt.exclude?.(prior))return true;
        if((p[source]||story.title!==x.h)&&(flat(story.title)===flat(prior.title)||tracker.repeated(story,prior)))return true;
        if(refs.has(prior.url))return false;
        const y=view(prior);
        if(incompatible(x,y)||tracker.scopeConflict?.(story,prior))return true;
        const focus=opt.focus&&tracker.focusHit({focus:opt.focus},prior);
        if(focus&&tracker.focusHit({focus},story))return false;
        const e=evidence(x,y);
        if(code&&tracker.focusHit({focus:code},prior)&&!e.hits.includes(code))return true;
        return !check(x,y,e);
      }
      const rows=base.rank({...story,title:ordinal(story.title)},history.map(project),{
        ...opt,focus:opt.focus||code,limit,exclude
      });
      // Only a dated, locally filed article can bridge two different links.
      // Publication order can differ from the order of import.
      const dated=[];
      if(story.platform==='manual'&&story.publishedOn&&tracker.datedProgress){
        for(const p of history){
          if(!p?.tracked||p.platform!=='manual'||!p.publishedOn||p.remote||p.public===false||
             p.sameAs||p.blocked||p.excluded||!p.title||refs.has(tracker.safeUrl(p.url))||
             !tracker.articleLink(p.url)||!tracker.readingDetail(p)||opt.exclude?.(p)||incompatible(x,view(p)))continue;
          const basis=tracker.datedProgress(p,story);
          if(!basis||tracker.repeated(story,p))continue;
          dated.push({prior:{...p,url:tracker.safeUrl(p.url)},basis,phrase:'',direct:true});
        }
        dated.sort((a,b)=>b.prior.publishedOn.localeCompare(a.prior.publishedOn));
      }
      // A reader may file two reports months apart under a precise subject.
      // Recover only a manually collected item from that folder. It is a
      // choice for comparison, never an automatic assertion of continuity.
      if(!rows.length&&!dated.length&&story.platform==='manual'){
        const named=new Map();
        for(const p of history){
          if(!p?.tracked||p.platform!=='manual'||!tracker.articleLink(p.url))continue;
          const phrase=String(p.trackingTitle||'').split(/[，,、|]/).map(w=>w.trim())
            .find(w=>flat(w).length>=4&&/\p{L}/u.test(w)&&flat(story.title).includes(flat(w))&&
              flat(title(p)).includes(flat(w)));
          if(!phrase||incompatible(x,view(p))||tracker.scopeConflict?.(story,p)||opt.exclude?.(p))continue;
          if(!named.has(phrase))named.set(phrase,[]);
          named.get(phrase).push(p);
        }
        const suggestions=[];
        for(const [focus,records] of named)for(const match of base.rank(story,records,{...opt,focus,limit})){
          if(!match.phrase||!tracker.articleLink(match.prior.url))continue;
          suggestions.push({...match,basis:'同一追踪「'+focus+'」',direct:false,fromFolder:true});
        }
        const seen=new Set();
        return suggestions.sort((a,b)=>b.prior.at-a.prior.at)
          .filter(m=>!seen.has(m.prior.url)&&seen.add(m.prior.url)).slice(0,limit);
      }
      const standard=rows.map(item=>{
        const prior=restore(item.prior),out={...item,prior};
        if(refs.has(prior.url)){
          out.direct=tracker.articleLink(prior.url);
          if(!out.direct)out.basis='页面链接相同，原文待核对';
          return out;
        }
        const qualified=tracker.datedProgress&&prior.platform==='manual'&&story.platform==='manual'&&
          prior.publishedOn&&story.publishedOn&&tracker.readingDetail(prior)&&tracker.readingDetail(story);
        out.direct=qualified?!!tracker.datedProgress(prior,story):direct(x,view(prior));
        if(code&&item.phrase===code)out.basis='共同型号「'+code+'」';
        const serial=item.phrase.match(/第\d+(?:届|代|部|季|期|轮)/u)?.[0];
        if(serial&&(!story.title.includes(serial)||!prior.title.includes(serial))&&
            x.h.includes(serial)&&ordinal(prior.title).includes(serial))out.basis='序号一致（'+serial+'）';
        return out;
      });
      if(!dated.length)return standard;
      const seen=new Set(),pinned=m=>refs.has(m.prior.url);
      return [...standard.filter(pinned),...dated,...standard.filter(m=>!pinned(m))]
        .filter(m=>!seen.has(m.prior.url)&&seen.add(m.prior.url)).slice(0,limit);
    }
    // A headline plus a passage also permits a search over dated clippings.
    // Relevance orders the two visible choices, never authenticates an edge.
    // Do not displace a known URL, or infer a date from the selected passage.
    function selectPassage(current,history,matches){
      if(!matches.length||matches.length===1&&!matches[0].fromArchive||
         !current.detail||!tracker.readingDetail(current)||matches.some(m=>m.prior.url===current.url))return matches;
      const terms=r=>Array.from((title(r)+'\n'+tracker.readingDetail(r).slice(0,230))
        .normalize('NFKC').toLowerCase().matchAll(/(?=([\p{L}\p{N}]{2}))/gu),m=>m[1]);
      const query=new Set(terms(current)),freq=new Map(),docs=[];
      let length=0;
      for(const row of history){
        if(!row?.tracked||row.platform!=='manual'||!row.publishedOn||row.remote||row.public===false||
           row.blocked||row.excluded||row.sameAs||row.at<=0||row.at>=current.at||
           row.url===current.url||!tracker.articleLink(row.url)||flat(row.title)===flat(current.title))continue;
        const tokens=terms(row),counts=new Map();
        for(const term of tokens)if(query.has(term))counts.set(term,(counts.get(term)||0)+1);
        for(const term of counts.keys())freq.set(term,(freq.get(term)||0)+1);
        docs.push({row,counts,len:tokens.length});
        length+=tokens.length;
      }
      if(!length)return matches;
      const n=docs.length,mean=length/n,ranked=[];
      for(const {row,counts,len} of docs){
        if(!counts.size)continue;
        let score=0;
        for(const [word,tf] of counts){
          const df=freq.get(word),idf=Math.log(1+(n-df+.5)/(df+.5));
          score+=idf*tf*2.2/(tf+1.2*(.25+.75*len/mean));
        }
        ranked.push({row,score});
      }
      ranked.sort((a,b)=>b.score-a.score||b.row.at-a.row.at||a.row.url.localeCompare(b.row.url,'en'));
      if(!ranked.length)return matches;
      const best=ranked[0].row;
      const existing=matches.find(hit=>hit.prior.index===best.index);
      // An unrelated high-scoring text cannot create a suggestion. Keep
      // the evidence filter independent of the term rank.
      if(!existing)return matches;
      const hit=!existing.fromArchive?existing:
        {prior:best,direct:false,lexical:true,basis:'标题与摘录中的共同字词'};
      return [hit,...matches.filter(h=>h.prior.url!==best.url&&!h.fromArchive)].slice(0,2);
    }
    return Object.freeze({...base,rank,selectPassage});
  }
  if(typeof module==='object'&&module.exports)module.exports={create,view,evidence,incompatible,common};
  else root.NewsPrior=create(root.NewsContext,root.NewsRadarTracker);
})(globalThis);
