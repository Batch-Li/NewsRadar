package io.github.batchli.newsradar;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.junit.Test;
import static org.junit.Assert.*;
import java.util.LinkedHashMap;
import java.util.Map;

/** Replay fixed candidate summaries through the actual offline digest pipeline. */
public final class DigestReplayTest {
    @Test public void verifyDevelopmentAndTransfer() throws Exception {
        JSONArray suite;
        try(InputStream stream = getClass().getResourceAsStream("/digest-candidates.json")) {
            assertNotNull(stream);
            suite = new JSONArray(new String(stream.readAllBytes(),StandardCharsets.UTF_8));
        }
        assertEquals(96,suite.length());
        Map<String,int[]> totals = new LinkedHashMap<>();
        for (int i=0; i<suite.length(); i++) {
            JSONObject row = suite.getJSONObject(i);
            JSONArray inputs = row.getJSONArray("sources");
            JSONArray ids = row.getJSONArray("cited");
            String summary = row.getString("candidate");
            String title = inputs.getJSONObject(ids.getInt(0)).getString("title");
            String kind = row.getString("set")+"/"+row.getString("kind");
            JSONArray reports = new JSONArray();
            for (int j=0; j<inputs.length(); j++) {
                JSONObject src = inputs.getJSONObject(j);
                reports.put(new JSONObject().put("title",src.getString("title"))
                    .put("detail",src.getString("summary")).put("source","平台"+j)
                    .put("url","https://example.invalid/report/"+j));
            }
            JSONObject input = new JSONObject().put("items",reports).put("threshold",5).put("limit",5);
            JSONObject fixed = new JSONObject().put("ids",ids).put("title",title).put("summary",summary).put("score",8);
            String reply = new JSONObject().put("items",new JSONArray().put(fixed)).toString();
            String text = DigestEngine.generate(input,(prompt,batch)->{
                if(batch.length()!=inputs.length()) throw new IllegalStateException("Material count");
                for(int j=0; j<inputs.length(); j++) {
                    JSONObject material=batch.getJSONObject(j);
                    if (material.getInt("id")!=j || !material.getString("title").equals(inputs.getJSONObject(j).getString("title")))
                        throw new IllegalStateException("Material order");
                }
                return reply;
            },message->{});
            if (!text.contains("### "+title)) throw new IllegalStateException("Report absent");
            boolean kept = text.lines().map(String::trim).anyMatch(summary::equals);
            int[] count = totals.computeIfAbsent(kind,k->new int[3]);
            count[1]++;
            boolean expected=row.getBoolean("expected");
            if (kept==expected) count[0]++;
            if (row.getBoolean("priorKept")==expected) count[2]++;
            System.out.printf("%02d  %-14s  %s%n", i+1,kind,kept?"retained":"omitted");
        }
        totals.forEach((k,n)->System.out.printf("%s prior %d/%d, current %d/%d%n", k,n[2],n[1],n[0],n[1]));
        // Each row carries the result observed before its corresponding intervention.
        for (String kind:new String[]{"grounded","wrong_source","wrong_unit","wrong_subject"}) {
            assertEquals(kind,6,totals.get("development/"+kind)[0]);
        }
        assertEquals(16,totals.get("transfer/grounded")[0]);
        assertEquals(8,totals.get("transfer/wrong_unit")[0]);
        assertEquals(8,totals.get("transfer/wrong_subject")[0]);
        assertEquals(20,totals.get("independent/grounded")[0]);
        assertEquals(10,totals.get("independent/wrong_unit")[0]);
        assertEquals(10,totals.get("independent/wrong_subject")[0]);
    }
}
