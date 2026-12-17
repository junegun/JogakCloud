package dev.jogak.cloud;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import org.json.JSONObject;
import org.json.JSONException;
import java.io.IOException;

/** Opt-in recovery for one Wi-Fi access point. Never stores a URL, IP, code, or service share. */
final class NetworkRecovery {
    private final Context app;
    private final SharedPreferences prefs;
    private final KeyAccess keys;
    private String trusted;
    private TrustedBrowsers browsers;
    private long retryAt;
    private int failures;
    private String state = "off";
    private boolean closed;

    NetworkRecovery(Context context,SharedPreferences prefs,KeyAccess keys) {
        this.app=context;
        this.prefs=prefs;
        this.keys=keys;
        trusted=prefs.getString("trustedWifi","");
        loadBrowsers();
    }

    private void loadBrowsers() {
        final String stamp=trusted;
        browsers=stamp.isEmpty()?null:new TrustedBrowsers(new TrustedBrowsers.Store(){
            public String read(){return prefs.getString("browsers","");}
            public boolean write(String value){
                return stamp.equals(prefs.getString("trustedWifi",""))
                    && prefs.edit().putString("browsers",value).commit();
            }
        },stamp);
    }

    private boolean ssh(){return prefs.getBoolean("recoverSSH",false);}
    synchronized boolean enabled(){return !closed && !trusted.isEmpty();}
    private void reset(){retryAt=0;failures=0;}

    synchronized JSONObject status(int restarts) throws JSONException {
        boolean permitted=WifiTrust.permitted(app);
        String now=permitted?WifiTrust.current(app):"";
        boolean match=enabled() && trusted.equals(now);
        String display=!enabled()?"off":!permitted?"permission":!match?"waiting":state;
        return new JSONObject().put("network",enabled()).put("matched",match)
            .put("available",!now.isEmpty()).put("state",display).put("ssh",enabled() && ssh())
            .put("trustedBrowsers",browsers==null?0:browsers.count())
            .put("updates",prefs.getBoolean("updates",false))
            .put("watchdog",prefs.getBoolean("watchdog",true)).put("restarts",restarts);
    }

    synchronized boolean manage(Lan lan,String action) {
        return !closed && lan.manage(action,browsers);
    }

    synchronized boolean forget(Lan lan) {
        if (lan.dashboard()) manage(lan,"revoke");
        lan.unpin();
        keys.unpin();
        trusted=""; browsers=null; state="off";reset();
        return prefs.edit().remove("trustedWifi").remove("recoverSSH").remove("browsers").commit();
    }

    synchronized boolean stopSSH(){
        keys.unpin();
        return prefs.edit().remove("recoverSSH").commit();
    }

    synchronized boolean setting(String name,boolean on,Lan lan) {
        if (closed) return false;
        switch (name) {
            case "watchdog":case "updates":
                return prefs.edit().putBoolean(name,on).commit();
            case "network":
                if (!on) return forget(lan);
                String current=WifiTrust.current(app);
                if (current.isEmpty()) return false;
                if (enabled() && !trusted.equals(current)) return false;
                if (!enabled()) {
                    if (!prefs.edit().putString("trustedWifi",current).remove("browsers").remove("recoverSSH").commit())
                        return false;
                    trusted=current;loadBrowsers();
                }
                break;
            case "ssh":
                if (!on) return stopSSH();
                if (!enabled() || !trusted.equals(WifiTrust.current(app)) || !keys.registered()) return false;
                if (!prefs.edit().putBoolean("recoverSSH",true).commit()) return false;
                break;
            case "browsers":
                if (on) return false;
                return browsers==null || browsers.clear();
            default: return false;
        }
        reset();
        return true;
    }

    // Called on the service's serial executor, never from the Android main thread.
    synchronized void refresh(Lan lan) {
        if (!enabled()) return;
        String current=WifiTrust.current(app);
        if (!trusted.equals(current)) {
            // The listeners independently recheck the binding on accept and during their lifetime.
            if (lan.pinned()) lan.close();
            if (keys.pinned()) keys.disable();
            state="waiting"; reset();
            return;
        }
        long now=SystemClock.elapsedRealtime();
        if (now < retryAt) return;
        boolean ok=false;
        try {
            if (!lan.dashboard()) lan.resume(prefs.getInt("dashboardPort",Lan.HTTPS),trusted);
            ok=lan.pin(trusted,browsers);
        } catch (IOException | RuntimeException failed) { /* Retry only on the same Wi-Fi. */ }
        if (ssh()) {
            try {
                if (!keys.pinned() && !keys.resume(trusted)) ok=false;
            } catch (RuntimeException failed) {ok=false;}
        }
        if (ok) {
            state="active";reset();
        } else {
            state="retrying";
            retryAt=now+Math.min(60000L,3500L << Math.min(failures++,5));
        }
    }

    synchronized void close(){closed=true;}
}
