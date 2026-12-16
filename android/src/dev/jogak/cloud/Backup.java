package dev.jogak.cloud;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

import static java.nio.file.LinkOption.NOFOLLOW_LINKS;
import static java.nio.file.StandardOpenOption.*;

/** Physical service snapshots. The caller serializes all service lifecycle
 * changes and stops every engine before calling save or restore. */
final class Backup {
    private static final String[] NAMES = {"nginx", "redis", "postgres", "mysql"};
    private static final String LIVE = "services", STAGE = ".restore-stage",
            OLD = ".restore-previous", RETIRED = ".restore-committed";
    private static final byte[] MAGIC = "JOGAKB01".getBytes(StandardCharsets.US_ASCII);
    private static final int CHUNK = 256 * 1024, MAX_PATH = 2048, TAG = 16;
    private static final int END = 0, DIR = 1, FILE = 2;

    private static void require(boolean condition) throws IOException {
        if (!condition) throw new IOException("Invalid or incomplete JogakCloud backup");
    }

    // V1: magic, 16-byte salt, 8-byte nonce prefix, then length-prefixed GCM
    // records. Entry headers (type, byte count, UTF-8 path) and each payload
    // chunk are separate authenticated records. A mandatory encrypted END
    // prevents truncation, including at an exact file boundary.
    private static final class Records {
        final byte[] header = new byte[32];
        final SecretKeySpec key;
        final Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        int sequence, entries;
        long total;

        Records(char[] password, DataInputStream source) throws Exception {
            if (password == null || Character.codePointCount(password, 0, password.length) < 12)
                throw new IOException("Use a passphrase with at least 12 characters");
            if (source == null) {
                new SecureRandom().nextBytes(header);
                System.arraycopy(MAGIC, 0, header, 0, MAGIC.length);
            } else {
                source.readFully(header);
                require(Arrays.equals(Arrays.copyOf(header, MAGIC.length), MAGIC));
            }
            PBEKeySpec spec = new PBEKeySpec(password, Arrays.copyOfRange(header, 8, 24), 600000, 256);
            try {
                byte[] derived = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                        .generateSecret(spec).getEncoded();
                key = new SecretKeySpec(derived, "AES");
                Arrays.fill(derived, (byte)0);
            } finally {
                spec.clearPassword();
            }
        }

        void account(long size) throws IOException {
            require(++entries <= 1_000_000 && size >= 0 && size <= (256L << 30) - total);
            total += size;
        }

        byte[] crypt(int mode, byte[] data, int length) throws IOException {
            require(sequence >= 0);
            byte[] iv = ByteBuffer.allocate(12).put(header, 24, 8).putInt(sequence++).array();
            try {
                cipher.init(mode, key, new GCMParameterSpec(128, iv));
                cipher.updateAAD(header);
                return cipher.doFinal(data, 0, length);
            } catch (GeneralSecurityException error) {
                throw new IOException("Incorrect passphrase or damaged backup", error);
            }
        }

        void write(DataOutputStream out, byte[] data, int length) throws IOException {
            byte[] sealed = crypt(Cipher.ENCRYPT_MODE, data, length);
            out.writeInt(sealed.length);
            out.write(sealed);
        }

        byte[] read(DataInputStream in, int max) throws IOException {
            int n = in.readInt();
            require(n > TAG && n <= max + TAG);
            byte[] sealed = new byte[n];
            in.readFully(sealed);
            return crypt(Cipher.DECRYPT_MODE, sealed, n);
        }
    }

    // Include database WAL/redo and the MySQL account marker. Keep init
    // passwords, temporary bootstrap directories and runtime logs out.
    private static boolean included(String path, boolean directory) {
        int split = path.indexOf('/');
        String name = split == -1 ? path : path.substring(0, split);
        if (!Arrays.asList(NAMES).contains(name)) return false;
        if (split == -1) return directory;
        String item = path.substring(split + 1);
        if (item.equals(".key")) return !directory;
        if (name.equals("nginx")) return (directory && item.equals("www")) || item.startsWith("www/");
        if (name.equals("redis")) {
            return directory ? item.equals("appendonlydir") :
                    item.equals("dump.rdb") || item.matches("appendonlydir/appendonlyfile\\.aof[.0-9a-z]*");
        }
        if (item.equals("cluster")) return directory;
        return item.startsWith("cluster/") && !item.equals("cluster/postmaster.pid")
                && !item.equals("cluster/postmaster.opts") && !item.endsWith(".sock")
                && !item.endsWith(".log") && !item.endsWith(".err");
    }

    private static void checkPath(String path) throws IOException {
        require(!path.isEmpty() && path.indexOf('\\') < 0 && path.indexOf('\0') < 0);
        String[] parts = path.split("/", -1);
        require(parts.length <= 64);
        for (String part : parts) {
            require(!part.isEmpty() && !part.equals(".") && !part.equals("..")
                    && part.getBytes(StandardCharsets.UTF_8).length <= 255);
        }
    }

    private static boolean present(Path path) throws IOException {
        if (Files.notExists(path, NOFOLLOW_LINKS)) return false;
        require(Files.isDirectory(path, NOFOLLOW_LINKS));
        return true;
    }

    private static void checkText(Path file, String format) throws IOException {
        require(Files.isRegularFile(file, NOFOLLOW_LINKS) && Files.size(file) <= 128);
        require(new String(Files.readAllBytes(file), StandardCharsets.US_ASCII).matches(format));
    }

    private static void validate(Path root) throws IOException {
        require(present(root));
        for (String name : NAMES) {
            require(present(root.resolve(name)));
            checkText(root.resolve(name + "/.key"), "[0-9a-f]{64}");
        }
        Path pg = root.resolve("postgres/cluster");
        if (present(pg)) {
            checkText(pg.resolve("PG_VERSION"), "16\n?");
            require(present(pg.resolve("global")) && present(pg.resolve("base"))
                    && present(pg.resolve("pg_wal")) && present(pg.resolve("pg_xact"))
                    && Files.isRegularFile(pg.resolve("global/pg_control"), NOFOLLOW_LINKS)
                    && Files.size(pg.resolve("global/pg_control")) > 0);
        }
        Path mysql = root.resolve("mysql/cluster");
        if (present(mysql)) {
            checkText(mysql.resolve(".jogak-user"), "1\n?");
            require(Files.isRegularFile(mysql.resolve("mysql.ibd"), NOFOLLOW_LINKS)
                    && Files.size(mysql.resolve("mysql.ibd")) > 0);
        }
    }

    static synchronized void save(File filesDir, OutputStream output, char[] passphrase) throws Exception {
        recover(filesDir);
        Path root = filesDir.toPath().resolve(LIVE);
        validate(root);
        Records records = new Records(passphrase, null);
        DataOutputStream out = new DataOutputStream(new BufferedOutputStream(output));
        out.write(records.header);
        byte[] block = new byte[CHUNK];
        try {
            Files.walkFileTree(root, new SimpleFileVisitor<Path>() {
                private void entry(Path file, boolean dir, long size) throws IOException {
                    String path = root.relativize(file).toString();
                    byte[] name = path.getBytes(StandardCharsets.UTF_8);
                    require(name.length <= MAX_PATH);
                    checkPath(path);
                    records.account(size);
                    byte[] header = ByteBuffer.allocate(9 + name.length)
                            .put((byte)(dir ? DIR : FILE)).putLong(size).put(name).array();
                    records.write(out, header, header.length);
                }

                @Override public FileVisitResult preVisitDirectory(Path path, BasicFileAttributes a)
                        throws IOException {
                    if (path.equals(root)) return FileVisitResult.CONTINUE;
                    if (!included(root.relativize(path).toString(), true)) return FileVisitResult.SKIP_SUBTREE;
                    entry(path, true, 0);
                    return FileVisitResult.CONTINUE;
                }

                @Override public FileVisitResult visitFile(Path file, BasicFileAttributes a)
                        throws IOException {
                    require(a.isRegularFile());
                    if (!included(root.relativize(file).toString(), false)) return FileVisitResult.CONTINUE;
                    long remaining = a.size();
                    entry(file, false, remaining);
                    try (DataInputStream in = new DataInputStream(Files.newInputStream(file, NOFOLLOW_LINKS))) {
                        while (remaining > 0) {
                            int length = (int)Math.min(remaining, CHUNK);
                            in.readFully(block, 0, length);
                            records.write(out, block, length);
                            remaining -= length;
                        }
                        require(in.read() == -1);
                    }
                    return FileVisitResult.CONTINUE;
                }
            });
            records.write(out, new byte[]{END}, 1);
            out.flush();
        } finally {
            Arrays.fill(block, (byte)0);
        }
    }

    private static void directory(Path path) throws IOException {
        Files.createDirectory(path);
        Files.setPosixFilePermissions(path, PosixFilePermissions.fromString("rwx------"));
    }

    private static void extract(Path stage, Records records, DataInputStream in) throws IOException {
        while (true) {
            ByteBuffer entry = ByteBuffer.wrap(records.read(in, 9 + MAX_PATH));
            byte type = entry.get();
            if (type == END) {
                require(!entry.hasRemaining() && in.read() == -1);
                return;
            }
            require((type == DIR || type == FILE) && entry.remaining() > 8);
            long remaining = entry.getLong();
            records.account(remaining);
            String name = StandardCharsets.UTF_8.newDecoder().decode(entry).toString();
            checkPath(name);
            require(included(name, type == DIR));
            // Parent directories must be explicit earlier entries. No links,
            // replacement, path normalization or application-supplied modes.
            Path target = stage.resolve(name);
            if (type == DIR) {
                require(remaining == 0);
                directory(target);
            } else try (FileChannel out = FileChannel.open(target, CREATE_NEW, WRITE, NOFOLLOW_LINKS)) {
                Files.setPosixFilePermissions(target, PosixFilePermissions.fromString("rw-------"));
                while (remaining > 0) {
                    int length = (int)Math.min(remaining, CHUNK);
                    byte[] block = records.read(in, length);
                    require(block.length == length);
                    ByteBuffer bytes = ByteBuffer.wrap(block);
                    while (bytes.hasRemaining()) out.write(bytes);
                    Arrays.fill(block, (byte)0);
                    remaining -= length;
                }
                out.force(true);
            }
        }
    }

    private static void sync(Path directory) throws IOException {
        try (FileChannel fd = FileChannel.open(directory, READ)) { fd.force(true); }
    }

    private static void finishTree(Path root, boolean discard) throws IOException {
        Files.walkFileTree(root, new SimpleFileVisitor<Path>() {
            @Override public FileVisitResult visitFile(Path file, BasicFileAttributes attrs)
                    throws IOException {
                if (discard) Files.delete(file);
                return FileVisitResult.CONTINUE;
            }

            @Override public FileVisitResult postVisitDirectory(Path dir, IOException failure)
                    throws IOException {
                if (failure != null) throw failure;
                if (discard) Files.delete(dir);
                else sync(dir);
                return FileVisitResult.CONTINUE;
            }
        });
    }

    private static void rename(Path source, Path target) throws IOException {
        Files.move(source, target, StandardCopyOption.ATOMIC_MOVE);
        sync(target.getParent());
    }

    // Directory names are the journal. OLD always means undo, RETIRED always
    // means commit. Recovery may itself be interrupted after any rename.
    static synchronized void recover(File filesDir) throws IOException {
        Path base = filesDir.toPath(), live = base.resolve(LIVE), stage = base.resolve(STAGE);
        Path old = base.resolve(OLD), retired = base.resolve(RETIRED);
        if (present(old)) {
            require(!present(retired));
            if (present(live)) {
                require(!present(stage));
                rename(live, stage);
            }
            rename(old, live);
        }
        if (present(retired)) {
            require(present(live));
            finishTree(retired, true);
        }
        if (present(stage)) finishTree(stage, true);
    }

    static synchronized void restore(File filesDir, InputStream input, char[] passphrase) throws Exception {
        recover(filesDir);
        Path base = filesDir.toPath(), live = base.resolve(LIVE), stage = base.resolve(STAGE);
        Path old = base.resolve(OLD), retired = base.resolve(RETIRED);
        DataInputStream in = new DataInputStream(new BufferedInputStream(input));
        Records records = new Records(passphrase, in);
        directory(stage);
        try {
            extract(stage, records, in);
            validate(stage);
            finishTree(stage, false);
            if (!present(live)) directory(live);
            rename(live, old);
            rename(stage, live);
            rename(old, retired);
        } catch (Exception failure) {
            try { recover(filesDir); }
            catch (Exception cleanup) { failure.addSuppressed(cleanup); }
            throw failure;
        }
        // Once committed, cleanup failures must not report a failed restore.
        // The next startup retries removal of any retired tree.
        try { finishTree(retired, true); } catch (IOException ignored) { }
    }
}
