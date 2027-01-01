// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import org.json.JSONObject;
import org.junit.Test;

import static org.junit.Assert.*;

public class SharedNewsTest {
    @Test public void takesPlainTextOnceInArrivalOrder() throws Exception {
        SharedNews inbox=new SharedNews();
        String original="新闻标题\n\"引述\" </script>\nhttps://example.org/story";
        StringBuilder source=new StringBuilder(original);
        inbox.offer(source);
        source.append("后续变更");
        inbox.offer("第二条");
        JSONObject first=inbox.take();
        assertEquals(original,first.getString("text"));
        assertEquals(1,first.getInt("remaining"));
        JSONObject second=inbox.take();
        assertEquals("第二条",second.getString("text"));
        assertEquals(0,second.getInt("remaining"));
        JSONObject empty=inbox.take();
        assertEquals("",empty.getString("text"));
        assertEquals(0,empty.getInt("remaining"));
    }

    @Test public void invalidInputCannotReplaceOrTruncateAnEarlierShare() throws Exception {
        SharedNews inbox=new SharedNews();
        String valid="文".repeat(8000);
        inbox.offer(valid);
        assertThrows(ReaderStore.Notice.class,()->inbox.offer(null));
        assertThrows(ReaderStore.Notice.class,()->inbox.offer(" \n　\t"));
        assertThrows(ReaderStore.Notice.class,()->inbox.offer(valid+"字"));
        assertEquals(valid,inbox.take().getString("text"));
        assertEquals("",inbox.take().getString("text"));
    }

    @Test public void excessSharesDoNotEvictUnreviewedNews() throws Exception {
        SharedNews inbox=new SharedNews();
        for (int i=0;i<8;i++) inbox.offer("第"+i+"条");
        assertThrows(ReaderStore.Notice.class,()->inbox.offer("超额"));
        assertEquals("第0条",inbox.take().getString("text"));
        inbox.offer("新分享");
        assertEquals(7,inbox.take().getInt("remaining"));
    }
}
