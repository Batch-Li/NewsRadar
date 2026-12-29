// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import java.net.URLEncoder;
import org.json.JSONArray;
import org.json.JSONObject;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;

/** Fetch only the public results page. No article requests, cookies or model keys. */
final class NewsSearch {
    static JSONArray query(Network network, String keyword) throws Exception {
        if (keyword.trim().isEmpty() || keyword.length()>64) throw new IllegalArgumentException();
        String url="https://search.cctv.com/search.php?qtext="+URLEncoder.encode(keyword,"UTF-8")+"&type=web&sort=date";
        return parse(network.chart(url,null));
    }

    static JSONArray parse(String html) throws Exception {
        Document doc=Jsoup.parse(html);
        JSONArray rows=new JSONArray();
        for (Element card:doc.select(".tright")) {
            Element link=card.selectFirst("[lanmu3=web_normal][lanmu1]");
            if (link==null) continue;
            String url=link.attr("lanmu1"),title=link.text();
            if (!url.matches("https://[a-zA-Z0-9.-]+\\.cctv\\.com/[\\w/-]+\\.shtml")
                    || title.isEmpty() || title.length()>500) continue;
            String time=card.select(".tim").text();
            rows.put(new JSONObject().put("title",title).put("url",url)
                    .put("detail",PublicCharts.summary(title,card.select("p.bre").text()))
                    .put("published",time.substring(Math.max(0,time.length()-19))));
            if (rows.length()==10) break;
        }
        if (rows.length()==0 && !doc.text().contains("没有找到")) throw new IllegalArgumentException();
        return rows;
    }
}
