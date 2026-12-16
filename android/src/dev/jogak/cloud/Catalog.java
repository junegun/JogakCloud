package dev.jogak.cloud;

import android.content.Context;
import android.os.SystemClock;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Only immutable, individually pinned APK payloads are installed. */
final class Catalog {
    static final String[] APPS={"python","node","java","windows"};
    static final String[] VERSION={"3.12.16","24.24.0","17.0.19","QEMU 11.1.4 x64"};
    static final String[] COMMAND={"python3 --version","node --version","java -version","jogak windows check"};
    final Context app;
    final Path tools;
    private final Path nativeDir;
    private final Set<String> ready=new HashSet<>();
    volatile String probe="idle";
    volatile long ms;
    volatile java.lang.Process guest;
    volatile boolean closed;
    Catalog(Context app){
        this.app=app;
        tools=app.getFilesDir().toPath().resolve("packages");
        nativeDir=Paths.get(app.getApplicationInfo().nativeLibraryDir);
    }
    boolean installed(String name) {
        return Files.isRegularFile(tools.resolve("."+name+"-active"),LinkOption.NOFOLLOW_LINKS);
    }

    private void materialize(JSONObject all,String group)throws Exception {
        if(ready.contains(group))return;
        JSONObject entries=all.getJSONObject(group);
        for(Iterator<String> it=entries.keys();it.hasNext();){
            if(closed)throw new InterruptedIOException();
            String key=it.next(),payload=entries.getString(key);
            Path dest=tools.resolve(key), parent=dest.getParent();
            Files.createDirectories(parent);
            if(payload.startsWith("lib/")){
                Path target=nativeDir.resolve(Paths.get(payload).getFileName());
                if(!Files.isReadable(target))throw new IOException("Missing runtime");
                if(Files.isSymbolicLink(dest)&&Files.readSymbolicLink(dest).equals(target))continue;
                Path temp=Files.createTempFile(parent,"link-",null);
                try {
                    Files.delete(temp);
                    Files.createSymbolicLink(temp,target);
                    Files.move(temp,dest,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                } finally {Files.deleteIfExists(temp);}
            }else{
                Path temp=Files.createTempFile(parent,"copy-",null);
                try(InputStream in=app.getAssets().open(payload.substring(7))){
                    Files.copy(in,temp,StandardCopyOption.REPLACE_EXISTING);
                    Files.move(temp,dest,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                } finally {Files.deleteIfExists(temp);}
            }
        }
        ready.add(group);
    }
    synchronized void install(String name)throws Exception{
        if(!Arrays.asList(APPS).contains(name)&&!"probe".equals(name))throw new IllegalArgumentException("invalid");
        JSONObject all=new JSONObject(Engine.asset(app,"extras.json"));
        materialize(all,"common");
        materialize(all,name);
        if(!"probe".equals(name))Engine.write(tools.resolve("."+name+"-active").toFile(),nativeDir.toString());
    }
    synchronized void refresh()throws Exception{
        for(String n:APPS)if(installed(n)){
            String old=new String(Files.readAllBytes(tools.resolve("."+n+"-active")),StandardCharsets.UTF_8);
            if(!nativeDir.toString().equals(old))install(n);
        }
    }
    static void configure(Context app,Map<String,String> env){
        String home=new File(app.getFilesDir(),"packages").getPath();
        env.put("JOGAK_TOOLS",home);
        env.put("PATH",home+"/bin:/system/bin");
        env.put("PYTHONHOME",home+"/usr");
        env.put("PYTHONDONTWRITEBYTECODE","1");
        env.put("PYTHONUTF8","1");
        env.put("SSL_CERT_FILE",home+"/etc/ssl/certs/ca-certificates.crt");
        env.put("JAVA_HOME",home+"/usr/lib/jvm/java-17-openjdk");
    }
    void probe(){
        java.lang.Process child=null;
        long start=SystemClock.elapsedRealtime();
        File log=new File(app.getCacheDir(),"uefi-probe.log");
        boolean ok=false;
        try{
            install("probe");
            ProcessBuilder pb=Studio.androidShell(app);
            pb.environment().put("LD_LIBRARY_PATH",tools+"/qemu/lib:"+tools+"/qemu/lib/pulseaudio");
            pb.command(tools+"/qemu/bin/qemu-system-aarch64","-nodefaults","-no-user-config","-display","none","-nic","none",
                "-machine","virt,gic-version=3","-accel","tcg,thread=single,tb-size=8","-cpu","max",
                "-smp","1","-m","192M","-monitor","none","-serial","stdio","-no-reboot",
                "-bios",tools+"/usr/share/AAVMF/QEMU_EFI.fd","-drive","if=none,format=raw,readonly=on,id=boot,file="+tools+"/probe.img",
                "-device","virtio-blk-pci,drive=boot,bootindex=1");
            if(closed)return;
            child=pb.directory(app.getCacheDir()).redirectErrorStream(true).redirectOutput(log).start();
            guest=child;
            while(!closed && (SystemClock.elapsedRealtime()-start)<30000){
                boolean ended=child.waitFor(180,TimeUnit.MILLISECONDS);
                if(log.length()>512*1024)break;
                if(log.isFile()&&new String(Files.readAllBytes(log.toPath()),StandardCharsets.US_ASCII)
                    .contains("JOGAK-UEFI-AARCH64-OK")){ok=true;break;}
                if(ended)break;
            }
        }catch(Exception ex){if(ex instanceof InterruptedException)Thread.currentThread().interrupt();}
        finally{
            if(child!=null&&child.isAlive())child.destroyForcibly();
            guest=null;
            ms=SystemClock.elapsedRealtime()-start;
            probe=ok?"passed":"failed";
        }
    }
    void close(){
        closed=true;
        java.lang.Process p=guest;
        if(p!=null&&p.isAlive())p.destroyForcibly();
    }
}
