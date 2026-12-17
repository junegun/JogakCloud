package dev.jogak.cloud;

import java.util.concurrent.atomic.AtomicLong;

/** Offline tests. Fixtures contain no real network, owner or per-device values. */
public final class TrustedBrowsersTest {
    private static final long MONTH = 30 * 24 * 60 * 60_000L;

    private static final class Memory implements TrustedBrowsers.Store {
        String text = "";
        boolean reject;
        public String read() { return text; }
        public boolean write(String value) {
            if (reject) return false;
            text = value;
            return true;
        }
    }

    private static void check(boolean valid) {
        if (!valid) throw new AssertionError();
    }

    private static void lifecycle() {
        Memory store = new Memory();
        AtomicLong wall = new AtomicLong(1_234_567_890_000L);
        AtomicLong uptime = new AtomicLong(50_000);
        TrustedBrowsers trusted = new TrustedBrowsers(store, "chosen-network", wall::get);
        LanAccess before = new LanAccess(uptime::get, trusted);
        before.issue(false);
        String code = before.code();
        String view = before.login("peer", code, true);
        check(view != null && before.login("peer", code, true) == null);
        check(!store.text.contains(view) && !store.text.contains("chosen-network"));
        check(before.role("changed", view, true) == 1 && before.role("peer", view, false) == 0);
        before.issue(true);
        String temporary = before.login("peer", before.code());
        check(before.count() == 2 && trusted.count() == 1);
        before.close();
        check(before.count() == 0 && before.role("peer", view, true) == 0);
        uptime.set(0);
        wall.addAndGet(24 * 60 * 60_000L);
        LanAccess after = new LanAccess(uptime::get, new TrustedBrowsers(store, "chosen-network", wall::get));
        check(after.count() == 1 && after.role("changed", view, true) == 1);
        check(after.role("peer", temporary, true) == 0);
        check(new TrustedBrowsers(store, "other-network", wall::get).role(view) == 0);
        after.issue(true);
        String control = after.login("peer", after.code(), true);
        check(after.role("peer", control, true) == 2 && !store.text.contains(control));
        check(after.logout("changed", control, true) && trusted.role(control) == 0);
        check(after.count() == 1 && after.role("peer", view, true) == 1);
        after.setTrusted(null);
        check(!after.canRemember() && after.role("peer", view, true) == 0);
        after.setTrusted(trusted);
        check(after.canRemember() && after.revoke() && store.text.isEmpty());
        check(new TrustedBrowsers(store, "chosen-network", wall::get).role(view) == 0);
    }

    private static void expiration() {
        Memory store = new Memory();
        AtomicLong wall = new AtomicLong(9000);
        TrustedBrowsers trust = new TrustedBrowsers(store, "network", wall::get);
        String token = TrustedBrowsers.hash("synthetic");
        check(TrustedBrowsers.MAX_AGE_SECONDS * 1000L == MONTH);
        check(trust.remember(token, 1));
        wall.addAndGet(MONTH - 1);
        check(trust.role(token) == 1);
        wall.incrementAndGet();
        check(trust.role(token) == 0 && trust.count() == 0);
        wall.decrementAndGet();
        check(trust.role(token) == 0);
        check(trust.remember(token, 2));
        wall.decrementAndGet();
        check(trust.role(token) == 0);
        wall.incrementAndGet();
        check(trust.count() == 0);
    }

    private static void damagedOrUnavailable() {
        Memory store = new Memory();
        String token = TrustedBrowsers.hash("synthetic");
        AtomicLong wall = new AtomicLong(2000);
        TrustedBrowsers trust = new TrustedBrowsers(store, "network", wall::get);
        check(!trust.remember(token, 3) && !trust.remember("", 1));
        check(trust.remember(token, 1));
        String enrolled = store.text;
        store.text = enrolled.replace(":1:", ":2:");
        check(trust.role(token) == 0);
        store.text = enrolled.replace("2000:", "1999:");
        check(trust.role(token) == 0);
        store.text = enrolled.substring(0, enrolled.length() - 2);
        check(trust.role(token) == 0 && trust.count() == 0);
        store.text = "invalid";
        check(trust.role(token) == 0 && trust.count() == 0);
        store.reject = true;
        check(!trust.remember(token, 1) && trust.role(token) == 0);
        store.reject = false;
        check(trust.clear() && trust.remember(token, 1));
        store.reject = true;
        check(!trust.forget(token) && trust.role(token) == 0);
        check(!trust.clear());
        store.reject = false;
        check(trust.clear() && store.text.isEmpty());
    }

    private static void revokeOnAnotherNetwork() {
        Memory store = new Memory();
        TrustedBrowsers saved = new TrustedBrowsers(store, "home");
        LanAccess original = new LanAccess(System::currentTimeMillis, saved);
        original.issue(true);
        String token = original.login("a", original.code(), true);
        check(token != null && saved.role(token) == 2);
        original.close();
        LanAccess manual = new LanAccess();
        manual.issue(false);
        String temporary = manual.login("b", manual.code());
        check(manual.role("b", temporary) == 1 && manual.role("b", token, true) == 0);
        manual.issue(true);
        check(manual.revoke(saved) && manual.count() == 0 && manual.code().isEmpty());
        check(new TrustedBrowsers(store, "home").role(token) == 0 && store.text.isEmpty());
        check(saved.remember(token, 1));
        store.reject = true;
        check(!manual.revoke(saved));
        store.reject = false;
        check(manual.revoke(saved) && store.text.isEmpty());
    }

    public static void main(String[] args) {
        lifecycle();
        revokeOnAnotherNetwork();
        expiration();
        damagedOrUnavailable();
        System.out.println("Trusted browser persistence, expiry and revocation checks passed");
    }
}
