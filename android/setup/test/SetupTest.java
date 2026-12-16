package dev.jogak.cloud.setup;

import java.io.*;
import java.nio.file.*;
import java.util.Arrays;

/** Exercise the same assembler as the installer, with or without a network. */
public final class SetupTest {
    private static void verify(File file, Path map) throws IOException {
        try (InputStream plan = Files.newInputStream(map)) { Provision.verify(file, plan); }
    }
    public static void main(String[] args) throws Exception {
        Path build = Paths.get(args[0]), work = Paths.get(args[1]);
        Path map = build.resolve("plan.bin");
        Path cache = Files.createDirectories(work.resolve("packages"));
        if (!"online".equals(args[2])) {
            for (String line : Files.readAllLines(build.resolve("host-inputs.txt"))) {
                String[] pair = line.split(" ", 2);
                Files.copy(Paths.get(pair[1]), cache.resolve(pair[0] + ".pkg"),
                        StandardCopyOption.REPLACE_EXISTING);
            }
        }
        String[] last = {""};
        File assembled;
        try (InputStream p = Files.newInputStream(map);
             InputStream t = Files.newInputStream(build.resolve("template.bin"))) {
            assembled = Provision.assemble(work.toFile(), p, t, (bytes, total, label) -> {
                if (!label.equals(last[0])) {
                    System.out.println(label + " " + bytes + "/" + total);
                    last[0] = label;
                }
            });
        }
        verify(assembled, map);
        if (cache.toFile().exists()) throw new AssertionError("Cache not cleaned");
        File expected = build.resolve("JogakCloud.apk").toFile();
        try (InputStream a = new FileInputStream(assembled); InputStream b = new FileInputStream(expected)) {
            byte[] x = new byte[65536], y = new byte[65536];
            for (int i; (i = a.read(x)) >= 0;) {
                if (i != b.read(y) || !Arrays.equals(x,y)) throw new AssertionError("APK changed");
            }
            if (b.read() != -1) throw new AssertionError("APK size differed");
        }
        byte[] tampered = Files.readAllBytes(map);
        tampered[12] ^= 1;
        try {
            Provision.verify(assembled, new ByteArrayInputStream(tampered));
            throw new AssertionError("Accepted a mismatching APK");
        } catch (IOException expectedMismatch) {}
        System.out.println("Full APK byte comparison and SHA-256 rejection passed.");
    }
}
