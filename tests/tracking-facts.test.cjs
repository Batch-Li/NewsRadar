const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {compare,changes}=require('../desktop/ui/signal-facts.js');

function fact(a,b,type) {
  const result=compare(a,b);
  assert.equal(result.length,1);
  const [item]=result;
  assert.equal(item.type,type);
  assert.ok(a.includes(item.beforeQuote)&&item.beforeQuote.includes(item.before));
  assert.ok(b.includes(item.afterQuote)&&item.afterQuote.includes(item.after));
  return item;
}

test('Different holiday lengths give both raw totals and the normalized daily direction',()=>{
  const row=fact('2025 国庆中秋 8 天国内出游 8.88 亿人次。','2026 国庆 7 天国内出游 8.26 亿人次。','scope');
  assert.equal(row.before,'8.88 亿人次');
  assert.equal(row.after,'8.26 亿人次');
  assert.match(row.reason,/8天、7天/);
  assert.match(row.reason,/日均人次约增加6\.3%/);
});


test('Distinct locations, routes, events and operators cannot imply a change',()=>{
  for(const [a,b] of [
    ['杭州接待游客31万人次','南京接待游客54万人次'],
    ['杭州马拉松报名人数达到1万人','苏州马拉松报名人数达到2万人'],
    ['广场地铁1号线客流量为2万人次','广场地铁2号线客流量为3万人次'],
    ['城东公交16路，昨日客流量达到2万人次','城东公交18路，昨日客流量达到3万人次'],
    ['地铁1号线。客流31万人次','地铁2号线。客流54万人次'],
    ['1路客流量31万人次','2路客流量54万人次'],
    ['西山公司公布业绩，营收3亿元','东山公司公布业绩，营收5亿元'],
    ['湖城马拉松。报名1万人','河城马拉松。报名2万人'],
    ['假期8天杭州市接待游客31万人次','假期7天南京市接待游客54万人次'],
    ['杭州国庆假期8天，国内接待游客31万人次','南京国庆假期7天，国内接待游客54万人次']
  ])assert.deepEqual(compare(a,b),[],a);
  fact('杭州马拉松报名人数达到1万人','杭州马拉松报名人数达到2万人','changed');
  fact('地铁2号线客流量2万人次','地铁2号线客流量3万人次','changed');
  fact('西山公司营收3亿元','营收5亿元','unclear');
});

test('Daily conversion requires common geography and compatible scopes',()=>{
  for(const [a,b] of [
    ['假期8天接待游客8万人次','假期7天接待游客9万人次'],
    ['假期8天国内出游8万人次','假期7天境外出游9万人次'],
    ['假期8天国内出游8万人次','假期7天国内出游超过9万人次'],
    ['假期8天国内出游8万人次','假期7天国内出游同比增加9万人次']
  ])assert.doesNotMatch(fact(a,b,'scope').reason,/折算|增加|减少/);
});

test('Administrative names survive time modifiers and unlisted measurements',()=>{
  for(const [a,b] of [
    ['今年的清河市首批保障房提供房源500套','今年的松涛市首批保障房提供房源580套'],
    ['海湾县今年共发放交通补贴68万元','鹿山宁县今年共发放交通补贴72万元'],
    ['端午假期，石桥区影院平均票价为30元','端午假期，朝阳区影院平均票价为35元']
  ]){
    const row=fact(a,b,'scope');
    assert.match(row.reason,/行政区不同/);
    assert.doesNotMatch(row.reason,/增加|减少|更正|折算/);
  }
});

test('Period changes preserve both values without asserting a correction',()=>{
  for(const [a,b,before,after] of [
    ['上月，双湖市公交日均发车量为30万次','本月，双湖市公交日均发车量为35万次','30万次','35万次'],
    ['西山大学去年在南江省的招生人数为650人','西山大学今年在南江省的招生人数为700人','650人','700人'],
    ['青山书店上季度的订单退款率为3.4%','青山书店本季度的订单退款率为2.7%','3.4%','2.7%'],
    ['昨天地面最高气温为19.6℃','今天地面最高气温为24.2摄氏度','19.6℃','24.2摄氏度']
  ]){
    const row=fact(a,b,'scope');
    assert.deepEqual([row.before,row.after],[before,after]);
    assert.match(row.reason,/^(时段|年份)不同/);
    assert.doesNotMatch(row.reason,/行政区|更正/);
  }
  assert.deepEqual(compare('订单退款率为3.4%','订单履约率为98%'),[]);
});

test('Opening counts use like-for-like totals even when an increment precedes the total',()=>{
  for(const [event,room,old,delta,total] of [
    ['海湾城市书展','展厅',12,4,16],['河谷国际影展','影厅',10,5,15]
  ]){
    const a='【模拟 · 初始报道】'+event+'首批开放'+old+'个'+room+'，后续安排将由组委会公布。';
    const b='【模拟 · 展会快讯】'+event+'组委会宣布，第二批新增'+delta+'个'+room+'，目前共开放'+total+'个'+room+'。';
    const c='【模拟 · 文化周刊】'+event+'目前共开放'+total+'个'+room+'，其中'+delta+'个为第二批开放。';
    for(const fresh of [b,c]){
      const row=fact(a,fresh,'changed');
      assert.deepEqual([row.before,row.after],[old+'个'+room,total+'个'+room]);
    }
    assert.deepEqual(compare(b,c),[]);
  }
  assert.deepEqual(compare('山海书展开放12个展厅','山海书展新增4个展厅'),[]);
});

test('A time revision quotes its sole source and excludes ordinary opening hours',()=>{
  for(const [text,before,after] of [
    ['【模拟 · 展会公告】海湾城市书展组委会宣布，周六闭馆时间从18时延至20时。','18时','20时'],
    ['河谷国际影展组委会宣布，周日闭馆时间从17时延至19时。','17时','19时'],
    ['档案馆闭馆时间由１８：３０调整为１９：１５。','１８：３０','１９：１５']
  ]){
    const rows=changes(text);
    assert.equal(rows.length,1);
    const [row]=rows;
    assert.deepEqual([row.metric,row.before,row.after,row.type],['闭馆时间',before,after,'changed']);
    assert.equal(row.beforeQuote,row.afterQuote);
    assert.ok(text.includes(row.beforeQuote)&&row.beforeQuote.includes(before)&&row.beforeQuote.includes(after));
  }
  for(const text of [null,'营业时间从9:00到18:00','闭馆时间由19时改为19:00','闭馆时间从18时延至20时？',
    '闭馆时间从18时延至25时','网传闭馆时间从18时延至20时，尚未证实'])
    assert.deepEqual(changes(text),[]);
});

test('Equivalent quantities and rounded figures do not trigger a change',()=>{
  for(const [a,b] of [
    ['国内出游0.85亿人次','国内出游8500万人次'],
    ['累计报名10000人','累计报名1万人'],
    ['航班起降1.5万架次','航班起降15,000架次'],
    ['营业收入１．２３亿元','营收123,000,000元'],
    ['票房2.53亿元','票房25299万元'],
    ['失业率５．０％','失业率5%']
  ])assert.deepEqual(compare(a,b),[],a);
});

test('Scope checks distinguish periods, geographic coverage, per-person counts and ratios',()=>{
  for(const [a,b,reason] of [
    ['上半年客流量为120万人次','下半年客流量为90万人次','时段'],
    ['截至10月6日10时，接待游客100万人次','截至10月6日18时，接待游客112万人次','时点'],
    ['上海接待游客31万人次','北京接待游客54万人次','地域'],
    ['全国出游5万人','全国出游5万人次','计量单位'],
    ['营业收入同比增长10%','营业收入环比增长10%','比较基准'],
    ['就业率同比提高5%','就业率同比提高5个百分点','计量单位'],
    ['累计确诊200例','新增确诊5例','汇总方式']
  ])assert.ok(fact(a,b,'scope').reason.includes(reason));
});

test('Independent metrics retain their own units, signs and evidence despite reordering',()=>{
  const old='营业收入1.2亿元，同比增长 5%，净利润达1000万元。';
  const fresh='净利润达到1500万元，营收1.4亿元，同比下降 5%。';
  const items=compare(old,fresh);
  assert.deepEqual(items.map(r=>[r.metric,r.before,r.after,r.type]),[
    ['营收','1.2亿元','1.4亿元','changed'],
    ['营收','同比增长 5%','同比下降 5%','changed'],
    ['净利润','1000万元','1500万元','changed']
  ]);
  assert.match(items[1].reason,/方向/);
  assert.ok(items.every(row=>old.includes(row.beforeQuote)&&fresh.includes(row.afterQuote)));
  fact('一架航班延误。当天航班起降100架次。','当天航班起降101架次。','changed');
});

test('Estimates and missing comparison periods require review',()=>{
  const approx=fact('票房超过5亿元','票房达到5.9亿元','unclear');
  assert.equal(approx.before,'超过5亿元');
  fact('2025年参赛12万人','参赛13万人','unclear');
  fact('累计确诊120例','确诊125例','unclear');
});

test('Reserve historical baselines first and skip ambiguous or unrelated numbers',()=>{
  assert.deepEqual(compare('2024年营收10亿元，2025年营收12亿元','2025年营收12亿元'),[]);
  assert.deepEqual(compare('净利润10亿元，净利润12亿元','净利润11亿元'),[]);
  assert.deepEqual(compare('价格30美元','价格220元'),[]);
  assert.deepEqual(compare('营收30亿元','净利润20亿元'),[]);
  assert.deepEqual(compare('两地2027年3月分别宣布调整','预计2027年4月实施'),[]);
  assert.deepEqual(compare(null,{}),[]);
  const a='已有5人受伤，2人遇难。',b='造成3人死亡，6人受伤。';
  assert.deepEqual(compare(a,b).map(row=>[row.metric,row.before,row.after]),[
    ['受伤','5人','6人'],['死亡','2人','3人']
  ]);
});

test('Browser build works offline without CommonJS or other scripts',()=>{
  const context={};
  vm.runInNewContext(fs.readFileSync('desktop/ui/signal-facts.js','utf8'),context);
  assert.equal(context.NewsFacts.compare('票房12亿元','票房15亿元')[0].type,'changed');
});

test('Unknown noun phrases survive different verbs and date placement, without forced entity matches',()=>{
  const row=fact('2024年设备保有量为900万台。','2024年设备保有量更正为925万台。','changed');
  assert.equal(row.metric,'设备保有量');
  assert.equal(row.before,'900万台');
  assert.equal(row.after,'925万台');
  fact('客车完工量截至5月1日已达300辆','截至6月5日，累计客车完工量已达350辆','scope');
  assert.deepEqual(compare('龙湖集团营收3亿元','南山集团营收5亿元'),[]);
  assert.deepEqual(compare('汽车销量8万辆','摩托车销量9万辆'),[]);
  assert.deepEqual(compare('设备保有量30台','设备检修量35台'),[]);
  assert.deepEqual(compare('废纸回收量1.2万吨','废纸回收量1200万公斤'),[]);
});

test('Unit conversion checks dimension and distinguishes rates from totals',()=>{
  assert.deepEqual(compare('森林覆盖面积2平方公里','森林覆盖面积200公顷'),[]);
  assert.deepEqual(compare('森林覆盖面积2万平方米','森林覆盖面积2公顷'),[]);
  assert.deepEqual(compare('河道疏浚量1000立方米','河道疏浚量100万升'),[]);
  assert.deepEqual(compare('货车行驶里程20公里','货车行驶里程20000米'),[]);
  assert.deepEqual(compare('入库流量30立方米/秒','入库流量30立方米每秒'),[]);
  assert.deepEqual(compare('入库流量30立方米/秒','入库流量40立方米'),[]);
  const row=fact('站点日供水能力不低于15万立方米','站点日供水能力16万立方米','unclear');
  assert.equal(row.before,'不低于15万立方米');
  assert.equal(fact('全省有12所高校参与研究','全市有8所高校参与研究','scope').metric,'高校');
});

test('a period between a subject and a shared measure cannot erase the subject',()=>{
  assert.deepEqual(compare('明远科技4月电子设备交付量达70万台','锦程科技4月电子设备交付量达50万台'),[]);
  assert.deepEqual(compare('柳江大坝今日8时水位为180米','远山大坝今日8时水位为112米'),[]);
});

test('reporting clauses preserve an explicit measure without inheriting a different subject',()=>{
  const report=fact('2023年国内生产总值，国家统计局初步核算为1260582亿元。',
    '国家统计局结合经济普查结果和核算方法调整，将2023年国内生产总值修订为1294272亿元。','changed');
  assert.equal(report.metric,'国内生产总值');
  fact('2025年旅游收入，统计中心核算为186亿元','2025年旅游收入修订为209亿元','changed');
  assert.deepEqual(compare('云湖公司营收，统计中心核算为9亿元','长桥公司营收为12亿元'),[]);
  assert.deepEqual(compare('去年营业收入，统计中心公布为8亿元','去年净利润为3亿元'),[]);
});
