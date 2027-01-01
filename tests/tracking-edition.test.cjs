'use strict';
const assert=require('node:assert/strict');
const suite=require('node:test');
const brief=require('../android/src/main/assets/brief.js');
const tracker=require('../desktop/ui/radar.js');
let n=0;
function test(title,excerpt,expected=excerpt){
  suite('source clause '+(++n)+' · '+title,()=>{
  const actual=brief.extract([{name:'日报',title,excerpt}],title);
  assert.deepEqual(actual,expected?[{name:'日报',text:expected}]:[],title+' / '+excerpt);
  });
}

// Direct quotations, context-dependent replies and figures must remain literal.
test('新桥恢复通行','4月3日，江州市。','');
test('港口停航','滨江港停航。其余码头正常运营。','滨江港停航。其余码头正常运营。');
test('港口停航','欢迎关注本账号，求三连。此前，河道因连续降雨一度关闭。交通部门表示，渡运将于明晨恢复。',
  '此前，河道因连续降雨一度关闭。交通部门表示，渡运将于明晨恢复。');
test('新桥恢复通行','据市交通局消息，北河桥预计下周恢复通行，欢迎关注。','据市交通局消息，北河桥预计下周恢复通行');
test('扶持政策','市财政局发布购房新政。每户最高补贴8万元。仅限首次购房。');
test('扶持政策','市财政局发布购房新政。每户最高补贴8万元。政策自明年1月1日起施行。');
test('临江大桥要拆？','网传临江大桥下月拆除。市住建局回应：不实。');
test('临江大桥要拆？','临江大桥下月将拆除吗？住建局回应，目前没有拆桥计划。');
test('临江大桥要拆？','临江大桥下月将拆除。不是。');
test('临江大桥要拆？','网传临江大桥下月拆除。官方辟谣…','');
test('临江大桥要拆？','网传临江大桥下月拆除。欢迎关注。经核实，消息不实。','');
test('轨道交通','三号线将于下月开通。市交通局表示：“目前无法确认。','');
test('轨道交通','据交通局通报：“下周能否开通？需要等验收结果。”');
test('轨道交通','“通行安全第一！”这句标语最早由救援人员在站台事故后提出。');
test('轨道交通','三号线开工。该项目预计投资3亿元。');
test('轨道交通','此前，该项目预计投资3亿元。','');
test('轨道交通','此前，三号线原定3月开通。现已调整为4月。');
test('轨道交通','三号线预计下周开通。最终以验收结果为准。');
test('票价降至3元','票价降至2元。');
test('北港大桥已开通','北港大桥尚未开通。');
test('北港大桥已开通','北港大桥已开通。','');
test('北港大桥已开通','北港大桥已开通。网友调侃：“太会玩了！”','');
test('周末回顾','大家好，我是阿明。太不容易啦！求三连！感谢大家！','');
test('周末回顾','视频制作：@某某。BGM：一首歌。','');
test('周末回顾','如题，下面是图片。有谁知道怎么回事？','');
test('轨道交通','地铁公司宣布周末免费通行。这是真的吗？');
test('轨道交通','地铁公司宣布周末免费通行。网友质疑消息真实性。');
test('轨道交通','地铁公司宣布周末免费通行，欢迎关注，官方否认上述消息。','');
test('轨道交通','1月5日，上海。她表示地铁将于5日恢复运营。','');
test('轨道交通','12月20日，该公司表示，预计投资3亿元。','');
test('轨道交通','欢迎大家订阅我的频道，后续会有重磅消息发布。','');
test('轨道交通','地铁方面表示：“明日通车。”欢迎关注！','地铁方面表示：“明日通车。”');
test('轨道交通','欢迎关注。\n市交通委发布换乘方案，旅客可在北站换乘3号线。','市交通委发布换乘方案，旅客可在北站换乘3号线。');
test('轨道交通','网传滨江大桥周一关闭。'+'交通部门正检修路面。'.repeat(25)+'市交警支队否认传言。','');
test('周末回顾','','');
test('推荐书单','这部作品仅供学习交流，禁止转载。','');
test('滨江路配套栈桥开放','这座连接湿地和码头的栈桥全长460米，设有两处观景台。');
test('首批移动保温设备运抵冷库','这套设备供工作人员在转运疫苗时使用，能够持续保温12小时。');
test('长河公园恢复开放','这座公园太好看了，欢迎大家关注！','');
test('新城隧道通车','南港隧道周一早上开放通行。沿线公交线路也在当天开通。');
test('展览资料','视频为本次展览的混剪合集。','');
test('演出结束','文 / 李编辑 音乐厅宣布临时增设两场演出。','音乐厅宣布临时增设两场演出。');
test('列车通行','新开列车开始运营，沿线设有三个站点。祝愿大家旅途愉快！','新开列车开始运营，沿线设有三个站点。');
test('车辆上市','新款车型最高售价为29万元。首批车辆将于6月分批交付。');
test('技术更新','研究团队发布新型芯片。分析指出，该芯片支持多种不同的图像格式。');
test('技术更新','分析指出，该芯片支持多种不同的图像格式。','');
test('技术更新','研究团队发布新型芯片。欢迎大家关注。分析指出，该芯片支持多种不同的图像格式。','研究团队发布新型芯片。');
test('轨道交通','通勤列车改为每日运营。站台开放日期尚未确认。');
test('图书馆延长开放时间','考试期间，图书馆连续7天延时开放。每晚额外开放300个座位。');

suite('only an additional source with new information takes a second place',()=>{
  const title='沿江大桥交通管制';
  const rows=['交警通报，沿江大桥每天限行4小时。','交警通报，沿江大桥每日限行4小时。',
    '交通部门表示，车辆可从沿江路绕行。'].map((detail,n)=>({
    detail,platform:'a',id:String(n),title,name:'日报',url:'https://example.org/'+n,
    public:true,current:true,status:'direct'
  }));
  assert.deepEqual(brief.extract(rows,title).map(p=>p.text),[rows[0].detail,rows[2].detail]);
  const {markdown}=brief.compose([rows],{tracker,brands:{a:'日报'}});
  assert.match(markdown,/日报 3 · 摘录 · 交通部门表示/u);
  assert.match(markdown,/\[日报 3 · 原文\]\(https:\/\/example.org\/2\)/u);
  assert.doesNotMatch(markdown,/每日限行4小时/);
  assert.equal(rows[2].name,'日报');
});

suite('scope, attribution, priority and cross-source excerpts',()=>{
  const title='桥梁交通管制';
  const claim='交警通报，沿江大桥每日限行4小时。';
  const change='交警通报，沿江大桥每日限行6小时。';
  const rows=['日报','电台','门户','晚报'].map((name,i)=>({name,title,detail:[claim,claim,change,'交通部门表示，车辆可从沿江路绕行。'][i]}));
  assert.deepEqual(brief.extract(rows,title),[{name:'日报',text:claim},{name:'门户',text:change}]);
  assert.deepEqual(brief.extract(rows.slice(0,3),title,[claim]),[{name:'门户',text:change}]);
  const options={brands:{a:'日报',b:'电台'},tracker,limit:2,rank:new Map(),priority:new Set(['focus'])};
  const row=(id,platform,title,detail='',extra={})=>({id,platform,title,detail,public:true,current:true,status:'direct',
    url:'https://example.org/'+id,...extra});
  const groups=[
    [row('blocked','a','屏蔽',claim,{blocked:true})],
    [row('remote','a','远端',claim,{remote:true})],
    [row('focus','a','优先词只命中标题')],
    [row('promo','a','剪辑花絮','欢迎关注，求三连。')],
    [row('news','a',title,claim)],
    [row('first','b','只有标题的首条')],
    [row('next','b','同一来源的普通报道',change)]
  ];
  const {editions,markdown}=brief.compose(groups,options);
  assert.deepEqual(editions.map(e=>e.rows[0].id),['focus','first','news','next']);
  assert.equal(editions[0].section,'关注动态');
  assert.equal(editions[0].parts.length,0);
  assert.equal(editions[1].section,'热点速览');
  assert.match(markdown,/\[日报 · 原文\]\(https:\/\/example.org\/focus\)/u);
  assert.doesNotMatch(markdown,/欢迎关注|屏蔽|远端/u);
});
