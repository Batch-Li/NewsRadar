// NewsRadar · Copyright © 2026 Batch-Li
// A read-only shortlist. A match is a reason to look, never an event identity.
(function(root){
  'use strict';
  const symbols=/[a-z]+[a-z\d_-]*|[\u3400-\u9fff]+/gu;
  const generic=/^(?:今天|昨日|今日|目前|近日|之后|后续|消息|报道|更新|突然|这个|一个|有人|正在|可以|相关|回应|网友|为何|如何|到底|还是|开始|现在|出现|如果|官方|时候|什么|记者|对于|特别|先生|表示|出来|视频|发布|正式|关于|真的|这次|首次|我们|大家|这样|公布|讨论|最新|活动|平均|精彩|他们|评论|是否|已经)$/u;
  const boilerplate=/^(?:[的了在和是与就又让为将我有来从去把]|.[的了是与给把为将和])|^[A-Z0-9]+$/u;
  const signal=/宣布|官宣|通报|证实|发声|发文|公布|回应|确认|开[放通工]|发布(?!会)|呼吁|发起|重启|恢复|暂[停缓]|实施|落地|更正|修订|批准|获批|出台|出炉|上线|开赛|举行|启用|达成|会谈|谈判|失联|救援|获救|启程|取消|延期|延长|调整|中止|终止|启动|入选|亮相|晋级|破纪录|夺冠|签约|击败|战胜|改为|退出|重返|送回|放归|曝光|追责|调查|完成|落成|运行|下架|告破|发生|降价|上涨|下降|降低|提高|新增|发现|称(?![称号作谓赞])/gu;
  const quantity=/\d+(?:\.\d+)?(?:%|[亿元万]|[名人户场家台项位岁吨例]|公里|小时|分钟)/gu;
  const speech=/宣布|通报|回应|发声|证实|澄清|确认|否认|辟谣|更正|修订/u;
  const closeClaim=/未|曾|已|疑|暂|否|增|不|拟|将|撤|禁|降|辟谣|正式|有望|\d+(?:\.\d+)?/gu;
  const opinion=/^(?:你|如何评价|盘点|回忆|科普|祝愿|祝贺|向你|假设|想看|攻略|教程)|(?:合集|穿搭|征集|混剪|同人|投稿|祝福|二创|挑战赛|花絮|直播间|点评|安利|推荐|幕后|评论区)/u;
  const norm=s=>String(s||'').normalize('NFKC').toLowerCase().trim();
  function terms(s,t){
    let v=norm(s);
    for(const word of norm(t.query).split(/[，,、|]/).map(w=>w.trim()).filter(Boolean))
      v=v.split(word).join(' ');
    const units=new Set();
    // A common verb is not a second subject. Match it separately against the
    // old action, never as evidence of the same actor or object.
    v=v.replace(signal,' ');
    for(const [text] of v.matchAll(symbols)){
      if(/^[a-z]/u.test(text)){if(text.length>=3)units.add(text);continue;}
      for(let i=0;i<text.length-1;i++){
        const unit=text.slice(i,i+2);
        if(!generic.test(unit)&&!boilerplate.test(unit))units.add(unit);
      }
    }
    return units;
  }
  function view(item,t){
    const title=norm(item.title);
    const text=title+' '+norm(item.detail).slice(0,160);
    const lead=title.split(/[。！？!?；;,，]/u).filter(c=>!/为什么|为何|何时|怎么样|如何|怎样|多少|哪些|是否|吗$|你怎么看/u.test(c)).join(' ');
    const actions=lead.match(signal)||[];
    // A short headline can be the name of an event. A later headline may
    // name only a participant, while the source lead spells out the event.
    const subject=title.replace(/^[#【《「]+|[#】》」]+$/gu,'').trim();
    const specific=subject.length>=5&&subject.length<=24&&!actions.length&&
      /^[\p{L}\p{N} ·-]+$/u.test(subject)&&!opinion.test(subject)&&
      norm(t.query).split(/[，,、|]/u).some(w=>w.trim()&&subject.includes(w.trim())&&
        subject.length-w.trim().length>=3);
    return {item,title:terms(title,t),all:terms(text,t),text,subject:specific?subject:'',actions,values:title.match(quantity)||[],
      guard:(title.match(closeClaim)||[]).sort().join('|')};
  }
  function overlapCopy(cur,old){
    const n=cur.title.size,m=old.title.size;
    return !old.item.distinct&&!cur.item.distinct&&n>=4&&m>=4&&cur.guard===old.guard&&
      cur.actions.join('|')===old.actions.join('|')&&
      [...cur.title].filter(k=>old.title.has(k)).length*2>=.82*(n+m);
  }
  function align(core,cur,old,frequencies){
    const same=cur.item.url===old.item.url&&cur.item.platform===old.item.platform&&core.articleLink(cur.item.url);
    const stage=!same&&old.item.publishedOn&&cur.item.publishedOn&&core.datedProgress?.(old.item,cur.item);
    const common=[...cur.all].filter(k=>old.all.has(k));
    const top=common.filter(k=>cur.title.has(k)&&old.title.has(k));
    // Retain short names that distinguish a branch, but downweight words
    // repeated throughout the reader's existing topic.
    const distinctive=top.find(term=>frequencies.get(term)===1);
    const title=top.length>0;
    const distinct=cur.actions.find(w=>!old.actions.includes(w));
    const changed=cur.values.some(v=>!old.values.includes(v));
    // Near copies keep their place in the timeline. A new value, caveat,
    // action, or explicit separation makes the comparison inconclusive.
    const n=cur.title.size;
    const sameClaim=!cur.item.distinct&&!distinct&&!changed&&old.guard===cur.guard;
    const copy=sameClaim&&overlapCopy(cur,old);
    const restated=sameClaim&&cur.actions.length>0&&top.length>=2&&top.length*2>=n;
    const named=old.subject&&cur.text.includes(old.subject)&&cur.title.size>0&&
      cur.all.size>=old.all.size+4&&[...cur.all].filter(k=>!old.all.has(k)).length>=5?
      old.subject:'';
    return {older:old.item,same,stage,copy,restated,named,
      anchor:distinctive||top[0]||common[0],aligned:!!distinctive||top.length>=2||common.length>=3,
      score:Math.min(6,common.length)+(title?3:0)+Math.min(3,top.length)};
  }
  function compare(a,b){
    return b.priority-a.priority||b.evidence-a.evidence||b.intersection-a.intersection||
      b.item.at-a.item.at||b.item.seq-a.item.seq||a.topic.id.localeCompare(b.topic.id);
  }
  function build(core,tracker,topics,hidden=()=>false){
    const result=[];
    for(const t of topics){
      if(t.muted)continue;
      const pending=tracker.pending(t);
      if(!pending.length)continue;
      const read=t.stories.filter(s=>!s.sameAs&&s.seq<=t.read&&!core.excluded(t,s)&&!hidden(s))
        .map(s=>view(s,t));
      const frequencies=new Map();
      for(const row of read)for(const term of row.title)frequencies.set(term,(frequencies.get(term)||0)+1);
      for(const item of pending){
        if(core.excluded(t,item)||hidden(item))continue;
        const focus=core.focusHit(t,item);
        const status=item.tag||core.classify(core.content(item)).label;
        const cur=view(item,t);
        const pairs=read.filter(x=>item.publishedOn&&x.item.publishedOn?
          x.item.publishedOn<item.publishedOn:x.item.at<item.at).map(x=>align(core,cur,x,frequencies))
          .sort((a,b)=>Number(b.same)-Number(a.same)||Number(!!b.stage)-Number(!!a.stage)||
            Number(!!b.named)-Number(!!a.named)||b.score-a.score);
        const support=pairs[0];
        const shared=support?.same,anchor=support?.anchor;
        const known=!!item.reference&&!core.excluded(t,item.reference)&&!hidden(item.reference);
        const revision=status==='correction',update=status==='update';
        const statement=cur.actions[0];
        const plain=!opinion.test(item.title)&&(!/[?？]/u.test(item.title)||!!statement);
        const caution=status==='uncertain'||status==='preview';
        // Order by the reader's choice and attributable evidence first. Keep weak leads
        // in the full list. No reclassification, marking read or auto-association here.
        const priority=focus?3:known||shared?2:t.focus?0:1;
        const linked=support?.aligned;
        const copy=pairs.some(p=>p.copy);
        const evidence=known||shared?7:revision||support?.stage?6:!plain||copy?0:
          caution?(support?.named&&status==='preview'?2:1):support?.restated?2:
          support?.named?5:linked&&statement?5:linked&&update?4:anchor&&statement?3:
          update||speech.test(statement||'')?2:anchor?1:0;
        const basis=focus?'优先词「'+focus+'」':known?'已保留出处':shared?'同一原文':
          support?.stage?support.stage:
          revision?'更正线索':support?.named&&plain?'提及已读的「'+support.named+'」':
          anchor&&plain?'与已读报道同含「'+anchor+'」':
          statement?'含「'+statement+'」':update&&plain?'进展线索':'';
        result.push({topic:t,item,status,focus,priority,evidence,intersection:support?.score||0,
          basis});
      }
    }
    return result.sort(compare);
  }
  function select(candidates,limit=5){
    const used=new Set(),seen=new Set(),out=[],more=[],weak=[],other=[];
    for(const row of candidates){
      if(!row.priority||!(row.focus||row.evidence>=2))continue;
      const key=norm(row.item.title).replace(/[^\p{L}\p{N}]/gu,'');
      if(!key||seen.has(key))continue;
      seen.add(key);
      // Diversify within each evidence tier. A weak lead on a new topic
      // should not displace a better-supported second thread in a topic.
      const clear=row.priority>=2||row.evidence>=4;
      if(used.has(row.topic.id))(clear?more:other).push(row);
      else{used.add(row.topic.id);(clear?out:weak).push(row);}
    }
    const selected=[],max=Number.isFinite(limit)?Math.max(0,Math.min(5,Math.floor(limit))):5;
    for(const row of out.concat(more,weak,other)){
      if(selected.length>=max)break;
      const lead=view(row.item,row.topic);
      // Do not spend two places on a light rewrite of the same thread.
      // Scope the test to one topic and only to matching assertion types.
      if(row.priority===1&&selected.some(p=>p.row.topic.id===row.topic.id&&
        p.row.status===row.status&&overlapCopy(lead,p.lead)))continue;
      selected.push({row,lead});
    }
    return selected.map(p=>p.row);
  }
  // The ranking signal may be much weaker than the evidence for an earlier
  // report. Only the final few cards pay the cost of the full subject check.
  function recap(core,row,prior=root.NewsPrior,hidden=()=>false){
    const {item,topic}=row;
    const valid=r=>r&&!r.sameAs&&!r.blocked&&!r.excluded&&r.public!==false&&!r.remote&&
      !core.excluded(topic,r)&&!hidden(r)&&core.safeUrl(r.url);
    const earlier=r=>{
      if(item.publishedOn&&r.publishedOn)return r.publishedOn<item.publishedOn;
      if(item.publishedOn)return false;
      return r.at>0&&r.at<item.at;
    };
    if(valid(item.reference)){
      const pin=item.reference;
      const original=pin.origin==='topic'&&pin.platform==='manual'&&topic.stories.find(
        r=>r.platform===pin.platform&&r.url===pin.url&&r.title===pin.title&&r.at===pin.at);
      const saved=original?{...pin,publishedOn:original.publishedOn}:pin;
      return {source:saved,caption:saved.origin==='search'||!earlier(saved)?'参考':'前情'};
    }
    if(item.reference)return null;
    const candidates=topic.stories.filter(r=>r.seq!==item.seq&&valid(r)&&earlier(r));
    const read=candidates.filter(r=>r.seq<=topic.read);
    const same=read.find(r=>r.url===item.url&&r.platform===item.platform&&core.articleLink(r.url));
    if(same)return {source:same,caption:'上次读到'};
    if(!prior||!candidates.length)return null;
    // When both dates are known the order of import is irrelevant.
    const at=r=>item.publishedOn?Date.parse(r.publishedOn)-Date.parse('0001-01-01')+1:r.at;
    function matched(pool,seen){
      if(!pool.length)return null;
      const hits=prior.rank({...item,at:at(item)},pool.map(r=>({...r,at:at(r),tracked:true,trackingTitle:topic.query})),
        {focus:topic.focus,limit:2});
      // A folder or a shared keyword alone is insufficient for unread material.
      // Ambiguous candidates remain available in the full comparison sheet.
      const hit=hits.find(h=>h.direct&&core.articleLink(h.prior.url))||
        (seen&&hits.length===1&&hits[0].fromFolder&&
          !(core.articleLink(item.url)&&item.publishedOn&&hits[0].prior.publishedOn)?hits[0]:null);
      if(!hit||(!seen&&hits.length!==1))return null;
      const source=pool.find(r=>r.seq===hit.prior.seq&&r.url===hit.prior.url);
      if(!source||core.hasAlternatives?.(topic,source,item,hidden))return null;
      const caption=seen?(hit.fromFolder?'该主题已读':'此前读过'):
        item.publishedOn&&source.publishedOn?'较早发布':'较早收录';
      return {source,caption};
    }
    return matched(read,true)||matched(candidates.filter(r=>r.seq>topic.read),false);
  }
  const api=Object.freeze({build,select,recap});
  root.NewsContinuation=api;
  if(typeof module==='object'&&module.exports)module.exports=api;
})(globalThis);
