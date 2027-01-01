// NewsRadar · Copyright © 2026 Batch-Li
// Local article pairing. The model only sees titles and excerpts, not URLs,
// platforms, readers' topics, publication dates or prior confirmation labels.
(function(root){
  'use strict';
  // Coefficients follow the order returned by features() below.
  const weights = [-2.99024393,1.4080139,0.76385204,1.38112572,2.9217372,0.28209441,-4.30998083,0.15122324,-0.03339874,0.86662573,1.32309246,-0.41390252,-0.13506984,-0.4427226];

  const text = s => String(s || '').slice(0,280).normalize('NFKC').replace(/\s+/g, ' ').trim();
  // Calendar/clock expressions and quantities are boundaries, never positive evidence.
  const boundary = /[^\p{L}\d+]+|(?:\d{4}年(?:度)?|[一二三四五六七八九十\d]+(?:个月|月底|月|日|时|点|分|周|天|晚|小时|分钟|名|万人|人次|亿元|公里)|(?:今|明|昨|本|上|下|去)(?:年|月|周|日|天|晚|午|晨)|周[一二三四五六日末]|上午|中午|下午|凌晨|当日|当天|上半年|下半年|年底|今晚)|(?<=高铁|铁路|公路|地铁|号线|高速|者|第[一二三四五六七八九十百零〇\d]+届)|(?=[A-Za-z])(?<=[\p{Script=Han}])|(?<=[a-zA-Z])(?=[\p{Script=Han}])|(?:正式|临时|首次|分批|首批|全面|提前|继续|逐渐|分别|本次|本届|全国|最终|重新|之前|之后|部分|刚刚|预计|计划|预定|原定|定于|定在|定档|安排|拟于|将于|将从|日前|宣布|公布|披露|启动|进入|通过|支持|提供|准备|实施|执行|实行|开始|完成|结束|投入|举行|举办|获批|邀约|邀请|迎来|迎接|参加|参与|设立|开设|开放|开幕|开通|启用|开工|施工|维修|改造|关闭|停运|停航|闭馆|闭园|暂停|停止|取消|恢复|重启|推迟|延期|调整|延长|改为|改到|改在|推送|推出|发售|上市|上线|开卖|开售|预购|预售|发布|新增|召回|展示|亮相|设在|超过|突破|超越|获得|赢得|夺得|拿下|闯进|挺进|晋级|入围|提名|落幕|闭幕|收官|揭晓|开赛|开考|起跑|报名|查询|成功|设|参观|出席|总决赛|负责|赴|共同|带着|接受|陈述|拿下|首胜|直落|来自|连续|最后|持续|历时|结果|期间|因|为|将|已|拟|的|与|及(?!展|文)|和|在|从|到|于|向|获|可|对|等|还|了|后|以|至|有|须)/u;
  const generic = /^(?:[零〇一二三四五六七八九十百千万两\d多余约近第]+[届期场名种个次]?|时间|服务|系统|项目|工作|集团|学校|当地|考生|公司|用户|人员|企业|市民|游客|顾客|观众|团队|选手|比赛|名额|消息|平台|活动|作品|相关|期间|假期|现场|首日|使用|首次|美元|万元|人次|中国|国际|世界|春季|秋季|夏季|冬季|门店|检修|预约|工程|主办方|学生|车辆|决赛|地区|学校|作品|现场|乘客|获奖|演员|检修|更换|设备|业务|平台|双方|演员|本轮|地点|公告|参赛|组织|组委会|全国|更多|产品|发布会|人员|合同|运营|新闻|表示|其中|赛季|评论|手机|出现|至少|系列|计划)$/u;
  const setting = /(?:公司|集团|大学|学院|学校|银行|医院|书店|博物馆|图书馆|广场|中心|球队|乐团|航空|食品|汽车|电子|医疗|航运|船厂|园区|水务|供电|地铁|站前|公园|码头|分馆|社区|广场|绿地|车站|市场|酒店|总店|商业街|商场|街道|夜市|部门|委员会)$/;
  const changes = [
    [/定档|公映计划|即将上映|首映礼|预售/,/上映|公映|首映|票房|观影人次|场次|延期|撤档/],
    [/预订|预售|首发|下线|研发|开发|计划|拟于|将于|定于/,/首销|开售|发布|销量|交付|实测|上线|上架/],
    [/造访|入围|迎战|逼近|争夺|角逐|拿到.{0,6}资格|夺得.{0,8}席位|挺进|杀入|闯入|包揽|淘汰|晋级|赛程|四强|八强|主竞赛/,/夺冠|捧起|拿下|战胜|摘得|夺得|击败|获.{0,8}奖|金牌|亚军|季军|冠军|冲金|出局|八强|决赛/],
    [/开放|开园|开幕|开馆|迎客|闭园|展期|开业|运营|预约|签约|摇号|投产/,/客流|接待|迎客|到访|签约|接收|走进|产量|成交|开园|开馆|闭园/],
    [/原定|定于|安排|计划|预计|将于|拟于|预告|延[期后]|推迟|举行|排在|开幕|展期|只展/, /取消|改[至为期到在]|延[期长]|推迟|定[档在]|提前|延后|并入/],
    [/暂停|停[止运航诊驶]|封闭|维修|闭[门馆园市]|停业|停办|停工/, /重[启开]|重新|恢复|复[航工课诊]|解封|开放|通车/],
    [/启动|实施|发布|签署|宣布|拟以|上线|开通|推出|开售|上市/, /终止|撤销|解除|结束|停运|关闭|撤回|下架|取消|降价/],
    [/拟于|将于|预计|定于|计划|将从|预购|预售|即将|原定|筹备|公布|报名|试用|推迟|开工|试运行/, /正式|完成|成功|落[地幕]|开[考卖售通]|上市|投[产运用]|上线|发射|启用|报到|参加|迎来|启动|结果|可查|超过|通车|投入|开讲|开幕/],
    [/公布|申请|预览|报名|试行|草案|安排/, /新增|扩大|安排|开放|通过|施行|批准|发布|公布|实施/],
    [/入围|提名|候选/, /获[^。；，,]{1,12}奖|中选|当选/],
    [/开[幕赛跑]|比赛|晋级|(?:闯进|挺进|晋级)[^，,。]{0,15}决赛|决赛|入围|出线|提名|角逐|开踢|展览|开放|亮相/, /决赛|四强|夺[金冠]|摘金|颁[发出]|金奖|获奖|赢得|胜出|负于|止步|收官|闭幕|揭晓|落幕/],
    [/推出|发行|首发|发售|展出|上映|上市|上线|开售|销量|票房/, /销售|销量|票房|价格|降至|突破|超过|超越|累计/]
  ].map(([before,after])=>[before,new RegExp(after.source,'g')]);
  function progression(a, b) {
    for (const [before, after] of changes) {
      const left = a.match(before);
      if (!left) continue;
      for(const [word] of b.matchAll(after))if(left[0]!==word)return left[0]+' → '+word;
    }
    return '';
  }
  // Explicit identity mismatch in the headlines overrides lexical resemblance.
  function identities(s) {
    const m = new Map();
    function set(k, v) { if (!m.has(k)) m.set(k, v); else m.set(k, null); }
    for (const x of s.matchAll(/第?([\d一二三四五六七八九十百零〇两]+)(号线|路公交|代|届|期|季|号机|号楼|号车|号船)/g))
      set(x[2], x[1].replace(/^[一二三四五六七八九]$/, n => String('〇一二三四五六七八九'.indexOf(n))));
    for (const x of s.matchAll(/第([一二三四五六七八九十\d]+)(?=([^，。\s]{2}))/g))
      if (!/^[届期代轮季名场]/.test(x[2])) set(x[2], x[1]);
    for (const x of s.matchAll(/([a-z]+)\s*(\d+(?:\.\d+)?)/ig)) set(x[1].toLowerCase(), x[2]);
    const edition = s.match(/(20\d\d)年度?(?=[^\d，。]{2,15}(?:赛|节|大会|运动会|展览|奖|考试))/);
    if (edition) set('年度',edition[1]);
    return m;
  }
  function conflicts(a,b) {
    const out = [], right = identities(b);
    if(scopeConflict({title:a},{title:b}))out.push('日期范围、对象或场次不同');
    for (const [key,x] of identities(a)) if (x && right.get(key) && x !== right.get(key))
      out.push(key + '不同（' + x + ' / ' + right.get(key) + '）');
    const titleNames = s => [...s.matchAll(/《([^》]+)》|“([^”]+)”号/g)].map(x=>x[1] || x[2]);
    const aa = titleNames(a), bb = titleNames(b);
    if (aa.length && bb.length && !aa.some(x=>bb.includes(x))) out.push(aa[0] + ' / ' + bb[0]);
    for (const type of [/(小学|中学|大学|高中|初中|本科|研究生|少年|青年|成人|儿童|青年|男子|女子|专业|业余)[^，。]{0,3}组/, /([\p{Script=Han}]{2})(?:菜市场|分馆|大桥|码头|社区食堂|水厂|派出所|分店|支行)/u]) {
      const x=a.match(type), y=b.match(type);
      if (x && y && x[1]!==y[1] && x[0].slice(2)===y[0].slice(2)) out.push(x[0] + ' / ' + y[0]);
    }
    const exc = b.match(/不受影响|照常(?:开|营业)|不停航|正常开放/);
    if (exc && /[，,。；;]/.test(b)) out.push('另述例外（' + exc[0] + '）');
    return out;
  }
  // Join only shared lexical spans. Match whole words in Latin text.
  function phrases(t,d) {
    return [t,d].flatMap((s,field)=>s.split(boundary).filter(x=>x.length>=2)
      .map(raw=>({raw, word:raw.toLowerCase(), lead:field})));
  }
  function parallels(a,b) {
    const idx = new Map(), seen = new Map();
    for (const y of b) for (let j=0;j+1<y.word.length;j++) {
      const h=y.word.slice(j,j+2);
      if (!idx.has(h)) idx.set(h,[]);
      if(idx.get(h).length<16)idx.get(h).push([y,j]);
    }
    for (const x of a) for (let i=0;i+1<x.word.length;i++) {
      const found = idx.get(x.word.slice(i,i+2));
      if (!found) continue;
      for (const [y,j] of found) {
        if (i && j && x.word[i-1]===y.word[j-1]) continue;
        let n=2;
        while (i+n<x.word.length && x.word[i+n]===y.word[j+n]) n++;
        const term=x.word.slice(i,i+n), whole=(n===x.word.length)+(n===y.word.length);
        if (generic.test(term) || (whole<2 && /[a-z]/.test(term))) continue;
        const level=x.lead+y.lead;
        const score=[1,.85,.45][level] * [.45,.8,1][whole] * (setting.test(term) ? .4 : 1);
        const last=seen.get(term);
        if (!last || last.score < score) seen.set(term,{term,score,level,whole,fromLead:x.lead,raw:x.raw.slice(i,i+n)});
      }
    }
    const ranked=[];
    for (const item of [...seen.values()].sort((x,y)=>y.score-x.score)) {
      if (!ranked.some(e=>e.term.includes(item.term)||item.term.includes(e.term))) ranked.push(item);
    }
    return ranked;
  }
  function features(early,late) {
    const a=text(early.title), b=text(late.title), c=text(early.detail), d=text(late.detail);
    const terms=parallels(phrases(a,c),phrases(b,d));
    const primary=terms[0], second=terms[1]?.score||0;
    const venueAction=/闭[园馆市]|封闭|停业|停运/.test(a) && /恢复|开放|重开|复业/.test(b);
    const sameVenue = venueAction && terms.some(t=>t.whole===2 && t.level<2 && setting.test(t.term));
    const first=sameVenue?1:(primary?.score||0);
    const embedded=terms.filter(t=>t.level<2 && !setting.test(t.term));
    const rebuttal=/否认|澄清|传闻/.test(b);
    const directions=new Set(embedded.filter(t=>t.level===1 && t.whole>0).map(t=>t.fromLead));
    const cross=rebuttal?0:directions.size;
    const across=embedded.filter(t=>a.toLowerCase().includes(t.term) && b.toLowerCase().includes(t.term));
    const echoes=embedded.filter(t=>c.toLowerCase().includes(t.term) && d.toLowerCase().includes(t.term));
    const confirm=across.length && !rebuttal && echoes.some(x=>across.some(y=>x!==y));
    const sequence=progression(a,b), stage=sequence||progression(a+'。'+c,b+'。'+d);
    const quote=[...a.matchAll(/《[^》]+》|“[^”]+”/g)].map(x=>x[0]).find(x=>b.includes(x));
    const conflict=conflicts(a,b);
    const evidence=terms.slice(0,3).map(t=>t.raw);
    if (quote) evidence.unshift(quote);
    if (stage) evidence.push(stage);
    const solid = terms.some(t=>t.level<2 && (t.whole>0||t.term.length>=5) &&
      (!setting.test(t.term)||(t.whole===2 && venueAction)));
    const action=sequence?1:stage ? .7 : 0;
    // Distinguish a title whose main subject recurs from one that only
    // reuses a place or company name in the second half of a lead.
    const headTerms=terms.filter(t=>t.level===0);
    const reliable=headTerms.filter(t=>!setting.test(t.term));
    const coverage=Math.min(1,reliable.reduce((n,t)=>n+t.term.length,0)/Math.max(1,Math.min(a.length,b.length)));
    const sharedName=reliable.some(t=>t.term.length>=4&&t.whole>0);
    const directionsAgree=!!sequence&&reliable.length>0;
    const repeatedSubject=terms.some(t=>t.term.length>=3&&t.level<=1&&
      a.toLowerCase().includes(t.term)&&b.toLowerCase().includes(t.term)&&
      (c.toLowerCase().includes(t.term)||d.toLowerCase().includes(t.term)));
    const values=[1,first,second,+cross,action*(solid?1:.25),+!!quote,+!!conflict.length,+!!confirm,
      coverage,+sharedName,+directionsAgree,+repeatedSubject,
      +reliable.some(t=>t.term.length>=5),Math.min(2,reliable.filter(t=>t.term.length>=3).length)];
    return {values,evidence,conflicts:conflict,stage};
  }

  function score(early,late,w=weights) {
    const {values,evidence,conflicts,stage}=features(early,late);
    const logit=values.reduce((s,v,i)=>s+v*w[i],0);
    const score=conflicts.length?0:1/(1+Math.exp(-logit));
    return {match:score>=.5,score,evidence,conflicts,stage};
  }

  // A common venue, recurrent event or brand can mask an unrelated subject.
  // Only disjoint positive identifiers can veto a pair. Missing information
  // never counts as a match or a veto.
  const scopes=[
    /民办|公办/gu,
    /量产(?:车|版)|原型(?:车|机)|工程(?:机|版)/gu,
    /奥运会|世界杯|亚洲杯|世预赛|国际邀请赛|世乒赛|公开赛|亚运会|锦标赛|世锦赛|年终总决赛|联赛|冠军赛|[\u3400-\u9fff]{2}杯/gu,
    /主竞赛|新人单元|纪录片单元|短片单元/gu,
    /电影|舞剧|舞蹈诗剧|音乐剧|电视剧|舞台剧|话剧/gu,
    /(?:19|20)\d{2}(?=年|届|赛季|年度)/gu,
    /第[一二三四五六七八九十百零〇\d]+[届期轮季批代]/gu,
    /[a-z]?\d+(?:号线|路(?=公交|车)|号机组|号航站楼)/gu,
    /(?:上|下)半年|春季|秋季|夏季|冬季|寒[假期]|暑[假期]|五一|清明|国庆|元旦|中秋|春节/gu,
    /(?:男|女)(?:团|双|单|队|组|子)/gu,
    /[a-z]{2,}[- ]?\d{1,4}(?:promax|pro|plus|max|ultra|mini)?/gu,
    /[\u3400-\u9fff]{2,8}大学(?=(?:校|第|学生|运动|春季|秋季))/gu,
    /博士|硕士|本科|专科|中专/gu,
    /小学(?!生)|中学(?!生)|幼儿园|初中|高中/gu,
    /泊位|仓库|码头|候车廊|观景台|停车场|换乘厅|候机楼|停车楼/gu,
    /游泳馆|羽毛球馆|篮球馆|乒乓球馆|自习室|阅览室|实验室|报告厅/gu,
    /电影(?:放映)?会|音乐会|展销会|招聘会|交换会|运动会|交易会|发布会/gu,
    /[东西南北]区|[东西南北]校区|[东西南北]广场|[东西南北]站台/gu,
    /[一二三四五六七八九十百零\d]+代(?!表|替|价)/gu
  ];
  const cleanScope=s=>String(s||'').slice(0,500).normalize('NFKC').toLowerCase().replace(/[“”"'《》「」·\s]/gu,'')
    .replace(/([寒暑])期/gu,'$1假');
  // Preserve comparisons of alternative spellings of a numbered edition.
  const numberScope=s=>s.replace(/第([一二三四五六七八九十]{1,3})(?=[届轮期季批代])/gu,(_,ord)=>{
    const digit=x=>'零一二三四五六七八九'.indexOf(x);
    if(!ord.includes('十'))return '第'+[...ord].map(digit).join('');
    const [p,q]=ord.split('十');
    return '第'+(10*(p?digit(p):1)+(q?digit(q):0));
  });
  const separate=(x,y)=>x&&y&&!x.some(term=>y.includes(term));
  function scopeConflict(first,second){
    const a=numberScope(cleanScope(first?.title)),b=numberScope(cleanScope(second?.title));
    if(!a||!b)return false;
    for(const re of scopes)if(separate(a.match(re),b.match(re)))return true;
    // A passing reference in a second clause is not the subject of the report.
    const head=s=>s.split(/[,。:!;?]/u)[0];
    const x=head(a),y=head(b);
    for(const re of [/[一二三四五六七八九十\d]号(?:泊位|仓库|站台|机组|窗口|线|楼)/gu,
      /[\u3400-\u9fff]{3}(?=(?:亚运|奥运|赛事|竞赛|国际|国内)?版本)/gu,
      /高架桥|隧道|立交桥|跨江大桥/gu,/[\u3400-\u9fff]{2}社区/gu,
      /(?:至|到)[\u3400-\u9fff]{2,5}?(?:码头|车站|机场|站|港)/gu,
      /第[一二三四五六七八九十\d]+(?:中心|人民)?(?:医院|小学|中学|学院)/gu]){
      if(separate(x.match(re),y.match(re)))return true;
    }
    return false;
  }

  function create({content,readingDetail,publicationDate,articleLink,fold}){
    function datedProgress(early,late){
      if(!early?.publishedOn||!late?.publishedOn||early.publishedOn>=late.publishedOn||
        !publicationDate(early.publishedOn)||!publicationDate(late.publishedOn)||
        !early.title||!late.title||fold(early.title)===fold(late.title)||
        !articleLink(early.url)||!articleLink(late.url)||scopeConflict(early,late))return '';
      if(/^(?:如何|为什么|假如|如果|听说|盘点|回顾|评论|复盘)|谣传|传言|消息待核实|[？?]|并未|不曾/u.test(late.title))return '';
      const project=r=>({title:r.title,detail:readingDetail(r)});
      const pair=score(project(early),project(late));
      if(!pair.match||!pair.evidence.length)return '';
      // Show words found in the two originals. A score is never a verdict.
      if(pair.stage)return '原文线索 · '+pair.stage;
      const cue=pair.evidence.find(w=>w.length>1&&w.length<=16&&
        content(early).includes(w)&&content(late).includes(w));
      return cue?'两文均提到「'+cue+'」':'关联线索 · 对照原文';
    }
    return {datedProgress,scopeConflict};
  }
  if(typeof module==='object'&&module.exports)module.exports={create,scopeConflict,score,features,weights};
  else root.NewsLinks=Object.freeze({create});
})(globalThis);
