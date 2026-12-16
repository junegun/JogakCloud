package dev.jogak.cloud;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import java.io.*;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.*;

/**
 * Offline, signed ARM64 userlands. The kernel, app UID and network remain
 * Android's. PRoot translates paths and identities and is not a security boundary.
 */
final class Distro {
    private static final String[] NAMES = {"ubuntu", "debian", "alpine"};
    private static final LinkOption[] PHYSICAL = { LinkOption.NOFOLLOW_LINKS };

    static String[] names() { return NAMES.clone(); }
    static String version(String name) {
        switch (name) {
            case "ubuntu": return "24.04.5 LTS";
            case "debian": return "12";
            case "alpine": return "3.22.8";
            default: throw new IllegalArgumentException("Unknown distribution");
        }
    }

    private static Path root(Context app, String name) {
        version(name);
        return app.getFilesDir().toPath().resolve("distros").resolve(name);
    }

    static boolean installed(Context app, String name) {
        Path p = root(app, name);
        return Files.isDirectory(p, PHYSICAL) && Files.isRegularFile(p.resolve(".installed"), PHYSICAL);
    }

    private static Path folder(Path parent, String name) throws IOException {
        Path p = parent.resolve(name);
        if (!Files.isDirectory(p, PHYSICAL)) {
            try { Files.createDirectory(p); }
            catch (FileAlreadyExistsException raced) {
                if (!Files.isDirectory(p, PHYSICAL)) throw raced;
            }
        }
        return p;
    }

    private static void removeStage(Path stage) throws IOException {
        if (Files.notExists(stage, PHYSICAL)) return;
        Files.walkFileTree(stage, new SimpleFileVisitor<Path>() {
            public FileVisitResult visitFile(Path file, BasicFileAttributes attr) throws IOException {
                Files.delete(file);
                return FileVisitResult.CONTINUE;
            }
            public FileVisitResult postVisitDirectory(Path dir, IOException error) throws IOException {
                if (error != null) throw error;
                Files.delete(dir);
                return FileVisitResult.CONTINUE;
            }
        });
    }

    static synchronized void install(Context app, String name) throws IOException {
        Path dest = root(app, name);
        Path base = folder(app.getFilesDir().toPath(), "distros");
        if (installed(app, name)) return;
        if (Files.exists(dest, PHYSICAL)) throw new IOException("Distribution directory is occupied");
        Path stage = base.resolve("." + name + ".stage");
        removeStage(stage);
        Files.createDirectory(stage);
        try {
            try (InputStream in = app.getAssets().open("distros/" + name + ".jcfs")) {
                unpack(in, stage);
            }
            // The packaged library mount keeps symlinks stable over APK updates.
            folder(stage, ".jogak");
            folder(stage, "workspace");
            folder(folder(stage, "opt"), "jogak");
            folder(stage, "tmp");
            folder(stage, "root");
            Path etc = folder(stage, "etc");
            if (!Files.isRegularFile(etc.resolve("hosts"), PHYSICAL) || Files.size(etc.resolve("hosts")) == 0)
                Files.write(etc.resolve("hosts"), "127.0.0.1 localhost\n::1 localhost\n".getBytes(StandardCharsets.US_ASCII));
            Files.write(stage.resolve(".installed"), version(name).getBytes(StandardCharsets.UTF_8),
                        StandardOpenOption.CREATE_NEW);
            Files.move(stage, dest, StandardCopyOption.ATOMIC_MOVE);
        } finally {
            removeStage(stage);
        }
    }

    private static String text(DataInputStream in, int count) throws IOException {
        if (count < 1 || count > 4096) throw new IOException("Invalid entry");
        byte[] bytes = new byte[count];
        in.readFully(bytes);
        return new String(bytes, StandardCharsets.UTF_8);
    }

    // Only signed APK assets enter this reader. Links are installed last, so
    // no file write or directory creation can traverse a link in the archive.
    static void unpack(InputStream input, Path root) throws IOException {
        DataInputStream in = new DataInputStream(new BufferedInputStream(input, 65536));
        if (!"JCFS01".equals(text(in, 6))) throw new IOException("Invalid userland");
        Map<Path,Path> links = new LinkedHashMap<>();
        byte[] buffer = new byte[65536];
        long total = 0;
        for (int i = 0; ; i++) {
            int type = in.readUnsignedByte();
            if (type == 'E') break;
            String path = text(in, in.readUnsignedShort());
            Path target = root.resolve(path).normalize();
            int size = in.readInt();
            total += size;
            if (i >= 12000 || !target.startsWith(root) || target.equals(root)
                    || !root.relativize(target).toString().equals(path) || size < 0 || total > (192L << 20))
                throw new IOException("Invalid userland entry");
            Files.createDirectories(target.getParent());
            if (type == 'D' && size == 0) {
                Files.createDirectories(target);
            } else if (type == 'L') {
                Path value = Paths.get(text(in, size));
                if (value.isAbsolute() || !target.getParent().resolve(value).normalize().startsWith(root)
                        || links.put(target, value) != null) throw new IOException("Invalid link");
            } else if (type == 'F' || type == 'X') {
                try (OutputStream out = Files.newOutputStream(target, StandardOpenOption.CREATE_NEW)) {
                    while (size > 0) {
                        int n = Math.min(size, buffer.length);
                        in.readFully(buffer, 0, n);
                        out.write(buffer, 0, n);
                        size -= n;
                    }
                }
                if (type == 'X') target.toFile().setExecutable(true, true);
            } else throw new IOException("Invalid type");
        }
        if (in.read() != -1) throw new IOException("Trailing bytes");
        for (Map.Entry<Path,Path> e : links.entrySet())
            Files.createSymbolicLink(e.getKey(), e.getValue());
    }

    private static void dns(Context app, Path path) throws IOException {
        // Use only the current network's DNS servers. Never hard-code a public resolver.
        StringBuilder config = new StringBuilder();
        try {
            ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
            Network network = cm.getActiveNetwork();
            LinkProperties links = network == null ? null : cm.getLinkProperties(network);
            if (links != null) for (InetAddress server : links.getDnsServers()) {
                if (server != null) config.append("nameserver ").append(server.getHostAddress()).append('\n');
            }
        } catch (SecurityException ignored) {}
        Files.write(path, config.toString().getBytes(StandardCharsets.US_ASCII),
                    StandardOpenOption.CREATE, StandardOpenOption.TRUNCATE_EXISTING, LinkOption.NOFOLLOW_LINKS);
    }

    static synchronized ProcessBuilder shell(Context app, String name) throws IOException {
        if (!installed(app, name)) throw new IOException("Install the distribution first");
        Path root = root(app, name);
        // Ubuntu's interactive sudo hint calls groups(1) on Android-only GIDs.
        // Its standard per-home opt-out also works on previously installed images.
        if ("ubuntu".equals(name)) {
            Path quiet = folder(root, "root").resolve(".hushlogin");
            try { Files.createFile(quiet); }
            catch (FileAlreadyExistsException present) { /* preserve the user's file */ }
        }
        Path lib = Paths.get(app.getApplicationInfo().nativeLibraryDir);
        Path files = app.getFilesDir().toPath();
        Path workspace = folder(files, "workspace");
        Path packages = folder(files, "packages");
        Path cache = folder(app.getCacheDir().toPath(), "proot");
        Path talloc = cache.resolve("libtalloc.so.2");
        if (!Files.isSymbolicLink(talloc) || !Files.readSymbolicLink(talloc).equals(lib.resolve("libjctalloc.so"))) {
            Files.deleteIfExists(talloc);
            Files.createSymbolicLink(talloc, lib.resolve("libjctalloc.so"));
        }
        Path resolver = cache.resolve("resolv.conf");
        dns(app, resolver);
        String shell = "alpine".equals(name) ? "/bin/sh" : "/bin/bash";
        ProcessBuilder builder = new ProcessBuilder(
                lib.resolve("libjcproot.so").toString(), "--kill-on-exit", "-0", "-r", root.toString(),
                "-b", "/dev", "-b", "/proc", "-b", lib + ":/.jogak", "-b", lib.toString(),
                "-b", workspace + ":/workspace",
                "-b", packages + ":/opt/jogak", "-b", resolver + ":/etc/resolv.conf",
                "-w", "/workspace", "/usr/bin/env", "-i",
                "HOME=/root", "USER=root", "LOGNAME=root", "LANG=C.UTF-8", "TERM=xterm-256color",
                "TMPDIR=/tmp", "PATH=/opt/jogak/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "JOGAK_TOOLS=/opt/jogak", "PYTHONDONTWRITEBYTECODE=1", "PYTHONUTF8=1",
                "JAVA_HOME=/opt/jogak/usr/lib/jvm/java-17-openjdk",
                "SHELL=" + shell);
        if (Files.isRegularFile(packages.resolve(".python-active"), PHYSICAL))
            builder.command().add("PYTHONHOME=/opt/jogak/usr");
        if (Files.isRegularFile(packages.resolve("etc/ssl/certs/ca-certificates.crt")))
            builder.command().add("SSL_CERT_FILE=/opt/jogak/etc/ssl/certs/ca-certificates.crt");
        builder.command().add(shell);
        builder.directory(workspace.toFile());
        Map<String,String> env = builder.environment();
        env.clear();
        env.put("LD_LIBRARY_PATH", lib + ":" + cache);
        env.put("PROOT_LOADER", lib.resolve("libjcprootloader.so").toString());
        env.put("PROOT_TMP_DIR", cache.toString());
        env.put("PROOT_NO_SECCOMP", "1");
        env.put("PROOT_DONT_SHARE_LIBANDROID_SHMEM", "1");
        env.put("PATH", "/system/bin");
        return builder;
    }
}
