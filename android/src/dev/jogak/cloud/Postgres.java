package dev.jogak.cloud;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.TimeUnit;

/** App-private PostgreSQL 16. The native wrapper and adapter ship in the APK. */
final class Postgres {
    private static void environment(ProcessBuilder pb, Engine e, File db) {
        pb.environment().put("HOME", e.base.getAbsolutePath());
        pb.environment().put("PGDATA", db.getAbsolutePath());
        pb.environment().put("ICU_DATA", new File(e.base, "share").getAbsolutePath());
        pb.environment().put("TZ", "GMT");
    }

    private static void initialize(Engine e, File db, File password, File log) throws Exception {
        // An interrupted bootstrap must never be mistaken for an existing cluster.
        File staging = Files.createTempDirectory(e.data.toPath(), "pg-bootstrap-").toFile();
        String home = e.base.getAbsolutePath();
        ProcessBuilder pb = e.command(home + "/lib/ld-musl-aarch64.so.1",
            "--library-path", home + "/lib", "--preload", home + "/lib/android.so",
            home + "/bin/initdb", "-D", staging.getAbsolutePath(), "-L", home + "/share/postgresql",
            "--no-locale", "-E", "UTF8", "--auth=scram-sha-256", "-U", "postgres",
            "--pwfile=" + password.getAbsolutePath(), "-c", "shared_memory_type=mmap",
            "-c", "dynamic_shared_memory_type=mmap", "-c", "max_connections=8",
            "-c", "shared_buffers=8MB", "-c", "jit=off", "-c", "max_parallel_workers=0",
            "-c", "timezone=GMT", "-c", "log_timezone=GMT");
        environment(pb, e, staging);
        pb.environment().put("JOGAK_INIT", "1");
        pb.redirectOutput(log);
        try {
            Engine.write(password, e.password + "\n");
            e.run(pb, 90);
            Files.move(staging.toPath(), db.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } catch (Exception failure) {
            // Errors during initdb may echo the initial ALTER USER command.
            if (log.isFile()) {
                try (BufferedReader in = Files.newBufferedReader(log.toPath());
                     FileOutputStream out = new FileOutputStream(e.log, true)) {
                    String line;
                    while ((line = in.readLine()) != null) {
                        if (!line.contains(e.password)) {
                            out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                        }
                    }
                }
            }
            throw failure;
        } finally {
            Files.deleteIfExists(password.toPath());
            Files.deleteIfExists(log.toPath());
        }
    }

    static synchronized Process start(Engine e) throws Exception {
        if (!e.password.matches("[0-9a-f]{64}")) throw new IOException("Invalid PostgreSQL credential");
        File db = new File(e.data, "cluster");
        File password = new File(e.data, "initdb.password");
        File log = new File(e.data, "initdb.log");
        Files.deleteIfExists(password.toPath());
        Files.deleteIfExists(log.toPath());
        if (!db.exists()) initialize(e, db, password, log);
        File version = new File(db, "PG_VERSION");
        if (!version.isFile() || !"16".equals(new String(Files.readAllBytes(version.toPath()),
                StandardCharsets.US_ASCII).trim()) || !new File(db, "global/pg_control").isFile()) {
            throw new IOException("Expected a PostgreSQL 16 cluster. Existing data preserved.");
        }
        ProcessBuilder pb = e.command(new File(e.base, "bin/postgres").getAbsolutePath(),
            "-D", db.getAbsolutePath(), "-h", "127.0.0.1", "-p", Integer.toString(e.port),
            "-k", "", "-c", "log_min_error_statement=panic");
        environment(pb, e, db);
        pb.environment().put("JOGAK_POSTMASTER", "1");
        Process p = e.spawn(pb);
        try {
            e.awaitLog(p, "database system is ready to accept connections", 45);
            return p;
        } catch (Exception failure) {
            if (p.isAlive()) {
                p.destroy();
                if (!p.waitFor(15, TimeUnit.SECONDS)) {
                    p.destroyForcibly();
                    p.waitFor();
                }
            }
            throw failure;
        }
    }
}
