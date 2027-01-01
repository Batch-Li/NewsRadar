// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.nio.charset.StandardCharsets;

import static org.junit.Assert.*;

public class SelectionSearchTest {
    @Test public void onlyShortVisibleTermsAreEligible() {
        assertTrue(SelectionSearch.valid("航天 2026"));
        assertTrue(SelectionSearch.valid("阿·巴-Ⅲ"));
        assertTrue(SelectionSearch.valid("𠮷".repeat(24)));
        assertFalse(SelectionSearch.valid(null));
        for (String invalid:new String[]{"","字","字".repeat(25),"𠮷".repeat(25)," - ","1·2"," 文字","文字 ",
                "字\n词","字\u0000词","字\u200b词","字\u202e词","字\t词","https://news.cn","news.cn","甲@乙",
                "电话1234567","编号12３４５６７","编号一１２３４５６７"})
            assertFalse(invalid,SelectionSearch.valid(invalid));
    }

    @Test public void linksMustBelongToTheRequestedPlatformAndArticleRoute() {
        String[][] cases={
                {"weibo","weibo.com/detail/123","s.weibo.com/weibo?q=news"},
                {"zhihu","www.zhihu.com/question/42/answer/8","www.zhihu.com/search?q=abc"},
                {"bilibili","www.bilibili.com/video/BV123","www.bilibili.com/video/../link"},
                {"douyin","www.douyin.com/note/798","www.douyin.com/hot/798"},
                {"baidu","baijiahao.baidu.com/s?id=7","baijiahao.baidu.com/s?id=7&id=8"},
                {"toutiao","www.toutiao.com/article/78","so.toutiao.com/search/jump?url=abc"},
                {"cctv","news.cctv.com/2026/01/31/ARTI1.shtml","news.cctv.com/../abc.shtml"}
        };
        assertEquals("",SelectionSearch.label(null));
        assertEquals("",SelectionSearch.label("other"));
        for (String[] c:cases) {
            String site=c[0],url="https://"+c[1];
            assertFalse(SelectionSearch.label(site).isEmpty());
            assertTrue(SelectionSearch.article(site,url));
            for (String[] other:cases) if (!other[0].equals(site)) assertFalse(SelectionSearch.article(other[0],url));
            for (String invalid:new String[]{"https://"+c[2],"http://"+c[1],"https://u@"+c[1],url+"#fragment",
                    url+"&extra=1",url.replace(".com/",".com:443/"),url.replace(".com/",".com.example/")})
                assertFalse(invalid,SelectionSearch.article(site,invalid));
        }
    }

    @Test public void onlyBoundedArticleFieldsReturnToTheLocalPage() throws Exception {
        JSONArray rows=new JSONArray();
        String unsafe="\"</script>\u2028\n";
        for (int i=0;i<12;i++) rows.put(new JSONObject().put("title",unsafe+"字".repeat(600))
                .put("url","https://www.toutiao.com/article/"+i).put("detail","文".repeat(900))
                .put("published","日".repeat(80)).put("extra","private"));
        JSONObject result=SelectionSearch.response("toutiao","航天","ok",rows);
        assertEquals("ok",result.getString("status"));
        assertEquals("航天",result.getString("query"));
        assertEquals("toutiao",result.getString("site"));
        assertTrue(result.toString().getBytes(StandardCharsets.UTF_8).length<24576);
        JSONArray items=new JSONObject(result.toString()).getJSONArray("items");
        assertEquals(10,items.length());
        JSONObject first=items.getJSONObject(0);
        assertFalse(first.has("extra"));
        assertFalse(first.getString("title").contains("\u2028"));
        assertTrue(first.getString("title").startsWith("\"</script>"));
        assertEquals(240,first.getString("title").length());
        assertEquals(320,first.getString("detail").length());
        assertEquals(24,first.getString("published").length());
    }

    @Test public void errorsAndUntrustedRowsNeverLeaveOpenableResults() throws Exception {
        JSONObject item=new JSONObject().put("title","新闻").put("url","https://weibo.com/detail/42");
        JSONArray rows=new JSONArray().put("invalid").put(item).put(item);
        for (String status:new String[]{"empty","cancelled","login","verify","restricted","timeout","failed"}) {
            JSONObject result=SelectionSearch.response("weibo","航天",status,rows);
            assertEquals(status,result.getString("status"));
            assertEquals(0,result.getJSONArray("items").length());
        }
        assertEquals(1,SelectionSearch.response("weibo","航天","ok",rows).getJSONArray("items").length());
        assertEquals("failed",SelectionSearch.response("baidu","航天","ok",rows).getString("status"));
        assertEquals("failed",SelectionSearch.response("weibo","航天","retry",rows).getString("status"));
        assertEquals("empty",SelectionSearch.response("weibo","航天","ok",new JSONArray()).getString("status"));
    }
}
