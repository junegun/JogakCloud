package dev.jogak.cloud;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.*;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;
import org.json.JSONArray;

/** One owner key. Only the USB provider can enroll a public key. The phone
 * holds a distinct server identity. Sharing never resumes on a new network. */
final class KeyAccess implements Closeable {
    static final int PORT=18222;
    private final Context context;
    private final SharedPreferences prefs;
    private final Lan lan;
    private boolean closed;

    KeyAccess(Context c,Panel panel){
        context=c;
        prefs=c.getSharedPreferences("owner-ssh",Context.MODE_PRIVATE);
        lan=new Lan(c,panel,Collections.emptyMap());
    }

    static boolean publicBlob(String encoded) {
        if(encoded==null||!encoded.matches("[A-Za-z0-9_-]{68}"))return false;
        byte[] data=Base64.getUrlDecoder().decode(encoded);
        byte[] prefix={0,0,0,11,'s','s','h','-','e','d','2','5','5','1','9',0,0,0,32};
        return data.length==51&&Arrays.equals(prefix,Arrays.copyOf(data,prefix.length));
    }

    private static String fingerprint(String key) throws Exception {
        if(!publicBlob(key))return "";
        byte[] hash=MessageDigest.getInstance("SHA-256").digest(Base64.getUrlDecoder().decode(key));
        return "SHA256:"+Base64.getEncoder().withoutPadding().encodeToString(hash);
    }

    static String call(String op) {
        CloudService service=CloudService.current();
        return service==null?"unavailable":service.manageKey(op);
    }
    private String owner(){return prefs.getString("owner","none");}
    private String host(){return prefs.getString("host","none");}

    private String reply(){
        String ip=lan.host();
        return "ok."+owner()+"."+host()+"."+URI.create(CloudService.url).getPort()+"."
            +(ip.isEmpty()?"0.none":PORT+"."+ip);
    }

    synchronized JSONObject status() throws Exception {
        String ip=lan.host();
        return new JSONObject().put("paired",publicBlob(owner())).put("enabled",!ip.isEmpty())
            .put("fingerprint",fingerprint(owner())).put("hostFingerprint",fingerprint(host()))
            .put("host",ip).put("port",PORT);
    }
    synchronized boolean registered() { return publicBlob(owner()) && publicBlob(host()); }
    synchronized boolean enabled() { return lan.enabled(); }
    synchronized boolean pinned() { return lan.pinned(); }
    synchronized void unpin() { lan.unpin(); }
    synchronized boolean resume(String required) {
        if (closed || !registered() || required.isEmpty()) return false;
        if (lan.enabled()) return lan.pin(required, null);
        return control("on", required).startsWith("ok.");
    }

    synchronized void disable(){lan.close();}
    @Override public synchronized void close(){closed=true;disable();}

    // Use the very same ProcessBuilder as USB SSH. The separate SSH endpoint
    // selects an installed guest from this local list, never from a client path.
    private String shells() throws Exception {
        JSONObject shells=new JSONObject();
        for(String name:Distro.names()){
            if(!Distro.installed(context,name))continue;
            try {
                ProcessBuilder pb=Distro.shell(context,name);
                // The APK path can contain '='. env(1) would consume it as a variable.
                JSONArray env=new JSONArray();
                for(Map.Entry<String,String> e:pb.environment().entrySet())env.put(e.getKey()+"="+e.getValue());
                shells.put("jogak-"+name,new JSONObject().put("argv",new JSONArray(pb.command())).put("env",env));
            } catch(IOException ignored){ /* Keep Android and other userlands available. */ }
        }
        return shells.toString();
    }

    synchronized String control(String op) { return control(op,""); }

    private String control(String op, String required) {
        if(closed||op==null||CloudService.url==null)return "unavailable";
        if(op.equals("status"))return reply();
        if(op.equals("revoke")||op.equals("off")){
            disable();
            if(op.equals("revoke")&&!prefs.edit().clear().commit())return "unavailable";
            return reply();
        }
        String registered=owner();
        String key=registered;
        if(op.startsWith("pair.")){
            key=op.substring(5);
            if(!publicBlob(key))return "invalid";
            if(!registered.equals("none")&&!key.equals(registered))return "conflict";
        }else if(!op.equals("on"))return "invalid";
        if(!publicBlob(key))return "missing";
        if(lan.enabled())return reply();

        Process child=null;
        boolean complete=false;
        try{
            File endpoint=new File(context.getApplicationInfo().nativeLibraryDir,"libjogakssh.so");
            File secret=new File(context.getNoBackupFilesDir(),"ssh-host-ed25519");
            ProcessBuilder pb=Studio.androidShell(context);
            List<String> cmd=new ArrayList<>(Arrays.asList(endpoint.toString(),"--key-server",secret.toString(),key));
            cmd.addAll(pb.command());
            pb.environment().put("JOGAK_PANEL_URL",CloudService.url);
            pb.environment().put("JOGAK_KEY_SHELLS",shells());
            final Process proc=pb.command(cmd).redirectErrorStream(false).start();
            child=proc;
            FutureTask<String> hello=new FutureTask<>(()->{
                try(BufferedReader r=new BufferedReader(new InputStreamReader(proc.getInputStream(),StandardCharsets.US_ASCII))){
                    return r.readLine();
                }
            });
            new Thread(hello,"owner-ssh-ready").start();
            String line=hello.get(5,TimeUnit.SECONDS);
            if(line==null||!line.matches("[1-9][0-9]{3,4}\\.[A-Za-z0-9+/]{68}"))return "unavailable";
            int dot=line.indexOf('.');
            int upstream=Integer.parseInt(line.substring(0,dot));
            String server=line.substring(dot+1).replace('+','-').replace('/','_');
            if(!publicBlob(server)||(!host().equals("none")&&!host().equals(server)))return "conflict";
            try {lan.ssh(child,upstream,required);}catch(IOException unavailable){return "wifi";}
            if(!prefs.edit().putString("owner",key).putString("host",server).commit())return "unavailable";
            complete=true;
            return reply();
        }catch(Exception failure){
            if(failure instanceof InterruptedException)Thread.currentThread().interrupt();
            return "unavailable";
        }finally{
            if(!complete){
                lan.close();
                if(child!=null&&child.isAlive())child.destroy();
            }
        }
    }
}
