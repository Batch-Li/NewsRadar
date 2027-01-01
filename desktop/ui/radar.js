// NewsRadar · Copyright © 2026 Batch-Li
// Each topic has a reading cursor. New rankings and repeat observations never move it.
(function(root) {
  'use strict';
  const predictor=root.NewsSignal||(typeof require==='function'?require('./signal-model.js'):null);
  const numbers=root.NewsFacts||(typeof require==='function'?require('./signal-facts.js'):null);
  const events=root.NewsEvent||(typeof require==='function'?require('./signal-event.js'):null);
  const categories=['update','correction','uncertain','preview','other'];
  const MAX_TOPICS=16,MAX_STORIES=24,MAX_SOURCES=12;
  const clean=(s,n)=>typeof s==='string'?s.trim().slice(0,n):'';
  const fold=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}.%+-]/gu,'');
  const newestFirst=(a,b)=>b.at-a.at||b.seq-a.seq;
  const validTime=(at,now)=>Number.isSafeInteger(at)&&at>0&&at<=now+300000;
  // The date printed on a report has no time of day. Never replace the reading clock with it.
  const today=now=>new Date(now+28800000).toISOString().slice(0,10);
  function publicationDate(value,now=Date.now()){
    if(typeof value!=='string'||!/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(value)||value>today(now))return '';
    const [year,month,day]=value.split('-').map(Number);
    const leap=year%4===0&&(year%100!==0||year%400===0);
    return day>0&&day<=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31][month-1]?value:'';
  }
  function checkedDate(value,now=Date.now()){
    if(value==='')return '';
    if(!publicationDate(value,now))throw Error('请填写不晚于今天的有效发布日期（YYYY-MM-DD）');
    return value;
  }
  function publicationHint(value,now=Date.now()){
    const text=clean(value,8000).normalize('NFKC').replace(/(?:\w+:\/\/|www\.)\S+/gi,' ');
    const match=text.match(/(?:^|[\s,。、;:!?【(·|])(?:文章|报道|原文|本文)?(?:发布于|发布日期|发布时间)[ \t]*:?[ \t]*(\d{4})(?:年\s*(\d{1,2})月\s*(\d{1,2})日|([-./])(\d{1,2})\4(\d{1,2}))(?!\d|[-./]\d)/u);
    if(!match||/(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}月\s*\d{1,2}日|发布于|发布日期|发布时间)/u.test(text.replace(match[0],'')))return '';
    const [,year,m,d,,month,day]=match;
    return publicationDate([year,(m||month).padStart(2,'0'),(d||day).padStart(2,'0')].join('-'),now);
  }
  const datedPair=(a,b)=>!!(a.publishedOn&&b.publishedOn&&a.publishedOn!==b.publishedOn);
  const uncertainOrder=(a,b)=>(a.platform==='manual'||b.platform==='manual')&&!datedPair(a,b);
  const content=s=>[s.title,s.detail].filter(Boolean).join('。');
  function readingDetail(record){
    const source=String(record.detail||record.excerpt||'');
    if(!record.publishedOn)return source;
    // Hide an exact duplicate of the displayed label only. Stored text, dates
    // embedded in the story and a conflicting publication line stay intact.
    return source.split(/\n+/u).filter(line=>!/^(?:原文|文章|报道|本文)?(?:发布日期|发布时间|发布于)\s*[:：]?\s*\d{4}[-./年]\d{1,2}[-./月]\d{1,2}日?\s*$/u.test(line.trim())||
      publicationHint(line)!==record.publishedOn).join('\n').trim();
  }
  const tokens=s=>s.match(/[-+]?\d+(?:\.\d+)?(?:[\u4e00-\u9fff%]{0,5})|上半年|下半年|单日|累计|人均|日均|同比|环比|暂停|恢复|停运|复运|停开|开通|关闭|开放|开馆|闭馆|封闭|解封|延误|延期|推迟|提前|取消|未|不|无|否认|辟谣|谣言|更正|计划|将于|已|通报/g)?.join('/')||'';
  // Bounded local history: keep compact keys for rows that have scrolled off the timeline.
  function fingerprint(s) {
    const value=fold(content(s));
    let a=2166136261,b=5381;
    for(let i=0;i<value.length;i++){
      const ch=value.charCodeAt(i);
      a=Math.imul(a^ch,16777619);
      b=Math.imul(b,33)^ch;
    }
    return (a>>>0).toString(36)+'-'+(b>>>0).toString(36);
  }
  const bigrams=t=>new Set(Array.from(t.slice(1),(_,i)=>t.slice(i,i+2)));
  function overlap(a,b) {
    if(a===b)return 1;
    if(Math.min(a.length,b.length)<6)return 0;
    const x=bigrams(a), y=bigrams(b);
    let shared=0;
    for(const word of x)if(y.has(word))shared++;
    return 2*shared/(x.size+y.size);
  }
  function safeUrl(value) {
    try {
      const url=new URL(value);
      if(url.protocol!=='https:'||url.username||url.password||url.port||url.href.length>2048)return '';
      url.hash='';
      for(const key of [...url.searchParams.keys()]){
        if(key==='wd'&&url.hostname==='www.baidu.com'&&url.pathname==='/s')continue;
        if(key==='articleId'&&url.hostname==='app.xinhuanet.com'&&url.pathname==='/news/article.html'&&
          url.searchParams.getAll(key).length===1&&/^[a-f0-9]{32}$/i.test(url.searchParams.get(key)))continue;
        if(!['keyword','q','word','search_query','id','v'].includes(key))url.searchParams.delete(key);
      }
      return url.href;
    } catch { return ''; }
  }
  const isTopic=url=>/^https:\/\/(?:www\.toutiao\.com\/trending\/|www\.douyin\.com\/hot\/)/i.test(url);
  // Some publishers place the story ID in the directory name. A bare
  // directory index or a search query is still only a navigation link.
  const publishedDocument=url=>
    /^https:\/\/app\.www\.gov\.cn\/govdata\/gov\/\d{6}\/\d{2}\/\d+\/article\.html$/.test(url)||
    /^https:\/\/lyt\.ln\.gov\.cn\/lyt\/index\/[a-z0-9_]+\/\d{14,24}\/index\.shtml$/.test(url)||
    /^https:\/\/www\.forestry\.gov\.cn\/search\/\d+$/.test(url);
  const isSearch=url=>!publishedDocument(url)&&(isTopic(url)||/^https:\/\/www\.baidu\.com\/s(?:\?|$)|\/(?:search_result|search|weibo|all)(?:\?|\/|$)|[?&](?:q|keyword|word|search_query)=/i.test(url));
  function articleLink(url){
    const clean=safeUrl(url);
    if(publishedDocument(clean))return true;
    if(!clean||isSearch(clean))return false;
    const {pathname,searchParams}=new URL(clean);
    if(/\/(?:topics?|tags?|category|categories|channels?|sections?|trending|rankings?|hot|lists?|feeds?)(?:\/|\.|$)/i.test(pathname))return false;
    if(searchParams.get('id')||searchParams.get('v')||searchParams.get('articleId'))return true;
    return !/^\/+$|\/(?:index|home|news|article|rank|latest|live)(?:\.[a-z]+)?\/?$/i.test(pathname);
  }
  function story(raw,now,restoring=false) {
    const title=clean(raw?.title,500);
    if(!title || !fold(title))return null;
    const platform=clean(raw.platform,36)||'manual';
    const publishedOn=platform==='manual'&&(restoring?publicationDate(raw.publishedOn,now):checkedDate(raw.publishedOn??'',now));
    return {title,detail:clean(raw.detail,1200),platform,...(publishedOn?{publishedOn}:{}),
      ...(raw.digest===true?{digest:true}:{}),
      url:safeUrl(raw.url),at:validTime(raw.at,now)?raw.at:now};
  }
  // A saved reference is never a new story. Its private notes, search
  // results and stored snapshot do not enter matching, sharing or model requests.
  function referenceOf(item,raw,now,restoring=false){
    const url=safeUrl(raw?.url),title=clean(raw?.title,500),platform=clean(raw?.platform,36);
    if(!url||!title||!fold(title)||!platform||raw.blocked||raw.excluded)return;
    const search=raw.origin==='search';
    const at=validTime(raw.at,now)?raw.at:0;
    const publishedOn=platform==='manual'&&publicationDate(raw.publishedOn,now);
    // A checked edge stays pinned when either date is later corrected or cleared.
    const earlier=publishedOn&&item.publishedOn?publishedOn<item.publishedOn:at<item.at;
    const pinned=restoring&&(at<item.at||raw.origin==='topic'&&publishedOn);
    if(!search&&(!at||!pinned&&!earlier))return;
    const detail=clean(raw.detail||raw.excerpt,320);
    if(url===item.url&&(search||isSearch(url)||
      (fold(title)===fold(item.title)&&fold(detail)===fold(clean(item.detail,320)))))return;
    return {url,title,platform,detail,at,...(publishedOn?{publishedOn}:{}),origin:search?'search':raw.origin==='topic'?'topic':'library',
      historical:!search&&raw.historical===true};
  }
  // Keep a bounded reference to each reprint. Legacy rows only recorded platform names.
  function addSource(row,raw,now) {
    const platform=clean(raw?.platform,36),url=raw?.url?safeUrl(raw.url):'';
    if(!platform||(row.platform===platform&&(!url||row.url===url)))return false;
    const known=row.sources.find(s=>s.platform===platform&&(!url||!s.url||s.url===url));
    if(known&&(known.url||!url))return false;
    if(!known&&row.sources.length>=MAX_SOURCES)return false;
    const ref={platform,url,title:clean(raw.title,160),at:validTime(raw.at,now)?raw.at:0};
    if(platform==='manual'&&publicationDate(raw.publishedOn,now))ref.publishedOn=raw.publishedOn;
    if(known)Object.assign(known,ref);
    else row.sources.push(ref);
    if(platform!==row.platform&&!row.also.includes(platform))row.also.push(platform);
    return true;
  }
  function latestVersion(t,item) {
    if(!articleLink(item.url))return;
    const same=s=>s.platform===item.platform&&s.url===item.url;
    let latest;
    for(const row of t.stories){
      const ref=same(row)?row:row.sources.find(same);
      if(ref&&(!latest||ref.at>latest.at))latest={row,at:ref.at};
    }
    return latest;
  }
  // A synopsis offered as a lead. Trim link tokens before preview, storage and export.
  function pasted(value) {
    let url='';
    const body=clean(value,8000).replace(/https?:\/\/[^\s，。；、！？】）》]+/gi,link=>{
      url=url||safeUrl(link);
      return ' ';
    }).replace(/[ \t]+/g,' ').trim();
    const lines=body.split(/\n+/);
    const title=lines.shift()?.trim()||'';
    return {platform:'manual',title:title.slice(0,500),detail:[title.slice(500),...lines].join('\n').trim().slice(0,1200),url};
  }
  function suggest(title){
    const topic=title.match(/[#【《「]([^#】》」]{2,22})[#】》」]/)?.[1];
    if(topic)return topic;
    // Prefer a reusable subject to a one-off action or itinerary. Leave the
    // literal source phrase editable and never subscribe on a suggestion.
    const short=title.replace(/^(?:快讯|独家|突发|最新|消息)[：:\s]*/,'')
      .split(/[，,：:！!？?。；;\n]|将于|宣布|计划|首次|首日|正式|发布|公布|预计|回应|辟谣|开幕|今日|举办|再度|成功|调整|确认|突破|获批|即将|已经|迁徙途中|迁徙中|开启|现已|即日起|今起/)[0].trim();
    const subject=short.split(/闯入|夺得|晋级|击败|战胜|获(?:得|奖|选|评|提名|国家|国际)|重返|启程|主线贯通|正式通车|从(?=.{1,12}(?:出发|启航|升空|起飞|启程|启运|前往))|成功(?:发射|着陆|入选|下线)|签约|完成(?:首飞|发射|铺设|合龙)|(?:已|将)?抵达/u)[0].trim();
    const usable=subject.length>=2&&!/^(?:国内|中国|当地|去年|今年|今日|今日起|明年|现场|我国|全国|全球|本次|近日|消息|首届|首个|首次|选手|官方|记者|新一代)$/u.test(subject);
    return (usable?subject:short.length>=2?short:title).slice(0,18);
  }
  // Chinese headlines often omit tense. Look for an event in the opening
  // statement, keeping a trailing question and a quoted work title out of it.
  const reportCue=/回应|通报|答记者问|发声|官宣|宣布|公布|发布(?!会)|签订|出台|颁布|印发|签署|表态|提出|警告|提醒|禁止|叫停|批准|致歉|道歉|发表|公开(?=.{1,14}(?:报告|名单|数据|专利|文件|录音|视频|信件))|(?:发言人|负责人|办公室|委员会|警方|法院|部门|部|局|厅)[：:]/g;
  const changeCue=/获批|落地|上线|上架|下架|启用|开通|接通|通车|贯通|开工|投产|交付|开幕|闭幕|举行|召开|开播|上映|首映|开售|售罄|停运|复航|停航|暂停|恢复|取消|撤销|下调|上调|降价|涨价|大幅?调整|开启|启动|达成/g;
  const resultCue=/当选|就任|出任|卸任|离任|辞职|辞任|任命|任(?=[^，。！？]{1,12}(?:部长|局长|院长|主任|主席|总经理|董事长))|被(?:捕|查|判|罚|拘|免|撤|禁|诉|困|救)|获救|身亡|遇难|去世|逝世|失联|起火|坠毁|发生(?=.{0,8}(?:事故|冲突|地震|火灾|爆炸|故障))|爆炸|抵达|返回|运抵|传回|发射|着陆|(?:率先|首次|首度)(?=.{2})|首秀|同台|登场|出场|演?唱(?=《)|夺冠|夺金|夺得|拿下|战胜|击败|晋级|出局|淘汰|逆转|绝杀|破纪录|开门红$/g;
  const measureCue=/(?:增至|降至|升至|涨至|跌至|回落至|突破|破|增长|下降|上涨|下跌|新增|减少|售出|亏损|获赔|花费|只花|仅花|买入|卖出|罚款|造成|致|气温)\s*[约超近逾+-]?(?:\d+(?:\.\d+)?|[一二三四五六七八九十百千万亿]+)(?:[%％万亿人名元℃成倍]|死|伤)?/g;
  // 新谓词分别要求宾语、句末结果、数值或体貌标记。名词短语本身不表示进展。
  const speechCue=/谴责|指责|抨击|批评|炮轰|力挺|声援|驳斥|放话|致电|祝贺|披露|自曝|回应称|强调|重申|承认|斥责|控诉|呼吁|拒绝|回复|致敬|点赞|谈及|称(?!呼|谓|号|为|作|赞|职|霸|重|帝)|斥(?!资)|比作|比喻为|形容为|称为|说(?!明|法|话|出|谎|服|笑|唱|书|好|完|理|起|白|到|过)|问(?=为何|为什么)/g;
  const eventCue=/发起|发动(?!机)|袭击|会晤|会见|率队|出席|访问|收购|签约|加盟|转会|跳槽|辞去|退出|现身|亮相|参演|出任|入选|入围|获颁|参加|遭遇|遭受|救出|抓获|查获|查封|逮捕|拘留|起诉|判处|约谈|收到|完成|打击|发现|认定|引发/g;
  const outcomeCue=/获刑|获释|获救|被窃|遇袭|暴跌|暴涨|揭晓|破产|退市|离职|去职|卸任|辞退|落选|胜出|当选|折桂|摘金|出炉|封顶|通航|复工|复产|停产|复课|竣工|开庭|宣判|被(?:盗|撤职|开除|遣返|查封|取消|拘留|逮捕|罢免|通报|停职|约谈|撤销)|遭(?:入侵|袭击|封禁|起诉|拘留|处罚|查封)|引(?:发)?(?:热议|争议|关注)|公开(?:反对|支持|说不)/g;
  const trendCue=/(?:涨|跌|降|增|升|减|攀升|下滑|跌破|涨粉|悬赏|排队|上涨|下跌|突破|降至|高达|达到|增至|减至)\s*[近约超逾达至了上]?\s*(?:\d+(?:\.\d+)?(?:余|多)?|[一二三四五六七八九十百千万亿两半]+)\s*(?:[%％万亿人名元℃成倍家吨项起个辆例场票笔套户座台]|美元|公里|百分点)/g;
  const aspectCue=/(?:大幅|急剧|大量|持续|显著|加速|迅速|集中|集体|突然|再度|激烈|首次|成功|全面)(?:贬值|升值|回落|反弹|释放|增加|减少|缩减|缩水|收缩|扩张|流入|流出|交锋|过关|回归|恢复|突破|撤离|撤出|回国|重返|离开|亮相|成交|签约|告别)|(?:学会|收到|完成|实现|获得|公布|发布|打破|赢得|签下|击中|突破|赢下|拿下|闯入|换上|穿上|带回|收获|失去|找回|领到)了(?=.{2})/g;
  const speechActor=/(?:记者|专家|律师|教练|负责人|发言人|校方|警方|当事人|男[子生]|女[子生]|家长|机构|组织|媒体|公司|商家|卖家|员工|选手|官员|部门|使馆|代表|总统|部长|总理|处|办|局|厅|部|院|会|人|方|员)$/;
  const nominalTail=/^(?:了?的|(?:之|以)?[前后]的|前夕|期间|以来|当天的|之际|式|仪式|须知|体验|流程|方案|准备|指南|规则|教程|条件|手册|原因|现象|攻略|技巧|说明书|注意事项|视频$|现场$|影响分析|信号$|人员名单|说明$)/;
  // 动词作定语或出现在固定名词中时，继续找后面的谓词，例如“开幕式昨晚举行”。
  const descriptors=/^(?:前后对比|政策解答|合同期限|时间表|日期表|时间成谜|工作原理|详细步骤|前瞻|手记|特辑|海报|直播|新闻汇总|消息汇总|注意事项|.{0,5}以来$)/;
  const request=/提议|提倡|呼吁|敦促|催促|请求|要求|申请|倡议|力争|暂缓|盼望|准备|筹备|讨论|酝酿|有机会|有意|尝试|如何|猜测|推测/;
  function predicate(lead) {
    const score=/(?:联赛|季后赛|赛季|决赛|小组赛|淘汰赛|第\s*\d+\s*轮|比分)/.test(lead)
      &&!/(?:明[日天晚早]|今晚|[上下]午|开球|开赛|开场|直播|时间)/.test(lead)&&lead.match(/\b\d{1,2}\s*[:：比]\s*\d{1,2}\b(?=\s*\p{L})/u);
    if(score)return {action:score};
    let nominal=/(?:之|以)?[前后]的|(?:的|及其)(?:具体)?(?:步骤|思考|启示|启发|启迪|后果|意义|感想|概率|教程|方法|原理|可能性|纪录片)$/.test(lead);
    for(const cue of [reportCue,measureCue,changeCue,resultCue,speechCue,eventCue,outcomeCue,trendCue,aspectCue]){
      for(const found of lead.matchAll(cue)){
        const left=lead.slice(0,found.index).trim(),verb=found[0],right=lead.slice(found.index+verb.length).trim();
        const subject=/[\p{L}\p{N}]{2}|《 》/u.test(left);
        const object=/[\p{L}\p{N}]{2}|《 》/u.test(right);
        const aspect=/(?:已[经于]?|刚刚?|正式|成功|紧急|全面|再次|再度|突然|大幅|集中|集体|[一二三四五六七八九十两\d]+[次度])$/.test(left);
        const witnessed=cue===reportCue&&/^(?:听完|读完|看完|收看了|观看了|阅读了).{2,40}$/.test(left)&&/^的.{2}/.test(right);
        const artifact=cue!==reportCue&&/^(?:公告|通知|汇总|简报|解答)$/.test(right);
        const noun=/^(?:提醒|警告|禁止|致敬)$/.test(verb)&&!right&&!aspect&&!speechActor.test(left)||
          verb==='发射'&&/^(?:场|器|基地|装置|系统)/.test(right)||
          verb==='启动'&&/^(?:器|项(?!目)|盘)/.test(right)||verb==='爆炸'&&/^(?:声|威力|物|当量)/.test(right);
        if(/的$/.test(left)||!left&&!object&&cue!==measureCue||artifact||noun||descriptors.test(right)||
            !witnessed&&nominalTail.test(right)||/(?:[前后]的|的(?:具体)?(?:步骤|思考|启示|后果|教程|方法|原理|概率)|才(?:能|可以|合格))/.test(right)){
          nominal=true;continue;
        }
        if(request.test(left)||/^(?:[一两几]+[场份封次种起则段]|此|上述|这场|这次|本次|如此|有关|严厉|强烈)$/.test(left)){
          nominal=true;continue;
        }
        if(cue===speechCue||cue===eventCue){
          if(!subject||!object)continue;
          if(/^(?:比作|比喻为|称为|形容为)$/.test(verb)&&!/[将把].{2,16}$/.test(left))continue;
          if(verb==='称'&&/[合简俗自别昵堪名职官人号全尊统声被相代宣戏]$/.test(left)&&!speechActor.test(left))continue;
          if(/^(?:称|问|说|斥)$/.test(verb)&&!speechActor.test(left)&&!/^(?:[“「：:]|了\d|.{2,20}(?:正在|已经|正与|仅|将于|正式|造成|发生))/.test(right))continue;
          if(/^(?:收到|打击|发现|参加|访问|会见)$/.test(verb)&&!aspect&&!speechActor.test(left))continue;
          if(verb==='点赞'&&!/发文|公开|现场|贺[词信]|回信|讲话|致辞/.test(left))continue;
          if(verb==='完成'&&!/检测|建设|验收|工程|修复|交付|手术|交易|收购|重组|改造|合并|融资|升级|发射|任务|投票/.test(right))continue;
          if(verb==='引发'&&!/纠纷|争议|关注|冲突|火灾|事故|爆炸|中断|拥堵/.test(right))continue;
        }
        if(cue===outcomeCue||cue===trendCue||cue===aspectCue){
          if(!subject||left.length>60)continue;
          if(cue===outcomeCue&&right&&!/^(?:了|[\d一二三四五六七八九十百千万亿])/.test(right)&&!/[被遭]/.test(verb))continue;
        }
        return {action:found};
      }
    }
    return {nominal};
  }
  function classify(text) {
    text=typeof text==='string'?text:'';
    const prediction=predictor.predict(text.slice(0,360));
    const pending=text.match(/(?:尚未|仍未|未经|暂未|未获|未|尚待|有待|仍待|待|还需|仍需|无法)(?:得到|官方|进一步){0,2}(?:证实|核实|确认|澄清|核查|查证|查明)|(?:暂无|尚无|没有)(?:确切消息|定论|官方回应)|真伪不明|来源(?:存疑|成谜)|(?:尚未|暂未|并未|未予|没有)(?:回应|否认|澄清|辟谣|答复|给出答复)|未予置评/);
    const correction=text.match(/辟谣|不属实|系谣言|更正|勘误|纠正|已改正|修订为|修正为|澄清|撤回声明|不实(?!行|现|用)|为假(?!期|日)|系(?:伪造|拼接|杜撰|误传)|假消息|纯属谣言|否认|证伪|并非事实|子虚乌有|与事实不符/);
    const caveat=text.match(/^曝(?!光)|疑(?:为|有|遭|被|已|将)|传言|传闻|猜测|网传|网曝|据传|或将|疑似|爆料|被曝|据称|据说|听说|听闻|网上流传|被指|网友称|有人称|知情人士|消息(?:人士)?称|或已|有可能|^传(?=[:：]|[^统播递承来感染输送说记动奇球回达]{1}.{1,36}(?:已|将|拟|或|有望|可能|正式|宣布|公布|发布))/);
    const response=text.match(/回应|经核查|核实后|调查发现|还原真相/);
    let label=prediction.label,check='';
    if(pending){label='uncertain';check='「'+pending[0]+'」提示仍需核实';}
    else if(correction){label='correction';check='「'+correction[0]+'」提示澄清或修订';}
    else if(caveat&&!(label==='correction'&&response)){
      label='uncertain';check='「'+caveat[0]+'」提示消息尚待核实';
    }else if(label==='preview'&&prediction.score<.5&&/合计|累计|同比|环比|截至|核算|已完成/.test(text)){
      label='other';check='统计数值不足以判断预告';
    }else if(label==='update'&&prediction.score<.5){label='other';check='分类线索不足';}
    if(label==='uncertain'||label==='correction'){
      // 只有模型单独触发且原文明确给出处置结果时，才复核；显式待核与辟谣始终优先。
      if(pending||correction||caveat||!/答记者问|被(?:罚款|取消资格|取消投标资格|判处|拘留|开除|逮捕)/.test(text)||
        /仍待|尚未|待查|待核|未证实|澄清|谣言|虚假|有误|存疑|真伪|待确认|说法|不准确|未明|假冒|尚无|未有|并无/.test(text))return {prediction,label,check};
      label='other';check='缺少明确的核实或修订措辞';
    }

    // Only strong evidence in the lead can add an update. A denial or
    // unverified claim anywhere in the report has already taken priority.
    const [opening,end]=text.slice(0,360).replace(/^(?:快讯|突发|最新|独家)[！!，,：:\s]+/,'')
      .replace(/《[^》\n]{1,80}》/g,'《 》')
      .split(/([，,。；;！!？?\n]|\s+(?=[^，,。；;！!？?\n\d\s]{0,8}(?:如何|为何|为什么|怎么|你看|你会)))/,2);
    // “因未…被处置”的否定限定原因。“签署… 另有…未…”的否定限定后句。
    const lead=opening.trim()
      .replace(/因(?:为)?(?:没有|没|未能|未|不)(?=[^因被未没不无]{2,22}被(?:取消|撤销|判处|罚|抓获|拘留|查处|查封))/,' ')
      .replace(/(?<=[\p{L}])\s+(?=[\p{L}]{2,12}(?:并未|未在|不在|仍未|尚未)).*$/u,'');
    const {action,nominal:fragment}=predicate(lead);
    const reported=action&&/^(?:放话|问|公开说不)$/.test(action[0]);
    const subject=reported?lead.slice(0,action.index):lead;
    const question=/[？?]/.test(end)||/为什么|为何|如何|怎么|怎样|多少|哪些|什么|何时|几时|哪天|多久|哪里|何处|是否|能否|会不会|能不能|为啥|哪种|哪一个|^谁|吗$|呢$/.test(subject);
    const review=/^关于|^当.{2,20}时|^从.{2,20}看|读懂|带你|盘点|回顾|回看|回忆|回放|解读|介绍|教程|指南|攻略|集锦|幕后|花絮|图集|精彩|科普|知识|常见问题|观后感|全记录|使用说明|使用方法|[前后]的第一[天周月年]|周年|之路|每(?:一?次|年|日|天|周|月)|(?:十|[一二三四五六七八九两\d]+)年前的今天|假如|如果|假设|若|一旦|万一|建议|希望|期待|呼吁|应该|考虑|打算|谨防|请勿|不要|的(?:影响|意义|原因|过程|准备|故事)|背后|以后才|(?:时间表?|日期表?|流程|方式|原因|费用|条件|地点)(?:$|和|分析)/.test(lead);
    const negative=subject.match(/未(?!来|成年)|没(?!收|落)|并无|并非|无法|不(?!仅|断|少|同|久|慎|幸)/);
    const modal=(action&&/(?:^|[^质怀嫌置])疑$/.test(lead.slice(0,action.index))?['疑']:null)||lead.match(/可能|或(?!者)|^传(?=[^统播递承来感染输送说记动奇球回达授世家神导教])/);
    const forecast=lead.replace(/[模虚]拟/g,'  ').replace(/将(?=.{2,14}(?:比作|比喻为|形容为|称为))/g,' ').match(/预计|预告|即将|马上|将于|将会|将要|定于|定档|拟(?=.{2})|计划(?=.{2})|有望|今[晚夜]|月[底末]|本周[一二三四五六日天末]|明[早晚天日起年月]|后天|下(?:周|月|季度|半年)|将(?=.{2})|倒计时/);
    if(label==='preview'&&!forecast&&!prediction.reasons.some(piece=>text.replace(/《[^》\n]{1,80}》/g,'').includes(piece))){
      label='other';check='预告线索仅出现在作品名中';
    }
    const nominal=!action&&(fragment||/《 》|发布会/.test(lead));
    if(modal&&(action||label==='update')){
      label='uncertain';check='「'+modal[0]+'」提示消息尚待核实';
    }else if(question||review||negative||nominal){
      if(label==='update'){
        label='other';
        check=negative?'「'+negative[0]+'」提示否定表述':'标题语境不足以判断进展';
      }
    }else if(forecast&&(action||label==='update'||/举行|举办|上演|直播|开赛|起跑|推出|增设|开售|开放|启用/.test(lead))){
      label='preview';check='「'+forecast[0]+'」提示后续安排';
    }else if(action&&(label==='other'||label==='preview'&&prediction.score<.5&&!/(?:周|星期)[一二三四五六日天]|预告|下轮|明[天晚日早]|本周末|计划于|拟于/.test(text))){
      label='update';check='「'+action[0]+'」提示动作或变化';
    }
    const result={prediction,label,check};
    if(!events||label!=='other'||negative||question||review||modal||forecast||nominal)return result;
    return events.refine(text,result);
  }
  function validateQuery(value) {
    const query=clean(value,64);
    if(!query.split(/[，,、|]/).some(w=>fold(w).length>=2))throw Error('请输入至少两个字的追踪词');
    return query;
  }
  function matchingTerm(value,text,min=1) {
    if(!value)return '';
    for(const term of value.split(/[，,、|]/)){
      const key=fold(term);
      if(key.length>=min&&text.includes(key))return term.trim();
    }
    return '';
  }
  function matchedKeyword(t,s) {
    const text=fold(content(s));
    return matchingTerm(t.exclude,text)?'':matchingTerm(t.query,text,2);
  }
  // Reader-selected cues change the order of unread rows, never the reading cursor.
  const focusHit=(t,row)=>matchingTerm(t.focus,fold(content(row)),2);
  const excluded=(t,row)=>!!matchingTerm(t.exclude,fold(content(row)))||!!t.ignored?.includes(fingerprint(row));
  function validateFocus(value) {
    const text=clean(value,64);
    if(!text)return '';
    if(text.split(/[，,、|]/).some(word=>fold(word).length<2))throw Error('每个优先词至少两个字');
    return text;
  }
  // Offer literal text spans only. A reader can replace any suggestion before saving.
  function clues(seed){
    const title=clean(seed?.title,500),body=clean(seed?.detail,1200);
    if(!title)return [];
    const offered=new Map();
    const exclude=/^(?:小时|分钟|每天|明年|去年|今日|我国|明天|下午|当天|时间|今天|首次|预计|今年|已经|宣布|显示|发布|情况|来源|有关|完成|目前|可能|进行|之后|通过|以及|仍然|正在|最新|其中|正式|本月|摘录|原文|相关|如何|他们|有人|自己|可以|什么|怎么|来自|继续|是否|附近|表示|最近|个月|多个|国内|记者|报道|为什么)$/u;
    function add(span,weight){
      const word=(span||'').trim();
      if(!/^[\p{L}\p{N}·-]{2,12}$/u.test(word)||!/\p{L}/u.test(word)||
         /^\d+(年|月|日|号|次|名|周|点|岁|人|天)$/.test(word)||exclude.test(word))return;
      if(!title.includes(word)&&!body.includes(word))return;
      const score=weight+Number(title.includes(word))*2+Number(body.includes(word))*2+Math.min(4,word.length);
      offered.set(word,Math.max(score,offered.get(word)||0));
    }
    for(const m of (title+'。'+body).matchAll(/[【《「#]([^#】》」]{2,12})[#】》」]/gu))add(m[1],10);
    for(const p of title.split(/[，,:：。、？！]/u)){
      const lead=p.replace(/^[一二三四五六七八九十\d]+(?:名|头|个|位|只|台|家|辆|座)/u,'')
        .split(/暂留|抵达|离开|返回|宣布|开通|更正|回应|调整|完成|开启|发售|重返|将于|正式|启用|计划|已经|首次|公布|(?:已|将)(?=[\p{L}]{2})/u)[0];
      if(lead&&lead!==p&&lead.length<=8)add(lead,6);
      else if(p.length<=6)add(suggest(p),2);
    }
    if(typeof Intl.Segmenter==='function'){
      const segmenter=new Intl.Segmenter('zh',{granularity:'word'});
      for(const {segment,isWordLike} of segmenter.segment(title+'。'+body.slice(0,260))){
        if(isWordLike&&!/^(计划|成功|启用|开通|开放|开始|结束|一头|一名|离开|回到|途中|确认|调查|调整|人员|日前|发布|报道|已经|到达|表示|更正)$/u.test(segment))add(segment,0);
      }
    }
    const choices=[];
    for(const [term] of [...offered].sort((a,b)=>b[1]-a[1])){
      if(!choices.some(x=>x.includes(term)&&x.length-term.length<2))choices.push(term);
      if(choices.length===5)break;
    }
    return choices;
  }
  const links=root.NewsLinks||(typeof require==='function'?require('./signal-links.js'):null);
  const {datedProgress,scopeConflict}=links?links.create({content,readingDetail,publicationDate,articleLink,fold}):
    {datedProgress:()=>'',scopeConflict:()=>false};
  function hasAlternatives(t,earlier,later,hidden=()=>false){
    if(!earlier?.publishedOn||!later?.publishedOn||later.reference)return false;
    return t.stories.some(s=>s.seq!==later.seq&&s.seq!==earlier.seq&&!s.sameAs&&s.publishedOn&&
      !excluded(t,s)&&!hidden(s)&&datedProgress(earlier,s));
  }
  // A shared subject alone does not prove that two different URLs update each other.
  // Require two independent textual cues plus an explicit transition. The result is
  // an invitation to compare the originals and never changes the status of either.
  function textProgress(t,first,later){
    if(!articleLink(first.url)||!articleLink(later.url))return '';
    const change=datedProgress(first,later);
    if(change)return change;
    const keyword=matchedKeyword(t,first),needle=focusHit(t,first);
    if(!keyword||!needle||fold(keyword).includes(fold(needle))||fold(needle).includes(fold(keyword)))return '';
    if(!fold(content(later)).includes(fold(needle))||!matchedKeyword(t,later))return '';
    const a=first.tag||classify(content(first)).label,b=later.tag||classify(content(later)).label;
    if(a!=='correction'&&b==='correction'&&(later.tag||classify(content(later)).check))
      return '同一线索「'+needle+'」有澄清或修订表述';
    if(a==='preview'&&b==='update'&&(later.tag||/已[经于]?|正式|完成|落地|开幕|启用|恢复|结束/.test(content(later))))
      return '同一线索「'+needle+'」有预告后的进展';
    return '';
  }
  // Ignore punctuation and close rewrites, but never drop a numeric or polarity change.
  function repeated(a,b) {
    const x=fold(content(a)),y=fold(content(b));
    if(x===y)return true;
    if(tokens(x)!==tokens(y)||Math.min(x.length,y.length)<10)return false;
    return overlap(x,y)>=.87&&!numbers.compare(content(a),content(b)).length&&
      classify(content(a)).label===classify(content(b)).label;
  }
  // A fuzzy match is a prompt for the reader. It never marks an item read.
  // Compare both characters and neighboring pairs to tolerate a reordered clause.
  function relatedVersion(item,earlier,label){
    const body=fold(item.title);
    if(body.length<10)return null;
    const cues=s=>(s.match(/[-+]?\d+(?:\.\d+)?%?|取消|更正|延期|退票|停运|暂停|恢复|否认|撤销|辟谣|澄清|闭园|封闭|解封|下架|撤回|不再|尚未/g)||[]).sort().join('/');
    const chars=new Set(body),guard=cues(body);
    let best=null,score=0;
    for(const row of earlier.slice(0,6)){
      const old=fold(row.title);
      if(old.length<10||guard!==cues(old))continue;
      const prior=new Set(old);
      const same=[...chars].filter(c=>prior.has(c)).length;
      const adjacent=overlap(body,old);
      const sim=(2*same/(chars.size+prior.size)+adjacent)/2;
      if(adjacent<.25||sim<.48||sim<=score)continue;
      // When one headline describes a plan and the other an outcome, the match
      // is unsafe. A user-corrected label takes precedence over the classifier.
      if(label!==undefined&&label!==(row.tag||classify(content(row)).label))continue;
      score=sim;best=row;
    }
    return best;
  }
  const sameRecord=(pin,r)=>pin.at===r.at&&pin.title===r.title&&pin.url===r.url&&pin.platform===r.platform;
  // Retention follows the reader's saved choices, even when a filter or
  // a date edit temporarily hides a path. Only topic pins have two local ends.
  function replacementIndex(t){
    const keep=new Set([t.stories.find(r=>r.seq<=t.read&&!r.sameAs)]);
    for(const child of t.stories){
      const pin=child.reference;
      if(!pin)continue;
      keep.add(child);
      if(pin.origin==='topic')for(const r of t.stories)if(sameRecord(pin,r))keep.add(r);
    }
    for(let i=t.stories.length-1;i>=0;i--)if(!keep.has(t.stories[i]))return i;
    return -1;
  }
  const atCapacity=t=>t.stories.length>=MAX_STORIES&&replacementIndex(t)<0;
  // Only a reader-confirmed reference between two complete, visible topic
  // records creates a path. A library clipping or a search hit remains local
  // to its owner. Re-resolve both records on every use after edits or removal.
  function lineage(t,selected,hidden=()=>false){
    const live=t.stories.filter(s=>!s.sameAs&&articleLink(s.url)&&!excluded(t,s)&&!hidden(s));
    const chain=[],branches=[];
    if(!live.includes(selected))return {chain,branches};
    const earlier=(p,r)=>p.publishedOn&&r.publishedOn?p.publishedOn<r.publishedOn:p.at<r.at;
    const parents=new Map();
    for(const child of live){
      const pin=child.reference;
      if(pin?.origin!=='topic')continue;
      const parent=live.find(r=>r!==child&&sameRecord(pin,r)&&earlier(r,child));
      if(parent)parents.set(child,parent);
    }
    // Mixed clocks and edited publication dates may invalidate a saved path.
    const seen=new Set([selected]);
    chain.push(selected);
    while(parents.has(chain[0])){
      const prev=parents.get(chain[0]);
      if(seen.has(prev)||!earlier(prev,selected))break;
      seen.add(prev);
      chain.unshift(prev);
    }
    while(chain.length<=live.length){
      const last=chain[chain.length-1];
      const next=live.filter(r=>!seen.has(r)&&parents.get(r)===last&&earlier(selected,r));
      if(next.length>1){branches.push(...next);break;}
      if(!next.length)break;
      chain.push(next[0]);
      seen.add(next[0]);
    }
    return {chain,branches};
  }
  function create(raw={},save=()=>{}) {
    let topics=[];
    const restoredAt=Date.now();
    if(Array.isArray(raw?.topics))for(const t of raw.topics.slice(0,MAX_TOPICS)){
      if(!t||typeof t.id!=='string'||!/^r\d{1,10}$/.test(t.id)||!clean(t.query,64)||!Array.isArray(t.stories))continue;
      const rows=[];
      for(const old of t.stories.slice(0,MAX_STORIES)){
        const item=story(old,restoredAt,true);
        if(!item||!Number.isSafeInteger(old.seq)||old.seq<=0)continue;
        const row={...item,seq:old.seq,late:old.late===true,also:[],sources:[],tag:categories.includes(old.tag)?old.tag:undefined};
        if(Array.isArray(old.sources))for(const ref of old.sources.slice(0,MAX_SOURCES))addSource(row,ref,restoredAt);
        if(Array.isArray(old.also))for(const platform of old.also.slice(0,MAX_SOURCES))addSource(row,{platform},restoredAt);
        if(Number.isSafeInteger(old.sameAs))row.sameAs=old.sameAs;
        if(old.distinct===true)row.distinct=true;
        const reference=referenceOf(row,old.reference,restoredAt,true);
        if(reference)row.reference=reference;
        rows.push(row);
      }
      rows.sort(newestFirst);
      for(const r of rows)if(r.sameAs&&!rows.some(p=>p.seq===r.sameAs&&newestFirst(r,p)<0))delete r.sameAs;
      // Older versions prepended manually added history even when it predated the latest report.
      for(const r of rows)if(rows.some(other=>other.seq<r.seq&&other.at>r.at))r.late=true;
      const seq=Math.max(0,...rows.map(s=>s.seq));
      const ignored=Array.isArray(t.ignored)?t.ignored.filter(k=>typeof k==='string').slice(0,32):[];
      const seen=Array.isArray(t.seen)?t.seen.filter(k=>typeof k==='string').slice(-1600):[];
      topics.push({seen,id:t.id,query:clean(t.query,64),focus:clean(t.focus,64),exclude:clean(t.exclude,64),muted:t.muted===true,stories:rows,seq,
        read:Number.isSafeInteger(t.read)?Math.max(0,Math.min(seq,t.read)):0,ignored});
    }
    let next=Math.max(0,...topics.map(t=>Number(t.id.slice(1))))+1;
    const get=id=>topics.find(t=>t.id===id);
    const findTopic=value=>topics.find(t=>fold(t.query)===fold(clean(value,64)));
    const persist=()=>save({topics});
    function add(t,item,auto=false,now=Date.now(),sources=[]) {
      if(!item)return false;
      const latest=latestVersion(t,item);
      if(auto&&(latest?matchingTerm(t.exclude,fold(content(item))):!matchedKeyword(t,item)))return false;
      if(latest&&latest.at>item.at)return false;
      const stamp=fingerprint(item);
      // A newer revision can restore an earlier value. Do not collapse A → B → A into A → B.
      const revised=latest&&latest.at<item.at&&!repeated(latest.row,item);
      if(t.ignored.includes(stamp)||!revised&&t.seen.includes(stamp))return false;
      const prior=t.stories.find(r=>(!revised||r.at>latest.at)&&repeated(r,item));
      // Reserve space before changing the cursor, history or saved sources.
      // A reprint can still credit its outlet without taking another slot.
      let replace=-1;
      if(!prior&&t.stories.length>=MAX_STORIES){
        replace=replacementIndex(t);
        if(replace<0){
          if(auto)return false;
          throw Error('本主题已满 24 条，请改选主题或在「查看关联」中取消旧关联后重试');
        }
        if(auto&&item.at<t.stories[replace].at)return false;
      }
      const late=!!t.stories.length&&item.at<t.stories[0].at;
      // A digest entry can cite several outlets. Commit them together at one reading position.
      const row=prior||{...item,seq:++t.seq,also:[],sources:[],late};
      let changed=!prior||addSource(row,item,now);
      if(Array.isArray(sources))for(const ref of sources.slice(0,MAX_SOURCES)){
        if(addSource(row,ref,now))changed=true;
      }
      if(prior)return changed;
      if(replace>=0){
        const [evicted]=t.stories.splice(replace,1);
        for(const other of t.stories)if(other.sameAs===evicted.seq)delete other.sameAs;
        t.seen.push(fingerprint(evicted));
        if(t.seen.length>1600)t.seen.shift();
      }
      t.stories.unshift(row);
      if(late)t.stories.sort(newestFirst);
      return true;
    }
    function start(value,seed,now=Date.now()) {
      const query=validateQuery(value);
      const initial=seed&&story(seed,now);
      let t=findTopic(query);
      if(!t){
        if(topics.length>=MAX_TOPICS)throw Error('已追踪 16 项，请先结束一项');
        t={id:'r'+next++,query,focus:'',exclude:'',stories:[],read:0,seq:0,ignored:[],seen:[],muted:false};
        topics.unshift(t);
      }
      if(seed){
        const first=!t.stories.length;
        add(t,initial,false,now,seed.sources);
        if(first)t.read=t.seq;
      }
      persist();
      return t;
    }
    function ingest(rows,now=Date.now()) {
      if(!topics.some(t=>!t.muted))return;
      const batch=rows.filter(r=>r&&['direct','published'].includes(r.status)&&!r.stale)
        .map(r=>story(r,now)).filter(Boolean).sort((a,b)=>a.at-b.at);
      let changed=false;
      for(const t of topics){
        if(t.muted)continue;
        for(const s of batch)changed=add(t,s,true,now)||changed;
      }
      if(changed)persist();
    }
    function action(id,verb,value) {
      const t=get(id);
      if(!t)throw Error('追踪已结束');
      if(verb==='read')t.read=t.seq;
      else if(verb==='mute')t.muted=!t.muted;
      else if(verb==='rename')t.query=validateQuery(value);
      else if(verb==='focus')t.focus=validateFocus(value);
      else if(verb==='exclude')t.exclude=clean(value,64);
      else if(verb==='sourceLink'){
        const item=t.stories.find(s=>s.seq===value?.seq);
        if(item?.platform!=='manual'||item.url!==value.previous)return false;
        const url=safeUrl(value.url);
        if(!articleLink(url))throw Error('请粘贴以 https:// 开头的报道原文链接');
        if(url===item.url)return true;
        if(t.stories.some(r=>r.reference?.origin==='topic'&&r.reference.url===item.url&&
          r.reference.title===item.title&&r.reference.at===item.at))
          throw Error('有后续沿用这份出处，请先解除相应关联');
        item.url=url;
      }
      else if(verb==='publication'){
        const owner=t.stories.find(s=>s.seq===value?.seq);
        const row=value?.source===undefined?owner:owner?.sources[value.source];
        if(row?.platform!=='manual')return false;
        const day=checkedDate(value.publishedOn);
        if(day)row.publishedOn=day;
        else delete row.publishedOn;
      }
      else if(verb==='reference'){
        const owner=t.stories.find(s=>s.seq===value?.seq);
        if(!owner)return false;
        if(value.row===null){
          if(!owner.reference)return false;
          delete owner.reference;
        }else{
          const ref=referenceOf(owner,value.row,Date.now());
          if(!ref||excluded(t,ref)||owner.reference)return false;
          owner.reference=ref;
        }
      }
      else if(verb==='tag'){
        const s=t.stories.find(r=>r.seq===value.seq);
        if(s)s.tag=categories.includes(value.tag)?value.tag:undefined;
      }
      else if(verb==='review'){
        const row=t.stories.find(r=>r.seq===value.seq);
        if(!row)return false;
        if(value.sameAs){
          const prior=t.stories.find(r=>r.seq===value.sameAs);
          if(!prior||newestFirst(row,prior)>=0)return false;
          row.sameAs=prior.seq;
        }else delete row.sameAs;
        row.distinct=value.distinct===true;
      }
      else if(verb==='end')topics=topics.filter(x=>x!==t);
      else if(verb==='ignore'){
        const s=t.stories.find(r=>r.seq===value);
        if(!s)return;
        t.ignored=[fingerprint(s),...t.ignored].slice(0,32);
        t.stories=t.stories.filter(r=>r!==s);
        for(const row of t.stories){
          if(row.sameAs===s.seq)delete row.sameAs;
          if(row.reference?.url===s.url&&row.reference.title===s.title)delete row.reference;
        }
      }else if(verb==='attach'){
        const now=Date.now(),s=story(value,now);
        if(!s)throw Error('请保留报道正文');
        if(!add(t,s,false,now,value.sources))return false;
      }else throw Error('未知操作');
      persist();
      return true;
    }
    // Confirmed dates can run backwards through the inbox. Keep uncertain pairs
    // in observation order and distinguish them from an actual later publication.
    function comparisons(t,selected,later){
      const dated=[],observed=[];
      for(const row of t.stories){
        if(row===selected||row.sameAs)continue;
        if(datedPair(selected,row)){
          if((row.publishedOn>selected.publishedOn)===later)dated.push(row);
        }else if(later?row.at>selected.at:newestFirst(selected,row)<0)observed.push(row);
      }
      dated.sort((a,b)=>b.publishedOn.localeCompare(a.publishedOn));
      return {dated,observed};
    }
    // 自选只列出本主题可核对的原文，不参与自动匹配和关联。
    function manualOptions(t,selected,hidden=()=>false){
      const visible=r=>!r.sameAs&&articleLink(r.url)&&!excluded(t,r)&&!hidden(r);
      if(!t||get(t.id)!==t||!t.stories.includes(selected)||!visible(selected))return [];
      const {dated,observed}=comparisons(t,selected,true);
      const original=fold(content(selected));
      return [...dated,...observed].filter(row=>row.seq!==selected.seq&&visible(row)&&
        !(row.publishedOn&&row.publishedOn===selected.publishedOn)&&fold(content(row))!==original);
    }
    function inspect(t,s) {
      const earlier=t.stories.filter(r=>!r.sameAs&&newestFirst(s,r)<0);
      const {dated,observed}=comparisons(t,s,false);
      const candidates=[...new Set([dated.find(r=>r.seq<=t.read),...dated.slice(0,5),
        observed.find(r=>r.seq<=t.read),...observed.slice(0,5)].filter(Boolean))];
      let baseline=candidates[0],facts=[];
      for(const prior of candidates){
        const evidence=numbers.compare(content(prior),content(s));
        if(evidence.length){baseline=prior;facts=evidence;break;}
      }
      const {prediction,label,check}=classify(content(s));
      const related=s.sameAs?t.stories.find(row=>row.seq===s.sameAs):
        s.distinct||facts.length||!isUnread(t,s)?null:relatedVersion(s,earlier,s.tag||label);
      return {prediction,label:s.tag||label,baseline,facts,check,related};
    }
    // Compare the selected source directly, independent of the reading cursor.
    // A later observation is a reason to review, never a verdict about truth.
    function followOptions(t,selected,hidden=()=>false){
      const refs=row=>[row,...row.sources].filter(r=>articleLink(r.url));
      const old=refs(selected);
      const {chain,branches}=lineage(t,selected,hidden);
      const index=chain.indexOf(selected);
      if(index>=0&&index<chain.length-1){
        const row=chain[chain.length-1];
        const status=row.tag||classify(content(row)).label;
        return [{row,facts:numbers.compare(content(selected),content(row)),status,linked:true,
          reason:uncertainOrder(selected,row)?'关联报道 · 发布先后待核实':'已关联的后续报道'}];
      }
      if(branches.length)return branches.map(row=>({row,facts:numbers.compare(content(selected),content(row)),
        status:row.tag||classify(content(row)).label,linked:true,reason:'已关联的后续报道'}));
      const {dated,observed}=comparisons(t,selected,true);
      const choices=[];
      for(const row of [...dated,...observed]){
        const shared=refs(row).some(r=>old.some(p=>p.platform===r.platform&&p.url===r.url));
        const facts=numbers.compare(content(selected),content(row));
        const transition=shared||facts.length?'':textProgress(t,selected,row);
        if(!shared&&!facts.length&&!transition)continue;
        if(excluded(t,row)||hidden(row)||!shared&&scopeConflict(selected,row))continue;
        const status=row.tag||classify(content(row)).label;
        const reason=uncertainOrder(selected,row)?
          (row.publishedOn&&selected.publishedOn?'原文同日发布，先后待核实':'按收录顺序对照，原文发布先后待核实'):
          status==='uncertain'?'后续说法待核实':
          facts.some(f=>f.type==='scope')?'统计口径有差异':
          transition|| (status==='correction'?'后续报道含修订或澄清':
          shared?'同一链接出现新版本':'同一指标有后续记录');
        const hit={row,facts,status,reason};
        if(shared)return [hit];
        choices.push(hit);
      }
      // Successive values of an otherwise identical indicator have one
      // newest observation. Distinct descriptions require a reader choice.
      if(choices.length>1){
        const template=r=>content(r).replace(/\d+(?:\.\d+)?(?![\d.年月日时届期])/gu,'#');
        const form=template(selected);
        if(form.includes('#')&&choices.every(hit=>hit.row.platform===selected.platform&&
          hit.facts.length&&hit.facts.every(f=>f.type==='changed')&&template(hit.row)===form))
          return choices.slice(0,1);
      }
      return choices;
    }
    function followUp(t,selected,hidden){
      const options=followOptions(t,selected,hidden);
      return options.length===1?options[0]:undefined;
    }
    // An older timestamp can still represent a new correction to a known source.
    // Require a prior version of that article, not just a keyword or a search page.
    function lateCorrection(t,s) {
      if(!s.late||!articleLink(s.url)||s.sameAs)return false;
      const prior=t.stories.some(row=>row.seq<s.seq&&[row,...row.sources].some(ref=>
        ref.platform===s.platform&&ref.url===s.url&&ref.at>0&&ref.at<s.at));
      if(!prior)return false;
      if(s.tag)return s.tag==='correction';
      const {label,check}=classify(content(s));
      return label==='correction'&&!!check;
    }
    const isUnread=(t,s)=>s.seq>t.read&&!s.sameAs&&(!s.late||lateCorrection(t,s));
    function pending(t){
      const items=t.stories.filter(s=>isUnread(t,s));
      if(!t.focus)return items;
      const first=[],rest=[];
      for(const item of items)(focusHit(t,item)?first:rest).push(item);
      return first.concat(rest);
    }
    return {start,get,findTopic,ingest,action,inspect,followUp,followOptions,manualOptions,isUnread,pending,lateCorrection,list:()=>topics.slice(),unread:t=>t.stories.filter(s=>isUnread(t,s)).length};
  }
  const api={create,content,readingDetail,pasted,safeUrl,articleLink,isSearch,isTopic,repeated,relatedVersion,suggest,clues,classify,matchedKeyword,focusHit,validateFocus,excluded,
    publicationDate,publicationHint,checkedDate,uncertainOrder,datedProgress,scopeConflict,lineage,atCapacity,hasAlternatives};
  root.NewsRadarTracker=api;
  if(typeof module==='object'&&module.exports)module.exports=api;
})(globalThis);
