// Fictional example content for the public static preview.
(() => {
  const stories = {
    weibo: [
      ["城市夜间公交加开演唱会散场专线", "热度 128.6 万", "周末演出结束后，场馆周边新增两条夜间接驳线路。沿途停靠火车站和大学城，末班车时间随演出结束时间调整。", ["希望线路图标上各个出口，散场时会方便很多。", "从南门出来就能到接驳点。"]],
      ["山野观星季迎来首个晴朗周末", "热度 84.6 万"],
      ["图书馆把借书点搬到了地铁站", "热度 61.3 万"],
      ["社区旧物修理铺重新开张", "热度 47.5 万"],
      ["海边城市开放环湾骑行道", "热度 38.9 万"]
    ],
    zhihu: [
      ["开源模型在 8 GB 显卡上的实际表现", "96 万热度", "讨论集中在量化精度、上下文长度与生成速度。有人把同一份文档交给几个模型，对比首字延迟和连续对话体验。", ["最好也记录一下长文本场景下的峰值显存。"]],
      ["城市更新中保留老街的设计思路", "73 万热度"],
      ["一张照片里的银河与星轨", "52 万热度"],
      ["小型团队维护开源软件的经验", "36 万热度"],
      ["骑行通勤的路线选择与装备清单", "21 万热度"]
    ],
    bilibili: [
      ["用一张 8 GB 显卡，在家搭一台 AI 工作站", "播放 92.4 万", "从安装推理工具到完成第一次对话，视频逐步演示了 4 位量化版本的部署过程。作者在第六分钟展示了显存占用和 CPU 负载。", ["把上下文调长以后，显存占用的变化很明显。", "第六分钟的参数表很实用，照着配好了。", "期待纯显卡和混合推理的速度对比。"]],
      ["把一座天文台装进背包里", "播放 68.7 万"],
      ["用旧相机记录一整年的日落", "播放 50.6 万"],
      ["一块木板做成的机械时钟", "播放 29.1 万"],
      ["自制一台桌面墨水屏阅读器", "播放 17.5 万"]
    ],
    douyin: [
      ["延时镜头下的山间云海", "热度 86.2 万", "固定机位拍下了日出前后的云层变化。随着阳光越过山脊，观测站逐渐露出白色的穹顶。"],
      ["下班后的十公里骑行", "热度 75.1 万"],
      ["旧厂房变成社区剧场", "热度 51.3 万"],
      ["手机拍出星空的参数分享", "热度 39.2 万"],
      ["校园里的露天电影节", "热度 26.8 万"]
    ],
    xiaohongshu: [
      ["周末去山顶看星星的轻装清单", "热度 62.8 万", "这份清单按徒步距离分成两套方案。近郊观测带上轻便脚架和红光手电，长线徒步再考虑保温和补给。", ["红光手电很实用，调设备时眼睛舒服很多。"]],
      ["小户型书房的桌面收纳", "热度 40.9 万"],
      ["沿着江边散步的三条路线", "热度 29.7 万"],
      ["在阳台种下一小片香草园", "热度 24.2 万"],
      ["骑车去看清晨六点的海", "热度 18.3 万"]
    ],
    twitter: [
      ["A tiny local model for offline note search", "1,204 赞", "A weekend build using a small embedding model and a local index. The author shares the memory footprint and a collection of sample queries.", ["The offline indexing numbers are especially useful."]],
      ["Building a quiet workstation for local inference", "862 赞"]
    ],
    reddit: [
      ["My 8 GB local inference setup after a week of testing", "r/LocalLLaMA", "A comparison of context sizes on a compact desktop. The author shares measurements for the same prompt across three configurations.", ["Please include prompt processing time in the next run.", "Short contexts worked best on my machine."]],
      ["A pocket-sized night sky tracker", "r/technology"]
    ],
    github: [["orbit-lab / pocket-atlas", "Trending", "An offline sky atlas for small screens."], ["north-lab / paper-index", "Release"]],
    hackernews: [["Show HN: A searchable archive of my reading notes", "439 分"], ["A field guide to SQLite indexes", "308 分"]],
    rss: [["把本地检索的等待时间缩短一半", "技术周刊"], ["重写日志检索工具的这三个月", "工程札记"]],
    telegram: [["本周开源工具精选", "频道更新"]],
    bluesky: [["A field notebook for the night sky", "新动态"]],
    mastodon: [["A public timeline for local astronomy clubs", "新动态"]],
    google_news: [["多地科技馆开放夜间观测活动", "科技新闻"]],
    gdelt: [["开放数据与城市夜间交通", "公共交通"]]
  };
  const keys = Object.keys(stories);
  const prefs = {sources:keys, take:10, limit:3, threshold:5, comments:true, endpoint:"https://api.deepseek.com",model:"deepseek-flash",
    webhook:false, email:false,wechat:false, smtp:"smtp.qq.com",port:465,platform:"feishu",reddit:"LocalLLaMA, technology",xKeywords:"local AI", xUsers:"orbit_lab",rss:"https://example.org/feed",google:"AI",gdelt:"public transport",telegram:"weekly",bluesky:"orbit.example",mastodon:"sky@example.org"};
  const items = keys.flatMap(platform => stories[platform].map(([title,metric,detail="",comments=[]], index) => ({
    title, metric, platform, rank:index+1, detail, time:"09:30", comments:comments.map((text,n)=>({text,likes:[326,108,92][n]}))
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
        const sample=reddit?[[3,64,367],[8,29,72]]:[[1,45,1204],[4,30,862]];
        const [higher,count,metric]=sample[place-1];
        const unit=reddit?'分':'赞';
        item.author=reddit?item.metric:'@orbit_lab';
        item.metric=`${metric.toLocaleString('en-US')} ${unit}`;
        item.relative={place:higher,total:count,basis:`近 30 天 · 发布后 3–6 小时 · ${count} 条中有 ${higher} 条达到 ${metric} ${unit}或以上`};
      }
    }
  }
  const issues = [
    ["8 GB 显卡的本地推理实测","B 站 · 知乎 · Reddit","一台家用电脑以 4 位量化模型完成了多轮问答。演示中，部分计算由 CPU 承担。长文本测试显示，上下文长度会明显影响峰值显存。","社区讨论","评论中有人建议把首字延迟和持续生成速度分开记录，以便比较纯显卡和混合推理。"],
    ["演唱会散场增开夜间专线","微博 · 城市生活","两条接驳线路分别通往火车站和大学城。末班车随演出结束时间调整，散场后可从场馆南门前往乘车点。","出行提示","场馆周边的接驳点将按目的地分区排队。"],
    ["山间迎来观星季","小红书 · 抖音","山顶观测点迎来晴朗的周末，几位摄影爱好者分享了他们的轻装方案。","随身装备","短途拍摄可带轻便脚架、红光手电和一件防风外套。"]
  ];
  const history=issues.map((article,index)=>{
    const d=new Date(); d.setDate(d.getDate()-index); d.setHours(9,30,0);
    return {id:String(index),time:d.toISOString(),title:article[0]};
  });
  function read(id) {
    const articles = [issues[Number(id)],issues[(Number(id)+1)%3]];
    const html="<h1>NewsRadar 每日速递</h1><blockquote>社交平台热点 · 示例简报</blockquote>"+articles.map(([title,source,text,subtitle,body])=>
      '<h3>'+title+'</h3><p class="byline">'+source+'</p><p>'+text+'</p><p><strong>'+subtitle+'</strong></p><p>'+body+'</p>').join("");
    return {id,html,markdown:articles.map(a=>a.join("\n\n")).join("\n\n")};
  }
  window.previewApi = async (action, data) => {
    switch(action) {
      case 'state': return {prefs,stored:{},history};
      case 'refresh': return {items:items.filter(i=>prefs.sources.includes(i.platform)&&(!i.rank||i.rank<=prefs.take)),updated:"09:30"};
      case 'read': return read(data.id);
      case 'save': Object.assign(prefs,data.prefs); return {prefs,stored:{},history};
      case 'open': window.open('https://github.com/Batch-Li/NewsRadar','_blank','noopener,noreferrer'); break;
    }
  };
})();
