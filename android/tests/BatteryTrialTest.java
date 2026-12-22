package dev.jogak.cloud;

/** A synthetic day of observations, without any Android APIs or actual delays. */
public final class BatteryTrialTest {
    private static final long WALL = 1_800_000_000_000L;
    private static final long DAY = 86_400_000;

    private static final class Memory implements BatteryTrial.Store {
        String data = "";
        int writes;
        boolean unavailable, failOnce;
        public String read() {
            if (unavailable) throw new IllegalStateException();
            return data;
        }
        public boolean write(String value) {
            writes++;
            if (unavailable) throw new IllegalStateException();
            data = value;
            if (!failOnce) return true;
            failOnce = false;
            return false;
        }
    }

    private static void check(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private static BatteryTrial.Snapshot expect(BatteryTrial trial, String state, String reason) {
        BatteryTrial.Snapshot result = trial.snapshot();
        check(state.equals(result.state) && reason.equals(result.reason));
        return result;
    }

    private static BatteryTrial start(Memory memory) {
        BatteryTrial trial = new BatteryTrial(memory);
        check(trial.arm());
        trial.tick(0, WALL, false, false, 95, "");
        expect(trial, "running", "");
        return trial;
    }

    private static void waiting() {
        Memory memory = new Memory();
        BatteryTrial trial = new BatteryTrial(memory);
        trial.tick(0, WALL, false, false, 80, "");
        check(!trial.cancel() && memory.writes == 0);
        check(expect(trial, "idle", "").startLevel == -1);
        check(trial.arm() && !trial.arm());
        trial.interrupt("power");
        trial.tick(1, WALL, true, false, 80, "");
        trial.tick(2, WALL, false, true, 80, "");
        trial.tick(3, WALL, false, false, -1, "");
        trial.tick(4, WALL, false, false, BatteryTrial.LOW_LEVEL, "");
        trial.tick(5, WALL, false, false, 80, "service");
        trial.tick(6, WALL, false, false, 80, "network");
        check(expect(trial, "armed", "").samples == 0);
        trial = new BatteryTrial(memory);
        expect(trial, "armed", "");
        trial.tick(DAY, WALL + DAY, false, false, 80, "");
        BatteryTrial.Snapshot first = expect(trial, "running", "");
        check(!trial.arm() && first.startedAt == WALL + DAY && first.endedAt == 0);
        check(first.samples == 1 && first.seconds == 0 && first.gapSeconds == 0);
        check(first.startLevel == 80 && first.endLevel == 80);
        trial.tick(DAY + 60_000, WALL + DAY + 60_000, false, false, 79, "");
        check(trial.snapshot().seconds == 60 && first.seconds == 0 && first.endLevel == 80);
        check(trial.cancel() && !trial.cancel());
        BatteryTrial.Snapshot stopped = expect(new BatteryTrial(memory), "cancelled", "user");
        check(stopped.samples == 2 && stopped.endedAt == WALL + DAY + 60_000);
        check(trial.arm());
        BatteryTrial.Snapshot fresh = expect(trial, "armed", "");
        check(fresh.seconds == 0 && fresh.samples == 0 && fresh.gapSeconds == 0);
        check(fresh.startedAt == 0 && fresh.endedAt == 0 && fresh.endLevel == -1);
        check(trial.cancel());
        expect(new BatteryTrial(memory), "cancelled", "user");
    }

    private static void fullDay() {
        Memory memory = new Memory();
        BatteryTrial trial = start(memory);
        // Wall time jumps forward and then back. Neither change should count.
        for (long ms = 60_000; ms < DAY; ms += 60_000) {
            trial.tick(ms, WALL + 2 * DAY - ms, false, false, 71, "");
            check(expect(trial, "running", "").seconds == ms / 1000);
        }
        check(memory.writes == 1441); // Arm, first sample, 1,439 further observations.
        trial.tick(DAY - 1, WALL - DAY, false, false, 12, "");
        check(expect(trial, "running", "").seconds == 86_399);
        trial.tick(DAY, WALL - DAY, false, false, BatteryTrial.LOW_LEVEL + 1, "");
        BatteryTrial.Snapshot result = expect(trial, "passed", "");
        check(result.seconds == 86_400 && result.gapSeconds == 60 && result.samples == 1442);
        check(result.startedAt == WALL && result.endedAt == WALL - DAY);
        check(result.startLevel == 95 && result.endLevel == 11);
        int writes = memory.writes;
        trial.interrupt("power");
        trial.tick(DAY + 60_000, WALL, true, true, 10, "probe");
        check(!trial.cancel() && memory.writes == writes);
        check(expect(new BatteryTrial(memory), "passed", "").seconds == result.seconds);
    }

    private static void deadlineFailures() {
        for (String problem : new String[]{"network", "gap", "storage"}) {
            Memory memory = new Memory();
            BatteryTrial trial = start(memory);
            for (long ms = 120_000; ms < DAY; ms += 120_000) {
                trial.tick(ms, WALL + ms, false, false, 80, "");
            }
            check(expect(trial, "running", "").gapSeconds == 120);
            memory.failOnce = problem.equals("storage");
            long last = problem.equals("gap") ? DAY + 1 : DAY;
            trial.tick(last, WALL + last, false, false, 80, problem.equals("network") ? problem : "");
            BatteryTrial.Snapshot result = expect(trial, "failed", problem);
            check(result.gapSeconds == (problem.equals("gap") ? 121 : 120));
            expect(new BatteryTrial(memory), "failed", problem);
        }
    }

    private static void failure(boolean plugged, boolean screen, int level, String why, String expected) {
        Memory memory = new Memory();
        BatteryTrial trial = start(memory);
        trial.tick(60_000, WALL + 60_000, plugged, screen, level, why);
        trial.tick(DAY, WALL + DAY, false, false, 90, "");
        trial.interrupt("restart");
        BatteryTrial.Snapshot result = expect(trial, "failed", expected);
        check(result.seconds == 0 && result.samples == 2 && result.endedAt == WALL + 60_000);
        check(result.endLevel == (level >= 0 && level <= 100 ? level : -1));
        expect(new BatteryTrial(memory), "failed", expected);
        check(!memory.data.contains("raw diagnostic"));
    }

    private static void interruptions() {
        for (String why : new String[]{"power", "screen", "service", "network", "probe", "low", "restart"}) {
            Memory memory = new Memory();
            BatteryTrial trial = start(memory);
            trial.tick(60_000, WALL + 60_000, false, false, 90, "");
            if (why.equals("restart")) trial = new BatteryTrial(memory);
            else trial.interrupt(why);
            BatteryTrial.Snapshot result = expect(trial, "failed", why);
            check(result.seconds == 60 && result.samples == 2 && result.endedAt == WALL + 60_000);
            expect(new BatteryTrial(memory), "failed", why);
        }
        BatteryTrial trial = start(new Memory());
        trial.tick(1000, WALL, false, false, 90, "");
        trial.tick(999, WALL + DAY, false, false, 90, "");
        expect(trial, "failed", "restart");
    }

    private static void storage() {
        Memory memory = new Memory();
        BatteryTrial trial = start(memory);
        memory.data = memory.data.replace("running", "passed");
        expect(new BatteryTrial(memory), "failed", "storage");
        memory.data = "1:incomplete";
        expect(new BatteryTrial(memory), "failed", "storage");
        memory.unavailable = true;
        expect(new BatteryTrial(memory), "failed", "storage");
        trial.tick(60_000, WALL, false, false, 90, "");
        expect(trial, "failed", "storage");
        check(!trial.arm());
        memory.unavailable = false;
        check(trial.arm());
        memory.failOnce = true;
        check(!trial.cancel());
        expect(new BatteryTrial(memory), "failed", "storage");
    }

    public static void main(String[] args) {
        waiting();
        fullDay();
        deadlineFailures();
        failure(true, false, 95, "", "power");
        failure(false, true, 95, "", "screen");
        failure(false, false, 10, "", "low");
        failure(false, false, 0, "", "low");
        failure(false, false, -1, "", "probe");
        failure(false, false, 101, "", "probe");
        failure(false, false, 95, "network", "network");
        failure(false, false, 95, "service", "service");
        failure(false, false, 95, "probe", "probe");
        failure(false, false, 95, "raw diagnostic", "probe");
        interruptions();
        storage();
        System.out.println("Battery trial checks passed");
    }
}
