package dev.jogak.cloud;

/** Monotonic battery observations. Avoid extrapolating a charging interval or a single percentage step. */
final class PowerPolicy {
    private long since;
    private int initial=-1, last=-1;
    private boolean paused;

    void observe(long elapsed,int percent,boolean plugged,boolean mode) {
        if (!mode || plugged) paused=false;
        else if (percent>=0 && percent<=BatteryTrial.LOW_LEVEL) paused=true;
        if (plugged || percent<0 || percent>100) {
            initial=last=-1;
            return;
        }
        if (initial<0 || elapsed<since || percent>last) {
            since=elapsed;
            initial=percent;
        }
        last=percent;
    }

    boolean paused() { return paused; }

    int minutes(long elapsed,boolean mode) {
        if (paused) return 0;
        if (last<0 || elapsed-since<600000 || initial-last<2) return -1;
        int margin=Math.max(0,last-(mode?BatteryTrial.LOW_LEVEL:0));
        double minutes=(elapsed-since)/60000.0*margin/(initial-last);
        return (int)Math.min(Integer.MAX_VALUE,Math.round(minutes));
    }
}
