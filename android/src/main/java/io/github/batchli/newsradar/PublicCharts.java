// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import java.net.URLEncoder;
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
    private static final ZoneOffset BEIJING = ZoneOffset.ofHours(8);
    private static final DateTimeFormatter FORMAT = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ssXXX", Locale.ROOT);
    private static final String[][] SITES = {
        {"weibo","https://weibo.com/ajax/side/hotSearch","https://weibo.com/","https://s.weibo.com/weibo?q="},
        {"zhihu","https://api.zhihu.com/topstory/hot-list?limit=50&reverse_order=0","https://www.zhihu.com/","https://www.zhihu.com/search?type=content&q="},
        {"bilibili","https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all","https://www.bilibili.com/","https://search.bilibili.com/all?keyword="},
        {"douyin","https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383","https://www.douyin.com/","https://www.douyin.com/search/"},
        {"xiaohongshu",null,null,"https://www.xiaohongshu.com/search_result?keyword="}
    };

    static JSONObject load(Network network, JSONArray requested) throws Exception {
        Set<String> names=new HashSet<>();
        for (int i=0; i<requested.length(); i++) names.add(requested.getString(i));
        ExecutorService pool=Executors.newFixedThreadPool(SITES.length);
        Map<String,Future<JSONObject>> jobs=new LinkedHashMap<>();
        JSONArray boards=new JSONArray();
        // One snapshot download per refresh, shared by the daily chart and failed direct sources.
        FutureTask<JSONArray> snapshot=new FutureTask<>(()->
                new JSONObject(network.chart(SNAPSHOTS,null)).getJSONArray("boards"));
        try {
            if (names.contains("xiaohongshu")) pool.execute(snapshot);
            for (String[] site:SITES) if (site[1]!=null && names.contains(site[0])) {
                jobs.put(site[0],pool.submit(()->{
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
            if (!names.isEmpty()) {
                if (!names.contains("xiaohongshu")) pool.execute(snapshot);
                try {
                    JSONArray list=snapshot.get(Math.max(0,deadline-System.nanoTime()),TimeUnit.NANOSECONDS);
                    for (int i=0; i<list.length(); i++) {
                        JSONObject board=list.optJSONObject(i);
                        if (board==null || !names.contains(board.optString("id"))) continue;
                        try {
                            OffsetDateTime stamp=OffsetDateTime.parse(board.getString("fetched_at")).withOffsetSameInstant(BEIJING);
                            for (String[] site:SITES) if (site[0].equals(board.optString("id"))) {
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

    private static JSONObject parse(String[] site, JSONArray rows, OffsetDateTime at, boolean snapshot) throws Exception {
        if (rows==null) return null;
        JSONArray entries=new JSONArray();
        Set<String> seen=new HashSet<>();
        for (int i=0; i<rows.length() && entries.length()<50; i++) {
            JSONObject row=rows.optJSONObject(i);
            if (row==null) continue;
            String title, url=null;
            int rank=i+1;
            if (snapshot) {
                title=row.optString("zh","");
                rank=row.optInt("rank",-1);
            } else switch (site[0]) {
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
                    url="https://www.zhihu.com/question/"+target.optString("id");
                }
                case "bilibili" -> {
                    if (!row.optString("bvid").matches("BV[0-9A-Za-z]+")) continue;
                    title=row.optString("title","");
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
            if (url==null) url=site[3]+URLEncoder.encode(title,"UTF-8").replace("+","%20");
            if (seen.add(url)) entries.put(new JSONObject().put("title",title).put("url",url).put("rank",rank));
        }
        if (entries.length()==0) return null;
        return new JSONObject().put("platform",site[0]).put("time",FORMAT.format(at))
                .put("snapshot",snapshot).put("size",Math.min(50,rows.length())).put("entries",entries);
    }
}
