package dev.jogak.cloud;

import java.io.*;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.*;

/** Single-use control-plane tickets are issued only to the authorized Android
 * debug shell. These routes are unavailable on the Wi-Fi listener. */
final class ArchiveTransport {
    private static final long MAX = 257L << 30;

    static void receive(CloudService service, Socket socket, String action,
                        Map<String,String> headers, InputStream stream) throws Exception {
        if(headers.containsKey("transfer-encoding"))throw new IOException();
        long total=Long.parseLong(headers.get("content-length"));
        if(total < 16 || total > MAX)throw new IOException();
        socket.setSoTimeout(30000);
        DataInputStream request=new DataInputStream(stream);
        int length=request.readInt();
        if(length<12 || length>4096 || length>total-4)throw new IOException();
        byte[] bytes=new byte[length];
        char[] pass=null;
        try {
            request.readFully(bytes);
            CharBuffer decoded=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes));
            pass=new char[decoded.remaining()];
            decoded.get(pass);
            if(decoded.hasArray())Arrays.fill(decoded.array(),(char)0);
            if(Character.codePointCount(pass,0,pass.length)<12)throw new IOException();
            long remaining=total-length-4;
            if("save".equals(action)){
                if(remaining!=0)throw new IOException();
                File file=File.createTempFile("snapshot-",".encrypted",service.getCacheDir());
                try {
                    try(OutputStream out=new BufferedOutputStream(new FileOutputStream(file))) {
                        service.transfer(false,null,out,pass);
                    }
                    send(socket,file);
                } finally {Files.deleteIfExists(file.toPath());}
            } else {
                // Stage ciphertext first. A stalled upload cannot keep the databases down.
                if(remaining<64 || remaining>service.getCacheDir().getUsableSpace())throw new IOException();
                File file=File.createTempFile("incoming-",".encrypted",service.getCacheDir());
                try {
                    try(OutputStream out=new FileOutputStream(file)) {
                        byte[] block=new byte[65536];
                        while(remaining>0) {
                            int count=request.read(block,0,(int)Math.min(remaining,block.length));
                            if(count<0)throw new EOFException();
                            out.write(block,0,count);remaining-=count;
                        }
                    }
                    try(InputStream in=new FileInputStream(file)) {
                        if("restore".equals(action))service.transfer(true,in,null,pass);
                        else if("verify".equals(action))verify(service,in,pass);
                        else throw new IOException();
                    }
                    send(socket,null);
                } finally {Files.deleteIfExists(file.toPath());}
            }
        } finally {
            Arrays.fill(bytes,(byte)0);
            if(pass!=null)Arrays.fill(pass,(char)0);
        }
    }

    // A test restore runs the same full validation and swap in a disposable
    // app-private directory. It never opens or publishes the active database.
    private static synchronized void verify(CloudService service,InputStream in,char[] pw) throws Exception {
        Path tmp=Files.createTempDirectory(service.getCacheDir().toPath(),"verify-");
        try {Backup.restore(tmp.toFile(),in,pw);}
        finally {
            Files.walkFileTree(tmp,new SimpleFileVisitor<Path>(){
                @Override public FileVisitResult visitFile(Path file,BasicFileAttributes attrs) throws IOException {
                    Files.delete(file);return FileVisitResult.CONTINUE;
                }
                @Override public FileVisitResult postVisitDirectory(Path dir,IOException err) throws IOException {
                    if(err!=null)throw err;
                    Files.delete(dir);return FileVisitResult.CONTINUE;
                }
            });
        }
    }

    private static void send(Socket s,File file)throws IOException {
        OutputStream out=s.getOutputStream();
        long size=file==null?2:file.length();
        String headers="HTTP/1.1 200 OK\r\nConnection: close\r\nCache-Control: no-store\r\n"+
            "Content-Type: application/octet-stream\r\nContent-Length: "+size+"\r\n\r\n";
        out.write(headers.getBytes(StandardCharsets.US_ASCII));
        if(file==null)out.write(new byte[]{123,125});
        else Files.copy(file.toPath(),out);
        out.flush();
    }
}
