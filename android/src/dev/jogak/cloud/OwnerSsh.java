package dev.jogak.cloud;

import android.content.Context;
import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

/**
 * One SSH session for the device owner's authorized ADB shell. PairProvider
 * checks the caller UID. Neither dashboard port can request a session.
 */
final class OwnerSsh {
    private static Process current;
    private static String owner;

    static synchronized boolean active() {
        return current != null && current.isAlive();
    }

    static synchronized String open(Context context, String arg) {
        if (context == null || arg == null ||
                !arg.matches("(android|ubuntu|debian|alpine|close)\\.[A-Za-z0-9_-]{68}"))
            return "invalid";
        String name = arg.substring(0, arg.indexOf('.'));
        String publicKey = arg.substring(arg.indexOf('.') + 1);
        if (name.equals("close")) {
            // An older CLI finishing cleanup must never close a newer session.
            if (publicKey.equals(owner)) close();
            return "closed";
        }
        if (active()) return "busy";
        close();
        try {
            boolean android = name.equals("android");
            if (!android && !Distro.installed(context, name)) return "missing";
            ProcessBuilder pb = android ? Studio.androidShell(context) : Distro.shell(context, name);
            File endpoint = new File(context.getApplicationInfo().nativeLibraryDir, "libjogakssh.so");
            List<String> argv = new ArrayList<>();
            argv.add(endpoint.getAbsolutePath());
            argv.add(publicKey);
            argv.addAll(pb.command());
            final Process child = pb.command(argv).redirectErrorStream(false).start();
            current = child;
            owner = publicKey;
            FutureTask<String> hello = new FutureTask<>(() -> {
                try (BufferedReader reader = new BufferedReader(
                        new InputStreamReader(child.getInputStream(), StandardCharsets.US_ASCII))) {
                    return reader.readLine();
                }
            });
            new Thread(hello, "jogak-ssh-pair").start();
            String result = hello.get(5, TimeUnit.SECONDS);
            if (result != null && result.matches("[1-9][0-9]{3,4}\\.[A-Za-z0-9+/]{68}"))
                return result;
        } catch (Exception error) {
            if (error instanceof InterruptedException) Thread.currentThread().interrupt();
        }
        close();
        return "unavailable";
    }

    static synchronized void close() {
        if (current == null) return;
        // EOF on stdin cancels an idle listener or tears down an active channel.
        try { current.getOutputStream().close(); } catch (IOException ignored) {}
        try {
            if (!current.waitFor(400, TimeUnit.MILLISECONDS)) current.destroy();
        } catch (InterruptedException interrupted) {
            current.destroy();
            Thread.currentThread().interrupt();
        }
        current = null;
        owner = null;
    }
}
