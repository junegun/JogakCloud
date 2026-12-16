package dev.jogak.cloud;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

/** Credential-encrypted data is available after first unlock. No direct-boot secrets. */
public final class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent event) {
        if(!Intent.ACTION_BOOT_COMPLETED.equals(event.getAction())) return;
        SharedPreferences settings=context.getSharedPreferences("settings",Context.MODE_PRIVATE);
        if(!settings.getBoolean("boot",false)) return;
        try {
            context.startForegroundService(new Intent(context,CloudService.class));
            settings.edit().putBoolean("bootFailed",false).apply();
        } catch(IllegalStateException | SecurityException denied) {
            settings.edit().putBoolean("bootFailed",true).apply();
        }
    }
}
