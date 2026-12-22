package dev.jogak.cloud;

import android.content.*;
import android.os.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.Executor;
import org.json.*;

/** Observe actual power and screen events on the phone. Never depend on a browser timer. */
final class ServerPower implements AutoCloseable {
    private final Context app;
    private final SharedPreferences prefs;
    private final PowerManager pm;
    private final PowerPolicy policy=new PowerPolicy();
    private final BatteryTrial trial;
    private final Runnable refresh;
    private PowerManager.WakeLock wake;
    private boolean plugged=true, known, closed, probing;
    private int level=-1;
    private long renew, settled=-1, nextProbe, epoch;
    private static long now() { return SystemClock.elapsedRealtime(); }

    ServerPower(Context context,SharedPreferences prefs,Runnable refresh) {
        this.app=context;
        this.prefs=prefs;
        this.refresh=refresh;
        pm=app.getSystemService(PowerManager.class);
        trial=new BatteryTrial(new BatteryTrial.Store() {
            public String read(){return prefs.getString("batteryTrial","");}
            public boolean write(String value){return prefs.edit().putString("batteryTrial",value).commit();}
        });
        IntentFilter filter=new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
        filter.addAction(Intent.ACTION_POWER_CONNECTED);
        filter.addAction(Intent.ACTION_POWER_DISCONNECTED);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        Intent initial=Build.VERSION.SDK_INT>=33
            ? app.registerReceiver(receiver,filter,Context.RECEIVER_NOT_EXPORTED)
            : app.registerReceiver(receiver,filter);
        battery(initial);
    }

    private boolean mode(){return prefs.getBoolean("powerMode",false);}
    private boolean keep(){return mode() && prefs.getBoolean("powerWake",false);}
    private void battery(Intent event) {
        if (event==null || !Intent.ACTION_BATTERY_CHANGED.equals(event.getAction())) return;
        int scale=event.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
        int reading=event.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
        int source=event.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
        level=scale>0 && reading>=0 && reading<=scale ? (int)(100L*reading/scale) : -1;
        known=source>=0 && event.getBooleanExtra(BatteryManager.EXTRA_PRESENT,true);
        plugged=source!=0;
        policy.observe(now(),level,plugged,mode());
    }

    private final BroadcastReceiver receiver=new BroadcastReceiver(){
        @Override public void onReceive(Context context,Intent event) {
            synchronized(ServerPower.this) {
                if (closed) return;
                String action=event.getAction();
                battery(event);
                if (Intent.ACTION_POWER_CONNECTED.equals(action)) {
                    plugged=true;
                    policy.observe(now(),level,true,mode());
                }
                if (Intent.ACTION_POWER_DISCONNECTED.equals(action)) {
                    plugged=false;
                    policy.observe(now(),level,false,mode());
                }
                if (Intent.ACTION_SCREEN_ON.equals(action) || pm.isInteractive()) {
                    trial.interrupt("screen");
                    settled=-1;
                } else if (plugged) {
                    trial.interrupt("power");
                    settled=-1;
                }
            }
            refresh.run();
        }
    };

    synchronized boolean paused(){return policy.paused();}
    synchronized void interrupted(String reason){trial.interrupt(reason);}

    synchronized boolean set(String option,boolean on,boolean ready) {
        if (closed) return false;
        if ("trial".equals(option)) {
            if (!on) {epoch++;return trial.cancel();}
            if (!mode() || !ready || !known || paused() || level<=BatteryTrial.LOW_LEVEL) return false;
            if (!trial.arm()) return false;
            epoch++;
            settled=-1;nextProbe=0;
            return true;
        }
        if ("mode".equals(option)) {
            SharedPreferences.Editor edit=prefs.edit().putBoolean("powerMode",on);
            if (!on) edit.putBoolean("powerWake",false);
            if (!edit.commit()) return false;
            if (!on) {epoch++;trial.cancel();}
        } else if ("wake".equals(option)) {
            if (on && !mode()) return false;
            if (!prefs.edit().putBoolean("powerWake",on).commit()) return false;
        } else return false;
        policy.observe(now(),level,plugged,mode());
        if (!keep()) release();
        return true;
    }

    private void release() {
        try { if (wake!=null && wake.isHeld()) wake.release(); }
        catch(RuntimeException ignored) { /* Bounded timeout even on release failure. */ }
        wake=null;renew=0;
    }

    private void lock(boolean busy,long current) {
        if (!keep() || !busy || closed) {release();return;}
        try {
            if (wake==null) {
                wake=pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"JogakCloud:Servers");
                wake.setReferenceCounted(false);
            }
            // A stalled service cannot keep the CPU awake indefinitely.
            if (!wake.isHeld() || current>=renew) {
                wake.acquire(90000L);
                renew=current+45000L;
            }
        } catch(RuntimeException denied) {release();}
    }

    static boolean healthy(Map<String,Engine> servers) {
        if (servers.size()!=4) return false;
        for (Engine e:servers.values()) {
            java.lang.Process child=e.child;
            if (!"running".equals(e.state) || child==null || !child.isAlive()) return false;
        }
        return true;
    }

    // Read-only readiness checks on the app's loopback services. Keep SQL credentials
    // inside the engines, and do not create repeated unauthenticated database sessions.
    private static boolean responds(Engine e,boolean web) throws IOException {
        try (Socket socket=new Socket()) {
            socket.connect(new InetSocketAddress("127.0.0.1",e.port),2000);
            socket.setSoTimeout(2500);
            OutputStream out=socket.getOutputStream();
            String request=web?"GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
                :"AUTH "+e.password+"\r\nPING\r\n";
            out.write(request.getBytes(StandardCharsets.US_ASCII));
            BufferedReader reader=new BufferedReader(new InputStreamReader(socket.getInputStream(),StandardCharsets.US_ASCII));
            String first=reader.readLine();
            return web ? first!=null && first.matches("HTTP/1[.][01] 200 .*")
                       : "+OK".equals(first) && "+PONG".equals(reader.readLine());
        }
    }

    synchronized void observe(Map<String,Engine> servers,boolean network,Executor queue) {
        if (closed) return;
        long current=now();
        boolean busy=false;
        for (Engine e:servers.values()) if ("running".equals(e.state) || "starting".equals(e.state)
                || "stopping".equals(e.state)) busy=true;
        lock(busy,current);
        String state=trial.snapshot().state;
        if (!"running".equals(state) && !"armed".equals(state)) return;
        String failure=paused()?"low":!healthy(servers)?"service":!network?"network":"";
        if (!known || plugged || pm.isInteractive() || !failure.isEmpty()) {
            settled=-1;
            if ("running".equals(state))
                trial.tick(current,System.currentTimeMillis(),plugged,pm.isInteractive(),known?level:-1,failure);
            return;
        }
        // USB removal itself can briefly illuminate a phone. Start only once it has settled.
        if (settled<0) settled=current;
        if (current-settled<15000 || current<nextProbe || probing) return;
        probing=true;
        final long generation=epoch;
        nextProbe=current+55000;
        queue.execute(()->{
            boolean ok=false;
            try {
                ok=healthy(servers) && responds(servers.get("nginx"),true) && responds(servers.get("redis"),false);
            } catch(IOException | RuntimeException unavailable) { /* Never log secrets. */ }
            synchronized(ServerPower.this) {
                probing=false;
                if (closed || generation!=epoch || settled<0) return;
                String problem=!healthy(servers)?"service":!ok?"probe":"";
                trial.tick(now(),System.currentTimeMillis(),plugged,pm.isInteractive(),known?level:-1,problem);
            }
        });
    }

    synchronized JSONObject status(boolean remote) throws JSONException {
        JSONObject p=new JSONObject().put("mode",mode()).put("wake",keep())
            .put("held",wake!=null && wake.isHeld()).put("plugged",plugged)
            .put("level",level).put("remainingMinutes",policy.minutes(now(),mode()))
            .put("saver",pm.isPowerSaveMode()).put("exempt",pm.isIgnoringBatteryOptimizations(app.getPackageName()))
            .put("paused",paused());
        if (!remote) {
            BatteryTrial.Snapshot t=trial.snapshot();
            p.put("interactive",pm.isInteractive());
            p.put("trial",new JSONObject().put("state",t.state).put("reason",t.reason)
                .put("seconds",t.seconds).put("samples",t.samples).put("gapSeconds",t.gapSeconds)
                .put("startedAt",t.startedAt).put("endedAt",t.endedAt)
                .put("startLevel",t.startLevel).put("endLevel",t.endLevel));
        }
        return p;
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed=true;
        trial.interrupt("restart");
        try {app.unregisterReceiver(receiver);} catch(IllegalArgumentException ignored) {}
        release();
    }
}
