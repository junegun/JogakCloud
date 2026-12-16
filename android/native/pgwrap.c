/* AArch64 Linux static PIE in the APK. initdb starts this executable by name.
 * No writable launch scripts or Android linker environment changes are needed. */
__asm__(".text\n"
        ".global _start\n"
        "_start:\n"
        "mov x0, sp\n"
        "bl start_postgres\n"
        "mov x8, #93\n" /* exit */
        "svc #0\n");

static int path(char *out, const char *home, const char *suffix) {
    unsigned n = 0;
    while (*home && n < 960) out[n++] = *home++;
    if (*home) return -1;
    while (*suffix) out[n++] = *suffix++;
    out[n] = 0;
    return 0;
}

__attribute__((used)) static int start_postgres(unsigned long *stack) {
    unsigned long count = stack[0];
    if (!count || count > 256) return 126;
    char **argv = (char **)(stack + 1);
    char **env = argv + count + 1;
    const char *home = 0;
    for (char **e = env; *e; e++) {
        const char *s = *e;
        if (s[0]=='H' && s[1]=='O' && s[2]=='M' && s[3]=='E' && s[4]=='=') home = s + 5;
    }
    char loader[1024], libs[1024], adapter[1024], wrapper[1024], server[1024];
    if (!home || *home != '/' ||
        path(loader, home, "/lib/ld-musl-aarch64.so.1") ||
        path(libs, home, "/lib") || path(adapter, home, "/lib/android.so") ||
        path(wrapper, home, "/bin/postgres") || path(server, home, "/bin/postgres.real"))
        return 126;

    char *args[264];
    args[0] = loader;
    args[1] = "--library-path";
    args[2] = libs;
    args[3] = "--preload";
    args[4] = adapter;
    args[5] = "--argv0";
    args[6] = wrapper;
    args[7] = server;
    for (unsigned i = 1; i <= count; i++) args[7+i] = argv[i]; /* includes null */
    register char *x0 __asm__("x0") = loader;
    register char **x1 __asm__("x1") = args;
    register char **x2 __asm__("x2") = env;
    register long number __asm__("x8") = 221; /* execve */
    __asm__ volatile ("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(number) : "memory");
    return 127;
}
