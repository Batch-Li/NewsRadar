// NewsRadar · Copyright © 2026 Batch-Li
// On-device extractive edition. Inputs are filtered event groups from the current public charts.
(function(root){
  'use strict';
  const compact=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const line=s=>String(s||'').replace(/https?:\/\/\S+/gi,' ').replace(/\s+/gu,' ').trim();
  const grams=s=>new Set(Array.from(s.slice(1),(_,i)=>s.slice(i,i+2)));
  const fresh=s=>s==='direct'||s==='published';
  const change=/尚未|暂未|未获|尚无|未经|网传|传闻|传言|谣言|属实|为假|有误|误传|误读|误解|质疑|存疑|来源不明|无法核实|未证实|未予|未曾|尚需|并无|毫无根据|不是|不实|否认|并非|绝非|辟谣|澄清|更正|撤回|暂停|取消|修订|推迟|疑似|据称|可能|或将|待核实|无法确认|有待|尚待|初步|暂定|待定|仍需|以[^。！？]{1,28}为准|但(?:是|仍|未|不)|并未|不会|不再|并不|尚不|然而|不过|没有|(?:条件|前提)是|仅限|需满足|前提为|除外|不包括|不适用|改[为至]|变更|延期|调整为|另行通知|未确认|未发布|不确定/u;
  const qualified=/预计|计划|拟于|原定|原计划|截至|此前|一度|停运|开行|开工|投入运行|受.{1,15}影响|原因|由于|为此|因为|起因|历经|改为|随后|从而|导致|因此|恢复|生效|调整|今年以来/u;
  const attribution=/记者|报道|采访|公告|发布|通报|通知|获悉|表示|宣布|透露|回应|指出|证实|介绍|披露|证据|核实|提醒|解释|说明|报告|数据显示|告诉|称[，：:“「]|据.{2,15}(?:统计|消息|报道|调查|测算)|^[\p{L}·]{2,12}[：:]/u;
  const action=/实施|执行|施行|取消|新增|增加|降低|提高|下降|增长|上调|下调|减少|扩大|降至|降价|调整|开放|复工|开通|恢复|上线|发布|上架|推出|投入运行|开行|开工|停运|停工|启[动用]|试行|试点|限[制速行]|通行|推迟|延[长迟]|签署|印发|禁止|发现|完成|通过|发射|批准|发生|举行|出席|主持|调查|开幕|开赛|演唱|合唱|表演|亮相|带来|使用|搭载|配备|参赛|进入|获胜|夺冠|晋级|登场|首次|时隔|用于|包括|涉及|覆盖|达到|超过|有效期|共计|在建|负责|投资|建成|施工|拆除|运营|改建|下架|售出|停用|改造|官宣|落地/u;
  const figure=/(?:\d+(?:[.]\d+)?|[一二两三四五六七八九十百千万亿]+)\s*(?:[%％]|万|亿|元|人|位|名|个|家|吨|米|千米|公里|次|辆|架|座|场|宗|件|项|条|天|周(?!年)|年内|小时|分钟|岁|倍|分|套|班|万户|级|度|台)/u;
  const promo=/https?:\/\/|www\.|(?:^|\s)(?:bgm|mv|音乐来源|编辑|作者|记者|制图|配音|摄影|视频来源|图片来源|撰稿人|责任编辑|来源|剪辑|出品|制作)[：:]|(?:^|\s)[^，。！？]{0,8}(?:制作|模仿了|演唱|编曲)[：:]|@[^\s，。]{2,}|感谢.{0,16}(?:大家|支持|赞助)|谢谢大家|感谢(?:收看|观看|收听|订阅)|(?:欢迎|邀请).{0,8}(?:关注|收听|收看|订阅|观看|留言|转发)|订阅(?:我|本)|我的频道|点击(?:查看|下方|链接|进入)|关注(?:我们|一下|我)|求.{0,3}(?:三连|关注|转发)|投.{0,3}币|一键三连|网页链接|详情戳|详见|阅读原文|更多内容|敬请期待|转赞评|点赞|评论区|评论留言|观众朋友|下期更|期待下期|记得关注|点个关注|节目效果|请勿当真|视频制作|[\[【][^\]】]{0,40}制作[\]】]|(?:如题|如下图|下面是图片|问题详情)|大家好|你好[，,！!]|希望大家|祝大家|^[-—=≈]{3,}|(.)\1{5}/iu;
  const chat=/^(?:嘻嘻|哈哈|啊啊|来了[，,]|累死|你以为|假如|如果你|看过的|例如[：:]|愿我们|想问|想知道|你们|大家都|你觉得)|(?:^|[，、。\s])我(?![国市省县区校院军方队社局台部司们])|你以为|想知道大家|想复盘|你怎么看|如何评价|怎么看待|有谁知道|(?:吧|呀|啦|哦|哇|呢|哈)[！!。？?]*$/u;
  // A dependent sentence may add evidence but cannot supply its own antecedent.
  const dependent=/^(?:(?:此前|随后|目前|当天|当日|同时|当时|截至目前|近日|另外|其后|最终)[，,、\s]*)*(?:[他她它](?!国|方|人)|其(?!他)|该|这|那[个些项场次]|此[事消息举]|上述|前者|后者|两人|双方|(?:本次|此次)(?![^，。]{0,10}[《「“]|活动|会议|展览|演出|比赛|赛事|调整)|对此|为此|因[此而]|从而|随之|然而|不过|但|而|并[未非不将于]|更正[为至]|所[以致]|还[将有需]|且|另有|也|同样|其中|一方面|另一方面|继续|仅限|现已|条件是|前提是|已[经于]|将[于在由]|不再|仍[需在将]|改[为至]|由此|具体[为是]|此外|另外|同时[，,]|比如|例如|[”」』》）】])/u;
  const signature=s=>(String(s||'').normalize('NFKC').match(/\d+(?:\.\d+)?%?|不|未|无|疑|否|取消|恢复|暂|拟|预计|可能|计划|推迟|更正|澄清|辟谣|网传|[?？]/gu)||[]).join('|');
  function fingerprint(text){
    const body=compact(text);
    return {body,pairs:grams(body),key:signature(text)};
  }
  function overlap(a,b){
    let n=0;
    for(const x of a)if(b.has(x))n++;
    return n;
  }
  function repeats(a,b){
    return b.body.includes(a.body)||a.key===b.key&&2*overlap(a.pairs,b.pairs)>=.86*(a.pairs.size+b.pairs.size);
  }
  // Normalise only for comparing extracts. The text on screen stays verbatim.
  function factWords(text){
    const body=compact(text).replace(/每天/gu,'每日').replace(/星期([一二三四五六日天])/gu,'周$1')
      .replace(/共计|合计|一共/gu,'共').replace(/公里/gu,'千米');
    return {body,pairs:grams(body),key:signature(text)};
  }
  // Keep bylines, usage restrictions and calls to action outside the excerpt.
  // A creator's name can be the news itself, so skip only editorial markers.
  const credit=/^(?:本作品|本视频|本片|本人|个人|本作)?(?:原创|自制|二创|混剪)|(?:未经授权|禁止|请勿|不得|严禁).{0,6}(?:转载|搬运|二次创作|商用)|(?:仅供|仅作为).{0,9}(?:传播|交流|使用|学习)|(?:AI|人工智能)\s*(?:制作|生成|创作)[（(：: ]|仅代表个人观点|(?:^|\s)(?:文|图|作者|剪辑|编辑|配音|策划|制作)\s*[\/／|｜]\s*[\p{L}]/iu;
  const closingWish=/(?:^|[，,。！ ])(?:祝愿|祝福|祝|愿)(?:你|我|大家|各位|每一?个|所有人|朋友们)|万事(?:皆可期|如意|胜意)/u;
  const genericCaption=/^(?:一个|一些|一段|一组|本期|本周|今天的)?.{0,15}(?:合集|混剪|片段|剪辑|精彩集锦|竖屏版|纯享版|完整版|超清版)[。！!]?$/u;
  // Record offsets, not rewritten strings. Keep punctuation inside quotes and
  // parentheses with its speaker. Treat an unfinished final quote as a cut.
  function sentences(source){
    const closing={'“':'”','‘':'’','「':'」','『':'』','《':'》','（':'）','(':')','【':'】','"':'"'};
    const stack=[],result=[];
    let start=0,broken=false;
    function add(end){
      const part=source.slice(start,end);
      // A trailing invitation has a clear boundary. Keep the preceding clause
      // verbatim, without inserting replacement punctuation.
      const left=part.match(/^\s*(?:[-—=]{3,}\s*)?(?:(?:图文|文字|图|文|编辑|撰稿)\s*[\/／|｜]\s*[\p{L}·]{2,10}\s+)?/u)[0].length;
      const cutoff=part.search(/[，,；;]\s*(?:(?:欢迎|邀请).{0,7}(?:关注|观看|收听|收看|订阅|留言)|点击查看|敬请关注|详情请见|感谢大家|请关注)/u);
      const tail=part.slice(cutoff+1);
      const right=cutoff<0||/[”」』》）)】，,；;？?]/u.test(tail)||change.test(tail)?part.length:cutoff;
      const text=part.slice(left,right).trim();
      if(text)result.push({text,start:start+left,end:start+right,ad:right<part.length,broken:broken||stack.length>0});
      start=end;broken=false;
    }
    for(let i=0;i<source.length;i++){
      const c=source[i];
      if(c===stack[stack.length-1])stack.pop();
      else if(closing[c])stack.push(closing[c]);
      else if(/[”’」』》）)】]/u.test(c))broken=true;
      if(stack.length)continue;
      if(/[”」』"]/u.test(c)&&/[。！？!?]/u.test(source[i-1]||'')&&
        (attribution.test(source.slice(start,i))||/^\s*(?:文|图|编辑|撰稿)\s*[\/／|｜]/u.test(source.slice(i+1))))add(i+1);
      if(/[。！？!?]/u.test(c)){
        while(/[。！？!?]/u.test(source[i+1]||''))i++;
        add(i+1);
      }else if(c==='\n'||(c==='.'&&/\s/u.test(source[i+1]||'')))add(i+1);
    }
    add(source.length);
    return result;
  }
  function assess(s,title){
    const t=s.text,fp=fingerprint(t),n=fp.body.length;
    const hits=overlap(fp.pairs,title.pairs),gain=fp.pairs.size-hits;
    const location=/位于|坐落|设在|设于|途经|改道|迁往|迁至|铺设|沿线设置|通往|搬至|延伸至|增设/u;
    const quote=attribution.test(t),news=action.test(t)||location.test(t),data=figure.test(t);
    const question=/[?？][”」』"]*$/u.test(t);
    const doubt=question&&/真[的吗假]|属实|可靠|可信|靠谱吗|是否|有无|有依据/u.test(t);
    const changeCue=change.test(t)||doubt,context=qualified.test(t);
    const date=!news&&!data&&!changeCue&&/^(?:当地时间|北京时间)?(?:\d{4}\s*年)?\s*\d{1,2}\s*月\s*\d{1,2}\s*日(?:上午|下午|晚|凌晨)?[，,、\s]*[\p{L}]{0,8}[。.]?$/u.test(t);
    const filler=/^(?:(?:有些|不少|有)?网友(?:调侃|评价|喊话|直呼|纷纷|表示)|朋友们|小伙伴们)|(?:周年|生日|新年)快乐/u;
    // A publisher's stand-alone date line is not an additional fact. A sentence
    // about an event on that day must still be eligible, including all qualifiers.
    const dateline=/^(?:(?:原文|文章|报道|本文)?(?:发布日期|发布时间|发布于|更新时间|更新于)|发稿时间|刊发时间)\s*[：:]?\s*\d{4}[-./年]\s*\d{1,2}[-./月]\s*\d{1,2}日?(?:[ T]\d{1,2}[:：]\d{2}(?::\d{2})?)?(?:\s*北京时间)?[。.]?$/u.test(t);
    const bad=s.broken||dateline||n<2||promo.test(t)||filler.test(t)||/^(?:…|\.{2,})|(?:…|\.{2,}|[，：；、,:;]|但是|不过|然而|由于|包括|因[为此]|[与及的和])$/u.test(t)||
      credit.test(t)||(!quote&&(chat.test(t)||closingWish.test(t)||genericCaption.test(t)));
    const lead=t.replace(/^(?:(?:当地时间|北京时间)?(?:\d{4}\s*年)?\s*\d{1,2}\s*月\s*\d{1,2}\s*日|今[天日]|昨[天日]|明天)(?:上午|下午|晚|凌晨)?[，,、\s]*/u,'');
    const subject=lead.replace(/^(?:据悉|据了解|报道称|分析指出|公告显示|声明称|报道指出|资料显示|数据显示)[，,：:]\s*/u,'');
    const need=dependent.test(subject)||/^(?:不实|不是|没有|尚未|尚无|不属实|未确定|待定)[。！!]?$/u.test(t)||/^([“「『"])(?!.*(?:说|表示|回应|称|提到))/u.test(t)&&!quote&&/[”」』"]$/u.test(t);
    const emptyLead=/^(?:近日[，,]?)?(?:据悉|记者获悉|据[\p{L}]{1,8}消息|消息显示)[。.]?$/u.test(t);
    const rest=title.body.length>=5?fp.body.replace(title.body,''):fp.body;
    const novelty=!title.body.includes(fp.body)&&(gain>=4||changeCue||gain>=1&&(data||news)&&fp.key!==title.key);
    const timing=/(?:\d{1,2}月(?:\d{1,2}日)?|[上下]周[一二三四五六日天]?|[上下]半年|分批|首批|即日起|届时|年[初底末])[^，。！？]{0,12}(?:开放|启用|交付|通行|施行|实施|生效|运营|发售|发货|结束|售票|公布|完成|开工|展出|恢复|开始|落地|投产)/u.test(t);
    const useful=novelty&&!date&&!emptyLead&&!question&&(changeCue&&n>=2||news&&data&&n>=5||timing&&n>=6||
      n>=7&&(rest===fp.body&&(quote||news||data)||attribution.test(rest)||action.test(rest)||figure.test(rest)||
        context&&n>=10||rest===fp.body&&(hits>=2&&n>=15||n>=24)));
    const points=1.8*Number(quote)+2*Number(news)+2.6*Number(data)+2.3*Number(context)+
      2.4*Number(changeCue)+Math.min(3,hits*.58)+Math.min(3,gain*.12)+.6*Number(/\d/u.test(t));
    return {...s,fp,bad,need,date,emptyLead,useful,question,doubt,points,changeCue,context,quote,data,news};
  }
  function alternatives(row,title){
    const source=String(row.detail||row.excerpt||'').slice(0,1200).replace(/^(?:摘录|来源摘录)\s*·\s*/u,'')
      .replace(/[^\S\n]+/gu,' ').trim();
    if(!source)return [];
    const head=fingerprint(title),units=sentences(source).map(s=>assess(s,head)),choices=[];
    // Never take a rumour away from its correction, even if a more fluent
    // earlier sentence would score higher. Gaps, ads and cuts are not joined.
    const guard=units.filter(s=>s.changeCue||s.bad&&!promo.test(s.text)&&s.quote&&/…|\.{3}/u.test(s.text));
    for(let i=0;i<units.length;i++){
      const first=units[i];
      // A concrete noun phrase in the original lead can identify a place or
      // object and supply a measurable attribute. Bare pronouns, commentary
      // and leads from a differently titled article still require context.
      const physicalLead=i===0&&title===row.title&&head.body.length>=5&&
        /^这[座处套条架艘台辆栋段幅批片列][\p{L}\p{N}－—·]{2,18}?(?:全长|全线|海拔|占地|长约|宽约|重约|位于|坐落|地处|横跨|北起|东起|可?供.{1,12}(?:使用|在|开展|穿戴|通行))/u.test(first.text);
      if(first.bad||first.need&&!physicalLead)continue;
      const previous=units[i-1];
      // A recurring schedule inherits the period stated in the previous line.
      if(previous&&/(?:期间|最后|首个|连续|[前后][一二三四五六七八九十两\d]+[天周月年日]|截至|起至|至\d+月)/u.test(previous.text)
        &&/^(?:每[个天日周月晚年]|每逢|周末|其间|每隔)/u.test(first.text))continue;
      if(previous&&!previous.bad&&previous.quote&&/^(?:每[户人家位个套]|最高|最低|预计|共计|相比|原则上|自\d|拟于|据此)/u.test(first.text))continue;
      let points=0,best=0,eligible=false;
      for(let j=i;j<Math.min(units.length,i+4);j++){
        const last=units[j];
        if(last.bad||last.end-first.start>200||j>i&&units[j-1].ad)break;
        if(last.need&&!eligible&&(first.date||first.emptyLead))break;
        if(last.useful){
          eligible=true;
          points+=last.points;
          best=Math.max(best,last.points);
        }
        if(!eligible||!last.useful&&!last.doubt)continue;
        if(guard.some(s=>s.start<first.start||s.end>last.end))continue;
        if(previous&&!previous.bad&&(previous.question||first.changeCue&&first.fp.pairs.size<9))continue;
        const next=units[j+1];
        if(next?.useful&&last.context&&next.quote)continue;
        const text=source.slice(first.start,last.end).trim().replace(/\s+/gu,' ');
        const fp=fingerprint(text);
        if(fp.body.length<5||repeats(fp,head))continue;
        const support=first.question||first.date||first.quote||first.context||last.need;
        const consequence=j>i&&last.news&&/(?:同日|当日|当天|同月|同期|同时|随之|同步|受此影响|由此|带动|意味着)/u.test(last.text);
        // Prefer a compact pair when the adjacent sentence adds a condition,
        // subject or detail. Do not extend past a clipped or promotional line.
        const tail=j>i&&text.length<=90&&last.useful&&last.fp.pairs.size>=5
          &&!repeats(factWords(last.text),factWords(source.slice(first.start,last.start)))
          &&(first.useful||first.need||first.date||first.question||last.need);
        if(j>i&&units.slice(i,j).some(s=>s.useful&&repeats(factWords(last.text),factWords(s.text))))continue;
        const score=best+.23*(points-best)+Number(support)*.85-(j-i)*1.35+(consequence?1.6:0)+(tail?1.75:0)+
          (first.date?1.65:0)+(j>i&&last.data?1:0)+(j>i&&last.quote&&units[j-1].context?1.4:0)+
          (j>i&&last.context&&(last.news||last.data||last.quote)?1:0)+
          (j>i&&/有效期|起施行|起执行|起生效/u.test(last.text)?2.8:0)-
          Math.max(0,text.length-85)*.035-i*.18;
        choices.push({text,score,fp,units:units.slice(i,j+1)});
      }
    }
    return choices.sort((a,b)=>b.score-a.score);
  }
  // Identify repeated dates and quantities separately from repeated wording.
  // Keep the original span for presentation: normalisation never rewrites a quote.
  function facts(text){
    const p=factWords(text);
    const numbers=new Set();
    const source=text.normalize('NFKC').replace(/公里/gu,'千米')
      .replace(/(\d+)\s*月\s*(\d+)\s*[日号]/gu,(_,m,d)=>{
        numbers.add('date:'+Number(m)+'-'+Number(d));return ' ';
      });
    for(const m of source.matchAll(/(\d+(?:\.\d+)?)\s*(日|号|时|分钟|分|秒|小时|年|个月|万人次|万人|人次|人|吨|亿元|元|%|平方米|千米|米|公斤|厘米|个|项|条|家|枚|次|座|台|辆|架|套|种|天|名|件|页|站|级|倍)?/gu)){
      const unit=m[2]||'';
      if(unit==='日'||unit==='号')numbers.add('day:'+Number(m[1]));
      else if(unit||m[1].length>1)numbers.add(m[1]+unit);
    }
    return {...p,numbers};
  }
  function supplement(first,candidate,head){
    const words=facts(candidate.text);
    const correction=candidate.units.some(u=>u.changeCue&&!repeats(factWords(u.text),first));
    if(!correction&&candidate.units.some(u=>u.useful&&repeats(factWords(u.text),first)))return -Infinity;
    const comparable=s=>s.replace(/\d+/gu,'#');
    const revised=correction||first.key!==words.key&&comparable(first.body)===comparable(words.body);
    if(!revised&&repeats(words,first))return -Infinity;
    let added=0,shared=0,common=0,numeric=0;
    for(const pair of words.pairs){
      if(head.pairs.has(pair))continue;
      if(first.pairs.has(pair))shared++;else added++;
    }
    for(const fact of words.numbers){
      if(head.numbers.has(fact))continue;
      const isDay=fact.startsWith('day:')&&Array.from(first.numbers).some(v=>v.startsWith('date:')&&v.endsWith('-'+fact.slice(4)));
      if(first.numbers.has(fact)||isDay)common++;else numeric++;
    }
    if(!revised&&(added<3||added<8&&common&&!numeric))return -Infinity;
    const fresh=added/Math.max(1,words.pairs.size);
    const turning=/(?:首次|第一次|创下|纪录|生效|允许|主要|扩至|增至|降至|缩短|提高到|下降到|不得|仅限|适用于)/u.test(candidate.text);
    const focus=/(?:首次|第一次|首个|最早|最快|突破|纪录|生效|期限|条件|预计|计划|将于|用于|可在|允许|支持|提供|时间为|范围|包括|覆盖|主要|此前|增至|降至|缩短|由于|原因|减少|增加|变化|相比)/u.test(candidate.text);
    // Repeated datelines must not crowd out a self-contained second sentence.
    // A changed value in an otherwise identical assertion wins over an aside.
    return (revised?12:0)+Math.min(13,candidate.score)*.25+Math.min(28,added)*.11+
      Math.min(2,numeric)*.55+Number(focus)*1.6+Number(turning)*2+fresh*1.7-
      Math.min(3,common)*3-Math.min(9,shared)*.32-
      Math.max(0,words.body.length-35)*.045;
  }
  function choose(rows,title,prior,cache){
    const chosen=[];
    let first,second,best=-Infinity;
    const head=rows.length>1?facts(title):null;
    for(const row of rows){
      const choices=cache?.get(row)||alternatives(row,title);
      for(const c of choices){
        if(prior.some(p=>repeats(c.fp,p)||c.units.some(u=>u.useful&&repeats(u.fp,p)&&
            !c.units.some(v=>v.changeCue&&!repeats(v.fp,p)))))continue;
        if(!first){
          first=facts(c.text);
          chosen.push({name:row.name,text:c.text});
          prior.push(c.fp);
          break;
        }
        const score=supplement(first,c,head);
        if(score>best&&score>0){best=score;second={name:row.name,part:c};}
      }
    }
    if(second){
      chosen.push({name:second.name,text:second.part.text});
      prior.push(second.part.fp);
    }
    return chosen;
  }

  function extract(rows,title,shown=[]){
    return choose(rows,title,shown.map(fingerprint));
  }
  // A reader's own short clipping is already a selection. Show it intact
  // beside its source, including exceptions in the second sentence.
  // Long extracts and public feed text use the ordinary digest selector.
  function selectionNote(row,title,shown=[]){
    const detail=String(row.detail||'').trim();
    if(row.platform==='manual'&&detail&&detail.length<=80&&!detail.includes('\n')&&
      !/https?:\/\/|www\.|[，、：；,:;…]$|\.{2,}$/iu.test(detail)){
      const head=fingerprint(title),units=sentences(detail).map(s=>assess(s,head));
      if(units.length&&units.every(s=>!s.bad&&!s.ad&&!s.emptyLead&&!s.date&&!s.question)&&
          ![title,...shown].some(other=>repeats(fingerprint(detail),fingerprint(other))))return detail;
    }
    return extract([row],title,shown)[0]?.text||'';
  }
  // A small set of filler phrases can otherwise turn a duplicate into a new section.
  // Explicitly split events always keep their own entry.
  function groupKey(item){
    const text=compact(item.title).replace(/(?:一起来|一起去|一同|一起(?=奔|走|迎|去|看|庆|向|出发))/gu,'');
    return !item.split&&text.length>=10?text:'';
  }
  function compose(groups,{tracker,brands,rank,priority,limit,stamp}){
    const order=i=>rank?.get(i.id)??1;
    const candidates=[];
    for(const group of groups){
      const rows=[],used=new Set();
      for(const item of group){
        if(!item.public||!item.current||item.remote||item.blocked||!brands[item.platform])continue;
        const url=tracker.safeUrl(item.url);
        const title=line(item.title);
        if(!url||!title||used.has(url))continue;
        used.add(url);
        rows.push({...item,url,title,name:brands[item.platform]});
      }
      if(!rows.length)continue;
      rows.sort((a,b)=>Number(fresh(b.status))-Number(fresh(a.status))||order(a)-order(b));
      candidates.push({rows,lead:rows[0],priority:rows.some(i=>priority?.has(i.id)),
        reduced:rows.some(i=>i.reduced),read:rows.every(i=>i.read),position:Math.min(...rows.map(order))});
    }
    candidates.sort((a,b)=>Number(a.reduced)-Number(b.reduced)||Number(b.priority)-Number(a.priority)||
      Number(a.read)-Number(b.read)||a.position-b.position||b.lead.updatedAt-a.lead.updatedAt);
    const sections=new Map(),counts=new Map(),editions=[],shown=[];
    const anchors=new Map(),merged=[];
    for(const event of candidates){
      const key=groupKey(event.lead),prior=key&&anchors.get(key);
      if(prior){
        for(const row of event.rows)if(!prior.rows.some(r=>r.url===row.url))prior.rows.push(row);
        continue;
      }
      merged.push(event);
      if(key)anchors.set(key,event);
    }
    const perSource=Math.max(1,Math.min(20,Math.trunc(Number(limit))||6));
    // Leave a place for each outlet's highest item. Within the same reader priority,
    // favour reporting which can supply evidence beyond a headline.
    const firstOfSource=new Set(),cache=new Map();
    for(const event of merged){
      event.first=!firstOfSource.has(event.lead.platform);
      firstOfSource.add(event.lead.platform);
      for(const row of event.rows)cache.set(row,alternatives(row,event.lead.title));
      event.full=event.rows.some(row=>cache.get(row).length);
    }
    merged.sort((a,b)=>Number(a.reduced)-Number(b.reduced)||Number(b.priority)-Number(a.priority)||
      Number(a.read)-Number(b.read)||Number(b.first)-Number(a.first)||Number(b.full)-Number(a.full)||
      a.position-b.position);
    for(const {rows,lead,priority:focus} of merged){
      const count=counts.get(lead.platform)||0;
      if(count>=perSource)continue;
      counts.set(lead.platform,count+1);
      const serial=new Map();
      for(const row of rows){
        const n=(serial.get(row.name)||0)+1;
        serial.set(row.name,n);
        if(n>1)row.name+=' '+n;
      }
      const parts=choose(rows,lead.title,shown,cache);
      const label=tracker.classify([lead.title,...parts.map(p=>p.text)].join('。')).label;
      const multi=new Set(rows.map(r=>r.platform)).size>1;
      const section=label==='uncertain'?'待核线索':focus?'关注动态':parts.length?
        (multi?'多方报道':'新闻摘编'):multi?'多平台热点':'热点速览';
      if(!sections.has(section))sections.set(section,[]);
      const record={rows,title:lead.title,parts,label,section};
      sections.get(section).push(record);
      editions.push(record);
    }
    if(!editions.length)throw Error('当前范围没有可整理的公开报道');
    const names=new Set(editions.flatMap(i=>i.rows.map(r=>r.platform)));
    const message=[line(stamp),names.size+' 个来源',editions.length+' 条'].filter(Boolean).join(' · ');
    const output=['# 本机简报','> '+message];
    for(const title of ['关注动态','多方报道','新闻摘编','多平台热点','热点速览','待核线索']){
      const events=sections.get(title);
      if(!events)continue;
      output.push('## '+title);
      for(const event of events){
        output.push('### '+event.title);
        if(event.parts.length){
          output.push(event.parts.map(p=>(event.rows.length>1?p.name+' · 摘录 · ':'摘录 · ')+p.text).join('　'));
        }
        for(const r of event.rows){
          const kind=tracker.isTopic(r.url)?'话题':tracker.isSearch(r.url)?'相关搜索':'原文';
          const label=r.name+(fresh(r.status)?'':' · 快照')+' · '+kind;
          output.push('- ['+label+']('+r.url.replace(/\(/g,'%28').replace(/\)/g,'%29')+')');
        }
      }
    }
    return {markdown:output.join('\n\n')+'\n',editions};
  }
  const api=Object.freeze({compose,extract,selectionNote});
  root.NewsBrief=api;
  if(typeof module==='object'&&module.exports)module.exports=api;
})(globalThis);
