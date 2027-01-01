// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Local ranking is deliberately independent of paid model calls. */
final class LocalEdition {
    private static final String[] IDS={"weibo","zhihu","bilibili","douyin","baidu","toutiao","twitter","reddit","github","hackernews"};
    private static final String[] NAMES={"微博","知乎","B 站","抖音","百度","今日头条","X","Reddit","GitHub","Hacker News"};
    private final List<Item> items=new ArrayList<>();
    private final int limit;

    private LocalEdition(int limit) { this.limit=limit; }

    private static boolean contains(JSONArray values,String value) {
        if (values!=null) for (int i=0;i<values.length();i++) if (value.equals(values.optString(i))) return true;
        return false;
    }

    static JSONArray selectedSources(JSONArray selected) {
        JSONArray kept=new JSONArray();
        if (selected==null) return new JSONArray(Arrays.asList(IDS));
        boolean retired=false;
        for (int i=0;i<selected.length();i++) {
            String id=selected.optString(i);
            if (!"rss".equals(id)&&!Arrays.asList(IDS).contains(id)) retired=true;
            else if (!contains(kept,id)) kept.put(id);
        }
        // The old nine-source preset contained all eight continuing charts and one retired chart.
        boolean legacy=retired&&selected.length()==9&&kept.length()==8
                &&!contains(kept,"baidu")&&!contains(kept,"toutiao")&&!contains(kept,"rss");
        return legacy?new JSONArray(Arrays.asList(IDS)):kept;
    }

    static JSONArray sources(JSONObject prefs) {
        JSONArray result=new JSONArray(), selected=selectedSources(prefs.optJSONArray("sources")), global=prefs.optJSONArray("publicFeeds");
        for (String id:IDS) {
            if (!contains(selected,id)) continue;
            if (id.equals("twitter")||id.equals("reddit")||id.equals("github")) {
                String field=id.equals("twitter")?"xFeed":id;
                if (global!=null?!contains(global,id):!prefs.optString(field,"").trim().isEmpty()) continue;
            }
            result.put(id);
        }
        return result;
    }

    private static String fold(String s) {
        return Normalizer.normalize(s,Normalizer.Form.NFKC).toLowerCase(Locale.ROOT).trim();
    }

    // Keep Latin token boundaries consistent with the in-app subscription list.
    private static boolean word(char c) { return c>='a'&&c<='z'||c>='0'&&c<='9'; }
    private static boolean matches(String text,String key) {
        if (key.isEmpty()) return false;
        for (int i=text.indexOf(key);i>=0;i=text.indexOf(key,i+key.length())) {
            int end=i+key.length();
            if (i>0&&word(key.charAt(0))&&word(text.charAt(i-1))) continue;
            if (end<text.length()&&word(key.charAt(key.length()-1))&&word(text.charAt(end))) continue;
            return true;
        }
        return false;
    }

    private static boolean applies(JSONArray rules,String text,String mode) {
        if (rules==null) return false;
        for (int i=0;i<rules.length();i++) {
            JSONObject rule=rules.optJSONObject(i);
            if (rule==null||(mode==null?rule.optBoolean("muted"):!mode.equals(rule.optString("mode")))) continue;
            String key=fold(rule.optString("keyword",""));
            if (!key.isEmpty()&&(text==null||matches(text,key))) return true;
        }
        return false;
    }

    static boolean hasFollows(JSONObject snapshot) { return applies(snapshot.optJSONArray("follows"),null,null); }

    private static final class Item {
        final String title,url,source,identity,detail;
        final int rank,priority;
        Item(JSONObject row,String source,String text,int priority) throws Exception {
            this.source=source;
            this.priority=priority;
            title=row.getString("title").replaceAll("[\\r\\n\\[\\]<>]"," ");
            detail=PublicCharts.summary(row.getString("title"),row.optString("detail",""))
                    .replaceAll("[\\r\\n\\[\\]<>#*_\u0060]"," ");
            url=row.getString("url").replace("(","%28").replace(")","%29");
            rank=row.optInt("rank",50);
            identity=text.replaceAll("[^\\p{L}\\p{N}]","");
        }
    }

    static LocalEdition select(JSONArray boards,JSONObject prefs,JSONObject snapshot,long now) throws Exception {
        LocalEdition result=new LocalEdition(Math.max(1,Math.min(20,prefs.optInt("limit",6))));
        JSONArray enabled=sources(prefs),rules=snapshot.optJSONArray("rules"),follows=snapshot.optJSONArray("follows");
        int take=Math.max(1,Math.min(50,prefs.optInt("take",30)));
        for (int i=0;i<boards.length();i++) {
            JSONObject board=boards.getJSONObject(i);
            String id=board.getString("platform");
            if (!contains(enabled,id)) continue;
            long age=now-OffsetDateTime.parse(board.getString("time")).toInstant().toEpochMilli();
            boolean daily=board.optBoolean("snapshot");
            long ttl=(id.equals("reddit")&&daily?48:12)*3600_000L;
            if (age< -300_000L||age>=ttl) continue;
            JSONArray rows=board.getJSONArray("entries");
            for (int j=0;j<Math.min(rows.length(),take);j++) {
                JSONObject row=rows.getJSONObject(j);
                String title=fold(row.getString("title"));
                String text=title+"\n"+fold(PublicCharts.summary(row.getString("title"),row.optString("detail","")));
                if (applies(rules,text,"block")) continue;
                int priority=applies(rules,text,"reduce")?2:applies(follows,text,null)?0:1;
                Item item=new Item(row,NAMES[Arrays.asList(IDS).indexOf(id)],title,priority);
                if (!item.identity.isEmpty()) result.items.add(item);
            }
        }
        result.items.sort((a,b)->a.priority!=b.priority?Integer.compare(a.priority,b.priority):Integer.compare(a.rank,b.rank));
        return result;
    }

    String markdown(String label,String date) {
        StringBuilder body=new StringBuilder();
        Set<String> titles=new HashSet<>();
        Set<String> paragraphs=new HashSet<>();
        Map<String,Integer> counts=new HashMap<>();
        int last=-1;
        for (Item item:items) {
            if (counts.getOrDefault(item.source,0)>=limit || !titles.add(item.identity)) continue;
            counts.merge(item.source,1,Integer::sum);
            int section=item.priority==0?0:1;
            if (section!=last) body.append(section==0?"## 关注动态\n\n":"## 热榜速览\n\n");
            last=section;
            body.append("### ").append(item.title).append("\n\n");
            if (!item.detail.isEmpty() && (item.detail.length()<18 || paragraphs.add(item.detail)))
                body.append(item.detail).append("\n\n");
            boolean topic=item.url.startsWith("https://www.toutiao.com/trending/")||item.url.startsWith("https://www.douyin.com/hot/");
            body.append("- [").append(item.source)
                .append(topic?" · 话题":PublicCharts.isSearch(item.url)?" · 相关搜索":" · 原文")
                .append("](").append(item.url).append(")\n\n");
        }
        return body.length()==0?"":"# "+label+"\n\n> "+date+" · 本地整理 · "+titles.size()+" 条\n\n"+body;
    }

    String alerts(JSONObject seen,long now) throws Exception {
        for (Iterator<String> it=seen.keys();it.hasNext();) {
            long age=now-seen.optLong(it.next());
            if (age<0||age>48*3600_000L) it.remove();
        }
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        int count=0;
        String first="";
        for (Item item:items) {
            if (item.priority!=0) break;
            String key=new java.math.BigInteger(1,digest.digest(item.identity.getBytes(StandardCharsets.UTF_8))).toString(16);
            if (!seen.has(key)&&count++==0) first=item.title;
            seen.put(key,now);
        }
        return count<=1?first:first+" 等 "+count+" 条新动态";
    }
}
