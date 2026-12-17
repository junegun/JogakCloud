package dev.jogak.cloud;

import android.content.*;
import android.net.Uri;
import android.os.*;
import android.database.Cursor;

/** Local management for the device owner's authorized local Android debug shell. */
public final class PairProvider extends ContentProvider {
    private static String ticket;
    private static long expires;
    private static synchronized String issue() {
        ticket=Engine.token();
        expires=SystemClock.elapsedRealtime()+30000;
        return ticket;
    }
    static synchronized boolean consume(String given){
        if(ticket==null || !ticket.equals(given) || SystemClock.elapsedRealtime()>=expires)return false;
        ticket=null;return true;
    }
    @Override public boolean onCreate(){return true;}
    @Override public Bundle call(String method,String arg,Bundle extra) {
        if(Binder.getCallingUid()!=2000)throw new SecurityException();
        Bundle result=new Bundle();
        if("ssh".equals(method) && CloudService.url!=null)result.putString("ssh",OwnerSsh.open(getContext(),arg));
        else if("key".equals(method))result.putString("key",KeyAccess.call(arg));
        else if("panel".equals(method))result.putString("url",CloudService.url);
        else if("prepare-reboot".equals(method)) {
            CloudService service=CloudService.current();
            result.putBoolean("accepted",service!=null && service.prepareReboot());
        }
        else if("archive".equals(method) && CloudService.url!=null)result.putString("ticket",issue());
        else throw new SecurityException();
        return result;
    }
    @Override public Cursor query(Uri uri,String[] projection,String where,String[] args,String sort){return null;}
    @Override public String getType(Uri uri){return null;}
    @Override public Uri insert(Uri uri,ContentValues values){throw new UnsupportedOperationException();}
    @Override public int delete(Uri uri,String where,String[] args){throw new UnsupportedOperationException();}
    @Override public int update(Uri uri,ContentValues values,String where,String[] args){throw new UnsupportedOperationException();}
}
