// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.net.SocketTimeoutException;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

/** Boundary between a single public search and the offline selection page. */
final class SelectionSearch {
    private static final Pattern WORD=Pattern.compile("[\\p{L}\\p{N} ·-]{2,24}");
    private static final Pattern NUMBER=Pattern.compile("\\p{N}{7}");

    static String label(String site) {
        return switch (site==null?"":site) {
            case "weibo" -> "微博";
            case "zhihu" -> "知乎";
            case "bilibili" -> "B 站";
            case "douyin" -> "抖音";
            case "baidu" -> "百度";
            case "toutiao" -> "今日头条";
            case "cctv" -> "央视网";
            default -> "";
        };
    }

    static boolean valid(String word) {
        return word!=null&&word.length()<=48&&word.equals(word.trim())&&WORD.matcher(word).matches()
                &&word.codePoints().anyMatch(Character::isLetter)&&!NUMBER.matcher(word).find();
    }

    // Only direct article forms returned by search-page.js and NewsSearch are eligible.
    static boolean article(String site,String url) {
        if (site==null||url==null||url.length()>256||!url.startsWith("https://")) return false;
        String path=url.substring(8);
        return switch (site) {
            case "weibo" -> path.matches("(?:(?:www\\.)?weibo\\.com/(?:detail/[0-9]+|[0-9]+/[a-zA-Z0-9]+)|m\\.weibo\\.cn/(?:detail|status)/[a-zA-Z0-9]+)");
            case "zhihu" -> path.matches("(?:www\\.zhihu\\.com/question/[0-9]+(?:/answer/[0-9]+)?|zhuanlan\\.zhihu\\.com/p/[0-9]+)");
            case "bilibili" -> path.matches("(?:www\\.)?bilibili\\.com/video/BV[a-zA-Z0-9]+");
            case "douyin" -> path.matches("www\\.douyin\\.com/(?:video|note)/[0-9]+");
            case "baidu" -> path.matches("baijiahao\\.baidu\\.com/s\\?id=[0-9]{1,20}");
            case "toutiao" -> path.matches("www\\.toutiao\\.com/article/[0-9]{1,20}");
            case "cctv" -> path.matches("(?:[a-zA-Z0-9-]+\\.)+cctv\\.com/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\\.shtml");
            default -> false;
        };
    }

    private static String text(JSONObject row,String key,int limit) {
        if (!(row.opt(key) instanceof String s)) return "";
        return s.substring(0,Math.min(limit,s.length()))
                .replaceAll("[\\p{Cc}\\p{Cf}\\p{Cs}\\p{Zl}\\p{Zp}]"," ").trim();
    }

    static JSONObject response(String site,String word,String status,JSONArray rows) {
        JSONArray items=new JSONArray();
        try {
            if ("ok".equals(status)&&rows!=null) {
                Set<String> seen=new HashSet<>();
                for (int i=0;i<Math.min(rows.length(),10);i++) {
                    JSONObject row=rows.optJSONObject(i);
                    if (row==null) continue;
                    String title=text(row,"title",240),url=row.optString("url");
                    if (title.isEmpty()||!article(site,url)||!seen.add(url)) continue;
                    items.put(new JSONObject().put("title",title).put("url",url)
                            .put("detail",text(row,"detail",320)).put("published",text(row,"published",24)));
                }
                if (items.length()==0) status=rows.length()==0?"empty":"failed";
            } else status=switch (status) {
                case "empty","cancelled","login","verify","restricted","timeout" -> status;
                default -> "failed";
            };
            return new JSONObject().put("site",site).put("query",word).put("status",status).put("items",items);
        } catch (JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    static JSONObject query(Network net,PlatformSearch search,String site,String word) {
        try {
            if ("cctv".equals(site)) return response(site,word,"ok",NewsSearch.query(net,word));
            JSONObject page=search.query(net,site,word,false);
            String status=page.optString("status");
            if ("ok".equals(status)&&!word.equals(page.optString("query"))) status="failed";
            return response(site,word,status,page.optJSONArray("items"));
        } catch (SocketTimeoutException timeout) {
            return response(site,word,"timeout",null);
        } catch (InterruptedException cancelled) {
            Thread.currentThread().interrupt();
            return response(site,word,"cancelled",null);
        } catch (Exception failure) {
            return response(site,word,"failed",null);
        }
    }
}
