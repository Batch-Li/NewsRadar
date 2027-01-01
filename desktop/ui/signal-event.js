// NewsRadar · Copyright © 2026 Batch-Li
// 只补充普通话题。模型使用离线训练的特征权重。
(function(root) {
  'use strict';
  const weights = {"action":0.312,"aspect":0.934,"bias":-1.8083,"calendar":-0.4384,"caution":-2.9128,"compound":0.6217,"denied":0.0307,"detail":1.3993,"direct":1.1143,"disposal":0.135,"finite":1.1236,"measure":1.1247,"modifier":-1.2053,"multiple":0.3161,"number":0.7979,"object":0.5967,"onlyDate":-0.1874,"passive":0.2416,"patient":-0.0458,"perfect":0.0538,"personal":-0.8717,"plan":-1.8467,"program":-0.9285,"question":-0.6411,"quotation":-0.07,"reaction":-0.6776,"record":0.4352,"relation":-0.1836,"result":-0.2229,"review":-0.8198,"source":0.3185,"speech":0.2716,"terminal":0.6858,"verbstem":1.0913,"voice":0.0537};
  const predicates = [
    ['speech',/回应|发声|表态|发表|宣布|宣告|宣称|表示|声称|承认|指出|提出|强调|重申|警告|提醒|披露|证实|通报|透露|引述|批评|谴责|抗议|斥责|致歉|道歉|拒绝|答复|发文|谈及|谈到|点评|称赞|点赞|发布(?!会)|公布|自述|自曝|直言|坦言|喊话|发出|(?<![简俗别名全昵号堪戏爱职美通代旧又总])称(?=[:：“「]|.{2})/],
    ['action',/(?:打击|袭击|攻击|抗击|阻击|空袭|轰炸|拦截)(?=.{2})|击落|击毙|逮捕|拘留|起诉|审理|判处|裁定|制裁|禁止|封锁|查获|查处|调查发现|抓获|营救|解救|撤离|疏散|释放|救出|批准|签署|签订|(?<!一)会见|致电|致函|出席|访问|接见|任命|辞去|撤销|取消|暂停|恢复|关闭|中断|停课|停工|停产|停运|复工|复产|复航|开航|延误|启动|开放|启用|上线|开售|举办|召开|举行|达成|完成|收购|收回|卖出|买入|夺得|击败|战胜|淘汰|失去|取得|获得|夺回|打破|刷新|演唱(?!会)|献唱|唱(?=《)/],
    ['result',/落地|出台|生效|启航|抵达|上任|辞职|就职|当选|入选|获奖|获批|获救|脱险|入院|出院|坠落|坠毁|起火|遇袭|遇难|身亡|丧生|死亡|去世|失联|受伤|爆发|发生|遭遇|遭到|被迫|失踪|出现|曝光|流出|出炉|售罄|开通|开幕|开播|上映|亮相|落幕|晋级|夺冠|胜出|惨败|落败|逆转|绝杀|登顶|破纪录|下降|上涨|下跌|降价|涨价|增长|减少|激增|翻倍|暴跌|暴涨|突破|达到|超过|超越|升至|降至|增至|跌至|涨至|涨超|跌超|跌破|创下|涌入|闯入|离开|重返|退出|结束|引发|导致|造成|引起/]
  ];
  const special = [
    ['passive',/被(?:[一-龥]{0,8}?(?:查|抓|捕|拘|罚|判|封|停|救|困|杀|撞|拦|拒|辞|盗|骗|撤|免|抢|禁|换|夺|送|带|约谈|开除|通报|起诉|取消|解雇|发现|曝光|调侃|击败|逮捕)|[一-龥]{2,9}了)/],
    ['record',/(?:同比|环比|合计|新增|累计|收入|售价|营收|损失|亏损|花费|只花|赔偿|罚款|成交|售出|突破了?|超出|达到|破|增至|升至|降至|跌至|涨至|气温|致|造成)\s*[超约逾近+-]?(?:\d+(?:\.\d+)?|[一二三四五六七八九十百千万亿]+)(?:[%％人名元万亿℃倍成]|死|伤)?/],
    ['record',/(?:^|[^\d])(\d{1,2}\s*[:：比]\s*\d)(?![\d时分秒])/],
    ['disposal',/将[^，。！？]{1,16}?(?:比作|称作|列入|定为|视作|定性为|认定为|作为|移交|交给|交由|送往|纳入|改为)/],
    ['source',/(?:发言人|记者|负责人|警方|法院|官方|专家|媒体|有关部门|办公室|委员会|政府|医院|[部局厅社院长])[：:](?=.{2,})/]
  ];
  // 书名只保留边界。找到的是原句片段，任何替换都不改变 UTF-16 坐标。
  function extract(text) {
    const title = typeof text === 'string' ? text.slice(0,360).trim() : '';
    const masked = title.replace(/《[^》\n]{1,80}》/g,x=>'《'+' '.repeat(x.length-2)+'》');
    const [head='',stop] = masked.split(/([，,。；;！!？?\n])/,2);
    const flags = {}, spans = {};
    function add(name,match,offset=0) {
      if (!match) return;
      const at = match.index+offset;
      const end = match.index+match[0].length;
      const before = head.slice(0,at).trim();
      if (before.replace(/[^\p{L}\p{N}》]/gu,'').length<2 && !before.endsWith('》')) return;
      if (/^(?:时间|地点|条件|方式|名单|原因|内容|日期|流程|费用|准备|前景|结果|影响|意味着什么)$|的(?:方法|原因|意义|影响|时间|条件|准备|故事|标准)|(?:流程|规则|指南|教程|方式|费用|汇总|盘点|回顾|集锦|花絮|图集|攻略|原理|历史)$/.test(head.slice(end))) flags.review=1;
      const part = title.slice(at,end);
      if (!part || part.includes('《')) return;
      spans[name] = {at,end,part};
      flags[name] = 1;
    }
    for (const [name,pattern] of predicates) add(name,head.match(pattern));
    for (const [name,pattern] of special) {
      const m=head.match(pattern);
      add(name,m,m?.[1] ? m[0].length-m[1].length : 0);
    }
    const evidence = Object.entries(spans);
    const first = evidence.sort((a,b)=>a[1].at-b[1].at)[0]?.[1];
    const before = first ? head.slice(0,first.at) : head;
    if (/(?:已于|现已|已经|正式|成功|首次|率先|再度|再次|紧急|突然|当场|昨日|昨晚|刚刚|今日)(?=[一-龥]{2,})/.test(head)) flags.aspect=1;

    if (evidence.length>1) flags.multiple=1;
    if (first && head.slice(first.end).trim().length>=2) flags.object=1;
    if (first && head.slice(first.end).trim().length===0) flags.terminal=1;
    if (head.length>=12) flags.detail=1;
    if (/(?:\d+|[十百千万亿]+)(?:\.\d+)?[%％元人名个次倍吨℃件期轮场台份岁天月日小时分钟公里]|\d+\.\d+/.test(head)) flags.number=1;
    if (/[“「『]/.test(head)) flags.quotation=1;
    if (stop && /[，,；;]/.test(stop)) flags.compound=1;
    if (/被|遭|因.{2,20}(?:致|获|受)|向.{1,8}(?:发|提|致|交|送|转|开)/.test(head)) flags.patient=1;
    if (/^关于|^(?:假设|一旦|希望|期待|建议|请勿|谨防|每当|每次)|回顾|回看|重温|盘点|教程|攻略|科普|回放|全集|幕后|背后|一览|每年|每次|每一次|猜想|要是|如果|倘若|假如/.test(head)) flags.review=1;
    if (/[?？]/.test(stop||'') || /为什么|为何|如何|怎么|怎样|能否|会否|何时|是否|会不会|多少|哪些|什么|几时|多久|吗[呀啊]?$|呢$/.test(head)) flags.question=1;
    if (/未经|暂未|尚未|尚待|有待|未获|待确认|或将|据称|消息称|传言|被曝|网传|传闻|疑似|爆料|据传|不实|谣言|更正|修订|勘误|否认|辟谣|澄清|证伪|有误/.test(masked)) flags.caution=1;
    if (/将于|将要|定于|定档|预计|即将|有望|计划|拟(?=.{2})|明[早晚天日起年月]|下[月周]|本周末|预告|倒计时|预定|在即|明后天|将(?=举行|关闭|恢复|取消|开放|暂停|启用|开始|结束|重启|推出|公布|发布|达到|实施|开播|开通)/.test(masked) ||
        /将|可能|或(?!者)|准备|打算|考虑|应该|建议|呼吁|希望|期待|允许|若|愿意|需要/.test(before)) flags.plan=1;
    if (/(?:没|未|无|不|无法|并非|没有|从未)(?:能|再|曾|予|表示|正式|公开|真正|得到|获|已经|可能|会|计划|继续|考虑|停止|发生){0,2}$/.test(before.trim())) flags.denied=1;
    const direct=evidence.length>0;
    if (direct) flags.direct=1;
    // 允许较宽的候选。动词词素、完成体及数量宾语可以提供证据，是否足够由上下文决定。
    const subject=/[\p{L}\p{N}》]{2}/u;
    function weak(name,pattern) {
      const m=head.match(pattern);
      if (!m || !subject.test(head.slice(0,m.index)) || !m[0].trim()) return;
      spans[name]={at:m.index,end:m.index+m[0].length,part:title.slice(m.index,m.index+m[0].length)};
      flags[name]=1;
    }
    weak('voice',/[遭被获][一-龥]{1,3}/);
    // 单凭完成体也可能只是在抒情。保留为上下文特征。
    if (/已(?:经)?[一-龥]{2}|(?<![除为罢得不])了(?=[一-龥\d]{2})/.test(head)) flags.perfect=1;
    weak('finite',/(?:正式|此前|先后|公开|主动|首次|再次|刚刚|突然|连夜|紧急|亲自|意外|成功|率先|大幅|激烈|强烈)[一-龥]{2}/);
    weak('measure',/(?:\d+(?:\.\d+)?[余多万亿千百]?|[上逾超近数][百千万亿])[元人名户件台辆倍吨套宗项次份米斤万亿％%]/);
    weak('verbstem',/(?:[批斥拒揭赞问谈说称劝诉抗认判获促签捐赔罚售买卖收退转增降涨跌升减送救拦抢夺拿引追袭邀]|发[出起布表放售动现言])(?=[一-龥\d])/);
    if (/[我你您咱]|人家|大家|自己/.test(head)) flags.personal=1;
    if (/的|地|得/.test(head)) flags.modifier=1;
    if (/[！!]/.test(stop||'') || /[啊呀吧嘛啦哇]$|太.{1,5}了|真是|真好|这么|那么|超好/.test(head)) flags.reaction=1;
    if (/《|》|【|】|\||\[[^\]]+\]|演唱会|晚会|庆典|热词|集锦|语录|金句|回忆录|第.{1,3}[期集季]|(?:视频|直播|现场|全文|金句|海报|合集|片段|完整版)$/.test(head)) flags.program=1;
    if (/[一-龥]{2}(?:因|遭|被|对|向|在|给|为|与|把|让|从|同|将)[一-龥]{2,}/.test(head)) flags.relation=1;
    if (/\d{1,4}\s*[年月日周时分]|今[天晚日年]|明[年天晚]|昨[日天晚]/.test(head)) flags.calendar=1;
    if (/^[\d\s年月日]+$/.test(before)) flags.onlyDate=1;
    if (/^[传曝疑](?!播|统|染|导|承|说|奇|递|光)|消息人士|有人称|尚不明确|有待核实|已辟谣|有误|存疑|未证实/.test(head)) flags.caution=1;
    if (!direct && /预计|有望|将|或|可能|计划|想要|准备|考虑|应该|希望|呼吁|打算|需要|即将|明天|下周|若/.test(head)) flags.plan=1;
    if (!direct && /没有|从未|并未|不[会能要肯愿]|未(?!来|成年)/.test(head)) flags.denied=1;
    const chosen=direct ? evidence[0] : Object.entries(spans)[0];
    if (!chosen) return {flags};
    const [kind,{part,at,end}]=chosen;
    const quote=direct && part.length>=2 ? part : head.length<=24 ? title.slice(0,head.length).trim() :
      (Array.from(title.slice(0,at)).slice(-7).join('')+part+Array.from(title.slice(end,head.length)).slice(0,7).join('')).trim();
    return {flags,clue:quote,kind};
  }
  // 只有词素、数量或副词等较弱线索时，采用更严格的界限。
  const cutoff=flags=>flags.direct ? Math.log(2/3) : 0;
  function score(flags,model=weights) {
    const value=Object.keys(flags).reduce((n,key)=>n+(model[key]||0),model.bias);
    const cue=flags.direct || flags.voice || flags.finite || flags.measure || flags.verbstem;
    const safe=!!cue && !flags.caution && !flags.denied && !flags.plan && !flags.question && !flags.review;
    return {safe,value};
  }
  function evaluate(text,model=weights) {
    const {flags,clue,kind}=extract(text);
    return {flags,...score(flags,model),clue,kind};
  }
  function refine(text,base) {
    if (base?.label!=='other') return base;
    const {safe,value,clue,kind,flags}=evaluate(text);
    if (!safe || !clue || value<cutoff(flags)) return base;
    const reason=kind==='speech'||kind==='source'?'含发言线索':
      kind==='measure'||kind==='record'?'含数量或比分线索':
      '含动作或结果线索';
    return {...base,label:'update',check:'「'+clue+'」'+reason};
  }
  if (typeof module==='object' && module.exports) module.exports={refine,extract,evaluate,weights,score,cutoff};
  else root.NewsEvent=Object.freeze({refine});
})(globalThis);
