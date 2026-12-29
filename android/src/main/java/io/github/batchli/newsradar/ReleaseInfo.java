// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.IOException;
import java.net.URL;
import java.security.MessageDigest;

final class ReleaseInfo {
    static final String LATEST="https://api.github.com/repos/Batch-Li/NewsRadar/releases/latest";
    static final String PAGE="https://github.com/Batch-Li/NewsRadar/releases";
    static final String DOWNLOADS="https://batch-li.github.io/NewsRadar/downloads/";
    static final String CDN="https://cdn.jsdelivr.net/gh/Batch-Li/NewsRadar@android-download/";
    static final String RAW="https://raw.githubusercontent.com/Batch-Li/NewsRadar/android-download/";
    private static final String APK="NewsRadar-Android.apk";
    final String version, notes, url, digest, mirror;
    final int size;
    final boolean newer;

    private static int code(String name) throws IOException {
        if (!name.matches("(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,2})\\.(0|[1-9][0-9]{0,2})"))
            throw new IOException();
        String[] parts=name.split("\\.");
        int major=Integer.parseInt(parts[0]);
        if (major>=2100) throw new IOException();
        return major*1000000+Integer.parseInt(parts[1])*1000+Integer.parseInt(parts[2]);
    }

    ReleaseInfo(JSONObject json,String installed) throws IOException,JSONException {
        String tag=json.getString("tag_name");
        if (!tag.startsWith("v") || json.optBoolean("draft",true) || json.optBoolean("prerelease",true))
            throw new IOException();
        version=tag.substring(1);
        newer=code(version)>code(installed);
        url=PAGE+"/download/"+tag+"/"+APK;
        mirror=DOWNLOADS+APK+"?v="+version;
        JSONArray assets=json.getJSONArray("assets");
        JSONObject apk=null;
        for (int i=0;i<assets.length();i++) {
            JSONObject item=assets.getJSONObject(i);
            if (APK.equals(item.optString("name"))) {
                if (apk!=null) throw new IOException();
                apk=item;
            }
        }
        if (apk==null || !url.equals(apk.optString("browser_download_url"))
                || !"uploaded".equals(apk.optString("state"))) throw new IOException();
        long length=apk.getLong("size");
        String hash=apk.getString("digest");
        if (length<=0 || length>64*1024*1024 || !hash.matches("sha256:[0-9a-f]{64}")) throw new IOException();
        size=(int)length;
        digest=hash.substring(7);
        String body=json.optString("body","").replaceAll("(?m)^.*\\]\\(https?://.*$","")
                .replaceAll("(?m)^#+\\s*","").replace("**","").replaceAll("\\n{3,}","\n\n").trim();
        notes=body.length()>600?body.substring(0,600)+"…":body;
    }

    static boolean allowedRedirect(URL target) {
        return "https".equals(target.getProtocol()) && target.getUserInfo()==null && target.getPort()==-1
                && target.getRef()==null && ("release-assets.githubusercontent.com".equals(target.getHost())
                || "objects.githubusercontent.com".equals(target.getHost()));
    }

    String[] downloadUrls() {
        return new String[]{CDN+APK+"?v="+version,mirror,url,RAW+APK};
    }

    static boolean canAppend(String range,long offset,int size) {
        return offset>0 && offset<size && ("bytes "+offset+"-"+(size-1)+"/"+size).equals(range);
    }

    boolean matches(int length,byte[] hash) {
        byte[] expected=new byte[32];
        for (int i=0;i<32;i++) expected[i]=(byte)Integer.parseInt(digest.substring(i*2,i*2+2),16);
        return length==size && MessageDigest.isEqual(expected,hash);
    }
}
