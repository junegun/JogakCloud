/* Append to jogak.postgres._ADAPTER with the base shmctl renamed to
 * jogak_base_shmctl. This extension is only needed in the installed APK. */
#undef shmctl
extern void *dlsym(void *, const char *);
extern char *strdup(const char *), *strcpy(char *, const char *);
extern size_t strlen(const char *);
extern int strncmp(const char *, const char *, size_t);
extern int open(const char *, int, ...), flock(int, int);
extern long write(int, const void *, size_t);

/* PostgreSQL finds its peers and share directory relative to argv[0].
 * For the two installed executables preserve that logical location instead
 * of resolving symlinks to the APK's flat, read-only native library dir. */
char *realpath(const char *path, char *resolved) {
    const char *home = getenv("HOME");
    if (path && home && home[0] == '/' && !strncmp(path, home, strlen(home))) {
        const char *suffix = path + strlen(home);
        if (!strcmp(suffix, "/bin/initdb") || !strcmp(suffix, "/bin/postgres"))
            return resolved ? strcpy(resolved, path) : strdup(path);
    }
    char *(*original)(const char *, char *) = dlsym((void *)-1, "realpath");
    if (!original) { errno = 38; return 0; }
    return original(path, resolved);
}

/* A persistent cluster cannot rely on just an anonymous shared header.
 * Hold an exclusive kernel lock on its directory for the entire lifetime
 * of the postmaster AND all inherited fork workers. Only release on exit. */
static int cluster_fd = -1;
__attribute__((constructor)) static void lock_cluster(void) {
    if (!getenv("JOGAK_POSTMASTER")) return;
    const char *data = getenv("PGDATA");
    if (data && *data == '/') cluster_fd = open(data, 0);
    if (cluster_fd < 0 || flock(cluster_fd, 2 | 4) < 0) { /* LOCK_EX | LOCK_NB */
        const char msg[] = "PostgreSQL cannot acquire exclusive cluster lock\n";
        write(2, msg, sizeof(msg) - 1);
        _exit(1);
    }
}

int shmctl(int id, int cmd, void *info) {
    if (cluster_fd >= 0 && id == 1 && cmd == 2 && !header) {
        /* IPC_STAT after an unclean stop. This process owns the directory
         * lock, so the previous anonymous segment has no live users. */
        errno = 22; /* EINVAL */
        return -1;
    }
    return jogak_base_shmctl(id, cmd, info);
}

/* Bionic uses accept4. Request close-on-exec for the accepted descriptor. */
extern int accept4(int, void *, unsigned *, int);
int accept(int fd, void *addr, unsigned *len) {
    return accept4(fd, addr, len, 0x80000);
}
