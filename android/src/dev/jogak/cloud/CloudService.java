package dev.jogak.cloud;

import android.app.*;
import android.content.*;
import android.os.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONArray;
import org.json.JSONObject;

public final class CloudService extends Service {
    static final String STOP="dev.jogak.cloud.STOP";
    static volatile String url;
    private static volatile CloudService instance;
    private volatile Map<String,Engine> engines=Collections.emptyMap();
    private volatile Lan lan;
    private volatile boolean configuring, maintenance;
    private volatile String problem="";
    private SharedPreferences settings;

    static CloudService current() { return instance; }
    private void loadEngines() throws Exception {
        Map<String,Engine> next=new LinkedHashMap<>();
        next.put("nginx",new Engine(this,"nginx","1.28.3",18081));
        next.put("redis",new Engine(this,"redis","8.0.4",16381));
        next.put("postgres",new Engine(this,"postgres","16.16",15433));
        next.put("mysql",new Engine(this,"mysql","8.4.13",13308));
        engines=Collections.unmodifiableMap(next);
    }
    private final ExecutorService queue=Executors.newSingleThreadExecutor();
    private volatile boolean closing;
    private Panel panel;
    Studio studio;
    private KeyAccess keys;
    private NetworkRecovery recovery;
    private ServerPower power;
    private boolean lowSuspended;
    private long nextStopAttempt;
    private final RestartPolicy restarts=new RestartPolicy();
    private boolean recoveryQueued;
    private volatile long pausedUntil;
    private volatile String launchSource="manual";
    private int lastCount=-1;
    private final Handler main=new Handler(Looper.getMainLooper());
    private static final String CHANNEL="local_servers";

    static String connectionInfo(String name) {
        CloudService service=instance;
        Engine e=service==null?null:service.engines.get(name);
        if(e==null)return "";
        String host="127.0.0.1:"+e.port;
        if(name.equals("nginx")) return "http://"+host+"/";
        String user=name.equals("mysql")?"jogak":name.equals("postgres")?"postgres":"default";
        String db=name.equals("redis")?"0":user;
        return host+"\nUser · 계정   "+user+"\nDB   "+db+"\nPassword · 비밀번호\n"+e.password;
    }

    private Notification note(int count) {
        PendingIntent open=PendingIntent.getActivity(this,1,new Intent(this,MainActivity.class),
            PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent stop=PendingIntent.getService(this,2,new Intent(this,CloudService.class).setAction(STOP),
            PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this,CHANNEL).setSmallIcon(R.drawable.cloud)
            .setContentTitle("JogakCloud").setContentText(getString(R.string.notice,count))
            .setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true)
            .addAction(new Notification.Action.Builder(null,getString(R.string.stop),stop).build()).build();
    }

    // Preserve service preferences during a power pause. New starts and watchdog
    // retries are blocked until external power returns or the owner disables the mode.
    private void powerPause(long now) {
        lowSuspended=true;
        if (now<nextStopAttempt) return;
        boolean running=false;
        for (Engine e:engines.values()) {
            if ("starting".equals(e.state) || "stopping".equals(e.state)) return;
            if ("running".equals(e.state) || (e.child!=null && e.child.isAlive())) running=true;
        }
        if (!running) return;
        maintenance=true;
        queue.execute(()->{
            try {
                for (Engine e:engines.values()) {
                    if (!power.paused()) break;
                    if (e.child==null || !e.child.isAlive()) {
                        if ("running".equals(e.state)) e.state="idle";
                        continue;
                    }
                    e.state="stopping";
                    e.stop(false);
                }
            } finally {
                synchronized(CloudService.this) {
                    nextStopAttempt=SystemClock.elapsedRealtime()+30000L;
                    maintenance=false;
                }
                main.post(this::supervise);
            }
        });
    }

    private void enqueueStart(Engine e) {
        e.state="starting";
        queue.execute(()->{
            if (closing || power.paused()) {
                e.state="idle";
                return;
            }
            e.start();
        });
    }

    private synchronized void supervise() {
        if (closing || maintenance || configuring || recovery == null) return;
        long now=SystemClock.elapsedRealtime();
        boolean network=!recovery.enabled() || (lan.dashboard() && lan.pinned() &&
            (!settings.getBoolean("recoverSSH",false) || (keys.enabled() && keys.pinned())));
        power.observe(engines,network,queue);
        if (power.paused()) {
            powerPause(now);
            if (maintenance) return;
        } else if (lowSuspended) {
            lowSuspended=false;
            nextStopAttempt=0;
            for (Engine e:engines.values()) {
                if (e.prefs.getBoolean(e.name,false) && ("idle".equals(e.state) || "error".equals(e.state)))
                    action("start",e.name);
            }
        }
        if (pausedUntil>0) {
            if (now<pausedUntil) return;
            pausedUntil=0;
            for (Engine e:engines.values())
                if (e.prefs.getBoolean(e.name,false) && e.state.equals("idle")) action("start",e.name);
        }
        for (Engine e:engines.values()) {
            if (e.state.equals("running") && e.child!=null && !e.child.isAlive()) e.state="error";
            if (!power.paused() && settings.getBoolean("watchdog",true)
                && restarts.shouldRestart(e.name,e.state,e.prefs.getBoolean(e.name,false),now)
                && (e.child==null || !e.child.isAlive())) {
                enqueueStart(e);
            }
        }
        if (!recoveryQueued && recovery.enabled()) {
            recoveryQueued=true;
            queue.execute(()->{
                try {
                    if (!closing && !maintenance && !configuring) recovery.refresh(lan);
                } finally { synchronized (CloudService.this) {recoveryQueued=false;} }
            });
        }
    }

    private final Runnable monitor=new Runnable(){
        public void run() {
            if(closing)return;
            supervise();
            int count=0;
            for(Engine e:engines.values()) {
                if(e.state.equals("running"))count++;
            }
            if(count!=lastCount) {
                lastCount=count;
                getSystemService(NotificationManager.class).notify(1,note(count));
            }
            main.postDelayed(this,3500);
        }
    };

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager=getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL,getString(R.string.channel),NotificationManager.IMPORTANCE_LOW));
        startForeground(1,note(0));
        try {
            settings=getSharedPreferences("settings",MODE_PRIVATE);
            if (!settings.contains("updates"))
                settings.edit().putBoolean("updates",settings.getBoolean("boot",false)).apply();
            Backup.recover(getFilesDir());
            loadEngines();
            studio=new Studio(this);
            panel=new Panel(this);
            keys=new KeyAccess(this,panel);
            lan=new Lan(this,panel,engines);
            recovery=new NetworkRecovery(this,settings,keys);
            power=new ServerPower(this,settings,()->main.post(this::supervise));
            instance=this;
            url=panel.start();
            main.post(monitor);
        } catch(Exception error) {
            android.util.Log.e("JogakCloud","Local dashboard start failed: "+error.getClass().getSimpleName());
            stopSelf();
        }
    }

    @Override public int onStartCommand(Intent intent,int flags,int id) {
        if(intent!=null && STOP.equals(intent.getAction())){
            shutdown();return START_NOT_STICKY;
        }
        if (intent==null) launchSource="restart";
        else if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) launchSource="boot";
        else if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction())) launchSource="update";
        if(!closing && !maintenance && pausedUntil==0 && instance==this)for(Engine e:engines.values())
            if(e.prefs.getBoolean(e.name,false) && e.state.equals("idle"))action("start",e.name);
        return START_STICKY;
    }

    synchronized boolean action(String verb,String name) {
        Engine e=engines.get(name);
        if(closing || maintenance || configuring || e==null || pausedUntil!=0)return false;
        if(verb.equals("start") && !power.paused() && (e.state.equals("idle") || e.state.equals("error"))) {
            restarts.reset(name);
            enqueueStart(e);return true;
        }
        if(verb.equals("stop") && (e.state.equals("running") || e.state.equals("error"))) {
            power.interrupted("service");
            restarts.reset(name);
            e.state="stopping";
            queue.execute(e::stop);return true;
        }
        return false;
    }

    // The authorized USB owner can request a clean database stop just before reboot.
    // Keep the desired set intact and resume it if the reboot is cancelled.
    synchronized boolean prepareReboot() {
        if (closing || maintenance || configuring || pausedUntil!=0 || !settings.getBoolean("boot",false)) return false;
        for (Engine e:engines.values())
            if (!"running".equals(e.state) && !"idle".equals(e.state)) return false;
        power.interrupted("service");
        maintenance=true;
        queue.execute(()->{
            try {
                for (Engine e:engines.values()) if ("running".equals(e.state)) {
                    e.state="stopping";
                    e.stop(false);
                }
            } finally {
                boolean stopped=true;
                for (Engine e:engines.values())
                    if (!"idle".equals(e.state) || (e.child!=null && e.child.isAlive())) stopped=false;
                // Never report a safe reboot on a timeout. Let the supervisor resume
                // the services already stopped on the next pass, even without watchdog.
                pausedUntil=SystemClock.elapsedRealtime()+(stopped ? 120000 : 0);
                maintenance=false;
            }
        });
        return true;
    }

    private synchronized void shutdown() {
        if(closing)return;
        closing=true;
        if(recovery!=null){recovery.forget(lan);recovery.close();}
        if(keys!=null)keys.close();
        if(lan!=null)lan.close();
        queue.execute(()->{
            for(Engine e:engines.values())e.stop();
            main.post(()->{stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();});
        });
    }

    @Override public void onDestroy() {
        main.removeCallbacks(monitor);
        if(power!=null) power.close();
        instance=null;url=null;
        if(recovery!=null)recovery.close();
        if(panel!=null)panel.close();
        if(keys!=null)keys.close();
        if(studio!=null)studio.close();
        OwnerSsh.close();
        if(lan!=null)lan.close();
        if(!closing){
            closing=true;
            queue.execute(()->{for(Engine e:engines.values()) {
                java.lang.Process p=e.child;
                if(p!=null && p.isAlive()) p.destroy();
            }});
        }
        queue.shutdown();
        super.onDestroy();
    }


    @Override public IBinder onBind(Intent intent){return null;}

    synchronized boolean compose(Set<String> names) {
        if(closing||maintenance||configuring||pausedUntil!=0||power.paused())return false;
        for(String n:names) {
            Engine e=engines.get(n);
            if(e==null||e.state.equals("stopping"))return false;
        }
        for(String n:names) {
            Engine e=engines.get(n);
            if(e.state.equals("idle")||e.state.equals("error"))action("start",n);
        }
        return true;
    }

    synchronized String manageKey(String op) {
        if(closing||keys==null)return "unavailable";
        if((configuring||maintenance)&&!("status".equals(op)||"off".equals(op)||"revoke".equals(op)))return "busy";
        if (("off".equals(op)||"revoke".equals(op)) && !recovery.stopSSH()) return "unavailable";
        return keys.control(op);
    }

    synchronized boolean manageLan(String action) {
        return !closing && !maintenance && !configuring && lan != null && recovery.manage(lan,action);
    }

    synchronized boolean setting(String[] path, String requestedPort, String requestedNetwork) {
        if(maintenance || configuring || closing || pausedUntil!=0)return false;
        if ("power".equals(path[0])) {
            boolean changed=power.set(path[1],"on".equals(path[2]),ServerPower.healthy(engines));
            if (changed) main.post(this::supervise);
            return changed;
        }
        if ("recovery".equals(path[0])) {
            boolean ok=recovery.setting(path[1],"on".equals(path[2]),lan);
            if (ok && "watchdog".equals(path[1])) for (Engine e:engines.values()) restarts.reset(e.name);
            if (ok && ("network".equals(path[1]) || "ssh".equals(path[1]))) {
                problem="";
                queue.execute(()->{if(!closing && !maintenance)recovery.refresh(lan);});
            }
            return ok;
        }
        if(path[0].equals("boot")) {
            boolean ok=settings.edit().putBoolean("boot",path[1].equals("on")).remove("bootFailed").commit();
            problem=ok?"":"boot"; return ok;
        }
        boolean enable = "wifi".equals(path[0]) && "on".equals(path[1]);
        final int port;
        final DashboardNetwork extra;
        try {
            if (enable && requestedPort != null && !requestedPort.matches("[1-9][0-9]{3,4}")) return false;
            port = enable && requestedPort != null ? Integer.parseInt(requestedPort)
                : settings.getInt("dashboardPort", Lan.HTTPS);
            if (enable && !lan.availablePort(port)) return false;
            extra = enable ? DashboardNetwork.parse(requestedNetwork) : DashboardNetwork.LOCAL;
        } catch (IllegalArgumentException invalid) { return false; }
        configuring=true;
        queue.execute(()->{
            try {
                if ("wifi".equals(path[0]) && !enable && !recovery.forget(lan)) throw new IOException();
                if ("wifi".equals(path[0]) && "disable".equals(path[1])) keys.disable();
                lan.change(path,port,extra);
                if (enable) settings.edit().putInt("dashboardPort",port).apply();
                recovery.refresh(lan);
                problem="";
            } catch(Exception failed) {
                problem="wifi";
            } finally {configuring=false;}
        });
        return true;
    }

    // Serialize snapshots with lifecycle actions. A maintenance stop preserves
    // restart preferences, including if the phone loses power during a snapshot.
    void transfer(boolean restore,InputStream input,OutputStream output,char[] password) throws Exception {
        Future<?> job;
        synchronized(this) {
            if(maintenance || configuring || closing || pausedUntil!=0)throw new IOException("busy");
            for(Engine e:engines.values())
                if(e.state.equals("starting") || e.state.equals("stopping"))throw new IOException("busy");
            power.interrupted("service");
            maintenance=true;
            job=queue.submit(()->{
                Set<String> restart=new LinkedHashSet<>();
                try {
                    if(restore){if(!recovery.forget(lan))throw new IOException("access");keys.disable();lan.close();}
                    for(Engine e:engines.values()) {
                        if(e.child!=null && e.child.isAlive()) {
                            restart.add(e.name);
                            e.state="stopping";
                            e.stop(false);
                            if(e.child!=null && e.child.isAlive())throw new IOException("busy");
                        }
                    }
                    if(restore) {
                        Backup.restore(getFilesDir(),input,password);
                        lan.close();
                        loadEngines();
                        lan=new Lan(this,panel,engines);
                    } else Backup.save(getFilesDir(),output,password);
                    problem="";
                    return null;
                } catch(Exception err) {
                    problem=restore?"restore":"backup";
                    throw err;
                } finally {
                    try {
                        for(String name:restart) {
                            Engine e=engines.get(name);
                            if(!closing && !power.paused() && (e.child==null || !e.child.isAlive())) {
                                e.state="starting";e.start();
                            }
                        }
                    } finally {maintenance=false;}
                }
            });
        }
        job.get();
    }

    JSONObject status(boolean remote) throws Exception {
        JSONObject phone=new JSONObject().put("android",Build.VERSION.RELEASE).put("model",Build.MODEL)
            .put("kernel",android.system.Os.uname().release).put("arch",Build.SUPPORTED_ABIS[0]);
        ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(mem);
        phone.put("MemAvailable",mem.availMem/1024).put("MemTotal",mem.totalMem/1024)
            .put("storageTotal",getFilesDir().getTotalSpace()).put("storageFree",getFilesDir().getUsableSpace())
            .put("uptimeSeconds",android.os.SystemClock.elapsedRealtime()/1000);
        Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if(battery!=null) {
            phone.put("level",battery.getIntExtra(BatteryManager.EXTRA_LEVEL,0))
                .put("temperature",battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,0));
        }
        JSONArray rows=new JSONArray();
        for(Engine e:engines.values())rows.put(e.status());
        Lan link=lan;
        String error=problem;
        if(error.isEmpty() && settings.getBoolean("bootFailed",false))error="boot";
        if(error.isEmpty() && !link.error().isEmpty())error="wifi";
        JSONObject config=new JSONObject()
            .put("boot",settings.getBoolean("boot",false)).put("remote",remote)
            .put("lan",link.dashboard()).put("services",new JSONArray(link.services()))
            .put("host",link.host()).put("busy",configuring).put("maintenance",maintenance || pausedUntil!=0)
            .put("power",power.status(remote)).put("error",error);
        if(!remote) {
            link.describe(config,settings.getInt("dashboardPort",Lan.HTTPS));
            config.put("recovery",recovery.status(restarts.count()).put("source",launchSource).put("prepared",pausedUntil>SystemClock.elapsedRealtime()));
        }
        JSONObject result=new JSONObject().put("standalone",true).put("phone",phone).put("services",rows).put("settings",config);
        if(!remote)result.put("studio",studio.status(mem).put("key",keys.status()));
        return result;
    }
}
