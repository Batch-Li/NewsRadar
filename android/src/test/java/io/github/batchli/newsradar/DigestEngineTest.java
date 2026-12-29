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
}
