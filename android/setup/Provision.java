package dev.jogak.cloud.setup;

import java.io.*;
import java.net.URI;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.GZIPInputStream;
import org.tukaani.xz.SingleXZInputStream;

/**
 * Fill a signed APK's exact, precomputed byte ranges. The only map comes from
 * the installed Setup package. No download controls extraction names or offsets.
 */
final class Provision {
    interface Progress { void update(long current, long total, String label) throws IOException; }
    private static final int BLOCK = 65536;
    private static void require(boolean ok) throws IOException {
        if (!ok) throw new IOException("Invalid package data");
    }

    private static byte[] hash(DataInputStream in) throws IOException {
        byte[] bytes = new byte[32];
        in.readFully(bytes);
        return bytes;
    }

    private static boolean matches(File file, long size, byte[] expected) throws IOException {
        if (!Files.isRegularFile(file.toPath(), LinkOption.NOFOLLOW_LINKS) || file.length() != size)
            return false;
        MessageDigest md;
        try { md = MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new AssertionError(e); }
        try (InputStream in = new FileInputStream(file)) {
            byte[] block = new byte[BLOCK];
            for (int n; (n = in.read(block)) != -1;) md.update(block, 0, n);
        }
        return MessageDigest.isEqual(expected, md.digest());
    }

    private static long header(DataInputStream plan) throws IOException {
        require(plan.readInt() == 0x4a435331); // JCS1
        long length = plan.readLong();
        require(length > 0 && length <= Integer.MAX_VALUE);
        return length;
    }

    static void verify(File apk, InputStream plan) throws IOException {
        DataInputStream input = new DataInputStream(plan);
        if (!matches(apk, header(input), hash(input))) throw new IOException("APK SHA-256 mismatch");
    }

    private static String hex(byte[] data) {
        StringBuilder result = new StringBuilder();
        String hex = "0123456789abcdef";
        for (byte b : data) result.append(hex.charAt((b & 255) >>> 4)).append(hex.charAt(b & 15));
        return result.toString();
    }

    private static void transfer(InputStream in, RandomAccessFile out, int[] dest,
                                 int size, byte[] buffer) throws IOException {
        int offset = 0;
        while (offset < size) {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
            int n = in.read(buffer, 0, Math.min(size - offset, buffer.length));
            if (n <= 0) throw new EOFException("Truncated source");
            if (dest != null) for (int at : dest) {
                out.seek(at + (long)offset);
                out.write(buffer, 0, n);
            }
            offset += n;
        }
    }

    private static void template(InputStream stream, RandomAccessFile out, long size,
                                 byte[] buffer) throws IOException {
        DataInputStream input = new DataInputStream(new BufferedInputStream(stream, BLOCK));
        int last = 0;
        while (true) {
            int at = input.readInt(), n = input.readInt();
            if (n == 0 && at == 0) break;
            require(at >= last && n > 0 && at <= size - n);
            transfer(input, out, new int[]{at}, n, buffer);
            last = at + n;
        }
        require(input.read() == -1);
    }

    private static void fill(File source, RandomAccessFile out, DataInputStream plan,
                             long size, byte[] buffer) throws IOException {
        int skip = plan.readInt(), format = plan.readUnsignedByte(), count = plan.readInt();
        require(skip >= 0 && skip < source.length() && format >= 1 && format <= 3
                && count > 0 && count <= 50000);
        try (FileInputStream file = new FileInputStream(source)) {
            file.getChannel().position(skip);
            InputStream raw = new BufferedInputStream(file, BLOCK);
            try (InputStream in = format == 2 ? new SingleXZInputStream(raw, 98304)
                                               : new GZIPInputStream(raw, BLOCK)) {
                int cursor = 0;
                for (int i = 0; i < count; i++) {
                    int at = plan.readInt(), n = plan.readInt(), copies = plan.readInt();
                    require(at >= cursor && n > 0 && at <= Integer.MAX_VALUE - n
                            && copies > 0 && copies <= 50000);
                    int[] positions = new int[copies];
                    for (int j = 0; j < copies; j++) {
                        positions[j] = plan.readInt();
                        require(positions[j] >= 0 && positions[j] <= size - n);
                    }
                    transfer(in, out, null, at - cursor, buffer);
                    transfer(in, out, positions, n, buffer);
                    cursor = at + n;
                }
            }
        }
    }

    static synchronized File assemble(File dir, InputStream sourcePlan, InputStream sourceTemplate,
                                      Progress progress) throws IOException {
        DataInputStream plan = new DataInputStream(new BufferedInputStream(sourcePlan));
        long size = header(plan);
        byte[] expected = hash(plan);
        long total = plan.readLong(), done = 0;
        int count = plan.readInt();
        require(count > 0 && count <= 512 && total > 0 && total <= Integer.MAX_VALUE);
        File apk = new File(dir, "JogakCloud.apk");
        if (matches(apk, size, expected)) return apk;
        Files.deleteIfExists(apk.toPath());
        File cache = new File(dir, "packages");
        Files.createDirectories(cache.toPath());
        Downloads client = new Downloads();
        File work = new File(dir, "assembling.tmp");
        byte[] buffer = new byte[BLOCK];
        try {
            Files.deleteIfExists(work.toPath());
            progress.update(0, total, "JogakCloud");
            try (RandomAccessFile out = new RandomAccessFile(work, "rw")) {
                out.setLength(size);
                template(sourceTemplate, out, size, buffer);
                for (int i = 0; i < count; i++) {
                    String url = plan.readUTF();
                    long bytes = plan.readLong();
                    require(bytes > 0 && bytes <= total - done);
                    byte[] checksum = hash(plan);
                    File pkg = new File(cache, hex(checksum) + ".pkg");
                    final long base = done;
                    final String title = (i + 1) + "/" + count + "  " + URI.create(url).getHost();
                    progress.update(done, total, title);
                    if (!matches(pkg, bytes, checksum)) {
                        File temp = new File(cache, "download.part");
                        try {
                            client.fetch(url, bytes, temp, (n, limit, label) ->
                                    progress.update(base + n, total, title));
                            if (!matches(temp, bytes, checksum))
                                throw new IOException("Download SHA-256 mismatch");
                            Files.move(temp.toPath(), pkg.toPath(), StandardCopyOption.REPLACE_EXISTING);
                        } catch (IOException e) {
                            throw new IOException(title + "  " + e.getMessage(), e);
                        } finally { temp.delete(); }
                    }
                    fill(pkg, out, plan, size, buffer);
                    done += bytes;
                }
                require(done == total && plan.read() == -1);
                out.getFD().sync();
            }
            progress.update(total, total, "SHA-256");
            if (!matches(work, size, expected)) throw new IOException("APK SHA-256 mismatch");
            Files.move(work.toPath(), apk.toPath(), StandardCopyOption.ATOMIC_MOVE);
            File[] files = cache.listFiles();
            if (files != null) for (File f : files) if (f.getName().matches("[0-9a-f]{64}\\.pkg")) f.delete();
            cache.delete();
            return apk;
        } finally { work.delete(); }
    }

    private Provision() {}
}
