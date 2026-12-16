package dev.jogak.cloud;

import java.util.Arrays;
import java.util.Base64;

/** Host-side validation tests. Use Android SDK android.jar on the host JVM classpath. */
public final class WorkspaceTest {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static void reject(String code, Runnable operation) {
        try {
            operation.run();
            throw new AssertionError("Unexpectedly accepted");
        } catch (IllegalArgumentException expected) {
            check(code.equals(expected.getMessage()));
        }
    }

    private static String repeat(String value, int times) {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < times; i++) text.append(value);
        return text.toString();
    }

    public static void main(String[] args) {
        check(Workspace.components("", true).length == 0);
        check(Arrays.equals(Workspace.components("조각 구름/hello 👋🏼.txt", false),
                new String[] {"조각 구름", "hello 👋🏼.txt"}));
        check(Workspace.components(repeat("가", 85), false).length == 1);
        check(Workspace.components(repeat("a/", 31) + "b", false).length == 32);
        for (String path : new String[] {"..", "../services", "sub/../a", "./a", "/etc", "a//b", "foo/",
                "sub/.key", ".secret", "a\\b", "a\0b", "\n", "\u202epng", "a\udfff", "\u2066z"}) {
            reject("unsafe", () -> Workspace.components(path, false));
        }
        reject("invalid", () -> Workspace.components(null, false));
        reject("invalid", () -> Workspace.components("", false));
        reject("limit", () -> Workspace.components(repeat("a", 256), false));
        reject("limit", () -> Workspace.components(repeat("가", 86), false));
        reject("limit", () -> Workspace.components(repeat("a/", 32) + "b", false));
        reject("limit", () -> Workspace.components(repeat(repeat("x", 255) + "/", 8) + "y", false));
        check(Workspace.decode("").length == 0);
        check(Arrays.equals(Workspace.decode("AAEC/w=="), new byte[] {0, 1, 2, -1}));
        reject("invalid", () -> Workspace.decode("not base64"));
        int n = 2 * 1024 * 1024;
        check(Workspace.decode(Base64.getEncoder().encodeToString(new byte[n])).length == n);
        reject("limit", () -> Workspace.decode(Base64.getEncoder().encodeToString(new byte[n + 1])));
        reject("limit", () -> Workspace.decode(Base64.getEncoder().encodeToString(new byte[n + 4])));
        System.out.println("Workspace path, Unicode and 2 MiB transfer checks passed");
    }
}
