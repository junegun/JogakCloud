package dev.jogak.cloud;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

/** Credential-encrypted data is available after first unlock. No direct-boot secrets. */
public final class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent event) {
        boolean updated = Intent.ACTION_MY_PACKAGE_REPLACED.equals(event.getAction());
        if(!updated && !Intent.ACTION_BOOT_COMPLETED.equals(event.getAction())) return;
        SharedPreferences settings=context.getSharedPreferences("settings",Context.MODE_PRIVATE);
        boolean boot = settings.getBoolean("boot", false);
        if (!(updated ? settings.getBoolean("updates", boot) : boot)) return;
        try {
            context.startForegroundService(new Intent(context,CloudService.class).setAction(event.getAction()));
            settings.edit().putBoolean("bootFailed",false).apply();
        } catch(IllegalStateException | SecurityException denied) {
            settings.edit().putBoolean("bootFailed",true).apply();
        }
    }
}
