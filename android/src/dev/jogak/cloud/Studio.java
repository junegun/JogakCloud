package dev.jogak.cloud;

import android.app.ActivityManager;
import android.content.Context;
import android.os.Build;
import android.os.SystemClock;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.util.concurrent.*;

/** Available only on the private loopback owner endpoint. Never mounted on Wi-Fi. */
final class Studio implements Closeable {
    final CloudService app;
    private final Catalog catalog;
    private final Map<String,Session> sessions=new HashMap<>();
    private final ScheduledExecutorService timer=Executors.newSingleThreadScheduledExecutor();
    private final ExecutorService jobs=Executors.newSingleThreadExecutor();
    private volatile String installing="",error="";
    private boolean closed;
    private static final int OUTPUT=131072;
    private static long now(){return SystemClock.elapsedRealtime();}
    private static final class Session {
        final Process proc;
        final StringBuilder pending=new StringBuilder();
        final BlockingQueue<byte[]> input=new ArrayBlockingQueue<>(12);
        volatile long seen=now();
        volatile boolean ended;
        Session(Process p){
            proc=p;
            new Thread(()->{
                try(Reader r=new InputStreamReader(proc.getInputStream(),StandardCharsets.UTF_8)){
                    int size;
                    char[] block=new char[4096];
                    while((size=r.read(block))!=-1) synchronized(pending){
                        pending.append(block,0,size);
                        if(pending.length()>OUTPUT)pending.delete(0,pending.length()-OUTPUT);
                    }
                }catch(IOException ignored){}
                finally {ended=true;input.clear();input.offer(new byte[0]);}
            },"terminal-output").start();
            new Thread(()->{
                try(OutputStream out=proc.getOutputStream()){
                    while(!ended){
                        byte[] b=input.take();
                        if(b.length==0)break;
                        out.write(b);out.flush();
                    }
                }catch(IOException|InterruptedException ignored){}
            },"terminal-input").start();
        }
        void close(){
            ended=true;
            input.clear();input.offer(new byte[0]);
            if(proc.isAlive())proc.destroy();
        }
        JSONObject poll() throws JSONException {
            synchronized(pending){
                JSONObject r=new JSONObject().put("output",pending.toString()).put("alive",!ended);
                pending.setLength(0);
                return r;
            }
        }
    }
    Studio(CloudService service) {
        app=service;
        catalog=new Catalog(service);
        jobs.execute(()->{
            try{catalog.refresh();}
            catch(Exception failed){error="refresh";}
        });
        timer.scheduleWithFixedDelay(this::expire,20,20,TimeUnit.SECONDS);
    }
    private synchronized void expire(){
        Iterator<Session> it=sessions.values().iterator();
        while(it.hasNext()){
            Session session=it.next();
            if(now()-session.seen>(session.ended?60000:600000)){it.remove();session.close();}
        }
    }
    @Override public synchronized void close(){
        closed=true;
        for(Session s:sessions.values())s.close();
        sessions.clear();
        catalog.close();
        timer.shutdownNow();
        jobs.shutdownNow();
    }
    static ProcessBuilder androidShell(Context ctx)throws IOException{
        File home=new File(ctx.getFilesDir(),"workspace");
        Files.createDirectories(home.toPath());
        if(Files.isSymbolicLink(home.toPath()))throw new IOException("Invalid workspace");
        ProcessBuilder pb=new ProcessBuilder("/system/bin/sh").directory(home);
        Map<String,String> env=pb.environment();env.clear();
        env.put("HOME",home.toString());env.put("TMPDIR",ctx.getCacheDir().toString());
        env.put("TERM","dumb");env.put("LANG","C.UTF-8");env.put("SHELL","/system/bin/sh");
        env.put("PS1","jogak $ ");
        env.put("ANDROID_ROOT","/system");env.put("ANDROID_DATA","/data");
        Catalog.configure(ctx,env);
        return pb;
    }

    private synchronized JSONObject terminal(String action,JSONObject req)throws Exception{
        if(closed)throw new IllegalArgumentException("busy");
        if(action.equals("open")){
            if(sessions.size()>=3)throw new IllegalArgumentException("busy");
            String n=req.getString("name");
            boolean android=n.equals("android");
            if(!android&&!Distro.installed(app,n))throw new IllegalArgumentException("missing");
            ProcessBuilder pb=android?androidShell(app):Distro.shell(app,n);
            List<String> cmd=new ArrayList<>();
            cmd.add(app.getApplicationInfo().nativeLibraryDir+"/libjogakssh.so");
            cmd.add("--pty");
            cmd.addAll(pb.command());
            cmd.add("-i");
            String id=Engine.token();
            sessions.put(id,new Session(pb.command(cmd).redirectErrorStream(true).start()));
            return new JSONObject().put("id",id);
        }
        String id=req.getString("id");
        Session s=sessions.get(id);
        if(s==null)throw new IllegalArgumentException("missing");
        s.seen=now();
        if(action.equals("poll")){
            JSONObject out=s.poll();
            if(!out.getBoolean("alive")){sessions.remove(id);s.close();}
            return out;
        }
        if(action.equals("close")){sessions.remove(id);s.close();}
        else {
            String text=action.equals("interrupt")?"\003":req.getString("text");
            if(text.length()>16384)throw new IllegalArgumentException("limit");
            if(!text.isEmpty()&&!s.input.offer(text.getBytes(StandardCharsets.UTF_8)))
                throw new IllegalArgumentException("busy");
        }
        return new JSONObject();
    }
    private synchronized void install(String name){
        boolean distro=Arrays.asList(Distro.names()).contains(name);
        if(!distro&&!Arrays.asList(Catalog.APPS).contains(name))throw new IllegalArgumentException("invalid");
        if(closed||!installing.isEmpty()||catalog.probe.equals("running"))throw new IllegalArgumentException("busy");
        error="";installing=name;
        jobs.execute(()->{
            try {
                android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
                if(distro)Distro.install(app,name);else catalog.install(name);
            }catch(Exception failed){
                android.util.Log.w("JogakCloud","Install "+name+" failed: "+failed.getClass().getSimpleName());
                error=name;
            }finally{installing="";}
        });
    }
    private synchronized void probe(){
        if(closed||catalog.probe.equals("running")||!installing.isEmpty())throw new IllegalArgumentException("busy");
        ActivityManager.MemoryInfo info=new ActivityManager.MemoryInfo();
        app.getSystemService(ActivityManager.class).getMemoryInfo(info);
        if(info.lowMemory||info.availMem<1536L*1024*1024){catalog.probe="lowMemory";return;}
        catalog.probe="running";
        jobs.execute(()->{
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
            catalog.probe();
        });
    }
    JSONObject handle(String action,Map<String,String> headers,InputStream in)throws Exception {
        String length=headers.get("content-length");
        if(headers.containsKey("transfer-encoding")||length==null||!length.matches("[0-9]{1,7}"))
            throw new IllegalArgumentException("invalid");
        int n=Integer.parseInt(length);
        if(n<2||n>(action.equals("write")?2850000:100000))throw new IllegalArgumentException("limit");
        byte[] bytes=new byte[n];
        new DataInputStream(in).readFully(bytes);
        JSONObject req=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
        switch(action){
            case "key":
                String op=req.getString("action");
                if(!op.matches("on|off|revoke"))throw new IllegalArgumentException("invalid");
                String reply=app.manageKey(op);
                if(!reply.startsWith("ok."))throw new IllegalArgumentException(reply.equals("busy")?"busy":"io");
                break;
            case "list":case "read":case "write":case "mkdir":case "delete":case "rename":
                return Workspace.handle(app,action,req);
            case "open":case "poll":case "interrupt":case "input":case "close":
                return terminal(action,req);
            case "install":install(req.getString("name"));break;
            case "probe":probe();break;
            case "compose":
                Set<String> names=Compose.parse(req.getString("yaml"));
                if(!app.compose(names))throw new IllegalArgumentException("busy");
                return new JSONObject().put("services",new JSONArray(names));
            default:throw new IllegalArgumentException("invalid");
        }
        return new JSONObject();
    }
    JSONObject status(ActivityManager.MemoryInfo mem)throws Exception {
        JSONArray distros=new JSONArray(),apps=new JSONArray();
        for(String name:Distro.names())distros.put(new JSONObject().put("name",name)
            .put("version",Distro.version(name)).put("installed",Distro.installed(app,name)));
        for(int i=0;i<Catalog.APPS.length;i++){
            String n=Catalog.APPS[i];
            apps.put(new JSONObject().put("name",n).put("version",Catalog.VERSION[i])
                .put("installed",catalog.installed(n)).put("command",Catalog.COMMAND[i]).put("shell","android"));
        }
        File kvm=new File("/dev/kvm");
        JSONObject windows=new JSONObject().put("arch",Build.SUPPORTED_ABIS[0]).put("kvm",kvm.canRead()&&kvm.canWrite())
            .put("memoryMiB",mem.availMem>>20).put("ms",catalog.ms).put("probe",catalog.probe)
            .put("uefi",catalog.probe.equals("passed"));
        return new JSONObject().put("distros",distros).put("apps",apps).put("installing",installing)
            .put("installError",error).put("ssh",OwnerSsh.active()).put("windows",windows);
    }
}
