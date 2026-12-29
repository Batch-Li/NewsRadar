// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZonedDateTime;
import java.util.HashSet;
import java.util.Set;

import static org.junit.Assert.*;

public class BackgroundReaderTest {
    private static JSONObject request() throws Exception {
        return new JSONObject().put("messages",new JSONArray().put(new JSONObject().put("content","local text")));
    }

    @Test public void xhsReadsOnlyRecentSuccessfulChartsAndBuildsPlatformLinks() throws Exception {
        OffsetDateTime now=OffsetDateTime.parse("2026-12-30T01:40:00+08:00");
        JSONObject row=new JSONObject().put("title","旅行 & 城市").put("rank",2).put("url","https://example.org/");
        JSONObject board=new JSONObject().put("platform","xiaohongshu").put("ok",true)
                .put("fetched_at","2026-12-30T01:24:23.522553317+08:00").put("items",new JSONArray().put(row).put(row));
        JSONObject payload=new JSONObject().put("boards",new JSONArray().put(new JSONObject().put("platform","weibo")).put(board));
        JSONObject result=PublicCharts.xhsBoard(payload,now);
        assertEquals("2026-12-30T01:24:23+08:00",result.getString("time"));
        assertFalse(result.getBoolean("snapshot"));
        assertEquals(1,result.getJSONArray("entries").length());
        JSONObject first=result.getJSONArray("entries").getJSONObject(0);
        assertEquals(2,first.getInt("rank"));
        assertTrue(first.getString("url").startsWith("https://www.xiaohongshu.com/search_result?keyword="));
        assertNull(PublicCharts.xhsBoard(payload,now.plusHours(3)));
        assertNull(PublicCharts.xhsBoard(payload,now.minusHours(1)));
        board.put("ok",false);
        assertNull(PublicCharts.xhsBoard(payload,now));
    }

    @Test public void reservesBeforeDispatchAndSettlesOutOfOrder() throws Exception {
        JSONObject totals=UsageMeter.current("{}","2026-01-01");
        JSONObject cfg=new JSONObject().put("dailyCalls",2).put("inputPrice",1.2).put("outputPrice",2);
        UsageMeter first=UsageMeter.allocate(totals,cfg,request(),false);
        UsageMeter second=UsageMeter.allocate(totals,cfg,request(),true);
        assertThrows(ReaderStore.Notice.class,()->UsageMeter.allocate(totals,cfg,request(),true));
        second.reconcile(totals,new JSONObject().put("prompt_tokens",5).put("completion_tokens",3));
        first.reconcile(totals,new JSONObject().put("input_tokens",15).put("output_tokens",7));
        assertEquals(0,totals.getInt("pending"));
        assertEquals(20,totals.getInt("input"));
        assertEquals(10,totals.getInt("output"));
        assertEquals(0.000044,totals.getDouble("cost"),1e-10);
        assertFalse(totals.toString().contains("local text"));
        JSONObject tomorrow=UsageMeter.current(totals.toString(),"2026-01-02");
        first.reconcile(tomorrow,new JSONObject().put("prompt_tokens",20).put("completion_tokens",5));
        assertEquals(0,tomorrow.getLong("calls"));
        assertEquals(0,tomorrow.getLong("input"));
    }

    @Test public void boundsResponseAndKeepsUnconfirmedReservation() throws Exception {
        JSONObject totals=UsageMeter.current("{}","2026-01-01");
        JSONObject cfg=new JSONObject().put("dailyBudget",0.001);
        assertThrows(ReaderStore.Notice.class,()->UsageMeter.allocate(totals,cfg,request(),false));
        cfg.put("inputPrice",1).put("outputPrice",1);
        JSONObject request=request();
        UsageMeter first=UsageMeter.allocate(totals,cfg,request,false);
        assertTrue(request.getInt("max_tokens")<1000);
        assertTrue(totals.getDouble("cost")<=0.001);
        first.reconcile(totals,null);
        assertEquals(1,totals.getInt("pending"));
        assertThrows(ReaderStore.Notice.class,()->UsageMeter.allocate(totals,cfg,request(),true));
        assertEquals(1,totals.getInt("calls"));
    }

    @Test public void schedulesByLocalWallClockAcrossDaylightSaving() throws Exception {
        ZonedDateTime previous=ZonedDateTime.parse("2026-03-07T08:20:00-05:00[America/New_York]");
        assertEquals("2026-03-08T12:00:00Z",Instant.ofEpochMilli(ReaderJobs.next(previous,"08:00")).toString());
        assertThrows(ReaderStore.Notice.class,()->ReaderJobs.validate(new JSONObject().put("morning",true)
                .put("morningTime","25:00")));
    }

    private static JSONObject board(String platform,String...titles) throws Exception {
        JSONArray rows=new JSONArray();
        for (String title:titles)
            rows.put(new JSONObject().put("title",title).put("rank",rows.length()+1)
                    .put("url","https://s.weibo.com/weibo?q="+rows.length()));
        return new JSONObject().put("time","2026-01-01T12:00:00+08:00").put("platform",platform).put("entries",rows);
    }

    @Test public void onlyUsesEnabledPublicSourcesAndHonorsRulesAndMutes() throws Exception {
        JSONObject prefs=new JSONObject().put("sources",new JSONArray("[\"weibo\",\"github\",\"rss\"]"))
                .put("github","owner/repo").put("publicFeeds",new JSONArray());
        assertEquals("[\"weibo\"]",LocalEdition.sources(prefs).toString());
        JSONArray boards=new JSONArray().put(board("weibo","AI 城市","AI 广告","AI 比赛","AI 城市","AI 测试","音乐","Train"))
                .put(board("github","AI 私有仓库")).put(board("zhihu","AI 未订阅"));
        JSONObject snapshot=new JSONObject().put("follows",new JSONArray()
                .put(new JSONObject().put("keyword","ai"))
                .put(new JSONObject().put("keyword","音乐").put("muted",true)))
                .put("rules",new JSONArray().put(new JSONObject().put("keyword","广告").put("mode","block"))
                        .put(new JSONObject().put("keyword","比赛").put("mode","reduce"))
                        .put(new JSONObject().put("keyword","测试").put("mode","block")));
        long now=Instant.parse("2026-01-01T04:15:00Z").toEpochMilli();
        LocalEdition edition=LocalEdition.select(boards,prefs,snapshot,now);
        String text=edition.markdown("晨报","2026-01-01");
        assertTrue(text.startsWith("# 晨报"));
        assertTrue(text.contains("相关搜索"));
        assertTrue(text.contains("音乐"));
        assertTrue(text.indexOf("比赛")>text.indexOf("音乐"));
        assertFalse(text.contains("广告")||text.contains("私有")||text.contains("未订阅"));
        JSONObject seen=new JSONObject();
        assertEquals("AI 城市",edition.alerts(seen,now));
        assertEquals("",edition.alerts(seen,now+1800_000L));
        assertFalse(seen.toString().contains("城市"));
        assertEquals("",LocalEdition.select(boards,prefs,snapshot,now+86400_000L).markdown("晚报","2026-01-02"));
    }

    @Test public void extractsInlinePublicTextWithoutMarkupOrLinks() throws Exception {
        String body="<feed><entry><title>News</title><link href=\"https://www.reddit.com/r/news/comments/123/story\"/>"
                +"<content>&lt;div class=\"md\"&gt;Public text for summary &lt;script&gt;alert(1)&lt;/script&gt; "
                +"https://example.invalid/?private=1&lt;/div&gt;</content></entry></feed>";
        JSONObject row=PublicCharts.overseas("reddit",body).getJSONArray("entries").getJSONObject(0);
        assertEquals("Public text for summary",row.getString("detail"));
        assertEquals("",PublicCharts.excerpt("<p>Comments</p>"));
    }

    @Test public void searchesOnlyPublicArticlesAndPreservesInlineExcerpts() throws Exception {
        String html="<div class='tright'><span lanmu1='https://news.cctv.com/2026/12/29/ARTI123.shtml' "
                +"lanmu3='web_normal'><a href='link_p.php?ref=private'>展<font>览</font>开幕</a></span>"
                +"<p class='bre'>展览开幕：航天馆增设夜间讲解，游客需提前预约。</p>"
                +"<span class='tim'>发布时间：2026-12-29 12:00:00</span></div>";
        JSONArray hits=NewsSearch.parse(html+html.replace("news.cctv.com","news.cctv.com.invalid"));
        assertEquals(1,hits.length());
        assertEquals("航天馆增设夜间讲解，游客需提前预约。",hits.getJSONObject(0).getString("detail"));
        assertEquals("2026-12-29 12:00:00",hits.getJSONObject(0).getString("published"));
        assertFalse(hits.toString().contains("private"));
        assertThrows(IllegalArgumentException.class,()->NewsSearch.parse("<html>error</html>"));
        assertEquals(0,NewsSearch.parse("没有找到相关网页").length());
        JSONObject data=backup();
        data.getJSONObject("library").getJSONArray("follows").put(new JSONObject().put("keyword","航天").put("active",true));
        assertTrue(parse(data).has("library"));
    }

    @Test public void onlyEnabledPlatformsAndCanonicalVideosAreAccepted() throws Exception {
        assertTrue(PlatformSearch.address("weibo","A & B").endsWith("q=A%20%26%20B"));
        assertThrows(IllegalArgumentException.class,()->PlatformSearch.address("unknown","新闻"));
        String card="<a href='//www.bilibili.com/video/BV123/?p=3'><h3>航天</h3></a>";
        JSONArray rows=PlatformSearch.videos(card+card+card.replace("www.bilibili.com","invalid.example"));
        assertEquals(1,rows.length());
        assertEquals("https://www.bilibili.com/video/BV123",rows.getJSONObject(0).getString("url"));
        JSONObject data=backup();
        JSONArray sites=new JSONArray().put("weibo").put("zhihu");
        data.getJSONObject("library").getJSONArray("follows").put(new JSONObject().put("keyword","航天").put("sites",sites));
        assertTrue(parse(data).has("library"));
        sites.put("other");
        assertThrows(Exception.class,()->parse(data));
    }

    private static JSONObject backup() throws Exception {
        return new JSONObject().put("format","NewsRadar-1")
                .put("library",new JSONObject().put("version",1).put("items",new JSONArray())
                        .put("rules",new JSONArray()).put("follows",new JSONArray()))
                .put("preferences",new JSONObject().put("take",30).put("limit",6).put("threshold",5))
                .put("history",new JSONArray().put(new JSONObject().put("time",1767230400000L)
                        .put("kind","digest").put("markdown","# 每日简报")));
    }

    private static JSONObject parse(JSONObject data) throws Exception {
        return ReaderFiles.parse(new ByteArrayInputStream(data.toString().getBytes(StandardCharsets.UTF_8)));
    }

    @Test public void validatesBackupBeforeApplyingAnyChanges() throws Exception {
        JSONObject data=backup();
        assertEquals("NewsRadar-1",parse(data).getString("format"));
        data.getJSONObject("library").put("key","should not be exported");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        data.getJSONObject("library").remove("key");
        data.getJSONObject("preferences").put("take","30");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        data.getJSONObject("preferences").put("take",30);
        JSONObject item=data.getJSONArray("history").getJSONObject(0);
        item.put("kind","../ai");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("kind","digest").put("time",-1);
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("time",1767230400000L).put("markdown","a".repeat(1_000_001));
        assertThrows(ReaderStore.Notice.class,()->parse(data));
    }

    @Test public void keepsOriginalArchiveIdsAndDeduplicatesByContent() throws Exception {
        assertEquals(ReaderFiles.fingerprint("标题\n正文\n"),ReaderFiles.fingerprint("标题\r\n正文"));
        Set<String> names=new HashSet<>();
        assertEquals("1767230400000-ai",ReaderFiles.freshId(1767230400000L,"digest",names));
        assertEquals("1767230400001-ai",ReaderFiles.freshId(1767230400000L,"digest",names));
        assertEquals("1767230400000-quick",ReaderFiles.freshId(1767230400000L,"quick",names));
    }
}
