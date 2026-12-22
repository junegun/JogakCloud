package dev.jogak.cloud;

import java.io.*;
import org.json.JSONObject;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Supplier;

/** Loopback owner, private LAN link and browser sessions have separate authorization paths. */
final class Panel {
    private final CloudService service;
    private final ServerSocket server;
    private final String prefix="/"+Engine.token()+"/";
    private final String page;
    private final ThreadPoolExecutor workers=new ThreadPoolExecutor(2,4,10,TimeUnit.SECONDS,new ArrayBlockingQueue<>(8));

    Panel(CloudService app) throws Exception {
        service=app;
        page=Engine.asset(app,"dashboard.html");
        server=new ServerSocket();
        server.setReuseAddress(true);
        InetAddress local=InetAddress.getByName("127.0.0.1");
        try { server.bind(new InetSocketAddress(local,17861)); }
        catch(BindException busy){server.bind(new InetSocketAddress(local,0));}
    }

    String start() {
        new Thread(()->{
            while(!server.isClosed()) {
                try {
                    Socket s=server.accept();
                    try {workers.execute(()->handle(s,null,()->prefix,null));}
                    catch(RejectedExecutionException full){s.close();}
                } catch(IOException stopped){break;}
            }
        },"panel").start();
        return "http://127.0.0.1:"+server.getLocalPort()+prefix;
    }
    void close(){
        try{server.close();}catch(IOException ignored){}
        workers.shutdownNow();
    }

    private void reply(Socket s,int code,String body,boolean html)throws IOException {
        reply(s,code,body,html,null,0);
    }

    private static final String COOKIE="__Host-JogakSession=";

    private static String sessionToken(String cookies) {
        String token=null;
        if(cookies!=null)for(String item:cookies.split(";")) {
            String field=item.trim();
            if(field.startsWith(COOKIE)){
                if(token!=null)return null;
                token=field.substring(COOKIE.length());
            }
        }
        return token;
    }

    private void reply(Socket s,int code,String body,boolean html,String cookie,int seconds)throws IOException {
        String nonce=html?Engine.token():"";
        if(html)body=body.replace("@SCRIPT_NONCE@",nonce);
        byte[] bytes=body.getBytes(StandardCharsets.UTF_8);
        String head="HTTP/1.1 "+code+" "+(code==200?"OK":code==202?"Accepted":"Rejected")+
            "\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff"+
            "\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src "+(html?"'nonce-"+nonce+"'":"'none'")+
            "; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"+
            (cookie==null?"":"\r\nSet-Cookie: "+COOKIE+cookie+"; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age="+seconds)+
            "\r\nContent-Type: "+(html?"text/html":"application/json")+"; charset=utf-8\r\nContent-Length: "+bytes.length+"\r\n\r\n";
        OutputStream out=s.getOutputStream();
        out.write(head.getBytes(StandardCharsets.US_ASCII));out.write(bytes);out.flush();
    }

    void handleLan(Socket tls,String authority,Supplier<String> link,LanAccess access) {
        if(authority!=null && access!=null)handle(tls,authority,link,access);
    }

    private void handle(Socket client,String authority,Supplier<String> link,LanAccess access){
        boolean remote=authority!=null;
        try(Socket s=client) {
            s.setSoTimeout(4000);
            BufferedInputStream in=new BufferedInputStream(s.getInputStream());
            StringBuilder request=new StringBuilder();
            int end=0;
            while(request.length()<16384) {
                int next=in.read();
                if(next<0)return;
                request.append((char)next);
                end=(end<<8)|next;
                if(end==0x0d0a0d0a)break;
            }
            if(end!=0x0d0a0d0a)return;
            String[] lines=request.toString().split("\r\n");
            String[] first=lines[0].split(" ");
            Map<String,String> headers=new HashMap<>();
            for(int i=1;i<lines.length;i++) {
                int colon=lines[i].indexOf(':');
                if(colon<1)return;
                String name=lines[i].substring(0,colon).toLowerCase(Locale.ROOT);
                if(headers.put(name,lines[i].substring(colon+1).trim())!=null)return;
            }
            String host=headers.get("host"),origin=headers.get("origin");
            boolean post=first[0].equals("POST");
            if(first.length!=3 || !first[1].startsWith("/") || host==null ||
                (remote ? !authority.equals(host) : !host.matches("127[.]0[.]0[.]1:[0-9]{1,5}")) || (origin!=null || post) && !((remote?"https://":"http://")+host).equals(origin)) {
                reply(s,403,"{}",false);return;
            }
            // Read the private link after the request arrives so revocation applies to open sockets.
            String tokenPath=link.get();
            boolean session=tokenPath==null || !first[1].startsWith(tokenPath);
            if(session && !remote){reply(s,403,"{}",false);return;}
            String route=first[1].substring(session?1:tokenPath.length());
            boolean get=first[0].equals("GET");
            boolean home=get && route.isEmpty();
            if(!home && !"1".equals(headers.get("x-jogakcloud"))){reply(s,403,"{}",false);return;}
            int role=2;
            if(session){
                if(headers.containsKey("transfer-encoding") || !"0".equals(headers.getOrDefault("content-length","0"))){
                    reply(s,400,"{}",false);return;
                }
                String peer=client.getInetAddress().getHostAddress();
                String token=sessionToken(headers.get("cookie"));
                // Lan withholds the private link on routed subnets. Never allow
                // those peers to enroll or redeem persistent browser access.
                boolean local=tokenPath!=null;
                if(post && route.equals("login")){
                    boolean remember="1".equals(headers.get("x-jogak-remember"));
                    if(remember && (!local || !access.canRemember())){
                        reply(s,403,"{}",false);return;
                    }
                    String issued=access.login(peer,headers.get("x-jogak-code"),remember);
                    if(issued==null){reply(s,403,"{}",false);return;}
                    if(!access.logout(peer,token,local)){
                        access.logout(peer,issued,local);
                        reply(s,503,"{}",false);return;
                    }
                    reply(s,200,"{}",false,issued,remember?TrustedBrowsers.MAX_AGE_SECONDS:28800);return;
                }
                if(post && route.equals("logout")){
                    if(!access.logout(peer,token,local)){reply(s,503,"{}",false);return;}
                    reply(s,200,"{}",false,"",0);return;
                }
                role=access.role(peer,token,local);
                if(role==0){
                    if(home)reply(s,200,LanLogin.template(local && access.canRemember()),true);
                    else reply(s,401,"{}",false);
                    return;
                }
            }
            if(home){reply(s,200,page,true);return;}
            if(get && route.equals("status")){
                JSONObject status=service.status(remote);
                if(session)status.getJSONObject("settings").put("session",true).put("readOnly",role==1);
                reply(s,200,status.toString(),false);return;
            }
            if(post && !remote && route.startsWith("studio/")) {
                JSONObject result;
                try {
                    result=service.studio.handle(route.substring(7),headers,in);
                } catch(Exception ex) {
                    String error=ex instanceof IllegalArgumentException?ex.getMessage():"io";
                    if(error==null||!error.matches("invalid|missing|busy|exists|limit|unsafe|io"))error="invalid";
                    result=new JSONObject().put("error",error);
                    reply(s,400,result.toString(),false);return;
                }
                reply(s,200,result.toString(),false);return;
            }
            if(post && !remote && route.matches("wifi/(invite/(view|control)|revoke)")){
                reply(s,service.manageLan(route.substring(route.lastIndexOf('/')+1))?202:409,"{}",false);return;
            }
            if(post && !remote && route.matches("boot/(on|off)|wifi/(on|off|disable)|share/(nginx|redis|postgres|mysql)/(on|off)"
                    +"|recovery/(network|ssh|watchdog|updates)/(on|off)|recovery/browsers/off|power/(mode|wake|trial)/(on|off)")){
                reply(s,service.setting(route.split("/"),headers.get("x-jogak-port"),headers.getOrDefault("x-jogak-network",""))?202:409,"{}",false);return;
            }
            if(post && !remote && route.matches("archive/(save|restore|verify)")){
                if(!PairProvider.consume(headers.get("x-jogak-archive"))){reply(s,403,"{}",false);return;}
                try { ArchiveTransport.receive(service,s,route.substring(8),headers,in); }
                catch(Exception e){reply(s,409,"{}",false);}
                return;
            }
            if(post && route.matches("(start|stop)/(nginx|redis|postgres|mysql)")){
                if(role!=2){reply(s,403,"{}",false);return;}
                String[] parts=route.split("/");
                reply(s,service.action(parts[0],parts[1])?202:409,"{}",false);return;
            }
            reply(s,404,"{}",false);
        } catch(Exception ignored) { /* A closed or malformed request has no response. */ }
    }
}
