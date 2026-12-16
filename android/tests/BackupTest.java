package dev.jogak.cloud;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.Arrays;
import java.util.Random;

/** Run with a temporary scratch directory as argv[0]. No device required. */
public final class BackupTest {
    private static final char[] PASS = "test 🐢 백업 암호 0123".toCharArray();
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }
    private static void put(Path file, String value) throws IOException {
        Files.createDirectories(file.getParent());
        Files.write(file, value.getBytes(StandardCharsets.UTF_8));
    }
    private static void reject(File base, byte[] archive, char[] pass) throws Exception {
        try {
            Backup.restore(base, new ByteArrayInputStream(archive), pass);
            throw new AssertionError("invalid backup accepted");
        } catch (IOException expected) {
            check(new File(base, "services/keep").isFile());
            check(!new File(base, ".restore-stage").exists());
        }
    }
    public static void main(String[] args) throws Exception {
        Path base = Files.createTempDirectory(Paths.get(args[0]), "jogak-test-");
        Path services = base.resolve("services");
        File root = base.toFile();
        char[] key = new char[64];
        Arrays.fill(key, 'c');
        for (String service : new String[]{"redis", "nginx", "postgres", "mysql"})
            put(services.resolve(service + "/.key"), new String(key));
        put(services.resolve("nginx/www/한글.txt"), "private website");
        put(services.resolve("mysql/cluster/.jogak-user"), "1\n");
        put(services.resolve("mysql/cluster/mysql.ibd"), "mysql");
        put(services.resolve("mysql/mysql-init.sql"), "exclude");
        put(services.resolve("postgres/initdb.password"), "exclude");
        Path pg = services.resolve("postgres/cluster");
        put(pg.resolve("PG_VERSION"), "16\n");
        put(pg.resolve("global/pg_control"), "metadata");
        for (String dir : new String[]{"base", "pg_wal", "pg_xact"})
            Files.createDirectory(pg.resolve(dir));
        Path large = services.resolve("redis/appendonlydir/appendonlyfile.aof.1.incr.aof");
        Files.createDirectories(large.getParent());
        byte[] bytes = new byte[800001];
        new Random(13).nextBytes(bytes);
        Files.write(large, bytes);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        Backup.save(root, out, PASS);
        byte[] data = out.toByteArray();
        check(!new String(data, StandardCharsets.ISO_8859_1).contains("private website"));
        Files.write(large, new byte[0]);
        put(services.resolve("keep"), "original");
        reject(root, data, "incorrect-password".toCharArray());
        reject(root, Arrays.copyOf(data, data.length - 21), PASS); // missing END
        reject(root, Arrays.copyOf(data, data.length + 1), PASS);
        int index = data.length / 2;
        data[index] ^= 1;
        reject(root, data, PASS);
        data[index] ^= 1;
        Backup.restore(root, new ByteArrayInputStream(data), PASS);
        check(Arrays.equals(bytes, Files.readAllBytes(large)));
        check(Files.isRegularFile(services.resolve("nginx/www/한글.txt")));
        check(Files.isRegularFile(services.resolve("mysql/cluster/.jogak-user")));
        check(Files.isDirectory(pg.resolve("pg_wal")));
        check(Files.notExists(services.resolve("keep")));
        check(Files.notExists(services.resolve("mysql/mysql-init.sql")));
        check(Files.notExists(services.resolve("postgres/initdb.password")));
        check(Files.getPosixFilePermissions(pg).equals(PosixFilePermissions.fromString("rwx------")));
        check(Files.getPosixFilePermissions(large).equals(PosixFilePermissions.fromString("rw-------")));
        Path link = services.resolve("nginx/www/key");
        Files.createSymbolicLink(link, services.resolve("redis/.key"));
        try {
            Backup.save(root, new ByteArrayOutputStream(), PASS);
            throw new AssertionError("symlink accepted");
        } catch (IOException expected) {
            Files.delete(link);
        }
        Path old = base.resolve(".restore-previous");
        Files.move(services, old);
        put(base.resolve(".restore-stage/partial"), "interrupted");
        Backup.recover(root);
        check(Files.isRegularFile(large) && Files.notExists(base.resolve(".restore-stage")));
        Files.move(services, old);
        put(services.resolve("partial"), "interrupted");
        Backup.recover(root);
        check(Files.isRegularFile(large) && Files.notExists(services.resolve("partial")));
        put(base.resolve(".restore-committed/previous"), "obsolete");
        Backup.recover(root);
        check(Files.isRegularFile(large) && Files.notExists(base.resolve(".restore-committed")));
        System.out.println("Backup round-trip, damage, permissions, symlink and journal tests passed");
    }
}
