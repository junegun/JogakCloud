package dev.jogak.cloud;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;
import java.util.zip.*;

/** Host-JVM extraction tests with the real APK or android/build/distros.zip and a scratch directory. */
public final class DistroTest {
    private static void check(boolean value) {
        if (!value) throw new AssertionError();
    }

    private static void reject(Path scratch, String path, String link, String tail) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(bytes);
        out.writeBytes("JCFS01");
        out.writeByte(link.isEmpty() ? 'F' : 'L');
        out.writeUTF(path);
        out.writeInt(link.length());
        out.writeBytes(link + tail);
        Path target = Files.createTempDirectory(scratch, "invalid-");
        try {
            Distro.unpack(new ByteArrayInputStream(bytes.toByteArray()), target);
            throw new AssertionError("Invalid entry accepted");
        } catch (IOException expected) {
            check(Files.notExists(scratch.resolve("outside")));
        }
    }

    public static void main(String[] args) throws IOException {
        Path scratch = Paths.get(args[1]).toAbsolutePath();
        try (ZipFile source = new ZipFile(args[0])) {
            for (String name : Distro.names()) {
                Path stage = Files.createTempDirectory(scratch, name + "-");
                ZipEntry asset = source.getEntry("assets/distros/" + name + ".jcfs");
                try (InputStream stream = source.getInputStream(asset)) {
                    Distro.unpack(stream, stage);
                }
                String release = new String(Files.readAllBytes(stage.resolve("etc/os-release")),
                        StandardCharsets.UTF_8);
                check(release.contains("ID=" + name));
                check(release.contains(Distro.version(name)));
                int binaries = 0;
                try (Stream<Path> files = Files.walk(stage)) {
                    for (Iterator<Path> it = files.iterator(); it.hasNext(); ) {
                        Path file = it.next();
                        if (Files.isSymbolicLink(file)) {
                            Path target = file.getParent().resolve(Files.readSymbolicLink(file)).normalize();
                            check(target.startsWith(stage));
                            if (target.getParent().equals(stage.resolve(".jogak"))) {
                                ZipEntry lib = source.getEntry("lib/arm64-v8a/" + target.getFileName());
                                check(lib != null);
                                try (DataInputStream in = new DataInputStream(source.getInputStream(lib))) {
                                    check(in.readInt() == 0x7f454c46);
                                    binaries++;
                                }
                            }
                        } else if (Files.isRegularFile(file) && Files.size(file) >= 4) {
                            try (DataInputStream in = new DataInputStream(Files.newInputStream(file))) {
                                check(in.readInt() != 0x7f454c46);
                            }
                        }
                    }
                }
                check(binaries > 10);
                System.out.println(name + " " + Distro.version(name) + " " + binaries + " signed ELF links");
            }
        }
        reject(scratch, "../outside", "", "E");
        reject(scratch, "/etc/hosts", "", "E");
        reject(scratch, "a", "../outside", "E");
        reject(scratch, "a", "/dev/null", "E");
        reject(scratch, "a", "", "");
        reject(scratch, "a", "", "Eextra");
        System.out.println("Distro extraction and invalid-entry checks passed");
    }
}
