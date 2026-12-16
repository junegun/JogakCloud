package dev.jogak.cloud;

import java.io.*;
import org.json.JSONObject;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** The owner panel and Wi-Fi viewer have separate tokens. Only the owner has studio access. */
final class Panel {
    private final CloudService service;
    private final ServerSocket server;
    private final String prefix="/"+Engine.token()+"/";
    private final String nonce=Engine.token();
    private final String page;
    private final ThreadPoolExecutor workers=new ThreadPoolExecutor(2,4,10,TimeUnit.SECONDS,new ArrayBlockingQueue<>(8));

    Panel(CloudService app) throws Exception {
        service=app;
        page=Engine.asset(app,"dashboard.html").replace("@SCRIPT_NONCE@",nonce);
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
                    try {workers.execute(()->handle(s,null,prefix));}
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
        byte[] bytes=body.getBytes(StandardCharsets.UTF_8);
        String head="HTTP/1.1 "+code+" "+(code==200?"OK":code==202?"Accepted":"Rejected")+
            "\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff"+
            "\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-"+nonce+
            "'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"+
            "\r\nContent-Type: "+(html?"text/html":"application/json")+"; charset=utf-8\r\nContent-Length: "+bytes.length+"\r\n\r\n";
        OutputStream out=s.getOutputStream();
        out.write(head.getBytes(StandardCharsets.US_ASCII));out.write(bytes);out.flush();
    }

    void handleLan(Socket tls,String authority,String tokenPath) {
        if(authority!=null)handle(tls,authority,tokenPath);
    }

    private void handle(Socket client,String authority,String tokenPath){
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
            if(first.length!=3 || !first[1].startsWith(tokenPath) || host==null ||
                (remote ? !authority.equals(host) : !host.matches("127[.]0[.]0[.]1:[0-9]{1,5}")) || (origin!=null || post) && !((remote?"https://":"http://")+host).equals(origin)) {
                reply(s,403,"{}",false);return;
            }
            String route=first[1].substring(tokenPath.length());
            if(first[0].equals("GET") && route.isEmpty()){ reply(s,200,page,true);return; }
            if(!"1".equals(headers.get("x-jogakcloud"))){reply(s,403,"{}",false);return;}
            if(first[0].equals("GET") && route.equals("status")){
                reply(s,200,service.status(remote).toString(),false);return;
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
            if(post && !remote && route.matches("boot/(on|off)|wifi/(on|off|disable)|share/(nginx|redis|postgres|mysql)/(on|off)")){
                reply(s,service.setting(route.split("/"))?202:409,"{}",false);return;
            }
            if(post && !remote && route.matches("archive/(save|restore|verify)")){
                if(!PairProvider.consume(headers.get("x-jogak-archive"))){reply(s,403,"{}",false);return;}
                try { ArchiveTransport.receive(service,s,route.substring(8),headers,in); }
                catch(Exception e){reply(s,409,"{}",false);}
                return;
            }
            if(post && route.matches("(start|stop)/(nginx|redis|postgres|mysql)")){
                String[] parts=route.split("/");
                reply(s,service.action(parts[0],parts[1])?202:409,"{}",false);return;
            }
            reply(s,404,"{}",false);
        } catch(Exception ignored) { /* A closed or malformed request has no response. */ }
    }
}
