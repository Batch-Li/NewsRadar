// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.jsoup.parser.Parser;
import java.net.URLEncoder;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Android counterpart to src/scrapers/china_trends.py. No session cookies or model credentials. */
final class PublicCharts {
    private static final String SNAPSHOTS = "https://okdata.online/data/trends/latest.json";
    private static final String XHS_LATEST = "https://solarhell.github.io/hot-search-crawler/latest.json";
    private static final String XHS_HOURLY = "https://raw.githubusercontent.com/solarhell/hot-search-crawler/main/data/latest-hourly.json";
    private static final ZoneOffset BEIJING = ZoneOffset.ofHours(8);
    private static final DateTimeFormatter FORMAT = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ssXXX", Locale.ROOT);
    private static final String[][] SITES = {
        {"weibo","https://weibo.com/ajax/side/hotSearch","https://weibo.com/","https://s.weibo.com/weibo?q="},
        {"zhihu","https://api.zhihu.com/topstory/hot-list?limit=50&reverse_order=0","https://www.zhihu.com/","https://www.zhihu.com/search?type=content&q="},
        {"bilibili","https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all","https://www.bilibili.com/","https://search.bilibili.com/all?keyword="},
        {"douyin","https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383","https://www.douyin.com/","https://www.douyin.com/search/"},
        {"xiaohongshu",XHS_LATEST,null,"https://www.xiaohongshu.com/search_result?keyword="},
        {"twitter","https://trends24.in/",null,"https://x.com/search?q="},
        {"reddit","https://www.reddit.com/r/popular/.rss",null,"https://www.reddit.com/search/?q="},
        {"github","https://github.com/trending",null,null},
        {"hackernews","https://news.ycombinator.com/rss",null,null}
    };

    static boolean isSearch(String url) {
        for (String[] site:SITES) if (site[3]!=null&&url.startsWith(site[3])) return true;
        return false;
    }

    // Keep only the publisher's inline description. Never request article pages or retain markup.
    static String excerpt(String raw) {
        if (raw.isEmpty()) return "";
        Document doc=Jsoup.parseBodyFragment(raw);
        doc.select("script,style,noscript,iframe,form").remove();
        String text=doc.text().replaceAll("(?i)https?://\\S+"," ").replaceAll("\\s+"," ").trim();
        if (text.length()<8 || text.equalsIgnoreCase("comments") || text.equalsIgnoreCase("[comments]")) return "";
        return text.codePointCount(0,text.length())<=360?text:text.substring(0,text.offsetByCodePoints(0,360));
    }

    static String summary(String title,String raw) {
        String text=excerpt(raw);
        if (text.startsWith(title)) text=text.substring(title.length()).replaceFirst("^[ ：:，,。.!！?？·—-]+","");
        if (text.length()<8 || title.contains(text)) return "";
        if (text.codePointCount(0,text.length())<=120) return text;
        int end=text.offsetByCodePoints(0,119);
        int cut=Math.max(text.lastIndexOf('。',end),Math.max(text.lastIndexOf('！',end),text.lastIndexOf('？',end)));
        return cut>=end/2?text.substring(0,cut+1):text.substring(0,end).trim()+"…";
    }

    static JSONObject load(Network network, JSONArray requested) throws Exception {
        Set<String> names=new HashSet<>();
        for (int i=0; i<requested.length(); i++) names.add(requested.getString(i));
        ExecutorService pool=Executors.newFixedThreadPool(SITES.length+1);
        Map<String,Future<JSONObject>> jobs=new LinkedHashMap<>();
        JSONArray boards=new JSONArray();
        // Start the shared fallback early when Xiaohongshu may need both chart feeds.
        boolean preload=names.contains("xiaohongshu");
        FutureTask<JSONArray> snapshot=new FutureTask<>(()->
                new JSONObject(network.chart(SNAPSHOTS,null)).getJSONArray("boards"));
        try {
            if (preload) pool.execute(snapshot);
            for (String[] site:SITES) if (site[1]!=null && names.contains(site[0])) {
                jobs.put(site[0],pool.submit(()->{
                    if (site[0].equals("xiaohongshu")) return xiaohongshu(network);
                    if (site[2]==null) return overseas(site[0],network.get(site[1]));
                    JSONObject json=new JSONObject(network.chart(site[1],site[2]));
                    JSONArray rows=switch (site[0]) {
                        case "weibo" -> json.optInt("ok")==1 ? json.getJSONObject("data").getJSONArray("realtime") : null;
                        case "zhihu" -> json.getJSONArray("data");
                        case "bilibili" -> json.optInt("code",-1)==0 ? json.getJSONObject("data").getJSONArray("list") : null;
                        case "douyin" -> json.optInt("status_code",-1)==0 ? json.getJSONObject("data").getJSONArray("word_list") : null;
                        default -> null;
                    };
                    return parse(site,rows,OffsetDateTime.now(BEIJING),false);
                }));
            }
            long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(10);
            for (Future<JSONObject> job:jobs.values()) {
                try {
                    JSONObject board=job.get(Math.max(0,deadline-System.nanoTime()),TimeUnit.NANOSECONDS);
                    if (board!=null) {
                        boards.put(board);
                        names.remove(board.getString("platform"));
                    }
                } catch (ExecutionException | TimeoutException ignored) {
                    // The reader can still use a recent published chart for this source.
                }
            }
            names.remove("github");
            names.remove("hackernews");
            if (!names.isEmpty()) {
                if (!preload) pool.execute(snapshot);
                try {
                    JSONArray list=snapshot.get(Math.max(0,deadline-System.nanoTime()),TimeUnit.NANOSECONDS);
                    for (int i=0; i<list.length(); i++) {
                        JSONObject board=list.optJSONObject(i);
                        if (board==null) continue;
                        String key=switch(board.optString("id")) {
                            case "x" -> "twitter";
                            case "reddit-popular" -> "reddit";
                            case "reddit" -> "";
                            default -> board.optString("id");
                        };
                        if (!names.contains(key)) continue;
                        try {
                            OffsetDateTime stamp=OffsetDateTime.parse(board.getString("fetched_at")).withOffsetSameInstant(BEIJING);
                            if (key.equals("xiaohongshu") && stamp.isBefore(OffsetDateTime.now(BEIJING).minusHours(24))) continue;
                            for (String[] site:SITES) if (site[0].equals(key)) {
                                JSONObject parsed=parse(site,board.optJSONArray("items"),stamp,true);
                                if (parsed!=null) boards.put(parsed);
                            }
                        } catch (java.time.format.DateTimeParseException | org.json.JSONException invalid) {
                            // Skip a malformed source independently.
                        }
                    }
                } catch (ExecutionException | TimeoutException ignored) {
                    // The last published board is checked by the reader.
                }
            }
        } finally {
            pool.shutdownNow();
            network.cancel();
        }
        return new JSONObject().put("updated",FORMAT.format(OffsetDateTime.now(BEIJING))).put("boards",boards);
    }

    private static JSONObject xiaohongshu(Network network) throws Exception {
        JSONObject latest=null;
        for (String url:new String[]{XHS_LATEST,XHS_HOURLY}) {
            try {
                JSONObject payload=new JSONObject(network.chart(url,null));
                OffsetDateTime now=OffsetDateTime.now(BEIJING);
                JSONObject board=xhsBoard(payload,now);
                if (board==null) continue;
                if (latest==null || board.getString("time").compareTo(latest.getString("time"))>0) latest=board;
                if (!OffsetDateTime.parse(latest.getString("time")).isBefore(now.minusMinutes(30))) break;
            } catch (java.io.IOException | ReaderStore.Notice | org.json.JSONException | java.time.DateTimeException ignored) {
                // A failed feed can still have a recent hourly archive.
            }
        }
        return latest;
    }

    static JSONObject xhsBoard(JSONObject payload,OffsetDateTime now) throws Exception {
        JSONArray boards=payload.optJSONArray("boards");
        if (boards==null) return null;
        for (int i=0; i<boards.length(); i++) {
            JSONObject board=boards.optJSONObject(i);
            if (board==null || !"xiaohongshu".equals(board.optString("platform")) || !Boolean.TRUE.equals(board.opt("ok"))) continue;
            OffsetDateTime at=OffsetDateTime.parse(board.getString("fetched_at")).withOffsetSameInstant(BEIJING);
            if (at.isBefore(now.minusHours(2)) || at.isAfter(now.plusMinutes(5))) return null;
            for (String[] site:SITES) if (site[0].equals("xiaohongshu"))
                return parse(site,board.optJSONArray("items"),at,false);
        }
        return null;
    }

    // Parse data only. Never load third-party markup or scripts into the app WebView.
    static JSONObject overseas(String name,String body) throws Exception {
        boolean xml=name.equals("reddit") || name.equals("hackernews");
        Document doc=Jsoup.parse(body,"",xml?Parser.xmlParser():Parser.htmlParser());
        OffsetDateTime at=OffsetDateTime.now(BEIJING);
        JSONArray rows=new JSONArray();
        if (name.equals("twitter")) {
            Element list=doc.selectFirst("ol.trend-card__list");
            if (list==null || list.previousElementSibling()==null) return null;
            long seconds=(long)Double.parseDouble(list.previousElementSibling().attr("data-timestamp"));
            at=Instant.ofEpochSecond(seconds).atOffset(BEIJING);
            OffsetDateTime now=OffsetDateTime.now(BEIJING);
            if (at.isBefore(now.minusHours(12)) || at.isAfter(now.plusMinutes(5))) return null;
            for (Element link:list.select("a.trend-link"))
                rows.put(new JSONObject().put("title",link.text()));
        } else if (name.equals("github")) {
            for (Element repo:doc.select("article.Box-row")) {
                Element link=repo.selectFirst("h2 a[href]");
                if (link==null || !link.attr("href").matches("/[a-zA-Z0-9-]+/[a-zA-Z0-9._-]+")) continue;
                String path=link.attr("href"), desc=repo.select("p").text();
                rows.put(new JSONObject().put("title",path.substring(1)+(desc.isEmpty()?"":" · "+desc))
                        .put("url","https://github.com"+path));
            }
        } else if (name.equals("reddit")) {
            for (Element post:doc.select("entry")) {
                String link=post.select("link[href]").attr("href");
                if (!link.matches("https://www\\.reddit\\.com/r/\\w+/comments/[A-Za-z0-9]+/[^\\s]*")) continue;
                Element content=Jsoup.parseBodyFragment(post.select("content").text()).selectFirst(".md");
                rows.put(new JSONObject().put("title",post.select("title").text()).put("url",link)
                        .put("detail",content==null?"":content.html()));
            }
        } else if (name.equals("hackernews")) {
            for (Element post:doc.select("item")) {
                String link=post.select("comments").text();
                if (!link.matches("https://news\\.ycombinator\\.com/item\\?id=\\d+")) continue;
                rows.put(new JSONObject().put("title",post.select("title").text()).put("url",link)
                        .put("detail",post.select("description").text()));
            }
        }
        for (String[] site:SITES) if (site[0].equals(name)) return parse(site,rows,at,false);
        return null;
    }

    private static JSONObject parse(String[] site, JSONArray rows, OffsetDateTime at, boolean snapshot) throws Exception {
        if (rows==null) return null;
        JSONArray entries=new JSONArray();
        Set<String> seen=new HashSet<>();
        for (int i=0; i<rows.length() && entries.length()<50; i++) {
            JSONObject row=rows.optJSONObject(i);
            if (row==null) continue;
            String title, url=null, detail="";
            int rank=i+1;
            if (snapshot) {
                title=row.optString("zh","");
                if (site[0].equals("twitter") || site[0].equals("reddit")) title=row.optString("en",title);
                rank=row.optInt("rank",-1);
            } else switch (site[0]) {
                case "xiaohongshu" -> {
                    if (!(row.opt("title") instanceof String) || !(row.opt("rank") instanceof Integer)) continue;
                    title=row.getString("title");
                    rank=row.getInt("rank");
                }
                case "twitter" -> title=row.optString("title","");
                case "github","reddit","hackernews" -> {
                    title=row.optString("title","");
                    url=row.getString("url");
                    detail=row.optString("detail","");
                }
                case "weibo" -> {
                    if (row.optInt("is_ad")==1) continue;
                    title=row.optString("note","");
                    if (title.isEmpty()) title=row.optString("word","");
                    rank=row.optInt("realpos",rank);
                }
                case "zhihu" -> {
                    JSONObject target=row.optJSONObject("target");
                    if (target==null || !"question".equals(target.optString("type","question"))
                        || !target.optString("id").matches("[0-9]+")) continue;
                    title=target.optString("title","");
                    detail=target.optString("excerpt","");
                    url="https://www.zhihu.com/question/"+target.optString("id");
                }
                case "bilibili" -> {
                    if (!row.optString("bvid").matches("BV[0-9A-Za-z]+")) continue;
                    title=row.optString("title","");
                    detail=row.optString("desc","");
                    if (detail.isEmpty()) detail=row.optString("dynamic","");
                    url="https://www.bilibili.com/video/"+row.optString("bvid");
                }
                case "douyin" -> {
                    title=row.optString("word","");
                    rank=row.optInt("position",rank);
                    String id=row.optString("sentence_id","");
                    if (id.matches("[0-9]+")) url="https://www.douyin.com/hot/"+id;
                }
                default -> throw new IllegalArgumentException("Unknown platform");
            }
            title=title.replaceAll("\\s+"," ").trim();
            if (rank<1 || title.isEmpty() || title.equals("null") || title.length()>500) continue;
            if (url==null) url=site[3]+URLEncoder.encode(title.replaceFirst("…$",""),"UTF-8").replace("+","%20");
            if (seen.add(url)) {
                JSONObject entry=new JSONObject().put("title",title).put("url",url).put("rank",rank);
                for (String field:new String[]{"desc","summary","description"}) {
                    if (detail.isEmpty() && row.opt(field) instanceof String) detail=row.getString(field);
                }
                String text=excerpt(detail);
                if (!text.isEmpty()&&!title.contains(text)) entry.put("detail",text);
                entries.put(entry);
            }
        }
        if (entries.length()==0) return null;
        return new JSONObject().put("platform",site[0]).put("time",FORMAT.format(at))
                .put("snapshot",snapshot).put("size",Math.min(50,rows.length())).put("entries",entries);
    }
}
