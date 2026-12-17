package dev.jogak.cloud;

import android.content.Context;
import android.content.SharedPreferences;
import android.system.Os;
import android.util.AtomicFile;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.SecureRandom;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** One app-owned process, one private storage directory and one stable credential. */
final class Engine {
    final String name, password, version;
    final File base, data, log;
    final int port;
    final Context context;
    final SharedPreferences prefs;
    volatile String state = "idle";
    volatile Process child;

    static String token() {
        byte[] bytes = new byte[32];
        new SecureRandom().nextBytes(bytes);
        StringBuilder text = new StringBuilder();
        for (byte b : bytes) text.append(String.format(Locale.US,"%02x",b & 255));
        return text.toString();
    }

    Engine(Context c, String id, String release, int defaultPort) throws Exception {
        context = c;
        name = id; version = release;
        base = new File(c.getFilesDir(),"runtime/"+id);
        data = new File(c.getFilesDir(),"services/"+id);
        log = new File(base,"server.log");
        Files.createDirectories(base.toPath());
        Files.createDirectories(data.toPath());
        prefs=c.getSharedPreferences("services",Context.MODE_PRIVATE);
        port=prefs.getInt(name+".port",defaultPort);
        File key = new File(data,".key");
        if (!key.exists()) write(key,token());
        password=new String(Files.readAllBytes(key.toPath()),StandardCharsets.US_ASCII);
        if (!password.matches("[a-f0-9]{64}")) throw new IOException("Invalid credential");
    }

    static void write(File file,String text) throws IOException {
        AtomicFile target=new AtomicFile(file);
        FileOutputStream stream=target.startWrite();
        try {
            stream.write(text.getBytes(StandardCharsets.UTF_8));
            target.finishWrite(stream);
        } catch (IOException e) {
            target.failWrite(stream); throw e;
        }
    }

    static String asset(Context c,String path) throws IOException {
        try(InputStream in=c.getAssets().open(path); ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] block=new byte[8192];
            int n;
            while((n=in.read(block))!=-1) out.write(block,0,n);
            return out.toString("UTF-8");
        }
    }

    private void prepare() throws Exception {
        JSONObject table=new JSONObject(asset(context,"runtime.json")).getJSONObject(name);
        File lib=new File(context.getApplicationInfo().nativeLibraryDir);
        for(Iterator<String> it=table.keys();it.hasNext();) {
            String key=it.next(), value=table.getString(key);
            File file=new File(base,key);
            Files.createDirectories(file.getParentFile().toPath());
            if(value.startsWith("lib/")) {
                File target=new File(lib,new File(value).getName());
                if(!target.canRead()) throw new IOException("Missing packaged native library: "+key);
                if(Files.isSymbolicLink(file.toPath()) && Files.readSymbolicLink(file.toPath()).equals(target.toPath())) continue;
                Path temp=Files.createTempDirectory(base.toPath(),"link-");
                try {
                    File staged=new File(temp.toFile(),"link");
                    Os.symlink(target.getPath(),staged.getPath());
                    Os.rename(staged.getPath(),file.getPath());
                } finally { Files.deleteIfExists(temp); }
            } else {
                try(InputStream in=context.getAssets().open(value.substring(7))) {
                    Files.copy(in,file.toPath(),StandardCopyOption.REPLACE_EXISTING);
                }
            }
        }
    }

    ProcessBuilder command(String... args) {
        ProcessBuilder pb=new ProcessBuilder(args).directory(base).redirectErrorStream(true)
                .redirectOutput(ProcessBuilder.Redirect.appendTo(log));
        Map<String,String> env=pb.environment();
        env.clear();
        env.put("HOME",base.getAbsolutePath());
        env.put("TMPDIR",data.getAbsolutePath());
        env.put("PATH","/system/bin");
        env.put("LC_ALL","C");
        return pb;
    }

    Process spawn(ProcessBuilder pb) throws IOException {
        Process p=pb.start();
        try {p.getOutputStream().close();} catch(IOException ignored){}
        return p;
    }

    void run(ProcessBuilder pb,int seconds) throws Exception {
        Process p=spawn(pb);
        try {
            if(!p.waitFor(seconds,TimeUnit.SECONDS)) throw new IOException("Bootstrap timed out");
            if(p.exitValue()!=0) throw new IOException("Bootstrap exit "+p.exitValue());
        } finally {if(p.isAlive()) { p.destroyForcibly(); p.waitFor(); }}
    }

    void awaitLog(Process p,String needle,int seconds) throws Exception {
        for(int i=0;i<seconds*10;i++) {
            if(!p.isAlive()) throw new IOException("Server exit "+p.exitValue());
            if(log.isFile() && new String(Files.readAllBytes(log.toPath()),StandardCharsets.UTF_8).contains(needle))return;
            Thread.sleep(100);
        }
        throw new IOException("Readiness timeout");
    }

    private ProcessBuilder musl(String exe,String... args) {
        ProcessBuilder pb=command(base+"/lib/ld-musl-aarch64.so.1","--library-path",base+"/lib",base+"/bin/"+exe);
        Collections.addAll(pb.command(),args);
        return pb;
    }

    private Process redis() throws Exception {
        File config=new File(base,"redis.conf");
        write(config,"bind 127.0.0.1\nport "+port+"\nrequirepass "+password+"\ndir "+data+"\n"+
            "appendonly yes\nappendfsync everysec\nsave 300 1\nmaxmemory 32mb\nmaxmemory-policy noeviction\ndaemonize no\n");
        Process p=spawn(musl("redis-server",config.toString()));
        try {
            awaitLog(p,"Ready to accept connections",20);
            try(Socket socket=new Socket("127.0.0.1",port)){
                socket.setSoTimeout(2500);
                socket.getOutputStream().write(("AUTH "+password+"\r\nPING\r\n").getBytes(StandardCharsets.US_ASCII));
                BufferedReader in=new BufferedReader(new InputStreamReader(socket.getInputStream()));
                if(!"+OK".equals(in.readLine()) || !"+PONG".equals(in.readLine())) throw new IOException("Redis check failed");
            }
            return p;
        } catch(Exception error){p.destroy();p.waitFor(10,TimeUnit.SECONDS);throw error;}
    }

    private Process nginx() throws Exception {
        File dir=new File(data,"www");
        Files.createDirectories(dir.toPath());
        File index=new File(dir,"index.html");
        if(!index.exists()) write(index,"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"+
            "<title>JogakCloud</title><body style='background:#e4f4ff;color:#172949;font:18px system-ui;margin:12vw'>"+
            "<h1>JogakCloud</h1><p>nginx is running on this phone.</p><p lang=ko>이 폰에서 nginx가 실행 중입니다.</p></body>");
        write(new File(base,"nginx.conf"),"worker_processes 1; master_process off; daemon off; pid nginx.pid; error_log stderr notice; "+
            "events {worker_connections 64;} http {access_log off; client_body_temp_path tmp-client; proxy_temp_path tmp-proxy; "+
            "fastcgi_temp_path tmp-fastcgi; uwsgi_temp_path tmp-uwsgi; scgi_temp_path tmp-scgi; "+
            "server {listen 127.0.0.1:"+port+"; root "+dir+"; charset utf-8; default_type text/html; "+
            "location = /health {return 200 'JogakCloud';} } }");
        Process p=spawn(musl("nginx","-p",base+"/","-c","nginx.conf","-e","stderr"));
        try {
            for(int i=0;i<50 && p.isAlive();i++) {
                Thread.sleep(100);
                HttpURLConnection conn=(HttpURLConnection)new URL("http://127.0.0.1:"+port+"/health").openConnection(Proxy.NO_PROXY);
                conn.setConnectTimeout(500);conn.setReadTimeout(700);conn.setInstanceFollowRedirects(false);
                try {
                    if(conn.getResponseCode()==200 && "JogakCloud".equals(new BufferedReader(
                        new InputStreamReader(conn.getInputStream())).readLine()) && p.isAlive())return p;
                } catch(IOException ignored){} finally {conn.disconnect();}
            }
            throw new IOException("nginx startup failed");
        } catch(Exception error){p.destroy();p.waitFor(10,TimeUnit.SECONDS);throw error;}
    }

    void start() {
        try {
            write(log,"");
            prepare();
            switch(name) {
                case "nginx": child=nginx();break;
                case "redis": child=redis();break;
                case "mysql": child=MySQL.start(this);break;
                case "postgres": child=Postgres.start(this);break;
                default: throw new IllegalStateException();
            }
            if(!child.isAlive())throw new IOException("Early exit");
            prefs.edit().putBoolean(name,true).commit();
            state="running";
        } catch(Exception failure) {
            state="error";
            try(FileWriter writer=new FileWriter(log,true)) {
                writer.write("\n"+failure.toString().replace(password,"[redacted]")+"\n");
            } catch(IOException ignored){}
        }
    }

    void stop() {stop(true);}

    void stop(boolean remember) {
        if(remember)prefs.edit().putBoolean(name,false).commit();
        Process p=child;
        if(p!=null && p.isAlive()) {
            p.destroy();
            try {
                if(!p.waitFor(30,TimeUnit.SECONDS)) { state="running"; prefs.edit().putBoolean(name,true).commit();return; }
            } catch(InterruptedException e){ Thread.currentThread().interrupt();state="running";return; }
        }
        child=null;state="idle";
    }

    JSONObject status() throws Exception {
        // Only CloudService transitions state on child exit, serialized with the restart policy.
        JSONObject row=new JSONObject().put("name",name).put("version",version).put("owned",true).put("state",state);
        if(state.equals("running")) row.put("port",port).put("check",name.equals("redis")?"PONG":name.equals("nginx")?"HTTP 200":"TCP");
        return row;
    }
}
