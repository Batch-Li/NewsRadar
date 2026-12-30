// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.Assert.*;

public class DigestEngineTest {
    private JSONObject input(String... titles) throws Exception {
        JSONArray entries=new JSONArray();
        for(int i=0; i<titles.length; i++)
            entries.put(new JSONObject().put("source","平台"+i).put("title",titles[i])
                    .put("url","https://example.org/item/"+i));
        return new JSONObject().put("items",entries).put("threshold",5).put("limit",6);
    }

    private static String result(int[] ids,String title,String summary) throws Exception {
        JSONObject item=new JSONObject().put("ids",new JSONArray(ids)).put("title",title)
                .put("summary",summary).put("score",8);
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
}
