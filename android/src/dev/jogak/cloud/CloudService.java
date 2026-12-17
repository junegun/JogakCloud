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

    private final Runnable monitor=new Runnable(){
        public void run() {
            if(closing)return;
            int count=0;
            for(Engine e:engines.values()) {
                if(e.state.equals("running") && e.child!=null && !e.child.isAlive())e.state="error";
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
            Backup.recover(getFilesDir());
            loadEngines();
            studio=new Studio(this);
            panel=new Panel(this);
            keys=new KeyAccess(this,panel);
            lan=new Lan(this,panel,engines);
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
        if(!closing && !maintenance && instance==this)for(Engine e:engines.values())
            if(e.prefs.getBoolean(e.name,false) && e.state.equals("idle"))action("start",e.name);
        return START_STICKY;
    }

    synchronized boolean action(String verb,String name) {
        Engine e=engines.get(name);
        if(closing || maintenance || configuring || e==null)return false;
        if(verb.equals("start") && (e.state.equals("idle") || e.state.equals("error"))) {
            e.state="starting";
            queue.execute(e::start);return true;
        }
        if(verb.equals("stop") && e.state.equals("running")) {
            e.state="stopping";
            queue.execute(e::stop);return true;
        }
        return false;
    }

    private synchronized void shutdown() {
        if(closing)return;
        closing=true;
        if(keys!=null)keys.close();
        if(lan!=null)lan.close();
        queue.execute(()->{
            for(Engine e:engines.values())e.stop();
            main.post(()->{stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();});
        });
    }

    @Override public void onDestroy() {
        main.removeCallbacks(monitor);
        instance=null;url=null;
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
        if(closing||maintenance||configuring)return false;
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
        return keys.control(op);
    }

    synchronized boolean manageLan(String action) {
        return !closing && !maintenance && !configuring && lan != null && lan.manage(action);
    }

    synchronized boolean setting(String[] path, String requestedPort, String requestedNetwork) {
        if(maintenance || configuring || closing)return false;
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
                if ("wifi".equals(path[0]) && "disable".equals(path[1])) keys.disable();
                lan.change(path,port,extra);
                if (enable) settings.edit().putInt("dashboardPort",port).apply();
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
            if(maintenance || configuring || closing)throw new IOException("busy");
            for(Engine e:engines.values())
                if(e.state.equals("starting") || e.state.equals("stopping"))throw new IOException("busy");
            maintenance=true;
            job=queue.submit(()->{
                Set<String> restart=new LinkedHashSet<>();
                try {
                    if(restore){keys.disable();lan.close();}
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
                            if(!closing && (e.child==null || !e.child.isAlive())) {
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
            .put("host",link.host()).put("busy",configuring).put("maintenance",maintenance)
            .put("error",error);
        if(!remote)link.describe(config,settings.getInt("dashboardPort",Lan.HTTPS));
        JSONObject result=new JSONObject().put("standalone",true).put("phone",phone).put("services",rows).put("settings",config);
        if(!remote)result.put("studio",studio.status(mem).put("key",keys.status()));
        return result;
    }
}
