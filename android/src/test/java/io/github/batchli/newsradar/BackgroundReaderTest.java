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
    @Test public void trackingStorageBoundsSnapshotsAndRejectsBrokenCursors() throws Exception {
        JSONObject story=new JSONObject().put("seq",2).put("at",7000).put("title","新进展")
                .put("reference",new JSONObject().put("title","此前通报"));
        JSONArray rows=new JSONArray().put(story);
        JSONObject topic=new JSONObject().put("id","r5").put("query","通报").put("read",2).put("stories",rows);
        JSONObject data=new JSONObject().put("topics",new JSONArray().put(topic));
        String raw=data.toString();
        assertArrayEquals(raw.getBytes(StandardCharsets.UTF_8),ReaderFiles.tracking(raw));
        assertThrows(Exception.class,()->ReaderFiles.tracking(raw+"{}"));
        assertThrows(Exception.class,()->ReaderFiles.tracking(new JSONObject().put("unrelated",true).toString()));
        topic.put("read",-1);
        assertThrows(Exception.class,()->ReaderFiles.tracking(data.toString()));
        topic.put("read",2);
        rows.put(story);
        assertThrows(Exception.class,()->ReaderFiles.tracking(data.toString()));
        assertThrows(Exception.class,()->ReaderFiles.tracking(new String(new char[6*1024*1024+1])));
    }

    private static JSONObject request() throws Exception {
        return new JSONObject().put("messages",new JSONArray().put(new JSONObject().put("content","local text")));
    }

    @Test public void baiduUsesRealtimeRanksAndConstructsSearchLinks() throws Exception {
        OffsetDateTime now=OffsetDateTime.parse("2026-12-30T12:00:00+08:00");
        JSONObject row=new JSONObject().put("word","A & B").put("index",0).put("url","https://example.org/")
                .put("desc","<p>城市博物馆周末延长开放。</p>");
        JSONObject card=new JSONObject().put("typeName","realtime")
                .put("topContent",new JSONArray().put(new JSONObject().put("word","置顶").put("index",0)))
                .put("content",new JSONArray().put(row).put(row).put(new JSONObject().put("word","城市").put("index",2))
                        .put(new JSONObject().put("word","无效").put("index",-1)));
        JSONObject payload=new JSONObject().put("success",true)
                .put("data",new JSONObject().put("cards",new JSONArray().put(card)));
        JSONObject board=PublicCharts.domestic("baidu",payload,now);
        assertFalse(board.getBoolean("snapshot"));
        JSONArray rows=board.getJSONArray("entries");
        assertEquals(2,rows.length());
        assertEquals(1,rows.getJSONObject(0).getInt("rank"));
        assertEquals(3,rows.getJSONObject(1).getInt("rank"));
        assertEquals("https://www.baidu.com/s?wd=A%20%26%20B",rows.getJSONObject(0).getString("url"));
        assertEquals("城市博物馆周末延长开放。",rows.getJSONObject(0).getString("detail"));
        assertNull(PublicCharts.domestic("baidu",payload.put("success","true"),now));
        card.put("typeName","movie");
        assertNull(PublicCharts.domestic("baidu",payload.put("success",true),now));
    }

    @Test public void toutiaoKeepsOnlyCanonicalArticlesAndTopics() throws Exception {
        OffsetDateTime now=OffsetDateTime.parse("2026-12-30T12:00:00+08:00");
        JSONArray data=new JSONArray()
                .put(new JSONObject().put("Title","话题").put("Url","https://www.toutiao.com/trending/12/?from=hot"))
                .put(new JSONObject().put("Title","文章").put("Url","https://www.toutiao.com/article/34#link").put("ClusterIdStr","56"))
                .put(new JSONObject().put("Title","补全话题").put("ClusterIdStr","7722066651323269683"))
                .put(new JSONObject().put("Title","重复文章").put("Url","https://www.toutiao.com/article/34/"))
                .put(new JSONObject().put("Title","伪造域名").put("Url","https://www.toutiao.com.invalid/article/56"))
                .put(new JSONObject().put("Title","错误路径").put("Url","https://www.toutiao.com/redirect/78").put("ClusterIdStr","1/2"));
        JSONObject payload=new JSONObject().put("status","success").put("data",data).put("fixed_top_data",data);
        JSONArray rows=PublicCharts.domestic("toutiao",payload,now).getJSONArray("entries");
        assertEquals(3,rows.length());
        assertEquals("https://www.toutiao.com/trending/12/",rows.getJSONObject(0).getString("url"));
        assertEquals("https://www.toutiao.com/article/34/",rows.getJSONObject(1).getString("url"));
        assertEquals("https://www.toutiao.com/trending/7722066651323269683/",rows.getJSONObject(2).getString("url"));
        assertEquals(3,rows.getJSONObject(2).getInt("rank"));
        assertNull(PublicCharts.domestic("toutiao",payload.put("status","failed"),now));
        assertNull(PublicCharts.domestic("toutiao",payload.put("status","success").put("data",new JSONArray()),now));
    }

    @Test public void upgradesOnlyTheOldPresetAndIncludesBothBoardsInEditions() throws Exception {
        JSONObject prefs=new JSONObject().put("sources",new JSONArray()
                .put("weibo").put("zhihu").put("bilibili").put("douyin").put("retired")
                .put("twitter").put("reddit").put("github").put("hackernews"))
                .put("publicFeeds",new JSONArray()).put("github","owner/repo");
        assertTrue(ReaderStore.upgradeSources(prefs));
        assertFalse(ReaderStore.upgradeSources(prefs));
        assertEquals("owner/repo",prefs.getString("github"));
        assertEquals("[\"weibo\",\"zhihu\",\"bilibili\",\"douyin\",\"baidu\",\"toutiao\",\"hackernews\"]",
                LocalEdition.sources(prefs).toString());
        JSONObject baidu=board("baidu","城市博物馆");
        baidu.getJSONArray("entries").getJSONObject(0).put("url","https://www.baidu.com/s?wd=museum");
        JSONObject toutiao=board("toutiao","图书馆夜读");
        toutiao.getJSONArray("entries").getJSONObject(0).put("url","https://www.toutiao.com/article/34/");
        JSONArray boards=new JSONArray().put(baidu).put(toutiao).put(board("retired","旅行"));
        long now=Instant.parse("2026-01-01T04:15:00Z").toEpochMilli();
        String text=LocalEdition.select(boards,prefs,new JSONObject(),now).markdown("晨报","2026-01-01");
        assertTrue(text.contains("[百度 · 相关搜索]"));
        assertTrue(text.contains("[今日头条 · 原文]"));
        assertFalse(text.contains("旅行"));
    }

    @Test public void filtersOldSelectionsWithoutSubscribingUsersToOtherSources() throws Exception {
        JSONObject prefs=new JSONObject();
        assertTrue(ReaderStore.upgradeSources(prefs));
        assertEquals("[\"weibo\",\"zhihu\",\"bilibili\",\"douyin\",\"baidu\",\"toutiao\",\"twitter\",\"reddit\",\"github\",\"hackernews\"]",
                LocalEdition.sources(prefs).toString());
        prefs.put("sources",new JSONArray().put("rss").put("retired").put("github"));
        assertTrue(ReaderStore.upgradeSources(prefs));
        assertEquals("[\"rss\",\"github\"]",prefs.getJSONArray("sources").toString());
        assertFalse(ReaderStore.upgradeSources(prefs));
        prefs.put("sources",new JSONArray().put("retired"));
        assertTrue(ReaderStore.upgradeSources(prefs));
        assertEquals(0,LocalEdition.sources(prefs).length());
        assertFalse(ReaderStore.upgradeSources(prefs));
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
        assertEquals("https://www.baidu.com/s?tn=news&word=A%20%26%20B",PlatformSearch.address("baidu","A & B"));
        assertEquals("https://so.toutiao.com/search?keyword=A%20%26%20B&pd=information&dvpf=pc",
                PlatformSearch.address("toutiao","A & B"));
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
        assertThrows(ReaderStore.Notice.class,()->ReaderFiles.library(data.getJSONObject("library")));
        JSONObject filtered=parse(data).getJSONObject("library").getJSONArray("follows").getJSONObject(0);
        assertEquals("[\"weibo\",\"zhihu\"]",filtered.getJSONArray("sites").toString());
        sites.put(0,"other").put(1,"other");
        filtered=parse(data).getJSONObject("library").getJSONArray("follows").getJSONObject(0);
        assertFalse(filtered.has("sites"));
        assertEquals("航天",filtered.getString("keyword"));
    }

    @Test public void searchPermissionsStayLocalEvenWithAllSevenSites() throws Exception {
        JSONObject data=backup(), library=data.getJSONObject("library");
        JSONArray sites=new JSONArray().put("weibo").put("zhihu").put("bilibili").put("douyin")
                .put("baidu").put("toutiao").put("cctv");
        library.getJSONArray("follows").put(new JSONObject().put("keyword","科学").put("sites",sites))
                .put(new JSONObject().put("keyword","旧关注").put("active",true));
        JSONObject parsed=parse(data);
        JSONArray local=parsed.getJSONObject("library").getJSONArray("follows");
        assertEquals(sites.toString(),local.getJSONObject(0).getJSONArray("sites").toString());
        assertFalse(local.getJSONObject(1).has("sites"));
        JSONArray restored=ReaderFiles.importedLibrary(parsed).getJSONArray("follows");
        assertEquals("科学",restored.getJSONObject(0).getString("keyword"));
        assertFalse(restored.getJSONObject(0).has("sites"));
        assertFalse(restored.getJSONObject(1).has("active"));
    }

    @Test public void searchBookmarksKeepOnlyDirectNewsArticles() throws Exception {
        JSONObject data=backup();
        JSONObject item=new JSONObject().put("id","l1").put("platform","baidu").put("saved",true)
                .put("url","https://baijiahao.baidu.com/s?id=123").put("title","航天").put("firstSeen",1000)
                .put("updatedAt",2000).put("status","direct");
        data.getJSONObject("library").getJSONArray("items").put(item);
        assertTrue(parse(data).has("library"));
        item.put("url","https://www.baidu.com/link?url=redirect");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("url","https://baijiahao.baidu.com/s?id=123&from=search");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("platform","toutiao").put("url","https://www.toutiao.com/article/123");
        assertTrue(parse(data).has("library"));
        item.put("url","https://www.toutiao.com/trending/123/");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("public",true);
        assertTrue(parse(data).has("library"));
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

    @Test public void preservesArchivedBookmarksAndValidatesTheirAddresses() throws Exception {
        JSONObject data=backup();
        JSONObject item=new JSONObject().put("id","l1").put("platform","archive").put("saved",true)
                .put("url","https://example.org/story").put("title","旧收藏").put("firstSeen",1000)
                .put("updatedAt",2000).put("status","cached");
        data.getJSONObject("library").getJSONArray("items").put(item);
        JSONObject saved=parse(data).getJSONObject("library").getJSONArray("items").getJSONObject(0);
        assertEquals("https://example.org/story",saved.getString("url"));
        assertTrue(saved.getBoolean("saved"));
        item.put("url","file:///invalid");
        assertThrows(ReaderStore.Notice.class,()->parse(data));
        item.put("url","https://other@example.org/story");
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
