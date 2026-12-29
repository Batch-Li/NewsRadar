// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.content.SharedPreferences;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.time.LocalDate;

/** Durable per-device allowance shared by the UI, translations and analysis workers. */
final class UsageMeter {
    private static final String KEY="dailyUsage";
    private final String date;
    private final long input, output;
    private final double inPrice, outPrice;

    private UsageMeter(String date,long input,long output,double inPrice,double outPrice) {
        this.date=date;
        this.input=input;
        this.output=output;
        this.inPrice=inPrice;
        this.outPrice=outPrice;
    }

    static void validate(JSONObject cfg) throws ReaderStore.Notice {
        for (String key:new String[]{"dailyCalls","dailyBudget","inputPrice","outputPrice"}) {
            double value=cfg.has(key)?cfg.optDouble(key,Double.NaN):0;
            if (!Double.isFinite(value)||value<0||key.equals("dailyCalls")&&value!=(int)value)
                throw new ReaderStore.Notice("请检查每日限额和模型单价。");
        }
        if (cfg.optDouble("dailyBudget",0)>0 &&
                (cfg.optDouble("inputPrice",0)<=0||cfg.optDouble("outputPrice",0)<=0))
            throw new ReaderStore.Notice("启用预算前请填写输入和输出单价。");
    }

    static JSONObject current(String raw,String date) throws Exception {
        JSONObject usage=new JSONObject(raw);
        if (date.equals(usage.optString("date"))) return usage;
        return new JSONObject().put("date",date).put("calls",0).put("input",0)
                .put("output",0).put("cost",0.0).put("pending",0);
    }

    private static JSONObject today(SharedPreferences prefs) throws Exception {
        return current(prefs.getString(KEY,"{}"),LocalDate.now().toString());
    }

    static synchronized JSONObject read(SharedPreferences prefs) throws Exception {
        JSONObject usage=today(prefs);
        usage.put("estimated",usage.optInt("pending")>0);
        usage.remove("pending");
        return usage;
    }

    private static void write(SharedPreferences prefs,JSONObject usage) throws Exception {
        if (!prefs.edit().putString(KEY,usage.toString()).commit())
            throw new ReaderStore.Notice("未能保存用量，请检查设备存储空间。");
    }

    // Commit the full reservation before dispatch. A timeout or process death may still be billed.
    static synchronized UsageMeter reserve(SharedPreferences prefs,JSONObject cfg,JSONObject request,boolean test)
            throws Exception {
        JSONObject usage=today(prefs);
        UsageMeter meter=allocate(usage,cfg,request,test);
        write(prefs,usage);
        return meter;
    }

    static UsageMeter allocate(JSONObject usage,JSONObject cfg,JSONObject request,boolean test) throws Exception {
        validate(cfg);
        int calls=cfg.optInt("dailyCalls");
        if (calls>0&&usage.getLong("calls")>=calls) throw new ReaderStore.Notice("今日模型调用已达上限。");
        double budget=cfg.optDouble("dailyBudget",0), in=cfg.optDouble("inputPrice",0), out=cfg.optDouble("outputPrice",0);
        // UTF-8 bytes plus message framing form a conservative input estimate for byte-based tokenizers.
        long input=request.toString().getBytes(StandardCharsets.UTF_8).length+128L;
        long output=test?32:8192;
        if (budget>0) {
            double remaining=(budget-usage.getDouble("cost"))*1_000_000-input*in;
            output=Math.min(output,(long)Math.floor(remaining/out));
            if (output<(test?8:128)) throw new ReaderStore.Notice("今日模型预算不足。");
        }
        if (budget>0||test) request.put("max_tokens",output);
        UsageMeter meter=new UsageMeter(usage.getString("date"),input,output,in,out);
        usage.put("calls",usage.getLong("calls")+1).put("pending",usage.getInt("pending")+1);
        meter.adjust(usage,input,output);
        return meter;
    }

    private void adjust(JSONObject usage,long deltaIn,long deltaOut) throws Exception {
        double cost=usage.getDouble("cost")+(deltaIn*inPrice+deltaOut*outPrice)/1_000_000;
        usage.put("input",usage.getLong("input")+deltaIn).put("output",usage.getLong("output")+deltaOut)
                .put("cost",Math.max(0,cost));
    }

    void reconcile(JSONObject usage,JSONObject reported) throws Exception {
        if (!date.equals(usage.getString("date"))||reported==null) return;
        long actualIn=reported.optLong("prompt_tokens",reported.optLong("input_tokens",-1));
        long actualOut=reported.optLong("completion_tokens",reported.optLong("output_tokens",-1));
        boolean gotInput=actualIn>0&&actualIn<=Integer.MAX_VALUE;
        boolean gotOutput=actualOut>=0&&actualOut<=Integer.MAX_VALUE;
        if (usage.getInt("pending")<=0||usage.getLong("input")<input||usage.getLong("output")<output) return;
        adjust(usage,gotInput?actualIn-input:0,gotOutput?actualOut-output:0);
        if (gotInput&&gotOutput) usage.put("pending",usage.getInt("pending")-1);
    }

    void finish(SharedPreferences prefs,JSONObject reported) throws Exception {
        synchronized (UsageMeter.class) {
            JSONObject usage=today(prefs);
            reconcile(usage,reported);
            write(prefs,usage);
        }
    }
}
