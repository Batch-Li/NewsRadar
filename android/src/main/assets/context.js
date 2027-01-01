// NewsRadar · Copyright © 2026 Batch-Li
// Evidence retrieval on the phone. There are no network calls or writes in the matcher.
(function(root){
  'use strict';
  const tracker=root.NewsRadarTracker||(typeof require==='function'&&require('../../../../desktop/ui/radar.js'));
  const normalize=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
  const flat=s=>normalize(s).replace(/[^\p{L}\p{N}]/gu,'');
  const boiler=/^(?:近日|近日有|最新|今日|今天|日前|中国|我国|全国|正式|宣布|发布|消息|网友|时间|媒体|报道|表示|进行|举行|记者|工作|情况|方面|问题|开始|已经|计划|成功|完成|活动|今年|明年|去年|比赛|现场|回应|通知|相关|年度|首个|首次|确认|决定|正式发布|正式开通|正式启动|最新消息|最新进展|公开发布|引发关注|正式宣布|成功发射|首次亮相|登上热搜|正式开放|官方回应|北京发布|国际比赛|首次公开|国家级|全世界|当地时间|北京时间|计划于|正式通车|开幕式)$/u;
  const kana=/[\u3400-\u9fff\u3040-\u30ff]/u;
  const parts=s=>normalize(s).match(/[\p{L}\p{N}]+/gu)||[];
  const asStory=r=>({...r,title:String(r.title||'').slice(0,500),detail:String(r.detail||r.excerpt||'').slice(0,1200),
    url:tracker.safeUrl(r.url),at:Number(r.at||r.updatedAt)||0});
  function shape(text){
    const words=parts(text);
    const grams=new Set(),trigrams=new Map();
    for(const w of words){
      if(!kana.test(w)&&w.length>=3)grams.add(w);
      for(let i=0;i+1<w.length;i++){
        const unit=w.slice(i,i+2);
        if(kana.test(unit)&&!boiler.test(unit))grams.add(unit);
        if(i+2>=w.length)continue;
        if(!kana.test(w)&&i)break;
        const key=w.slice(i,i+3);
        if(!trigrams.has(key))trigrams.set(key,[]);
        const hits=trigrams.get(key);
        if(hits.length<5)hits.push(w.slice(i,i+24));
      }
    }
    return {words,grams,trigrams};
  }
  function evidence(a,b){
    let term='',hits=0;
    for(const unit of b.grams)if(a.grams.has(unit))hits++;
    for(const [key,words] of b.trigrams){
      const candidates=a.trigrams.get(key);
      if(!candidates)continue;
      for(const x of words)for(const y of candidates){
        let n=3;
        while(n<x.length&&x[n]===y[n])n++;
        const shared=x.slice(0,n);
        if(shared.length<=term.length||boiler.test(shared)||!/\p{L}/u.test(shared)||/^(发现|通过|进行|亮相|公布|调整|面向|启动|最新|所有|相关|当地|一起|今年|计划|成功)的$/u.test(shared))continue;
        if(!kana.test(shared)&&(n<x.length||n<y.length))continue;
        if(/^[\d零〇一二三四五六七八九十百]+[年月日天时分周届号次]*$/u.test(shared))continue;
        term=shared;
      }
    }
    return {term,hits,similarity:2*hits/Math.max(1,a.grams.size+b.grams.size)};
  }
  // An edition, product generation or line number is part of a name.
  function identifiers(text){
    const values=new Map();
    for(const m of normalize(text).matchAll(/(?:^|[^a-z0-9])([a-z]{2,18})[\s-]*(\d{1,4}[a-z]?)(?![a-z0-9])/gu)){
      if(!/^(?:on|in|may|aug|july|for|day|at|by|to|and|of|the|from)$/.test(m[1]))values.set(m[1],m[2]);
    }
    return values;
  }
  function conflict(a,b){
    const ids=text=>{
      const values=identifiers(text);
      const rx=/([\p{L}]{2,12}?)(?:第)?([〇一二三四五六七八九十百\d]+)(号线|号|届|季|期|代|部|轮)/gu;
      for(const m of normalize(text).matchAll(rx)){
        const tail=m[1].slice(-2);
        if(!['将于','通告','时间','截至','举办','下一','进入','计划','已经'].includes(tail))values.set(tail+m[3],m[2]);
      }
      // A leading ordinal names the event that follows, e.g. 第…届 + event title.
      for(const m of normalize(text).matchAll(/第([〇一二三四五六七八九十百\d]+)(届|季|期|代|部|轮)([\p{L}]{2,4})/gu))
        values.set(m[2]+m[3].slice(0,2),m[1]);
      return values;
    };
    const earlier=ids(b);
    for(const [entity,n] of ids(a))if(earlier.has(entity)&&earlier.get(entity)!==n)return true;
    return false;
  }
  // Split coincidental matches in recurrent events from actual continuity.
  const recurring=/(?:电影节|博览会|锦标赛|联赛|公开赛|世界杯|决赛|[杯奖]赛?|运动会|届|交易会|春晚|嘉年华|音乐节|年会|开幕式|秋季发布会)/;
  const gapDays=(a,b)=>Math.floor((a-b)/86400000);
  const genericSubject=/^(?:[一二三四五六七八九十两\d]+[家名项场届个种台所位部条]|\d+月|中国|全球|国际|国内|北京|首届|近日|今日|今天|当地|今年|明年|网友|全国|我国|官方|记者|快讯|新款|最新|正式|媒体|首次|央视|发布|确定|消息|相关|目前|视频|直播|本次|近日|现场|共有|已经|消息|未来|宣布|开幕|第[一二三四五六七八九十百\d]+届|截至|今年|本月|最新消息|多地|在此|各地|举行|人员)$/u;
  const broad=/^(?:(?:研究|发布|大会|项目|医院|比赛|峰会|开幕|建设|调查|升级|启动|正式|成功|首次|顺利|即将|宣布|宣布将|通过|确认|赛事|申遗|表示|恢复|预告|重复|完成|客运|中标|入围|新规|公开|举办|迎春|颁奖|获奖|上线|运营|开通|新建|举行|开市|消息|最新|道路|图书馆|水电站|博物馆|大型|体育馆|系列|进展|行动|科技|开发|中心|活动|揭晓|开学|报名|花市|公园|首次|发射|计划|航天员|载人|发售|利用|将在|预计|一批|节目|市场|科学家|冠军|强势|发布会|带来|领导|增长|发布|统计|震后|结束|展览)+)$/u;
  function quoted(story){
    return [...story.title.matchAll(/[“《「#【]([^”》」#】]{3,28})[”》」#】]/gu)]
      .map(m=>m[1]).filter(m=>!genericSubject.test(m)&&!broad.test(m));
  }
  function rank(current,history,{limit=2,focus='',exclude=()=>false,archive=false}={}){
    const story=asStory(current);
    if(!story.title||!Number.isSafeInteger(story.at)||story.at<=0)return [];
    const x=shape(story.title),text=shape(story.title+'。'+story.detail.slice(0,230));
    const currentName=flat(story.title),results=[];
    const codes=identifiers(story.title),topic=normalize(focus),names=quoted(story);
    const cues=[...text.grams,...Array.from(codes.keys())];
    const recurringName=recurring.test(story.title);
    const references=new Set([story.url,...(story.sources||[]).map(s=>tracker.safeUrl(s.url))].filter(Boolean));
    // Match an older version of the same permanent URL or an independently sourced account.
    for(const raw of history){
      if(!raw||raw.blocked||raw.remote||raw.public===false||raw.sameAs||raw.excluded)continue;
      const time=raw.at||raw.updatedAt;
      if(!Number.isSafeInteger(time)||time<=0||time>=story.at||!raw.url||!raw.title)continue;
      const candidate=normalize(raw.title),body=normalize(raw.detail||raw.excerpt||'').slice(0,230);
      if(!references.has(raw.url)&&!cues.some(token=>candidate.includes(token)||body.includes(token))&&!topic)continue;
      const prior=asStory(raw);
      if(!prior.url||exclude(prior))continue;
      const same=references.has(prior.url);
      if(same&&(tracker.isSearch(prior.url)||story.digest&&!prior.historical))continue;
      if(flat(prior.title)===currentName)continue;
      if(!same&&conflict(story.title,prior.title))continue;
      const age=gapDays(story.at,prior.at);
      const models=identifiers(prior.title);
      const key=Array.from(codes.keys()).find(name=>models.get(name)===codes.get(name));
      const model=key?key+' '+codes.get(key):'';
      const named=names.find(word=>prior.title.includes(word)||prior.detail.includes(word));
      const title=shape(prior.title);
      const h=evidence(x,title);
      const d=evidence(text,title);
      const clue=topic&&tracker.focusHit({focus},prior);
      const lead=clue&&tracker.focusHit({focus},story)&&(raw.tracked||h.hits>=2)?clue:'';
      if(!same&&recurringName&&recurring.test(prior.title)&&age>270&&!model){
        const edition=story.title.match(/第[〇一二三四五六七八九十百\d]+届|\b20\d{2}年?/u)?.[0];
        if(!edition||!prior.title.includes(edition))continue;
      }
      // A shared short name needs a second cue. Short matches in an excerpt alone
      // do not identify which of two otherwise similar events the reader is seeing.
      const support=evidence(text,shape(prior.title+'。'+body));
      const pinned=same||model||lead||named&&support.hits>=4;
      const independent=h.hits>=1&&support.hits>=4&&support.hits>h.hits;
      const cross=independent&&d.term.length>=4&&d.hits>=4;
      if(!pinned&&h.term.length<3&&!independent)continue;
      const phrase=lead||named||model||(!h.term?d.term||support.term:h.term);
      if(!same&&(!phrase||boiler.test(phrase)))continue;
      if(!pinned&&(broad.test(phrase)||genericSubject.test(phrase)))continue;
      if(tracker.repeated(story,prior))continue;
      const exact=phrase.replace(/(号线|号站|工程|项目|公司|高铁|隧道|车站|学期|季班)(?:开|已|近|于|再|将|迎|发|正|成|启|完)$/,'$1');
      const basis=same?'同一原文的早期记录':lead?'优先词「'+lead+'」':model?'共同型号「'+model+'」':'共同字词「'+exact+'」';
      // In an undated selection a manually filed source can still be useful
      // years later. Age still governs chronology, recurring editions and ranking.
      const stored=archive&&raw.tracked&&raw.platform==='manual'&&raw.publishedOn&&
        h.term.length>=3&&h.hits>=2&&tracker.articleLink(prior.url);
      const days=stored?Math.min(30,age):age;
      const value=(same?50:0)+(lead?8:0)+(model?8:0)+Math.min(10,h.term.length)+
        9*h.similarity+Math.min(6,d.hits)*.65+Math.min(8,d.term.length)*.3+
        8*support.similarity+Math.min(6,Math.max(0,support.hits-h.hits))*.45+4.5/(1+age/30)+
        (named&&independent?9:0)+(cross&&d.term.length>h.term.length?6:0)-(days>730?6:days>365?2:0);
      if(!pinned){
        if(days>365&&h.term.length<6)continue;
        if(days>120&&h.term.length<5&&(!h.term||h.hits<4||/[在与于将及和的]$/.test(h.term)))continue;
        if(value<13&&!(independent&&days<=60&&h.term.length>=3)&&!(cross&&h.hits)&&
          !(h.hits>=4&&h.term.length>=3&&value>=11&&days<=365))continue;
        if(!independent&&h.term.length<5&&h.hits<4&&days>30)continue;
      }
      results.push({prior,basis,phrase,value});
    }
    results.sort((a,b)=>b.value-a.value||b.prior.at-a.prior.at||a.prior.url.localeCompare(b.prior.url,'en'));
    const found=[];
    for(const entry of results){
      const p=entry.prior;
      if(found.some(({prior:q})=>p.url===q.url||flat(p.title)===flat(q.title)||tracker.repeated(p,q)))continue;
      found.push(entry);
      if(found.length>=limit)break;
    }
    return found;
  }
  // Use complete source clauses. A qualification or rebuttal belongs with its claim.
  function facts(record){
    const s=asStory(record),a=flat(s.title),headline=shape(s.title).grams;
    const detail=tracker.readingDetail(s).replace(/https?:\/\/\S+/g,'').replace(/^(?:摘录|来源摘录)\s*·\s*/,'').trim();
    const sentences=detail.split(/(?<=[。！？!?])|\n+/u).map(x=>x.trim()).filter(Boolean);
    const qualified=/未经|尚未|暂未|传言|网传|否认|疑似|尚无|有待|不实|谣言|辟谣|澄清|更正|修订|取消|撤回|推迟|并非|然而|不过|或将|可能|仍需|以.+为准|未获|预计|计划|拟于|尚需|尚待|但(?:是|仍|未|不)|尚不|传闻|无法确认|未曾|未予|不能|并未|待定|截至|初步|暂定/u;
    const clean=sentences.filter(x=>{
      const y=flat(x);
      if(y.length<5||a.includes(y)||/^(记者|编辑|图片来源|来源|制图|责任编辑|视频来源)[：:]/u.test(x)||/…$|\.\.\.$/.test(x))return false;
      const terms=shape(x).grams;
      return Array.from(terms).filter(t=>!headline.has(t)).length>=2||!kana.test(y);
    });
    if(!clean.length)return [];
    if(qualified.test(detail)){
      // An ellipsis may hide the rest of a denial. Leave the link in place instead.
      if(detail.length>200||/…$|\.\.\.$/.test(detail))return [];
      return [detail];
    }
    const weight=x=>Number(/此前|此前曾|原定|上次|起因|原先|此前已|由于|原因|影响|因而|改为|随后|之后|最早|目前|本次|至此|历经|今年以来/.test(x))*3+
      Number(/[\d]|完成|通过|开通|恢复|实施|生效|调整|首次|启动|发布|达到/.test(x))*2-
      Number(/详见|点击|阅读原文|更多内容|敬请期待|链接|分享|关注我们|欢迎留言|转赞评/.test(x))*6;
    return clean.filter(x=>x.length<=180&&weight(x)>=0).sort((a,b)=>weight(b)-weight(a));
  }
  const excerpt=record=>facts(record)[0]||'';
  function keyword(row){
    const title=String(row.title||'').replace(/https?:\/\/\S+/gi,'').slice(0,160);
    const quoted=title.match(/[【《「#“]([^#】》」”]{2,20})[#】》」”]/u);
    const code=title.match(/[a-zA-Z]{2,18}[\s-]*\d{1,4}[a-zA-Z]?\b/u);
    const clean=title.replace(/^(?:快讯|消息|通报|独家|最新)[：:\s]+/,'');
    const subject=clean.split(/[，。：；:！,!?？·]|将于|宣布|正式|发布|计划|获批|恢复|实现|已经|首次|再次|成功|预计|完成|开启|开始|启动|确认|申请|公布|回应|发生|确定|举行|推出|上线|登上|新增|通过|突破|进入|迎来|决定|澄清|辟谣|提出|落地|推出|开通|开放|举办/u)[0].trim();
    const guess=quoted?.[1]||code?.[0]||(subject.length>=2?subject:tracker.suggest(clean));
    return guess.split(/\s+(?:\||—|·)\s+/)[0].replace(/(?:于)?\d{1,2}月\d{1,2}日.*$/,'').slice(0,18).trim();
  }
  const api=Object.freeze({rank,excerpt,keyword,facts});
  root.NewsContext=api;
  if(typeof module==='object'&&module.exports)module.exports=api;
})(globalThis);
