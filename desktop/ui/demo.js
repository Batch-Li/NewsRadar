// Fictional example content for the public static preview.
(() => {
  const stories = {
    weibo: [
      ["城市夜间公交加开演唱会散场专线","热度 128.6 万","周末演出结束后，场馆周边新增两条夜间接驳线路。沿途停靠火车站和大学城，末班车时间随演出结束时间调整。",["希望线路图标上各个出口，散场时会方便很多。","从南门出来就能到接驳点。"]],
      ["山野观星季迎来首个晴朗周末","热度 84.6 万","天文社在山口安排晚间观测，首场活动开放两处固定机位。"],
      ["图书馆把借书点搬到了地铁站","热度 61.3 万","自助借还柜设在换乘通道外，读者线上预约后可在返程时凭借书证取书。"],
      ["社区旧物修理铺重新开张","热度 47.5 万","社区志愿者每周六接待居民，首场集中维修小家电和旧自行车。"],
      ["海边城市开放环湾骑行道","热度 38.9 万","新开放的环湾段连接渔港和湿地，沿途设有两个自行车维修点。"],
      ["旧车站二层改造为城市阅览室","热度 36.2 万","候车长椅和时刻表被保留下来，靠窗的一排座位配有阅读灯。阅览室每周四开放到晚上九点。"],
      ["春季半程马拉松公布沿途补给点","热度 32.4 万","赛道沿河堤折返，后半程增设两处补水站。起终点之间开通免费接驳车。"],
      ["自然博物馆首次展出深海采样器","热度 29.1 万","展厅用一段机械臂的水下录像，展示采样瓶如何封存海底沉积物。"],
      ["菜市场的流动音乐会","热度 26.3 万","弦乐四重奏在早市收摊前演出。摊主用粉笔把每首曲名写在了当天的菜价旁。"],
      ["小城开出第一班跨江水上巴士","热度 22.5 万","首班船从老码头发往科创园区，沿途经过三座桥。两岸的公交站同步调整了换乘时刻。"],
      ["湿地公园迎来第一批候鸟","热度 20.2 万","志愿者在东岸记录到三群越冬水鸟，公园将附近的步道临时调整为单向通行。"],
      ["公共球场开放午间预约","热度 18.9 万","体育中心将空余的午间时段纳入预约系统，工作日可按半小时预约羽毛球场。"],
      ["老城区试点雨天共享伞","热度 16.4 万","首批借还点设在公交车站、社区中心和学校门口，三类站点之间可以通借通还。"],
      ["沿海小镇的第一场帆船赛","热度 14.6 万","选手从旧渔港出发，绕过防波堤外的浮标后返航。灯塔旁的观赛台向公众开放。"],
      ["美术馆周五增加手语导览","热度 11.3 万","导览员和手语译员共同设计了路线，首期从馆藏水彩画的用色讲起。"]
    ],
    zhihu: [
      ["开源模型在 8 GB 显卡上的实际表现","96 万热度","讨论集中在量化精度、上下文长度与生成速度。有人把同一份文档交给几个模型，对比首字延迟和连续对话体验。",["最好也记录一下长文本场景下的峰值显存。"]],
      ["城市更新中保留老街的设计思路","73 万热度","老街改造保留沿街小店的原有开间，把排水和送货通道移至街区背面。"],
      ["一张照片里的银河与星轨","52 万热度","摄影师分时段记录银河和星轨，展示保持同一机位时星空如何在画面中移动。"],
      ["小型团队维护开源软件的经验","36 万热度","三名维护者将任务按排查、修复和发布分工，每周轮换一次值班人。"],
      ["骑行通勤的路线选择与装备清单","21 万热度","通勤者把坡度、红灯等待和车流量纳入比较，发现绕行河岸的路线每天更稳定。"],
      ["天文台的穹顶为何保留一条狭缝","19 万热度","望远镜随观测目标转动，穹顶只需露出对应方向的天空。狭缝也能减少侧风对镜筒的扰动。"],
      ["家用存储的照片分级备份","17 万热度","一位摄影师公开了原片、成片和目录数据库的备份计划，并演示从异地副本恢复损坏的相册。"],
      ["一条公交线的末班车如何排班","15 万热度","回答用换乘站的实际步行时间来解释，为什么两条线路的末班车要错开几分钟。"],
      ["长篇小说中的多线叙事","13 万热度","读者用三种颜色标记线索的第一次出现、交会点和最后一次回收。"],
      ["古建筑测绘中的误差修正","11 万热度","现场记录展示了如何将激光点云和手工尺寸相互核对，识别屋檐遮挡造成的数据缺口。"],
      ["近岸海水颜色的季节变化","9.2 万热度","同一观景台的四季照片记录了泥沙、藻类和天气对水色的影响。"],
      ["手冲咖啡的研磨与流速","8.8 万热度","咖啡师在相同粉水比下更换了三种研磨刻度，记录每次注水到滤杯排空的时间。"],
      ["高层住宅的自然通风设计","7.6 万热度","建筑师通过户型图比较单侧开窗和对流开窗的通风路径。"],
      ["铁路站名的历史沿革","6.9 万热度","回答将旧地图和现行线路叠在一起，展示车站迁址后保留下来的地名。"],
      ["开源字体里的生僻地名","5.4 万热度","维护者介绍了从查阅地方志、补画字形到测试地图显示效果的过程。"]
    ],
    bilibili: [
      ["用一张 8 GB 显卡，在家搭一台 AI 工作站","播放 92.4 万","从安装推理工具到完成第一次对话，视频逐步演示了 4 位量化版本的部署过程。作者在第六分钟展示了显存占用和 CPU 负载。",["把上下文调长以后，显存占用的变化很明显。","第六分钟的参数表很实用，照着配好了。","期待纯显卡和混合推理的速度对比。"]],
      ["把一座天文台装进背包里","播放 68.7 万","望远镜、赤道仪和电池分装在背包上下两层。整套设备从开包到完成校准约需十二分钟。"],
      ["用旧相机记录一整年的日落","播放 50.6 万","作者在同一座桥上拍摄日落，叠加每月的照片，展示太阳落点沿天际线移动的轨迹。"],
      ["一块木板做成的机械时钟","播放 29.1 万","木工师傅从齿轮放样开始制作摆钟，最后通过调节摆锤位置校准走时。"],
      ["自制一台桌面墨水屏阅读器","播放 17.5 万","阅读器每小时同步一次订阅内容，只在翻页和同步时唤醒主控芯片。"],
      ["用旧手机搭建花园延时相机","播放 16.9 万","作者用旧支架固定手机，连续七天记录花苞开放，再按同一时刻的光线挑选画面。"],
      ["拆开一台停产的磁带随身听","播放 15.2 万","维修从更换传动带开始。清理压带轮后，作者用测试带重新调节了转速。"],
      ["在自家阳台接收气象卫星云图","播放 13.4 万","博主记录了天线方向、过境时间和解码过程，整理出一组从海岸延伸至内陆的云图。"],
      ["从零画一张可折叠的徒步地图","播放 12.8 万","地图沿河谷分段排版。折叠后，每一面都能看见下一段路线的海拔变化和水源位置。"],
      ["给老式打字机装上传感器","播放 11.7 万","作者保留机械击键结构，在连杆下增加光电传感器，让打字机可以同时保存电子文稿。"],
      ["30 天记录屋檐下的燕子","播放 10.6 万","固定镜头从筑巢第一天开始拍摄，记录燕子衔泥、孵化和幼鸟试飞。"],
      ["打印一台迷你胶片扫描仪","播放 9.4 万","底片架采用可替换片门。作者用同一张底片比较了两种背光板的亮度分布。"],
      ["旧仓库的现场录音实验","播放 8.4 万","麦克风分放在墙角和舞台中央，录音师用一次击掌展示不同位置的混响差异。"],
      ["独立游戏的雨声制作","播放 7.1 万","音效师分别录下雨水落在玻璃、帆布和树叶上的声音，再随场景切换混音比例。"],
      ["两台相机拍下潮汐的一天","播放 6.3 万","一个镜头对准礁石，另一个俯拍港口。两条时间线在满潮时刻对齐。"],
      ["自制一套便携式气象站","播放 6.1 万","两根折叠支架固定风速计与温度计，数据每分钟写入一张存储卡。"],
      ["旧显示器改造航班信息屏","播放 5.8 万","作者使用低功耗主机驱动旧屏幕，按起飞时间展示航班和登机口的变化。"],
      ["给菜园布置滴灌管","播放 5.5 万","同样的供水时间下，种植者用量杯比较四条支路的出水量。"],
      ["少年乐团首次排练的幕后","播放 5.1 万","摄制组跟拍从分声部练习到全团合奏的过程，记录指挥如何调整各声部的音量。"],
      ["从手绘草稿到一座桥的模型","播放 4.9 万","模型师先用硬纸板试验拱圈比例，最后用木条完成桥面和栏杆。"],
      ["用开源软件给旧照片上色","播放 4.5 万","创作者将同一街区其他年代的彩色照片作为参考，逐一校对建筑外墙的颜色。"],
      ["消失的城市电车线路","播放 4.1 万","老地图上的线路与今天的街景逐站对应，旧电车库已经改成图书馆。"],
      ["拆解一架折叠胶片相机","播放 3.8 万","维修师展示皮腔漏光的位置，并用暗箱对照修复前后的成片。"],
      ["追踪一片树叶的颜色","播放 3.5 万","镜头每天中午拍下同一片叶子，展示秋季叶脉周围的颜色变化。"],
      ["让小型机器人分拣积木","播放 3.2 万","在不同光线下测试颜色识别后，作者给传送带加上了柔光罩。"],
      ["制作一把旅行尤克里里","播放 2.9 万","制琴师用削薄的木片弯出琴身，装弦前逐次测量面板的振动。"],
      ["微缩摄影里的城市雨夜","播放 2.6 万","创作者让灯光穿过一层细雾，拍出模型街道里的车灯光束。"],
      ["拍摄一张完整的月面拼图","播放 2.3 万","望远镜分区拍摄十五段视频，每段选取清晰帧叠加后拼接。"],
      ["峡谷步道上的声音地图","播放 2.1 万","徒步者沿途记录溪流、松林和木桥的声音，并在地图上标出收音位置。"],
      ["机械键盘轴体的耐用性实验","播放 1.9 万","作者用自制装置连续按压三种轴体，定时记录触发行程的变化。"],
      ["搭一套不联网的家庭相册","播放 1.7 万","家庭成员可以通过局域网上传照片，系统在本地识别拍摄日期并按月份归档。"],
      ["低照度环境里的自动对焦","播放 1.4 万","摄影师固定机位逐级调暗灯光，比较三种对焦方式完成合焦所需的时间。"],
      ["为视障读者制作触觉星图","播放 1.2 万","社团用不同高度的凸点标记恒星亮度，星座连线采用容易分辨的细纹。"],
      ["在旧电脑上运行实时字幕","播放 1.1 万","作者用一段讲座录音比较三种模型的字幕延迟和专有名词识别率。"],
      ["野外录音设备的风噪测试","播放 1.0 万","三组麦克风同步录制海浪，分别套上不同材质的防风罩，比较低频噪声。"]
    ],
    douyin: [
      ["延时镜头下的山间云海","热度 86.2 万","固定机位拍下了日出前后的云层变化。随着阳光越过山脊，观测站逐渐露出白色的穹顶。"],
      ["下班后的十公里骑行","热度 75.1 万","骑行者记录下班高峰的滨河绿道，比较跨桥和沿岸两种走法的用时。"],
      ["旧厂房变成社区剧场","热度 51.3 万","工厂旧有的吊轨现在用于悬挂灯具。第一次公演前，居民受邀测试不同区域的听感。"],
      ["手机拍出星空的参数分享","热度 39.2 万","摄影师固定手机后锁定焦距，在同一位置对照三组曝光时长拍下的星点。"],
      ["校园里的露天电影节","热度 26.8 万","学生社团用体育馆的白墙放映毕业短片，片尾由参与拍摄的同学分享幕后故事。"],
      ["一镜到底穿过山城早市","热度 25.1 万","拍摄者沿着石阶向下走，依次经过米粉店、花摊和江边的第一班渡船。"],
      ["夜班列车上的早餐准备","热度 22.8 万","列车离开最后一座夜间停靠站后，餐车开始为清晨下车的旅客准备早餐。"],
      ["竹编师傅修复一把旧藤椅","热度 19.9 万","师傅拆开损坏的坐面，保留完整的边框，沿原有孔位重新编织。"],
      ["海岛邮递员的工作日","热度 17.6 万","邮递员趁涨潮前的小船靠岸，先将包裹分类，再骑车送往岛上三个村落。"],
      ["慢镜头下的蜂鸟振翅","热度 15.4 万","高速摄影记录蜂鸟接近花朵时翼尖的轨迹，镜头随后切到正常速度。"],
      ["四代人同拍一张全家福","热度 13.7 万","一家人照着旧相册的站位，在翻修后的院门前重拍了四十年前的照片。"],
      ["深夜面包房的第一炉面包","热度 12.2 万","面包师记录深夜和面到清晨出炉的全过程，镜头里可以看到面团体积随时间变化。"],
      ["空中俯瞰稻田里的曲线","热度 10.4 万","晨雾散去后，梯田边缘的水面依次反光，沿山坡形成一组弧线。"],
      ["下雨天的街头倒影","热度 9.2 万","摄影师把镜头放在接近路面的高度，借积水映出反向驶过的有轨电车。"],
      ["山谷里的露天合唱","热度 7.8 万","两个声部分站在溪流两岸，轮流唱出同一段和声，录音保留了山壁的回声。"]
    ],
    xiaohongshu: [
      ["周末去山顶看星星的轻装清单","热度 62.8 万","这份清单按徒步距离分成两套方案。近郊观测带上轻便脚架和红光手电，长线徒步再考虑保温和补给。",["红光手电很实用，调设备时眼睛舒服很多。"]],
      ["小户型书房的桌面收纳","热度 40.9 万","窄桌面只保留灯和显示器，移动硬盘与电源放在桌下的抽拉托盘里。"],
      ["沿着江边散步的三条路线","热度 29.7 万","三条路线分别经过旧码头、沿江书店和滨水公园，步行时间从二十分钟到一小时。"],
      ["在阳台种下一小片香草园","热度 24.2 万","种植记录按光照时长划分位置，薄荷和迷迭香分盆养护。"],
      ["骑车去看清晨六点的海","热度 18.3 万","沿海岸线从城里出发，在日出前抵达防波堤，返程经过一处清晨开门的面包房。"],
      ["沿旧铁路散步的半日路线","热度 16.3 万","路线从旧站牌出发，沿改造后的铁轨步道穿过三个社区，终点是周末开放的机车展厅。"],
      ["一平方米的暗房布置","热度 14.5 万","利用可折叠遮光帘和滑轨，将放大机与冲洗盘分置在柜台两侧。"],
      ["短途通勤的防雨收纳","热度 12.6 万","骑行包内增加可拆卸干袋，外层网兜只放雨披和鞋套。"],
      ["记录鸟鸣的周末手账","热度 11.7 万","笔记按照时间、环境和鸣声节奏分栏，保留了每段录音的文件编号。"],
      ["两人露营的早餐准备","热度 10.4 万","出发前分装燕麦、坚果和咖啡，第二天早上只需煮一壶水。"],
      ["博物馆里的蓝色器物","热度 9.3 万","从青花瓷到琉璃杯，作者沿展厅顺序标注了六件器物的釉色和年代。"],
      ["小空间的黑胶唱片架","热度 8.9 万","低矮唱片架靠墙摆放，隔板按唱片尺寸留出翻阅空间。"],
      ["旅行途中整理照片的习惯","热度 7.7 万","每天按地点创建目录，标记第二天需要补拍的场景，返程后再统一整理色调。"],
      ["窗边的四季阅读角","热度 6.2 万","同一把椅子在四季换了四次位置。笔记附有不同时段的窗边日照记录。"],
      ["骑车探访城里的老水塔","热度 5.3 万","五座水塔串起一条十二公里的路线，途中经过旧纺织厂和河畔公园。"]
    ],
    twitter: [
      ["A tiny local model for offline note search","1,204 赞","A weekend build using a small embedding model and a local index. The author shares the memory footprint and a collection of sample queries.",["The offline indexing numbers are especially useful."]],
      ["Building a quiet workstation for local inference","862 赞","A low-speed fan and a larger heat sink keep the machine quiet during sustained inference."],
      ["A week of profiling a note-taking app","614 赞","The slowest operation was building a preview for every search result. Generating previews for visible rows cut the wait."],
      ["Mapping public drinking fountains","408 赞","A volunteer team records opening hours and step-free access alongside each location."]
    ],
    reddit: [
      ["My 8 GB local inference setup after a week of testing","r/LocalLLaMA","A comparison of context sizes on a compact desktop. The author shares measurements for the same prompt across three configurations.",["Please include prompt processing time in the next run.","Short contexts worked best on my machine."]],
      ["A pocket-sized night sky tracker","r/technology","A pocket tracker combines a folding stand with a small motor to follow the night sky."],
      ["A compact home archive with two drives","r/technology","A reader documents the recovery time after restoring a photo collection on a spare machine."],
      ["Testing a longer context on a small GPU","r/LocalLLaMA","Side-by-side measurements cover prompt processing, token generation and peak memory use."]
    ],
    github: [
      ["orbit-lab / pocket-atlas","Trending","An offline sky atlas for small screens."],
      ["north-lab / paper-index","Release","A new index format supports offline search across PDF annotations."],
      ["forest-tools / sound-map","Trending","An editor that places field recordings along a walking route."],
      ["clear-sky / cloud-notes","Trending","A photo notebook for observing cloud cover over time."]
    ],
    hackernews: [
      ["Show HN: A searchable archive of my reading notes","439 分","The author connects reading notes to source passages and adds an offline index for exact quotes."],
      ["A field guide to SQLite indexes","308 分","A visual walkthrough follows a query from its index lookup to the final row."],
      ["A transit map with no network connection","237 分","A commuter fits a full regional timetable and route search in a single offline file."],
      ["How we restored an old digital library","191 分","The team matched damaged scans to lending records and photographed the missing pages again."]
    ],
    rss: [
      ["把本地检索的等待时间缩短一半","技术周刊","作者将索引拆成常用与归档两层。用一组固定查询回放，常用笔记的检索时间缩短了一半。"],
      ["重写日志检索工具的这三个月","工程札记","工程团队发现时间戳解析占用了大部分处理时间，改成批量解析后重新测量了峰值吞吐量。"],
      ["从手写笔记到可检索的地图","自然观察手记","作者用观测时间和经纬度整理五年间的观鸟记录，按月份回看迁徙路线。"],
      ["一台家用服务器的用电记录","工程札记","实测表格列出待机、同步文件和建立索引三个阶段的功耗。"]
    ],
    telegram: [
      ["本周开源工具精选","频道更新","本周的社区通讯收录了离线星图、开源字幕编辑器和一款本地笔记搜索工具。"],
      ["社区夜跑活动移至河岸步道","频道更新","沿线设两个补水点，终点的公共储物柜延长开放至晚十点。"]
    ],
    bluesky: [
      ["A field notebook for the night sky","新动态","An observer pairs pencil sketches with notes on cloud cover and visibility."],
      ["An illustrated guide to coastal plants","新动态","A field artist records leaf shapes and flowering times on the dunes."]
    ],
    mastodon: [
      ["A public timeline for local astronomy clubs","新动态","Local clubs share observation nights and equipment sign-ups on one public calendar."],
      ["Sharing captions across local film clubs","新动态","Volunteer editors coordinate subtitle timing and terminology in a shared glossary."]
    ],
    google_news: [
      ["多地科技馆开放夜间观测活动","科技新闻","科技馆延长天文展厅的周末开放时间，游客可在屋顶观测区轮流使用望远镜。"],
      ["城市档案馆公开百年前的航拍图","城市文化","档案馆按街区整理了航拍图，读者可以对照现有路网查看城区变迁。"]
    ],
    gdelt: [
      ["开放数据与城市夜间交通","公共交通","交通研究团队把夜间公交的发车时刻与大型场馆的散场记录放在同一张城市地图上。"],
      ["跨城公交新增铁路换乘站","公共交通","新线路在两座城市的铁路枢纽之间增设四个站点，首班车提前二十分钟。"]
    ]
  };
  const keys = Object.keys(stories);
  const prefs = {sources:keys, take:30, limit:6, threshold:5, comments:true, endpoint:"https://api.deepseek.com",model:"deepseek-flash",
    webhook:false, email:false,wechat:false, smtp:"smtp.qq.com",port:465,platform:"feishu",reddit:"LocalLLaMA, technology",xKeywords:"local AI", xUsers:"orbit_lab",rss:"https://example.org/feed",google:"AI",gdelt:"public transport",telegram:"weekly",bluesky:"orbit.example",mastodon:"sky@example.org"};
  function visible(item) {
    return prefs.sources.includes(item.platform) && item.position<=prefs.take;
  }
  const items = keys.flatMap(platform => stories[platform].map(([title,metric,detail="",comments=[]], index) => ({
    title, metric, platform, position:index+1, rank:index+1, detail, time:"09:30", comments:comments.map((text,n)=>({text,likes:[326,108,92][n]}))
  })));
  const sizes={weibo:50, zhihu:50, bilibili:50, douyin:50, xiaohongshu:30, github:23, hackernews:50};
  for(const [i,item] of items.entries()){
    const total=sizes[item.platform], place=item.rank;
    item.timestamp=Date.now()/1000-i*100;
    if(total && !(item.platform==='github'&&place===2)) {
      item.relative={place,total,basis:`原榜第 ${place} 名 · 参照前 ${total} 条`};
    } else {
      item.rank=null;
      if(item.platform==='reddit'||item.platform==='twitter'){
        const reddit=item.platform==='reddit';
        const sample=reddit?[[3,64,367],[8,29,72],[11,36,53],[21,64,35]]:[[1,45,1204],[4,30,862],[7,45,614],[12,45,408]];
        const [higher,count,metric]=sample[place-1];
        const unit=reddit?'分':'赞';
        item.author=reddit?item.metric:'@orbit_lab';
        item.metric=`${metric.toLocaleString('en-US')} ${unit}`;
        item.relative={place:higher,total:count,basis:`近 30 天 · 发布后 3–6 小时 · ${count} 条中有 ${higher} 条达到 ${metric} ${unit}或以上`};
      }
    }
  }
  const features = [
    ["8 GB 显卡的本地推理实测","B 站 · 知乎 · Reddit","一台家用电脑以 4 位量化模型完成了多轮问答。演示中，部分计算由 CPU 承担。长文本测试显示，上下文长度会明显影响峰值显存。","社区讨论","评论中有人建议把首字延迟和持续生成速度分开记录，以便比较纯显卡和混合推理。"],
    ["演唱会散场增开夜间专线","微博 · 城市生活","两条接驳线路分别通往火车站和大学城。末班车随演出结束时间调整，散场后可从场馆南门前往乘车点。","出行提示","场馆周边的接驳点将按目的地分区排队。"],
    ["山间迎来观星季","小红书 · 抖音","山顶观测点迎来晴朗的周末，几位摄影爱好者分享了他们的轻装方案。","随身装备","短途拍摄可带轻便脚架、红光手电和一件防风外套。"]
  ];
  function pick(platform, label, position) {
    const [title,,body]=stories[platform][position-1];
    return [title,label,body];
  }
  // The preview uses hand-scored examples. Only today's edition follows the controls.
  const candidates = [
    ["bilibili",1,10,"B 站",0], ["weibo",1,9,"微博",1], ["xiaohongshu",1,9,"小红书",2],
    ["weibo",3,8,"微博"], ["twitter",3,8,"X"], ["zhihu",4,8,"知乎"], ["bilibili",5,8,"B 站"],
    ["rss",1,8,"技术周刊"], ["reddit",3,8,"Reddit"], ["douyin",3,7,"抖音"], ["xiaohongshu",6,7,"小红书"],
    ["google_news",2,7,"Google News"], ["github",3,7,"GitHub"], ["hackernews",3,7,"Hacker News"],
    ["bilibili",14,6,"B 站"], ["zhihu",15,6,"知乎"], ["bluesky",2,6,"Bluesky"], ["mastodon",2,6,"Mastodon"],
    ["telegram",1,5,"Telegram"], ["gdelt",1,5,"GDELT"],
    ["bilibili",32,6,"B 站"], ["bilibili",33,6,"B 站"], ["bilibili",34,5,"B 站"],
    ["bilibili",31,5,"B 站"], ["bilibili",35,5,"B 站"],
    ["weibo",9,4,"微博"], ["douyin",11,4,"抖音"], ["xiaohongshu",13,4,"小红书"]
  ];
  function today() {
    const articles=[], counts={};
    for(const [platform,position,score,label,feature] of candidates){
      if(!visible({platform,position})||score<prefs.threshold||(counts[platform]||0)>=prefs.limit)continue;
      counts[platform]=(counts[platform]||0)+1;
      const sources=feature===0?["zhihu","reddit"]:feature===2?["douyin"]:[];
      if(feature!==undefined&&sources.every(key=>prefs.sources.includes(key))&&(feature!==0||prefs.comments)){
        articles.push(features[feature]);
      }else{
        articles.push(pick(platform,label,position));
      }
    }
    return articles;
  }
  const issues = [
    today(),
    [
      pick("weibo","微博",10), pick("gdelt","GDELT",2), pick("bilibili","B 站",8),
      pick("zhihu","知乎",7), pick("xiaohongshu","小红书",9), pick("douyin","抖音",6),
      pick("rss","工程札记",2), pick("weibo","微博",8), pick("bilibili","B 站",7),
      pick("xiaohongshu","小红书",11), pick("zhihu","知乎",10), pick("douyin","抖音",8)
    ],
    [
      pick("bilibili","B 站",3), pick("rss","自然观察手记",3), pick("weibo","微博",6),
      pick("xiaohongshu","小红书",7), pick("zhihu","知乎",2), pick("douyin","抖音",5),
      pick("weibo","微博",15), pick("bilibili","B 站",10), pick("zhihu","知乎",12),
      pick("xiaohongshu","小红书",8), pick("telegram","Telegram",2), pick("douyin","抖音",9)
    ]
  ];
  const history=issues.map((articles,index)=>{
    const d=new Date(); d.setDate(d.getDate()-index); d.setHours(9,30,0);
    return {id:String(index),time:d.toISOString(),title:articles[0]?.[0]||'今日简报'};
  });
  function read(id) {
    const articles=issues[Number(id)];
    const heading="NewsRadar 每日速递";
    const info=articles.length?`示例简报 · ${articles.length} 条精选`:"本期暂无入选内容";
    const html=`<h1>${heading}</h1><blockquote>${info}</blockquote>`+articles.map(([title,source,text,subtitle,body])=>
      `<h3>${title}</h3><p class="byline">${source}</p><p>${text}</p>`+
      (subtitle?`<p><strong>${subtitle}</strong></p><p>${body}</p>`:"")).join("");
    const markdown=[`# ${heading}`,`> ${info}`,...articles.map(([title,...rest])=>
      [`### ${title}`,...rest].join("\n\n"))].join("\n\n");
    return {id,html,markdown};
  }
  window.previewApi = async (action, data) => {
    switch(action) {
      case 'state': return {prefs,stored:{},history};
      case 'refresh': return {items:items.filter(visible).map(i=>prefs.comments?i:{...i,comments:[]}),updated:"09:30"};
      case 'read': return read(data.id);
      case 'save':
        Object.assign(prefs,data.prefs);
        issues[0]=today();
        history[0].title=issues[0][0]?.[0]||'今日简报';
        return {prefs,stored:{},history,digest:null};
      case 'open': window.open('https://github.com/Batch-Li/NewsRadar','_blank','noopener,noreferrer'); break;
    }
  };
})();
