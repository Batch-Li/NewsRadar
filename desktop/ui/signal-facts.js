// Compare quantities only after the reader has associated two reports with one event.
(function(root){
  'use strict';
  const scale={'':1,百:100,千:1e3,万:1e4,百万:1e6,千万:1e7,亿:1e8,万亿:1e12};
  // Normalize scale and physical dimension separately. Rates do not share
  // the same dimension as their numerator, and currencies stay distinct.
  const convert={
    名:['人',1],位:['人',1],人民币:['元',1],元人民币:['元',1],
    公斤:['千克',1],吨:['千克',1000],克:['千克',.001],
    公里:['米',1000],千米:['米',1000],厘米:['米',.01],毫米:['米',.001],
    平方公里:['平方米',1e6],平方千米:['平方米',1e6],平米:['平方米',1],公顷:['平方米',1e4],
    升:['立方米',.001],毫升:['立方米',.000001],立方米每秒:['立方米/秒',1],
    公里每小时:['公里/小时',1],小时:['秒',3600],分钟:['秒',60],摄氏度:['℃',1]
  };
  const literals='个百分点 % 人次 架次 车次 艘次 美元 欧元 港元 日元 元 米 平方米 立方米 立方米/秒 公里/小时 千克 秒 千瓦时 栋 户 所 个 人 例 起 宗 家 台 辆 架 艘 项 次 笔 件 套';
  const names=literals.split(' ').concat('℃',Object.keys(convert)).sort((a,b)=>b.length-a.length);
  const quantity=new RegExp(String.raw`([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s{0,6}(万亿|千万|百万|亿|万|千|百)?\s{0,6}([余多]?)\s{0,6}(${names.join('|')})`,'g');
  // Keep offsets stable even for full-width numbers in copied headlines.
  const narrow=s=>s.replace(/[０-９＋－．，％]/g,c=>String.fromCharCode(c.charCodeAt(0)-0xfee0));
  const compact=s=>s.replace(/\s+/g,'');
  const measure=/死亡|遇难|丧生|身亡|受伤|伤者|失联|失踪|获救|被困|转移|确诊|感染|治愈|接诊|出院|接待游客|游客接待量|出游|旅游人数|旅游人次|客流量?|运送旅客|发送旅客|旅客发送量|旅客吞吐量|客运量|客运航班|航班|起降|票房|营业收入|营业额|营收|净利润|净利|利润率|利润|消费总额|消费额|出游总花费|出游花费|旅游收入|销售额|成交额|交易额|订单量?|出口额?|进口额?|进出口总额|产量|销量|交付量?|发电量|投资额?|融资额?|参赛|报名|录取|就业率|失业率|增长率|增速|支持率|开工率|达标率|覆盖率|普及率|使用率|上座率|收视率|市占率|市场份额|通胀率|利率|股价|油价|房价|价格|均价|降水量|国内生产总值|GDP|CPI|PPI/gi;
  const aliases={遇难:'死亡',身亡:'死亡',丧生:'死亡',伤者:'受伤',失踪:'失联',营业收入:'营收',净利:'净利润',
    旅游人数:'出游',旅游人次:'出游',游客接待量:'接待游客',旅客发送量:'发送旅客',
    客运航班:'航班',出游花费:'出游总花费',市场份额:'市占率',增长率:'增速',客流:'客流量'};
  const trend=/(同比|环比|较上年同期|较上月|比去年同期)?(?:增长|上升|提升|增加|上涨|提高|扩大|下降|降低|减少|下滑|下跌|收窄|下调|上调|降幅|增幅|涨幅|跌幅|降低至|降至|上升至|升至|增至|回落|下降至|增|涨|降|跌)$/;
  const estimate=/(大约|约为?|不超过|超过?|突破|至少|至多|最多|近|逾|不高于|不低于|不少于|不足|不到|多于|少于|预计|将达)$/;
  const relative=/(?:[上本下]个?(?:季度|月|星期|周)|[今去明本当上]年|[昨今明][日天]|当天)的?/g;

  // Unlisted quantities must share a full noun phrase. Strip reporting verbs,
  // time markers and qualifiers instead of aligning on a weak suffix like “总量”.
  function noun(context){
    const text=context.slice(-80).replace(trend,'').replace(estimate,'').replace(/[：:]$/,'')
      .replace(relative,' ')
      .replace(/\d{1,4}(?:年|月|日|天|时|点|分)|\d{1,2}[:：]\d\d|截至|截止|上半年|下半年|全年/g,' ')
      .replace(/同比|环比|全国|国内|境内|境外|全球|全省|全市|累计|新增|合计|总计|共计|日均|人均|平均/g,' ')
      .replace(/据悉|显示|统计|披露|公布|核算|通报|调整|下调|上调|修订|更正|修正|更新|实现|完成|达到|录得|超过|突破|预计|已|的|[为约至达有共从由]$/g,' ');
    const words=text.match(/[\u4e00-\u9fffA-Za-z]+/g)||[];
    return words.reverse().find(w=>w.length>=2&&w.length<=18&&
      !/^(?:时间|其中|包括|报道|消息|目前|部分|总量|总数|合共|本次|此次)$/.test(w))||'';
  }

  function label(left,right,prior,ratio,counter){
    const outcome=right.match(/^(?:已|不幸)?(死亡|遇难|身亡|丧生|受伤|失联|失踪|获救|被困|确诊|感染|出院|报名|参赛)/);
    const names=left.match(measure);
    let name=outcome?.[1]||names?.[names.length-1];
    if((name==='增长率'||name==='增速')&&names.length>1)name=names[names.length-2];
    if(ratio&&name&&!name.endsWith('率')){
      const qualifier=left.slice(left.lastIndexOf(name)+name.length).match(/^([\u4e00-\u9fff]{1,5}率)(?:为|是|达|达到)?$/);
      if(qualifier&&!/同比|环比|增长/.test(qualifier[1]))return name+qualifier[1];
    }
    if(name)return aliases[name]||name.toUpperCase();
    // A following percentage can qualify the preceding amount, but unrelated
    // numbers in a list must never inherit the previous measure.
    if(ratio&&prior&&/^(?:同比|环比|比去年同期|较上年同期|较上月|增长|下降|上升|提升)/.test(left))return prior;
    if(/^[所名位家户个]$/.test(counter)&&/(?:共|计|有|含|包括|涉及|新增|选取|遴选)$/.test(left)){
      const target=right.split(/参加|参与|入选|获|加入|签署|合作|支持|提供|在|将|已|承担|完成|开展|接受|申报|进行/)[0];
      const object=target.match(/^[\u4e00-\u9fffA-Za-z]{2,10}(?![\u4e00-\u9fffA-Za-z])/);
      if(object)return object[0];
    }
    const area=district(left);
    return noun(area?left.replace(area,' '):left);
  }

  // Use a local subject as a veto. In particular, a common metric or the
  // word “地铁” is insufficient evidence that two routes refer to one service.
  function entity(context,metric,region){
    const text=context.replace(relative,' ').replace(/\d{1,4}(?:年|月|日|天|时|点|分)|假期/g,' ');
    const names=text.match(/[\u4e00-\u9fffA-Za-z\d]{1,24}(?:公司|集团|银行|医院|机场|车站|港口|园区|学院|大学|基金|工厂|平台|马拉松|运动会|博览会|书展|影展|音乐节|景区|号线|高铁|航线|次列车)|[\u4e00-\u9fffA-Za-z]{0,16}\d{1,5}路/g);
    if(names)return names[names.length-1];
    if(!metric)return '';
    // Preserve free-form names immediately before the measure. A fixed list
    // of cities cannot cover all local events. Known geography lives in scope.
    // A date can split a free-form subject from an unlisted measure.
    // Keep the leading noun even when the metric has no dictionary entry.
    const field=text.match(measure)?.[0];
    const lead=context.match(/^([\u4e00-\u9fffA-Za-z]{2,16}?)(?=\d{1,4}[年月日时点]|[今昨明][日天]|[本上下一]个?(?:月|周|季度)|[今去明]年)/)?.[1];
    if(lead&&!district(lead)&&!/据|显示|公布|通报|报道|监测|统计|截至|全国|全球/.test(lead))return lead;
    if(!field)return '';
    const prefix=text.slice(0,text.indexOf(field))
      .replace(/(?:^|[,、])[^,、]*(?:测算|核算|通报|显示|报道|消息|宣布|公布|披露|统计|获悉)[,、]/g,' ')
      .replace(/国庆|中秋|春节|暑期|寒假|五一|端午|元旦|期间|截至|截止/g,' ');
    const subject=noun(prefix);
    return subject===region?'':subject;
  }

  // Keep an administrative name even when dates or qualifiers split the
  // subject from an unlisted metric. Do not infer locality from “全市”.
  function district(prefix){
    const text=prefix.replace(relative,' ').replace(/\d{1,4}[年月日天]|(?:国庆|中秋|春节|五一|端午)?假期|期间|近日|目前|截至|来自|位于|[在于据由从]/g,' ');
    const names=text.match(/(?:^|[^\u4e00-\u9fff])[\u4e00-\u9fff]{2,6}?(?:自治区|自治州|省|市(?!场)|县|区|旗|镇|乡)/g)||[];
    return names.map(s=>s.replace(/^[^\u4e00-\u9fff]/,''))
      .filter(s=>!/(?:全市|全省|本市|本省|城市|超市|上市|景区|园区|地区|社区|城区|市区)$/.test(s)).pop();
  }

  function scope(prefix,local){
    const fields={};
    const rules={
      年份:/(?:19|20)\d{2}(?=年|国庆|中秋|春节|暑期|寒假|五一|端午|元旦)|去年|今年|明年|上年|本年/g,
      时段:/(?:\d{1,2}[-至到~—])?\d{1,2}月(?:\d{1,2}日)?|(?:上|下)半年|前[\d一二三四五六七八九十]+个?月|第?[一二三四1234]季度|首季度|[上本下]个?(?:月|季度|周|星期)|[昨今明][日天]|全年/g,
      时点:/(?:凌晨|上午|下午|晚上)?\d{1,2}(?:[时点](?:\d{1,2}分)?|[:：]\d{2})/g,
      天数:/\d{1,2}天/g,
      地域:/全国|全球|全省|全市|国内|境内|境外|国外|海外|本市|本省|北京|上海|广州|深圳|重庆|天津|广东|广西|湖南|湖北|海南|香港|澳门/g,
      汇总方式:/累计|新增|单日|日均|人均|月均|年均|总计/g,
      比较基准:/同比|环比|比去年同期|较上年同期|较上月/g
    };
    const normalize={'比去年同期':'同比',较上年同期:'同比',较上月:'环比',境内:'国内',本省:'全省',本市:'全市',上年:'去年',本年:'今年',今天:'今日',昨天:'昨日',总计:'累计',首季度:'第一季度'};
    for(const [key,re] of Object.entries(rules)){
      const found=(key==='比较基准'||key==='汇总方式'?local:prefix).match(re);
      if(found)fields[key]=normalize[found[found.length-1]]||found[found.length-1];
    }
    const area=district(prefix);
    if(area)fields.行政区=area;
    return fields;
  }

  // A source attribution may follow the measure after a comma. It does not
  // license carrying a measure across a previous quantity or a new subject.
  const agency='(?:[一-龥]{2,10}(?:局|部|委|中心|院|厅))';
  const reporting='(?:初步|最终|重新)?(?:核算|统计|测算|修订|更正|公布|调整)(?:结果)?';
  const reportingTail=new RegExp('^'+agency+'?'+reporting+'(?:为|至|后为)?$');
  const reportingLead=new RegExp('^'+agency+'(?:'+reporting+'的?|[^,]{0,30}(?:调整|核算|测算|修订),将?)');
  function metricContext(text){
    const tail=text.split(/[,、]/).pop();
    if(tail!==text&&reportingTail.test(tail)){
      const before=text.slice(0,-tail.length-1).split(/[,、]/).pop();
      if(before.match(measure)?.length===1)return before;
    }
    return text.replace(reportingLead,'');
  }

  function extract(text){
    const facts=[];
    if(typeof text!=='string')return facts;
    let heading='';
    for(const raw of text.slice(0,6000).split(/[。！？；;\n\r]/)){
      const quote=raw.trim(),s=narrow(quote);
      let end=0,prior='',subject=heading;
      for(const m of s.matchAll(quantity)){
        if(facts.length>=40)return facts;
        if(/[\d.]/.test(s[m.index-1]||''))continue;
        const context=compact(s.slice(end,m.index));
        const local=metricContext(context);
        const left=local.split(/[,、]/).pop();
        const right=compact(s.slice(m.index+m[0].length,m.index+m[0].length+16));
        if((m[4]==='名'&&right.startsWith('次'))||(m[4]==='个'&&right.startsWith('月')))continue;
        const [unit,multiplier]=convert[m[4]]||[m[4],1];
        const ratio=unit==='%'||unit==='个百分点';
        const facility=m[4]==='个'&&s.slice(m.index+m[0].length).match(/^\s{0,6}(展厅|影厅|场馆|展位|窗口|站点|席位|名额)/);
        const metric=facility?facility[1]:label(left,right,prior,ratio,m[4])||(!left?label(context,right,prior,ratio,m[4]):'');
        end=m.index+m[0].length;
        prior=metric;
        if(!metric)continue;
        const factor=scale[m[2]||'']*multiplier;
        const number=m[1].replace(/,/g,'');
        const motion=left.match(trend)?.[0]||'';
        const negative=ratio&&!motion.endsWith('至')&&/下降|下跌|下滑|下调|降低|减少|降幅|跌幅|回落|收窄|[跌降]$/.test(motion);
        const amount=Number(number)*factor;
        const value=negative?-Math.abs(amount):amount;
        if(!Number.isFinite(value))continue;
        const approx=!!m[3]||estimate.test(left)||/^(?:左右|以上|以下|余|多)/.test(right)||/\d(?:[~至到—-])$/.test(left);
        const family=ratio?'比例':unit==='人'||unit==='人次'?'人数':unit;
        const digits=(number.split('.')[1]||'').length;
        // A rounded headline should not conflict with a more precise report.
        const tolerance=Math.min(factor*10**(-digits)/2,Math.abs(value)*.005);
        const basis=scope(compact(s.slice(0,m.index)),context);
        if(ratio&&motion)basis.数值含义=/至$/.test(motion)?'水平':'变幅';
        // An increment is a separate measure, even if no new total is given.
        const increment=facility&&/(?:新增|增设|增加|减少|撤销)$/.test(left);
        const key=metric+'|'+family+(increment?'|增减量':'');
        subject=entity(local,metric,basis.地域)||subject;
        // Include direction / uncertainty without normalizing the quoted source text.
        const qualifier=left.match(estimate)?.[0]||(ratio?motion:'');
        let start=m.index;
        for(let remaining=qualifier.length;remaining&&start>0;){
          if(!/\s/.test(s[--start]))remaining--;
        }
        const tail=s.slice(end).match(/^\s{0,6}(?:左右|以上|以下|余|多)/)?.[0]||'';
        const stop=end+(facility?facility[0].length:tail.length);
        facts.push({key,metric,unit,value,tolerance,approx,basis,quote,subject,raw:quote.slice(start,stop)});
      }
      if(!facts.length&&!heading&&!end)heading=entity(compact(s));
    }
    return facts;
  }

  function difference(a,b){
    const conflicts=[],unknown=[];
    if(a.subject!==b.subject)unknown.push('统计主体');
    for(const key of new Set([...Object.keys(a.basis),...Object.keys(b.basis)])){
      const x=a.basis[key],y=b.basis[key];
      if(!x||!y)unknown.push(key);
      else if(x!==y)conflicts.push(key+'不同（'+x+'、'+y+'）');
    }
    if(a.unit!==b.unit)conflicts.push('计量单位不同（'+a.unit+'、'+b.unit+'）');
    if(conflicts.length){
      let reason=conflicts.join('，');
      const days1=parseInt(a.basis.天数,10),days2=parseInt(b.basis.天数,10);
      if(days1&&days2&&days1!==days2&&a.unit==='人次'&&b.unit===a.unit&&!a.approx&&!b.approx&&
          !unknown.length&&a.basis.地域&&a.basis.地域===b.basis.地域&&!/^全[市省]$/.test(a.basis.地域)&&
          a.basis.行政区===b.basis.行政区&&a.basis.时段===b.basis.时段&&!a.basis.汇总方式&&!b.basis.汇总方式&&
          !a.basis.比较基准&&!b.basis.比较基准&&!a.basis.时点&&!b.basis.时点&&a.value>0&&b.value>0){
        const delta=(b.value/days2)/(a.value/days1)-1;
        if(Number.isFinite(delta))reason+=Math.abs(delta)<.0005?'。按天折算，日均人次基本持平':
          '。按天折算，日均人次约'+(delta>0?'增加':'减少')+(Math.abs(delta)*100).toFixed(1)+'%';
      }
      return {type:'scope',reason};
    }
    const noise=Number.EPSILON*Math.max(Math.abs(a.value),Math.abs(b.value));
    if(Math.abs(a.value-b.value)<=Math.max(a.tolerance,b.tolerance)+noise)return null;
    if(a.approx||b.approx)return {type:'unclear',reason:'含估计值、区间或上下界'};
    if(unknown.length)return {type:'unclear',reason:'一侧未注明'+unknown.join('、')};
    const turn=a.basis.数值含义==='变幅'&&Math.sign(a.value)*Math.sign(b.value)===-1;
    return {type:'changed',turn,reason:turn?'变动方向相反':'同一指标的数值有变化'};
  }

  function compare(previous,current){
    const old=extract(previous),next=extract(current),out=[];
    const exact=(a,b)=>a.subject===b.subject&&a.unit===b.unit&&JSON.stringify(a.basis)===JSON.stringify(b.basis);
    // Reserve exact time / unit pairs first. Do not assign one current value
    // arbitrarily to multiple historical periods or repeated measurements.
    for(const strict of [true,false]){
      const eligible=(a,b)=>a.key===b.key&&(!a.subject||!b.subject||a.subject===b.subject)&&(!strict||exact(a,b));
      for(const a of old){
        if(a.used)continue;
        const choices=next.filter(b=>!b.used&&eligible(a,b));
        if(choices.length!==1)continue;
        const b=choices[0];
        if(old.some(x=>x!==a&&!x.used&&eligible(x,b)))continue;
        b.used=a.used=true;
        const diff=difference(a,b);
        if(diff)out.push({metric:a.metric,before:a.raw,after:b.raw,beforeQuote:a.quote,afterQuote:b.quote,...diff});
      }
    }
    return out;
  }
  // Both values come from one sentence. Keep them separate from comparisons
  // between reports so the previous report cannot be cited for either time.
  const clock=String.raw`(?:[01]?\d|2[0-3])(?:[时点](?:[0-5]?\d分)?|[:：][0-5]\d)(?!\d)`;
  const revision=new RegExp(String.raw`(开馆|闭馆|开门|关门|开场|散场|开赛|发车|末班车|营业|截止)(?:时间)?\s*(?:从|由)\s*(${clock})\s*(?:延至|推迟至|提前至|延后至|改到|改为|调整至|调整为)\s*(${clock})`,'g');
  function changes(text){
    const rows=[];
    if(typeof text!=='string')return rows;
    const minutes=value=>{
      const [hour,minute=0]=value.match(/\d+/g).map(Number);
      return 60*hour+minute;
    };
    for(const raw of text.slice(0,6000).split(/[。！!；;\n\r]/)){
      const quote=raw.trim();
      if(/[?？]|网传|据传|传闻|疑似|暂未|尚未|有待|待核|未经|辟谣|否认|不实|不属实|谣言|拟将|可能/.test(quote))continue;
      for(const m of narrow(quote).matchAll(revision)){
        if(minutes(m[2])===minutes(m[3]))continue;
        const start=m.index+m[0].indexOf(m[2]),end=m.index+m[0].length;
        rows.push({metric:m[1]+'时间',before:quote.slice(start,start+m[2].length),after:quote.slice(end-m[3].length,end),
          beforeQuote:quote,afterQuote:quote,type:'changed',reason:'同一报道 · 时间调整'});
        if(rows.length===40)return rows;
      }
    }
    return rows;
  }
  const api={compare,changes};
  root.NewsFacts=api;
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
