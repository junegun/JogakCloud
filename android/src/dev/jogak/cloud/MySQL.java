package dev.jogak.cloud;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.TimeUnit;

/** Persistent, app-private Oracle MySQL. The public client uses TLS over loopback. */
final class MySQL {
    private static ProcessBuilder command(Engine e, File db) {
        ProcessBuilder pb = e.command(
            new File(e.base, "lib/ld-linux-aarch64.so.1").getAbsolutePath(),
            "--inhibit-cache", "--library-path", new File(e.base, "lib").getAbsolutePath(),
            new File(e.base, "bin/mysqld").getAbsolutePath(),
            "--no-defaults", "--basedir=" + e.base, "--datadir=" + db,
            "--tmpdir=" + new File(e.data, "tmp"), "--pid-file=" + new File(e.data, "mysql.pid"),
            "--plugin-dir=" + new File(e.base, "lib"),
            "--character-sets-dir=" + new File(e.base, "share/charsets"),
            "--lc-messages-dir=" + new File(e.base, "share"),
            "--socket=", "--bind-address=127.0.0.1", "--port=" + e.port,
            "--mysqlx=OFF", "--skip-name-resolve", "--secure-file-priv=NULL",
            "--local-infile=OFF", "--require-secure-transport=ON", "--log-raw=OFF",
            "--skip-log-bin", "--performance-schema=OFF", "--max-connections=8",
            "--table-open-cache=64", "--innodb-buffer-pool-size=32M",
            "--innodb-redo-log-capacity=16M", "--innodb-use-native-aio=OFF",
            "--innodb-flush-method=fsync");
        pb.environment().put("TZ", "UTC0");
        pb.environment().put("OPENSSL_CONF", "/dev/null");
        pb.environment().put("MALLOC_ARENA_MAX", "2");
        pb.environment().put("GLIBC_TUNABLES", "glibc.pthread.rseq=0");
        return pb;
    }

    private static void initialize(Engine e, File db) throws Exception {
        // Only publish after --initialize completed. A crash cannot turn a partial
        // data directory into a live cluster or overwrite an existing cluster.
        File staging = Files.createTempDirectory(e.data.toPath(), "mysql-bootstrap-").toFile();
        File setupLog = new File(e.data, "bootstrap.log");
        ProcessBuilder pb = command(e, staging);
        pb.command().add("--initialize");
        pb.command().add("--log-error-verbosity=1");
        // MySQL normally emits a generated root credential during initialization.
        // Keep this separate from the log shown in the dashboard.
        pb.redirectOutput(setupLog);
        try {
            e.run(pb, 90);
            Files.move(staging.toPath(), db.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } catch (Exception failure) {
            if (setupLog.isFile()) {
                try (BufferedReader in = Files.newBufferedReader(setupLog.toPath());
                     FileOutputStream out = new FileOutputStream(e.log, true)) {
                    String line;
                    while ((line = in.readLine()) != null) {
                        if (line.contains("[ERROR]") && !line.contains("password")) {
                            out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                        }
                    }
                }
            }
            throw failure;
        } finally {
            Files.deleteIfExists(setupLog.toPath());
        }
    }

    // On the registration run, never expose SQL containing the generated secret.
    private static void logRegistration(Engine e, Process p) {
        Thread thread = new Thread(() -> {
            try (BufferedReader in = new BufferedReader(new InputStreamReader(
                     p.getInputStream(), StandardCharsets.UTF_8));
                 BufferedWriter out = new BufferedWriter(new OutputStreamWriter(
                     new FileOutputStream(e.log, true), StandardCharsets.UTF_8))) {
                String line;
                while ((line = in.readLine()) != null) {
                    out.write(line.replace(e.password, "[redacted]"));
                    out.newLine();
                    out.flush();
                }
            } catch (IOException ignored) {
                // The readiness deadline also covers a log pipe closed during startup.
            }
        }, "mysql-registration-log");
        thread.setDaemon(true);
        thread.start();
    }

    static Process start(Engine e) throws Exception {
        if (!e.password.matches("[0-9a-f]{64}")) {
            throw new IOException("Invalid MySQL credential");
        }
        Files.createDirectories(new File(e.data, "tmp").toPath());
        File db = new File(e.data, "cluster");
        File init = new File(e.data, "mysql-init.sql");
        Files.deleteIfExists(init.toPath());
        if (!db.exists()) initialize(e, db);
        if (!new File(db, "mysql.ibd").isFile()) {
            throw new IOException("MySQL data directory is incomplete. Existing data preserved.");
        }
        File ready = new File(db, ".jogak-user");
        boolean register = !ready.isFile();
        ProcessBuilder pb = command(e, db);
        Process p = null;
        try {
            if (register) {
                // A first run interrupted between statements can resume safely.
                Engine.write(init, "CREATE DATABASE IF NOT EXISTS jogak;\n"
                    + "CREATE USER IF NOT EXISTS 'jogak'@'127.0.0.1' IDENTIFIED BY '"
                    + e.password + "' REQUIRE SSL;\n"
                    + "GRANT ALL PRIVILEGES ON jogak.* TO 'jogak'@'127.0.0.1';\n");
                pb.command().add("--init-file=" + init);
                pb.redirectOutput(ProcessBuilder.Redirect.PIPE);
            }
            p = e.spawn(pb);
            if (register) logRegistration(e, p);
            e.awaitLog(p, "ready for connections", 45);
            if (register) {
                Files.deleteIfExists(init.toPath());
                Engine.write(ready, "1\n");
            }
            return p;
        } catch (Exception failure) {
            if (p != null && p.isAlive()) {
                p.destroy();
                if (!p.waitFor(15, TimeUnit.SECONDS)) {
                    p.destroyForcibly();
                    p.waitFor();
                }
            }
            Files.deleteIfExists(init.toPath());
            throw failure;
        }
    }
}
