package dev.jogak.cloud;

public final class PowerPolicyTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        PowerPolicy policy=new PowerPolicy();
        policy.observe(0,100,true,true);
        policy.observe(100,100,false,true);
        policy.observe(600100,99,false,true);
        check(policy.minutes(600100,true)==-1);
        policy.observe(600101,98,false,true);
        check(policy.minutes(600101,true)==440 && policy.minutes(600101,false)==490);
        policy.observe(700000,99,false,true);
        check(policy.minutes(700000,true)==-1);
        policy.observe(800000,94,false,true);
        check(policy.minutes(800000,true)==-1);
        policy.observe(900000,10,false,true);
        check(policy.paused() && policy.minutes(900000,true)==0);
        policy.observe(910000,11,false,true);
        check(policy.paused());
        policy.observe(920000,8,true,true);
        check(!policy.paused() && policy.minutes(920000,true)==-1);
        policy.observe(930000,8,false,true);
        check(policy.paused());
        policy.observe(940000,8,false,false);
        check(!policy.paused());
        policy.observe(950000,-1,false,true);
        check(!policy.paused() && policy.minutes(950000,true)==-1);
        System.out.println("Power cutoff, unplugged estimates and resume checks passed");
    }
}
