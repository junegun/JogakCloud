package dev.jogak.cloud;

/** Deterministic host-JVM checks. No real clock, device or processes are needed. */
public final class RestartPolicyTest {
    private static void check(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private static void cooldown() {
        RestartPolicy policy = new RestartPolicy();
        long now = 0;
        check(!policy.shouldRestart("redis", "error", true, now));
        int attempts = 0;
        for (long delay : new long[]{3_500, 7_000, 14_000, 28_000, 56_000, 112_000, 300_000, 300_000}) {
            now += delay;
            check(!policy.shouldRestart("redis", "error", true, now - 1));
            check(policy.shouldRestart("redis", "idle", true, now));
            check(!policy.shouldRestart("redis", "error", true, now));
            check(policy.count() == ++attempts);
        }
        now += 86_400_000;
        check(policy.shouldRestart("redis", "error", true, now));
        check(!policy.shouldRestart("redis", "error", true, now + 1));
        check(policy.count() == attempts + 1);
    }

    private static void userControl() {
        RestartPolicy policy = new RestartPolicy();
        check(!policy.shouldRestart("nginx", "idle", false, 0));
        check(!policy.shouldRestart("nginx", "error", false, 90_000));
        check(!policy.shouldRestart("nginx", "error", true, 90_000));
        check(!policy.shouldRestart("nginx", "stopping", true, 94_000));
        check(!policy.shouldRestart("nginx", "idle", false, 98_000));
        check(!policy.shouldRestart("nginx", "idle", true, 100_000));
        check(policy.shouldRestart("nginx", "idle", true, 103_500));
        check(!policy.shouldRestart("nginx", "error", false, 120_000));
        check(!policy.shouldRestart("nginx", "error", true, 125_000));
        check(policy.shouldRestart("nginx", "error", true, 128_500));
        policy.reset("nginx");
        check(!policy.shouldRestart("nginx", "error", true, 140_000));
        check(policy.shouldRestart("nginx", "error", true, 143_500));
        check(policy.count() == 3);
    }

    private static void flapping() {
        RestartPolicy policy = new RestartPolicy();
        check(!policy.shouldRestart("mysql", "error", true, 0));
        check(policy.shouldRestart("mysql", "error", true, 3_500));
        check(!policy.shouldRestart("mysql", "starting", true, 8_000));
        check(!policy.shouldRestart("mysql", "starting", true, 105_000));
        check(!policy.shouldRestart("mysql", "running", true, 110_000));
        check(!policy.shouldRestart("mysql", "running", true, 169_999));
        check(!policy.shouldRestart("mysql", "error", true, 170_000));
        check(!policy.shouldRestart("mysql", "error", true, 173_500));
        check(policy.shouldRestart("mysql", "error", true, 177_000));
        check(!policy.shouldRestart("mysql", "running", true, 180_000));
        check(!policy.shouldRestart("mysql", "running", true, 240_000));
        check(!policy.shouldRestart("mysql", "error", true, 243_500));
        check(policy.shouldRestart("mysql", "error", true, 247_000));
        check(policy.count() == 3);
    }

    private static void independentServices() {
        RestartPolicy policy = new RestartPolicy();
        check(!policy.shouldRestart("redis", "idle", true, 0));
        check(policy.shouldRestart("redis", "idle", true, 3_500));
        check(!policy.shouldRestart("postgres", "error", true, 3_500));
        check(!policy.shouldRestart("redis", "error", true, 7_000));
        check(policy.shouldRestart("postgres", "error", true, 7_000));
        check(!policy.shouldRestart("postgres", "unknown", true, 15_000));
        check(policy.shouldRestart("redis", "error", true, 15_000));
        check(!policy.shouldRestart("postgres", "error", true, 30_000));
        check(!policy.shouldRestart("postgres", "error", true, 1_000));
        check(policy.shouldRestart("postgres", "error", true, 8_000));
        check(policy.count() == 4);
    }

    public static void main(String[] args) {
        cooldown();
        userControl();
        flapping();
        independentServices();
        System.out.println("Automatic restart policy checks passed");
    }
}
