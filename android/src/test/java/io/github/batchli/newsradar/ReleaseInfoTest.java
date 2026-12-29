// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import java.io.IOException;
import java.net.URL;
import java.security.MessageDigest;
import static org.junit.Assert.*;

public class ReleaseInfoTest {
    private JSONObject release() throws Exception {
        JSONObject apk=new JSONObject().put("name","NewsRadar-Android.apk").put("state","uploaded")
                .put("browser_download_url",ReleaseInfo.PAGE+"/download/v0.2.10/NewsRadar-Android.apk")
                .put("digest","sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
                .put("size",3);
        return new JSONObject().put("tag_name","v0.2.10").put("prerelease",false).put("draft",false)
                .put("assets",new JSONArray().put(apk));
    }

    @Test public void comparesNumericVersionsAndChecksBytes() throws Exception {
        ReleaseInfo info=new ReleaseInfo(release(),"0.2.9");
        assertEquals("https://batch-li.github.io/NewsRadar/downloads/NewsRadar-Android.apk?v=0.2.10",info.mirror);
        assertEquals(4,info.downloadUrls().length);
        assertTrue(ReleaseInfo.canAppend("bytes 1-2/3",1,3));
        assertFalse(ReleaseInfo.canAppend("bytes 0-2/3",1,3));
        assertFalse(ReleaseInfo.canAppend(null,1,3));
        assertTrue(info.newer);
        assertFalse(new ReleaseInfo(release(),"0.2.10").newer);
        assertFalse(new ReleaseInfo(release(),"0.3.0").newer);
        byte[] digest=MessageDigest.getInstance("SHA-256").digest(new byte[]{97,98,99});
        assertTrue(info.matches(3,digest));
        assertFalse(info.matches(2,digest));
        assertFalse(info.matches(3,new byte[32]));
    }

    @Test public void requiresOfficialStableReleaseAndAsset() throws Exception {
        for(String flag:new String[]{"draft","prerelease"})
            assertThrows(IOException.class,()->new ReleaseInfo(release().put(flag,true),"0.2.0"));
        JSONObject payload=release();
        JSONObject asset=payload.getJSONArray("assets").getJSONObject(0);
        asset.put("browser_download_url","https://example.org/NewsRadar-Android.apk");
        assertThrows(IOException.class,()->new ReleaseInfo(payload,"0.2.0"));
        assertTrue(ReleaseInfo.allowedRedirect(new URL("https://release-assets.githubusercontent.com/download")));
        assertFalse(ReleaseInfo.allowedRedirect(new URL("https://release-assets.githubusercontent.com.example.org/app")));
        assertFalse(ReleaseInfo.allowedRedirect(new URL("http://objects.githubusercontent.com/")));
    }
}
