package dev.jogak.cloud;

import android.content.Context;
import android.os.ParcelFileDescriptor;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.json.JSONArray;
import org.json.JSONObject;

/** Local owner file manager. Only the visible contents of files/workspace are addressable. */
final class Workspace {
    private static final int LIMIT = 2 * 1024 * 1024;
    private static final int MAX_LIST = 1024;

    private static IllegalArgumentException error(String code) {
        return new IllegalArgumentException(code);
    }

    // Validate the exact string supplied by the client. Never normalize away '..'
    // or decode a second representation after checking it.
    static String[] components(String path, boolean allowRoot) {
        if (path == null) throw error("invalid");
        if (path.isEmpty() && allowRoot) return new String[0];
        if (path.isEmpty()) throw error("invalid");
        if (path.length() > 2048 || path.getBytes(StandardCharsets.UTF_8).length > 2048)
            throw error("limit");
        String[] parts = path.split("/", -1);
        if (parts.length > 32) throw error("limit");
        for (String part : parts) {
            if (part.isEmpty() || part.startsWith(".") || part.indexOf('\\') >= 0)
                throw error("unsafe");
            if (part.getBytes(StandardCharsets.UTF_8).length > 255) throw error("limit");
            for (int i = 0; i < part.length();) {
                int cp = part.codePointAt(i);
                if (Character.isISOControl(cp) || Character.getType(cp) == Character.SURROGATE
                        || (cp >= 0x202a && cp <= 0x202e) || (cp >= 0x2066 && cp <= 0x2069))
                    throw error("unsafe");
                i += Character.charCount(cp);
            }
        }
        return parts;
    }

    static byte[] decode(String input) {
        if (input.length() > ((LIMIT + 2) / 3) * 4) throw error("limit");
        byte[] data;
        try { data = Base64.getDecoder().decode(input); }
        catch (IllegalArgumentException invalid) { throw error("invalid"); }
        if (data.length > LIMIT) throw error("limit");
        return data;
    }

    private static String string(JSONObject request, String field) {
        Object value = request.opt(field);
        if (!(value instanceof String)) throw error("invalid");
        return (String) value;
    }

    // Android's public Os API lacks openat(). Pin each parent with a descriptor,
    // then address exactly one already-validated child relative to that descriptor.
    // No operation follows a final symlink, even if a sibling shell changes a path.
    private static final class Dir implements Closeable {
        private final ParcelFileDescriptor handle;
        final String base;

        Dir(String path) throws Exception {
            FileDescriptor fd = Os.open(path, readFlags(), 0);
            try {
                if (!OsConstants.S_ISDIR(Os.fstat(fd).st_mode)) throw error("unsafe");
                handle = ParcelFileDescriptor.dup(fd);
                base = "/proc/self/fd/" + handle.getFd();
            } finally { Os.close(fd); }
        }

        @Override public void close() throws IOException { handle.close(); }

        static Dir walk(Context app, String[] parts, int count) throws Exception {
            String root = new File(app.getFilesDir(), "workspace").getAbsolutePath();
            try { Os.mkdir(root, 0700); }
            catch (ErrnoException exists) {
                if (exists.errno != OsConstants.EEXIST) throw exists;
            }
            Dir current = new Dir(root);
            try {
                for (int i = 0; i < count; i++) {
                    Dir previous = current;
                    current = new Dir(previous.base + "/" + parts[i]);
                    previous.close();
                }
                return current;
            } catch (Exception failure) {
                current.close();
                throw failure;
            }
        }
    }

    private static int readFlags() {
        return OsConstants.O_RDONLY | OsConstants.O_NOFOLLOW |
                OsConstants.O_CLOEXEC | OsConstants.O_NONBLOCK;
    }

    private static boolean ordinary(StructStat stat) {
        return OsConstants.S_ISREG(stat.st_mode) && stat.st_nlink == 1;
    }

    private static StructStat stat(String path) throws ErrnoException {
        StructStat item;
        try { item = Os.lstat(path); }
        catch (ErrnoException missing) {
            if (missing.errno == OsConstants.ENOENT) return null;
            throw missing;
        }
        if (!ordinary(item) && !OsConstants.S_ISDIR(item.st_mode)) throw error("unsafe");
        return item;
    }

    private static JSONObject list(Dir dir) throws Exception {
        List<JSONObject> entries = new ArrayList<>();
        try (DirectoryStream<Path> files = Files.newDirectoryStream(Paths.get(dir.base))) {
            for (Path file : files) {
                String name = file.getFileName().toString();
                StructStat item;
                try {
                    components(name, false);
                    item = stat(dir.base + "/" + name);
                } catch (IllegalArgumentException hidden) { continue; }
                if (item == null) continue;
                if (entries.size() >= MAX_LIST) throw error("limit");
                boolean folder = OsConstants.S_ISDIR(item.st_mode);
                entries.add(new JSONObject().put("name", name).put("size", folder ? 0 : item.st_size)
                        .put("dir", folder).put("modified", item.st_mtim.tv_sec * 1000L + item.st_mtim.tv_nsec / 1000000L));
            }
        }
        entries.sort((a, b) -> {
            int type = Boolean.compare(b.optBoolean("dir"), a.optBoolean("dir"));
            return type != 0 ? type : a.optString("name").compareTo(b.optString("name"));
        });
        return new JSONObject().put("entries", new JSONArray(entries));
    }

    private static boolean same(StructStat a, StructStat b) {
        return a == null || b == null ? a == b : a.st_dev == b.st_dev && a.st_ino == b.st_ino;
    }

    private static JSONObject read(String path, StructStat original) throws Exception {
        if (!ordinary(original)) throw error("invalid");
        FileDescriptor fd = Os.open(path, readFlags(), 0);
        try {
            StructStat live = Os.fstat(fd);
            if (!ordinary(live) || !same(original, live)) throw error("unsafe");
            if (live.st_size < 0 || live.st_size > LIMIT) throw error("limit");
            byte[] data = new byte[(int) live.st_size];
            for (int i = 0; i < data.length;) {
                int got = Os.read(fd, data, i, data.length - i);
                if (got <= 0) throw error("io");
                i += got;
            }
            if (Os.fstat(fd).st_size != data.length) throw error("io");
            return new JSONObject().put("data", Base64.getEncoder().encodeToString(data));
        } finally { Os.close(fd); }
    }

    private static void write(Dir dir, String path, StructStat original, JSONObject request) throws Exception {
        if (original != null && !ordinary(original)) throw error("exists");
        if (original != null && !Boolean.TRUE.equals(request.opt("replace"))) throw error("exists");
        byte[] bytes = decode(string(request, "data"));
        String temp = dir.base + "/.upload-" + UUID.randomUUID();
        FileDescriptor fd = Os.open(temp, OsConstants.O_WRONLY | OsConstants.O_CREAT |
                OsConstants.O_EXCL | OsConstants.O_NOFOLLOW | OsConstants.O_CLOEXEC, 0600);
        boolean moved = false;
        StructStat reserved = null;
        try {
            StructStat created;
            try {
                for (int pos = 0; pos < bytes.length; ) {
                    int n = Os.write(fd, bytes, pos, bytes.length - pos);
                    if (n <= 0) throw error("io");
                    pos += n;
                }
                Os.fsync(fd);
                created = Os.fstat(fd);
            } finally { Os.close(fd); }
            if (!ordinary(created) || !same(created, stat(temp))) throw error("unsafe");
            if (original == null) {
                // Android may disallow hard links. Reserve the name exclusively,
                // then replace only that empty file with the complete upload.
                FileDescriptor slot = Os.open(path, OsConstants.O_WRONLY | OsConstants.O_CREAT |
                        OsConstants.O_EXCL | OsConstants.O_NOFOLLOW | OsConstants.O_CLOEXEC, 0600);
                try { reserved = Os.fstat(slot); }
                finally { Os.close(slot); }
                original = reserved;
            }
            if (!ordinary(original) || !same(original, stat(path))) throw error("unsafe");
            Os.rename(temp, path);
            moved = true;
        } finally {
            if (!moved) {
                try {
                    if (reserved != null) {
                        StructStat current = stat(path);
                        if (same(reserved, current) && current.st_size == 0) Os.remove(path);
                    }
                } finally { Os.remove(temp); }
            }
        }
    }

    static synchronized JSONObject handle(Context app, String action, JSONObject request) throws Exception {
        boolean listing = "list".equals(action);
        String[] parts = components(string(request, "path"), listing);
        try (Dir parent = Dir.walk(app, parts, parts.length - (listing ? 0 : 1))) {
            if (listing) return list(parent);
            String path = parent.base + "/" + parts[parts.length - 1];
            StructStat item = stat(path);
            if ("mkdir".equals(action)) {
                Os.mkdir(path, 0700);
            } else if ("write".equals(action)) {
                write(parent, path, item, request);
            } else if ("read".equals(action) || "delete".equals(action) || "rename".equals(action)) {
                if (item == null) throw error("missing");
                if ("read".equals(action)) return read(path, item);
                if ("delete".equals(action)) {
                    Os.remove(path); // Never descends into a directory.
                } else {
                    String[] to = components(string(request, "to"), false);
                    try (Dir destination = Dir.walk(app, to, to.length - 1)) {
                        String next = destination.base + "/" + to[to.length - 1];
                        if (stat(next) != null) throw error("exists");
                        if (!same(item, stat(path))) throw error("unsafe");
                        Os.rename(path, next);
                    }
                }
            } else throw error("invalid");
            return new JSONObject();
        } catch (ErrnoException problem) {
            int n = problem.errno;
            if (n == OsConstants.ENOENT) throw error("missing");
            if (n == OsConstants.EEXIST || n == OsConstants.ENOTEMPTY) throw error("exists");
            if (n == OsConstants.ELOOP || n == OsConstants.ENOTDIR) throw error("unsafe");
            if (n == OsConstants.ENAMETOOLONG) throw error("limit");
            if (n == OsConstants.EINVAL || n == OsConstants.EISDIR) throw error("invalid");
            android.util.Log.w("JogakCloud", "Workspace " + action + " errno=" + n);
            throw error("io");
        } catch (IOException | DirectoryIteratorException problem) {
            android.util.Log.w("JogakCloud", "Workspace " + action + " " + problem.getClass().getSimpleName());
            throw error("io");
        }
    }
}
