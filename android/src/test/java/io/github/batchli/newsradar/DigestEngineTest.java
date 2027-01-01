// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.junit.Assert.*;

public class DigestEngineTest {
    private JSONObject input(String... titles) throws Exception {
        JSONArray entries=new JSONArray();
        for(int i=0; i<titles.length; i++)
            entries.put(new JSONObject().put("source","平台"+i).put("title",titles[i])
                    .put("url","https://example.org/item/"+i));
        return new JSONObject().put("items",entries).put("threshold",5).put("limit",6);
    }

    private static JSONObject candidate(int[] ids,String title,String summary) throws Exception {
        return new JSONObject().put("ids",new JSONArray(ids)).put("title",title)
                .put("summary",summary).put("score",8);
    }

    private static String result(int[] ids,String title,String summary) throws Exception {
        JSONObject item=candidate(ids,title,summary);
        return new JSONObject().put("items",new JSONArray().put(item).put(item)).toString();
    }

    @Test public void combinesDuplicatesAndDoesNotSendLinks() throws Exception {
        JSONObject data=input("城市博物馆延长夜间开放时间","城市博物馆延长夜间开放时间！","博物馆周末延长开放至晚九点");
        String text=DigestEngine.generate(data,(prompt,batch)->{
            assertEquals(2,batch.length());
            assertFalse(batch.toString().contains("example.org"));
            assertFalse(batch.toString().contains("平台"));
            return result(new int[]{0,1,9},"博物馆延长开放","周末延长至晚九点。");
        },message->{});
        assertTrue(text.contains("入选 1"));
        assertTrue(text.contains("平台0") && text.contains("平台1") && text.contains("平台2"));
    }

    @Test public void sameSupportingSentenceAppearsOnceWithBothSourcesRetained() throws Exception {
        String first="博物馆新展厅向观众开放", second="图书馆新增周末阅读专场";
        String note="进入场馆前需通过官方网站预约并在入口出示有效证件。";
        JSONObject request=input(first,second);
        for (int i=0;i<2;i++) request.getJSONArray("items").getJSONObject(i).put("detail",note);
        String text=DigestEngine.generate(request,(prompt,batch)->new JSONObject().put("items",
                new JSONArray().put(candidate(new int[]{0},first,note))
                        .put(candidate(new int[]{1},second,note))).toString(),message->{});
        assertEquals(1,text.split(Pattern.quote(note),-1).length-1);
        assertTrue(text.contains("item/0)") && text.contains("item/1)"));
        assertTrue(text.contains(first) && text.contains(second));
    }

    @Test public void labelsBaiduSearchAndToutiaoArticleInMergedStory() throws Exception {
        JSONObject data=input("城市博物馆夜间开放","城市博物馆夜间开放");
        JSONArray items=data.getJSONArray("items");
        items.getJSONObject(0).put("source","百度").put("url","https://www.baidu.com/s?wd=museum");
        items.getJSONObject(1).put("source","今日头条").put("url","https://www.toutiao.com/article/34/");
        String text=DigestEngine.generate(data,(prompt,batch)->result(new int[]{0},"城市博物馆夜间开放",""),m->{});
        assertTrue(text.contains("[百度 · 相关搜索 · 8 分](https://www.baidu.com/s?wd=museum)"));
        assertTrue(text.contains("[今日头条 · 原文](https://www.toutiao.com/article/34/)"));
    }

    @Test public void separatesUnrelatedEventsAndRejectsInventedNumbers() throws Exception {
        String text=DigestEngine.generate(input("ExampleApp出现短暂故障","ExampleApp发布使用量报告"),
                (prompt,batch)->result(new int[]{0,1},"故障和使用量","两者相关。"),m->{});
        assertTrue(text.contains("入选 2"));
        assertFalse(text.contains("两者相关"));
        String corrected=DigestEngine.generate(input("图书馆开放夜间自习室"),
                (prompt,batch)->result(new int[]{0},"开放自习室","新增 800 个座位。"),m->{});
        assertFalse(corrected.contains("800"));
    }

    @Test public void keepsNewDetailsWithoutRepeatingAHeadlineClause() throws Exception {
        String title="城市博物馆延长开放时间 周末夜间增设两场讲解";
        String detail="周末夜间增设两场讲解，需提前预约。";
        String text=DigestEngine.generate(input(title+"，需提前预约"),(prompt,batch)->
                result(new int[]{0},title,detail),m->{});
        assertTrue(text.contains("## 城市博物馆延长开放时间\n\n"+detail));
        String report="网传"+title;
        text=DigestEngine.generate(input(report),(prompt,batch)->result(new int[]{0},report,detail),m->{});
        assertTrue(text.contains("## "+report));
    }

    @Test public void oneRequestForStandardChartsAndCancellationBeforeModel() throws Exception {
        String[] titles=new String[130];
        for(int i=0;i<titles.length;i++)titles[i]="城市交通线路"+i;
        AtomicInteger calls=new AtomicInteger();
        DigestEngine.Model model=(prompt,batch)->{
            calls.incrementAndGet();
            assertEquals(130,batch.length());
            return result(new int[]{0},"交通线路","道路开通。");
        };
        DigestEngine.generate(input(titles),model,m->{});
        assertThrows(InterruptedException.class,()->DigestEngine.generate(input(titles),model,m->{
            throw new InterruptedException();
        }));
        assertEquals(1,calls.get());
    }

    @Test public void groupsByEvidenceAndPreservesEverySourceLink() throws Exception {
        JSONObject data=input("城市博物馆延长开放时间","城市博物馆延长开放时间！","公交站迁至南门");
        JSONArray items=data.getJSONArray("items");
        items.getJSONObject(0).put("source","微博").put("url","https://s.weibo.com/weibo?q=museum");
        items.getJSONObject(1).put("source","微博").put("url","https://weibo.com/a/123")
            .put("detail","周末增设 3 场讲解，需提前预约。 https://example.invalid/hidden")
            .put("time","18:37");
        String text=DigestEngine.generate(data.put("edition","晨报"),(prompt,batch)->{
            assertEquals(2,batch.length());
            assertTrue(batch.getJSONObject(0).getString("detail").contains("增设 3 场讲解"));
            assertFalse(batch.toString().contains("微博"));
            assertFalse(batch.toString().contains("18:37"));
            assertFalse(batch.toString().contains("example.invalid"));
            return "{\"items\":[{\"id\":1,\"score\":9,\"title\":\"公交站迁至南门\",\"summary\":\"公交站迁至南门。\"},"
                + "{\"id\":0,\"score\":8,\"title\":\"城市博物馆延长开放时间\",\"summary\":\"周末增设 3 场讲解，需提前预约。\"}]}";
        },m->{});
        assertTrue(text.startsWith("# 晨报\n"));
        assertTrue(text.contains("入选 2"));
        assertTrue(text.contains("## 重点\n\n### 城市博物馆延长开放时间\n\n周末增设 3 场讲解"));
        assertTrue(text.contains("## 短讯\n\n### 公交站迁至南门"));
        assertTrue(text.indexOf("## 重点")<text.indexOf("## 短讯"));
        assertTrue(text.contains("[微博 1 · 相关搜索 · 8 分](https://s.weibo.com/weibo?q=museum)"));
        assertTrue(text.contains("[微博 2 · 原文](https://weibo.com/a/123)"));
        assertEquals(text.indexOf("公交站迁至南门"),text.lastIndexOf("公交站迁至南门"));
    }

    @Test public void usesTranslationsForGroupingButNotAsNewFacts() throws Exception {
        JSONObject data=input("City library opens a new reading room","市图书馆开放新阅览室","市图书馆举办读书会");
        data.getJSONArray("items").getJSONObject(0).put("translated","市图书馆开放新阅览室");
        data.getJSONArray("items").getJSONObject(2).put("translated","市图书馆开放 30 间阅览室");
        String text=DigestEngine.generate(data.put("edition","晚报"),(prompt,batch)->{
            assertEquals(2,batch.length());
            assertEquals("市图书馆开放新阅览室",batch.getJSONObject(0).getString("translated"));
            assertFalse(batch.getJSONObject(1).has("translated"));
            return result(new int[]{0},"市图书馆开放新阅览室","新阅览室在市图书馆开放。");
        },m->{});
        assertTrue(text.startsWith("# 晚报\n"));
        assertTrue(text.contains("入选 1"));
        assertFalse(text.contains("## 重点"));
        assertTrue(text.contains("平台0")&&text.contains("平台1"));
        assertFalse(text.contains("平台2"));
    }

    @Test public void excludesInventedAttributionAndNumbersFromOtherStories() throws Exception {
        JSONObject data=input("网传公园将暂停开放","新增 40 条公交线路");
        String text=DigestEngine.generate(data,(prompt,batch)->
            result(new int[]{0,80},"官方确认公园将暂停开放","将持续 40 天。"),m->{});
        assertTrue(text.startsWith("# 每日简报\n"));
        assertTrue(text.contains("网传公园将暂停开放"));
        assertFalse(text.contains("官方"));
        assertFalse(text.contains("40"));
        assertFalse(text.contains("平台1"));
        assertFalse(text.contains("## 重点"));
    }

    @Test public void usesPublicExcerptWhenTheModelOnlyRepeatsAHeadline() throws Exception {
        JSONObject request=input("图书馆延长开放时间");
        request.getJSONArray("items").getJSONObject(0).put("detail","图书馆延长开放时间。周末增设夜间自习区。");
        String text=DigestEngine.generate(request,(prompt,batch)->
            result(new int[]{0},"图书馆延长开放时间","图书馆延长开放时间。"),m->{});
        assertTrue(text.contains("## 重点\n\n### 图书馆延长开放时间\n\n周末增设夜间自习区。"));
        assertFalse(text.contains("## 短讯"));
    }

    private static Set<String> numbers(String text) {
        Set<String> values=new HashSet<>();
        Matcher matcher=Pattern.compile("\\d+(?:\\.\\d+)?").matcher(text);
        while (matcher.find()) values.add(matcher.group());
        return values;
    }

    /** Synthetic candidates replayed at Model.complete. No live model or source requests. */
    @Test public void replaysCitationsAgainstBatchNumberCheck() throws Exception {
        String library="市图书馆开设夜间自习区", seats="夜间自习区新增 80 个座位。";
        String booking="市图书馆公布夜间预约规则", hours="每人可预约 2 小时。";
        String sports="市体育馆增设 12 片球场", rumor="网传公园将暂停开放";
        JSONObject request=input(library,library+"！",booking,sports,rumor);
        JSONArray rows=request.getJSONArray("items");
        rows.getJSONObject(1).put("detail",seats);
        rows.getJSONObject(2).put("detail",hours);

        String single="新增 80 个座位。", combined="新增 80 个座位，"+hours, borrowed="新增 12 个座位，"+hours;
        String full=library+"｜"+combined, excerpt=library+"｜"+seats;
        int[] one={0}, both={0,1}, park={3};
        // Links are original row indices. The first two rows become topic 0.
        record Trial(String name,int[] ids,String title,String summary,String expected,String links) {}
        Trial[] cases={
            new Trial("单个编号",one,library,single,library+"｜"+single,"01"),
            new Trial("两个编号",both,library,combined,full,"012"),
            new Trial("编号倒序",new int[]{1,0},library,combined,full,"201"),
            new Trial("漏引预约规则",one,library,combined,excerpt,"01"),
            new Trial("借用球场数",both,library,borrowed,excerpt,"012"),
            new Trial("虚增座位",both,library,"新增 800 个座位，"+hours,excerpt,"012"),
            new Trial("虚增时长",both,library,"新增 80 个座位，每人可预约 9 小时。",excerpt,"012"),
            new Trial("数值互换",both,library,"新增 2 个座位，每人可预约 80 小时。",excerpt,"012"),
            new Trial("多引球场编号",new int[]{0,1,2},library,borrowed,excerpt,"0123"),
            new Trial("新增归因",both,library,"官方确认"+combined,excerpt,"012"),
            new Trial("无据分句",both,library,"新增 80 个座位，周末面向游客发放纪念品。",excerpt,"012"),
            new Trial("抹去限定",park,"公园将暂停开放","",rumor,"4"),
            new Trial("无摘录可补",park,rumor,"施工期间禁止通行。",rumor,"4")
        };
        System.out.println("\n样本\t编号\t固定候选\t整批查数\t预期\t端侧输出\t原始行号");
        for (Trial c:cases) {
            Set<String> batchNumbers=new HashSet<>();
            String text=DigestEngine.generate(request,(prompt,batch)->{
                String[] titles={library,booking,sports,rumor}, details={seats,hours,"",""};
                assertEquals(titles.length,batch.length());
                for (int i=0;i<batch.length();i++) {
                    JSONObject row=batch.getJSONObject(i);
                    assertEquals(i,row.getInt("id"));
                    assertEquals(titles[i],row.getString("title"));
                    assertEquals(details[i],row.optString("detail"));
                    batchNumbers.addAll(numbers(row.getString("title")+" "+row.optString("detail")));
                }
                return new JSONObject().put("items",new JSONArray().put(candidate(c.ids,c.title,c.summary))).toString();
            },m->{});
            String body=text.substring(text.indexOf("### ")+4,text.indexOf("\n\n- [")).replace("\n\n","｜");
            StringBuilder links=new StringBuilder();
            Matcher link=Pattern.compile("\\]\\(https://example.org/item/(\\d+)\\)").matcher(text);
            while (link.find()) links.append(link.group(1));
            String raw=c.title+(c.summary.isEmpty()?"":"｜"+c.summary);
            boolean allowed=batchNumbers.containsAll(numbers(raw));
            System.out.println(String.join("\t",c.name,new JSONArray(c.ids).toString(),raw,
                    allowed?"放行":"拦截",c.expected,body,links));
            assertEquals(c.name,c.links,links.toString());
            assertEquals(c.name,c.expected,body);
            assertTrue(c.name,text.contains(c.expected.contains("｜")?"## 重点\n":"## 短讯\n"));
        }
        JSONObject invalid=candidate(new int[]{99},library,combined);
        DigestEngine.Failure failure=assertThrows(DigestEngine.Failure.class,()->DigestEngine.generate(
                request,(prompt,batch)->new JSONObject().put("items",new JSONArray().put(invalid)).toString(),m->{}));
        assertTrue(failure.getMessage().contains("没有入选条目"));
        System.out.println("编号越界\t[99]\t"+full+"\t—\t没有入选条目\t"+failure.getMessage()+"\t—");
    }

    @Test public void checksUnitsAcrossRewordedRailReports() throws Exception {
        String title="市郊铁路开通运营", length="新线全长 12 公里。";
        JSONObject request=input(title,"市郊铁路公布开行方案","市郊铁路客流数据公布","机场快线公布客流数据");
        String[] details={length+"单程运行 2 小时。","全日开行 12 趟列车。",
                "市郊铁路日均客流达到 3.8 万人次。周末客流增长 6.5%。","机场快线日均客流达到 9 万人次。"};
        for (int i=0;i<details.length;i++) request.getJSONArray("items").getJSONObject(i).put("detail",details[i]);
        int[] route={0,1,2};
        String[] valid={"新线全长 12 千米。","单程运行 2 个小时。","周末客流增长 ６．５％。",
                "全日开行 12 趟列车，新线全长 12 公里。","日均客流达到 3.8 万人次。"};
        String[] conflicts={"新线全长 12 米。","单程运行 2 分钟。","周末客流增长 6.5 个百分点。",
                "市郊铁路日均客流达到 3.8 亿人次。","市郊铁路日均客流达到 3.8 万人。"};
        for (String summary:valid) assertEquals(summary,replaySummary(request,route,title,summary));
        for (String summary:conflicts) assertEquals(summary,length,replaySummary(request,route,title,summary));
        int[] bothLines={0,1,2,3};
        String combined="市郊铁路日均客流达到 3.8 万人次，机场快线日均客流达到 9 万人次。";
        assertEquals(combined,replaySummary(request,bothLines,title,combined));
        assertEquals(length,replaySummary(request,bothLines,title,"市郊铁路日均客流达到 9 万人次。"));
    }

    @Test public void distinguishesAreaAndPackageCountsButAllowsSharedSubjects() throws Exception {
        String title="滨海公园公布养护数据", first="滨海公园完成绿化 16 公顷，清运废料 35 袋。";
        JSONObject request=input(title,"滨海公园组织清洁活动");
        request.getJSONArray("items").getJSONObject(0).put("detail",first);
        request.getJSONArray("items").getJSONObject(1).put("detail","滨海公园志愿者收集垃圾 8 袋。");
        int[] both={0,1};
        String rewritten="滨海公园完成绿化 16 公顷，志愿者收集垃圾 8 袋。";
        assertEquals(rewritten,replaySummary(request,both,title,rewritten));
        assertEquals(first,replaySummary(request,both,title,"滨海公园完成绿化 16 平方米。"));
        assertEquals(first,replaySummary(request,both,title,"滨海公园清运废料 35 吨。"));
    }

    @Test public void tiesEachCompetingValueToItsOwnClauseAndSourceSentence() throws Exception {
        String title="公园增设观景台", first="滨海公园东区本周新增 12 个观景台。";
        JSONObject request=input(title,"园区开放人工湖步道");
        request.getJSONArray("items").getJSONObject(0).put("detail",first+"滨海公园南区本周新增 5 个观景台。");
        request.getJSONArray("items").getJSONObject(1).put("detail","滨海公园西区本周新增 8 个观景台。");
        int[] both={0,1};
        String rewritten="滨海公园西区新增 8 个观景台，滨海公园东区新增 12 个观景台。";
        assertEquals(rewritten,replaySummary(request,both,title,rewritten));
        // Different report, different sentence in the same report, missing subject, joint claim.
        String[] ambiguous={"滨海公园东区本周新增 8 个观景台。","滨海公园东区本周新增 5 个观景台。",
                "本周新增 8 个观景台。","滨海公园东区和滨海公园西区分别新增 12 个和 8 个观景台。"};
        for (String summary:ambiguous) assertEquals(summary,first,replaySummary(request,both,title,summary));
    }

    @Test public void keepsRateAliasesButRejectsSubstitutedDenominators() throws Exception {
        String title="活动中心更新收费和借用规定";
        record Sample(String source,String equivalent,String substituted) {}
        Sample[] samples={
            new Sample("场地每小时收费 45 元。","场地收费 45 元/小时。","场地每分钟收费 45 元。"),
            new Sample("展柜的月租金为 260 元。","展柜每月租金为 260 元。","展柜的年租金为 260 元。"),
            new Sample("物品托运每千克收费 8 元。","物品托运每公斤收费 8 元。","物品托运每市斤收费 8 元。"),
            new Sample("球拍最长借用期限为 3 周。","球拍最长借用期限为 3 个星期。","球拍最长借用期限为 3 个月。"),
            new Sample("馆内电费按 2 元/千瓦时收取。","馆内电费按 2 元/度电收取。","馆内电费按 2 元/小时收取。")
        };
        int[] one={0};
        for (Sample sample:samples) {
            JSONObject request=input(title);
            request.getJSONArray("items").getJSONObject(0).put("detail",sample.source);
            assertEquals(sample.equivalent,replaySummary(request,one,title,sample.equivalent));
            assertEquals(sample.source,replaySummary(request,one,title,sample.substituted));
        }
    }

    @Test public void distinguishesRejoinedPhrasesFromTransferredValues() throws Exception {
        String title="林海剧院恢复售票", first="林海剧院恢复运营，上周售出戏票 680 张。";
        JSONObject request=input(title,"星湖剧院发布演出周报");
        request.getJSONArray("items").getJSONObject(0).put("detail",first);
        request.getJSONArray("items").getJSONObject(1).put("detail","星湖剧院售出戏票 530 张。");
        int[] both={0,1};
        String joined="林海剧院售出戏票 680 张，星湖剧院售出戏票 530 张。";
        assertEquals(joined,replaySummary(request,both,title,joined));
        assertEquals(first,replaySummary(request,both,title,"林海剧院售出戏票 530 张。"));
        assertEquals(first,replaySummary(request,both,title,"两家剧院分别售出戏票 530 张和 680 张。"));
    }

    @Test public void skipsDuplicateLeadsAndKeepsShortNewConditions() throws Exception {
        String title="城市图书馆周末延长夜间阅览室开放时间";
        JSONObject request=input(title);
        JSONObject row=request.getJSONArray("items").getJSONObject(0);
        row.put("detail",title+"，需预约。");
        assertEquals("需预约。",replaySummary(request,new int[]{0},title,title+"。"));
        String extra="每人只可预约一个时段。";
        row.put("detail",title+"。此事引发广泛关注。"+extra);
        assertEquals(extra,replaySummary(request,new int[]{0},title,""));
        assertEquals(extra,replaySummary(request,new int[]{0},title,title+"。"+extra+extra));
    }

    @Test public void addsAnExplicitEarlierEventOnlyWhenItIsCited() throws Exception {
        String title="南山图书馆恢复夜间开放", current="周五起开放至晚上九点。";
        String prior="南山图书馆此前因设备检修暂停夜间开放";
        JSONObject request=input(title,prior,"南山图书馆此前暂停少儿借阅");
        request.getJSONArray("items").getJSONObject(0).put("detail",current);
        assertEquals(current,replaySummary(request,new int[]{0},title,current));
        assertEquals(current,replaySummary(request,new int[]{0,2},title,current));
        assertEquals(current+prior+"。",replaySummary(request,new int[]{1,0},title,current));
        String text=DigestEngine.generate(request,(prompt,batch)->{
            assertEquals(3,batch.length());
            assertFalse(batch.toString().contains("example.org"));
            assertFalse(batch.toString().contains("平台"));
            return result(new int[]{0,1},title,current);
        },m->{});
        assertTrue(text.contains("平台0") && text.contains("平台1"));
        assertFalse(text.contains("平台2"));
    }

    @Test public void retainsTheSpeakerAndDistinguishesPlansFromCompletion() throws Exception {
        String title="市交通局公布桥梁维修进度";
        JSONObject request=input(title);
        String pending="市交通局表示，西桥尚未恢复通车。";
        JSONObject row=request.getJSONArray("items").getJSONObject(0);
        row.put("detail",pending);
        assertEquals(pending,replaySummary(request,new int[]{0},title,"西桥已经恢复通车。"));
        assertEquals(pending,replaySummary(request,new int[]{0},title,"西桥尚未恢复通车。"));
        String planned="施工单位计划下周完成桥面铺装。";
        row.put("detail",planned);
        assertEquals(planned,replaySummary(request,new int[]{0},title,"施工单位下周完成桥面铺装。"));
        String report=DigestEngine.generate(input("西桥计划下周开放通行"),(prompt,batch)->
                result(new int[]{0},"西桥下周开放通行",""),m->{});
        assertTrue(report.contains("### 西桥计划下周开放通行\n"));
    }

    @Test public void retainsMergedSourcesWithoutCopyingTruncatedContext() throws Exception {
        String title="海港轮渡恢复通航", fact="乘客须提前到码头检票。";
        String history="此前，海港轮渡因大雾停航。";
        JSONObject request=input(title,title+"！");
        JSONArray rows=request.getJSONArray("items");
        rows.getJSONObject(0).put("detail",fact);
        rows.getJSONObject(1).put("detail",history);
        String text=DigestEngine.generate(request,(prompt,batch)->{
            assertEquals(1,batch.length());
            return result(new int[]{0},title,fact);
        },m->{});
        assertTrue(text.contains(fact+history));
        assertTrue(text.contains("平台0") && text.contains("平台1"));
        rows.getJSONObject(0).put("detail",fact+"沿线码头".repeat(42)+"。此前，轮渡因大雾停航，"+"后续安排".repeat(30));
        JSONObject clipped=new JSONObject().put("items",new JSONArray().put(rows.getJSONObject(0)))
                .put("limit",6).put("threshold",5);
        assertEquals(fact,replaySummary(clipped,new int[]{0},title,fact));
    }

    @Test public void prefersCurrentFactsAndNeverInventsAHistory() throws Exception {
        String title="西桥恢复通行", fact="公交线路恢复原线行驶。";
        String history="此前，西桥因桥面结冰临时封闭。";
        JSONObject request=input(title);
        JSONObject row=request.getJSONArray("items").getJSONObject(0);
        row.put("detail",history+fact);
        assertEquals(fact+history,replaySummary(request,new int[]{0},title,""));
        assertEquals(fact+history,replaySummary(request,new int[]{0},title,fact));
        assertEquals(fact+history,replaySummary(request,new int[]{0},title,fact+history));
        row.put("detail",fact);
        assertEquals(fact,replaySummary(request,new int[]{0},title,"此前，公交线路恢复原线行驶。"));
        String brief=DigestEngine.generate(input(title),(prompt,batch)->
                result(new int[]{0},title,history),m->{});
        assertTrue(brief.contains("## 短讯"));
        assertFalse(brief.contains("桥面结冰"));
    }

    private static String replaySummary(JSONObject request,int[] ids,String title,String summary) throws Exception {
        JSONObject response=new JSONObject().put("items",new JSONArray().put(candidate(ids,title,summary)));
        String text=DigestEngine.generate(request,(prompt,batch)->response.toString(),m->{});
        String prefix="### "+title+"\n\n";
        assertTrue(text.contains(prefix));
        String actual=text.substring(text.indexOf(prefix)+prefix.length(),text.indexOf("\n\n- ["));
        System.out.println(title+"\t"+new JSONArray(ids)+"\t"+summary+"\t"+actual);
        return actual;
    }
}
