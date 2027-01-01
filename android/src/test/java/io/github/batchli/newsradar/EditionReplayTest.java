package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.junit.Assert.*;

/** Replay fixed AI responses and archived blind judgments. No API, keys or network. */
public final class EditionReplayTest {
    @Test public void replaysReviewedEditions() throws Exception {
        JSONObject data;
        try (InputStream in=getClass().getResourceAsStream("/edition-replay.json")) {
            assertNotNull(in);
            data=new JSONObject(new String(in.readAllBytes(),StandardCharsets.UTF_8));
        }
        JSONArray rounds=data.getJSONArray("rounds");
        assertEquals(2,rounds.length());
        assertEquals(12,data.getJSONArray("items").length());
        Set<Integer> blindIds=new HashSet<>();
        for (int i=0;i<rounds.length();i++) {
            JSONObject round=rounds.getJSONObject(i);
            assertEquals(i==0?"A":"B",round.getString("name"));
            assertEquals(i==1,round.getBoolean("withDetail"));
            verify(data,round,blindIds);
        }
        assertEquals(24,blindIds.size());
        System.out.println("复用两次独立 AI 盲评。文字重合只表示逐字相同，不能据此判断创作或调用来源。");
    }

    private static String render(JSONObject request,JSONObject response,boolean detail) throws Exception {
        AtomicInteger calls=new AtomicInteger();
        AtomicReference<JSONArray> sent=new AtomicReference<>();
        String text=DigestEngine.generate(request,(prompt,batch)->{
            calls.incrementAndGet();
            sent.set(batch);
            return response.toString();
        },m->{});
        assertEquals(1,calls.get());
        JSONArray items=request.getJSONArray("items"), batch=sent.get();
        assertEquals(items.length(),batch.length());
        for (int i=0;i<items.length();i++) {
            JSONObject src=items.getJSONObject(i), row=batch.getJSONObject(i);
            assertEquals(i,row.getInt("id"));
            assertEquals(src.getString("title"),row.getString("title"));
            assertEquals(detail,row.has("detail"));
            if (detail) assertEquals(src.getString("detail"),row.getString("detail"));
            assertEquals(detail?3:2,row.length()); // No links, source names or other metadata.
        }
        return text;
    }

    // Hold scores, IDs and candidate titles fixed. Observe the local fallback with blank summaries.
    private static Map<String,String> blankControl(JSONObject request,JSONObject response,boolean detail) throws Exception {
        JSONObject copy=new JSONObject(response.toString());
        JSONArray rows=copy.getJSONArray("items");
        for (int i=0;i<rows.length();i++) rows.getJSONObject(i).put("summary","");
        String text=render(request,copy,detail);
        Matcher blocks=Pattern.compile("(?m)^### [^\\n]+\\n\\n(?:([^\\n]+)\\n\\n)?- \\[[^\\n]+\\]\\((https://[^)\\n]+)\\)\\n\\n").matcher(text);
        Map<String,String> byUrl=new HashMap<>();
        while (blocks.find()) assertNull(byUrl.put(blocks.group(2),blocks.group(1)==null?"":blocks.group(1)));
        assertEquals(rows.length(),byUrl.size());
        return byUrl;
    }

    private static void verify(JSONObject data,JSONObject round,Set<Integer> blindIds) throws Exception {
        String name=round.getString("name");
        boolean detail=round.getBoolean("withDetail");
        JSONArray items=new JSONArray(data.getJSONArray("items").toString());
        int n=items.length();
        if (!detail) for (int i=0;i<n;i++) items.getJSONObject(i).remove("detail");
        JSONObject request=new JSONObject().put("items",items).put("threshold",data.getInt("threshold"))
                .put("limit",data.getInt("limit"));
        JSONObject response=round.getJSONObject("response");
        JSONArray rows=response.getJSONArray("items"), reviewed=round.getJSONArray("reviewed");
        assertEquals(n,rows.length());
        assertEquals(n,reviewed.length());
        Map<Integer,JSONObject> original=new HashMap<>();
        for (int i=0;i<n;i++) {
            JSONObject row=rows.getJSONObject(i);
            JSONArray ids=row.getJSONArray("ids");
            assertEquals(1,ids.length());
            assertNull(original.put(ids.getInt(0),row));
        }
        String actual=render(request,response,detail);
        Map<String,String> control=blankControl(request,response,detail);
        StringBuilder expected=new StringBuilder("# 每日简报\n\n> 采集 "+n+" · 入选 "+n+"\n\n");
        int[] added={0,0}, unsupported={0,0};
        int summaries=0, unchanged=0, sameControl=0, overlap=0, exactExcerpt=0, bothFields=0;
        String previous="";
        for (int i=0;i<n;i++) {
            JSONObject item=reviewed.getJSONObject(i);
            int id=item.getInt("id"), blind=item.getInt("blind");
            assertTrue(blind>=1 && blind<=2*n && blindIds.add(blind));
            JSONObject src=items.getJSONObject(id), raw=original.remove(id);
            assertNotNull(raw);
            String url=src.getString("url"), title=item.getString("title"), summary=item.getString("summary");
            String local=control.remove(url);
            assertNotNull(local);
            String section=summary.isEmpty()?"短讯":"重点";
            if (!section.equals(previous)) expected.append("## ").append(section).append("\n\n");
            previous=section;
            expected.append("### ").append(title).append("\n\n");
            if (!summary.isEmpty()) expected.append(summary).append("\n\n");
            expected.append("- [").append(src.getString("source")).append(" · 原文 · ")
                    .append(raw.getInt("score")).append(" 分](").append(url).append(")\n\n");
            JSONArray judges=item.getJSONArray("judges");
            assertEquals(2,judges.length());
            for (int j=0;j<2;j++) {
                JSONObject vote=judges.getJSONObject(j);
                int a=vote.getInt("added"), u=vote.getInt("unsupported");
                assertTrue((a==0 || a==1) && (u==0 || u==1));
                assertFalse(vote.getString("reason").trim().isEmpty());
                added[j]+=a;
                unsupported[j]+=u;
            }
            boolean same=summary.equals(raw.getString("summary"));
            if (same && title.equals(raw.getString("title"))) bothFields++;
            if (!summary.isEmpty()) {
                summaries++;
                if (same) unchanged++;
                if (summary.equals(local)) sameControl++;
                if (same && summary.equals(local)) overlap++;
                if (summary.equals(src.optString("detail"))) exactExcerpt++;
            }
            System.out.printf("%s  材料 %02d  盲评 %02d  %s%n",name,id,blind,url);
        }
        assertTrue(original.isEmpty() && control.isEmpty());
        // One exact comparison checks the reviewed text, order and the sole URL of each item.
        assertEquals(name,expected.toString(),actual);
        System.out.printf("%s  两次 AI 盲评新增有据 %d/%d、%d/%d，无据 %d/%d、%d/%d，链接对应 %d/%d，标题及提要同响应 %d/%d%n",
                name,added[0],n,added[1],n,unsupported[0],n,unsupported[1],n,n,n,bothFields,n);
        System.out.printf("%s  非空提要 %d/%d，其中同响应 %d/%d，同清空提要后的本机回退 %d/%d，两者重合 %d/%d，仅同响应 %d/%d，仅同回退 %d/%d，同整段摘录 %d/%d%n",
                name,summaries,n,unchanged,summaries,sameControl,summaries,overlap,summaries,
                unchanged-overlap,summaries,sameControl-overlap,summaries,exactExcerpt,summaries);
    }
}
