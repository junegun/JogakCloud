package dev.jogak.cloud;

import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/** Host-JVM checks for LAN sign-in. Never print codes or cookies. */
public final class LanAccessTest {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static String signIn(LanAccess access, boolean control) {
        access.issue(control);
        String token = access.login("a", access.code());
        check(token != null && token.matches("[a-f0-9]{64}"));
        return token;
    }

    private static void codes() {
        AtomicLong clock = new AtomicLong();
        LanAccess access = new LanAccess(clock::get);
        check(access.login("a", "") == null && access.remaining() == 0);
        access.issue(false);
        String old = access.code();
        check(old.matches("[0-9]{8}") && !access.control());
        access.issue(true);
        String code = access.code();
        check(!old.equals(code) && access.control() && access.remaining() == 300);
        check(access.login("a", old) == null && access.login("a", null) == null);
        check(access.login(null, code) == null && access.login("", code) == null);
        clock.set(299_999);
        check(access.remaining() == 1 && code.equals(access.code()));
        clock.set(300_000);
        check(access.login("a", code) == null && access.remaining() == 0);
        check(access.code().isEmpty() && !access.control());
    }

    private static void throttling() {
        AtomicLong clock = new AtomicLong(123);
        LanAccess access = new LanAccess(clock::get);
        for (int round = 0; round < 2; round++) {
            access.issue(true);
            String code = access.code();
            String wrong = code.equals("00000000") ? "11111111" : "00000000";
            for (int i = 0; i < 4; i++) {
                check(access.login("peer" + i, wrong) == null && code.equals(access.code()));
            }
            check(access.login("a", wrong) == null && access.code().isEmpty());
            check(access.login("a", code) == null && !access.control());
            clock.addAndGet(1000);
        }
        access.revoke();
        access.issue(false);
        String code = access.code();
        check(!code.isEmpty() && access.login("b", code) == null);
        clock.set(123 + 59_999);
        check(access.login("b", code) == null);
        clock.incrementAndGet();
        check(access.role("b", access.login("b", code)) == 1);
    }

    private static void sessions() {
        AtomicLong clock = new AtomicLong();
        LanAccess access = new LanAccess(clock::get);
        String view = signIn(access, false);
        clock.incrementAndGet();
        String control = signIn(access, true);
        check(!view.equals(control) && access.count() == 2);
        check(access.role("a", view) == 1 && access.role("a", control) == 2);
        check(access.role("b", control) == 0 && access.role("a", null) == 0);
        check(access.role("a", control.substring(1)) == 0);
        access.logout("b", control);
        check(access.count() == 2);
        clock.set(8 * 60 * 60_000L - 1);
        check(access.role("a", view) == 1);
        clock.incrementAndGet();
        check(access.role("a", view) == 0 && access.role("a", control) == 2);
        clock.incrementAndGet();
        check(access.count() == 0 && access.role("a", control) == 0);

        String first = signIn(access, false);
        for (int i = 1; i < 8; i++) signIn(access, false);
        access.issue(true);
        check(access.count() == 8 && access.code().isEmpty());
        access.logout("a", first);
        check(access.count() == 7 && access.role("a", first) == 0);
        String last = signIn(access, true);
        check(access.count() == 8 && access.role("a", last) == 2);
        access.revoke();
        check(access.count() == 0 && access.role("a", last) == 0);
        access.issue(true);
        String code = access.code();
        access.revoke();
        check(access.login("a", code) == null);
        String token = signIn(access, false);
        access.issue(true);
        access.close();
        access.issue(false);
        check(access.code().isEmpty() && access.role("a", token) == 0);
    }

    private static void mixedSessions() {
        LanAccess access = new LanAccess();
        access.issue(true);
        String code = access.code();
        check(access.login("a", code, true) == null && access.code().equals(code));
        TrustedBrowsers trusted = new TrustedBrowsers(new TrustedBrowsers.Store() {
            String data = "";
            public String read() { return data; }
            public boolean write(String value) { data = value; return true; }
        }, "selected-network");
        access.setTrusted(trusted);
        String remembered = access.login("a", code, true);
        check(remembered != null && access.count() == 1);
        for (int i = 1; i < 8; i++) signIn(access, false);
        access.issue(false);
        check(access.code().isEmpty() && access.count() == 8);
        check(access.logout("a", remembered, false) && access.count() == 8);
        check(access.logout("b", remembered, true) && access.count() == 7);
        access.issue(false);
        check(access.login("b", access.code(), true) != null && access.count() == 8);
        check(access.revoke() && access.count() == 0 && trusted.count() == 0);
    }

    private static void concurrentLogin() throws Exception {
        LanAccess access = new LanAccess();
        access.issue(true);
        String code = access.code();
        CountDownLatch start = new CountDownLatch(1);
        Callable<String> attempt = () -> {
            start.await();
            return access.login("a", code);
        };
        ExecutorService pool = Executors.newFixedThreadPool(2);
        try {
            Future<String> a = pool.submit(attempt);
            Future<String> b = pool.submit(attempt);
            start.countDown();
            boolean first = a.get(5, TimeUnit.SECONDS) != null;
            boolean second = b.get(5, TimeUnit.SECONDS) != null;
            check(first != second && access.count() == 1 && access.code().isEmpty());
        } finally {
            pool.shutdownNow();
        }
    }

    public static void main(String[] args) throws Exception {
        codes();
        throttling();
        sessions();
        mixedSessions();
        concurrentLogin();
        System.out.println("LAN browser access checks passed");
    }
}
