// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.HashMap;
import java.util.Map;

/** Activity-local plain text waiting for review. Only the UI thread accesses this queue. */
final class SharedNews {
    private static final int MAX_LENGTH=8000, MAX_PENDING=8;
    private final ArrayDeque<String> pending=new ArrayDeque<>();

    void offer(CharSequence input) throws ReaderStore.Notice {
        String text=input==null?"":input.toString().trim();
        if (text.length()>MAX_LENGTH) throw new ReaderStore.Notice("请选择 8000 字以内的内容分享");
        if (text.codePoints().allMatch(c->Character.isWhitespace(c)||Character.isSpaceChar(c)))
            throw new ReaderStore.Notice("请分享新闻标题、正文或链接");
        if (pending.size()>=MAX_PENDING) throw new ReaderStore.Notice("请先处理已有分享");
        pending.addLast(text);
    }

    JSONObject take() {
        String text=pending.pollFirst();
        Map<String,Object> result=new HashMap<>();
        result.put("text",text==null?"":text);
        result.put("remaining",pending.size());
        return new JSONObject(result);
    }
}
