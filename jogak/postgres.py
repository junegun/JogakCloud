"""Disposable PostgreSQL 16 service for Android's ADB shell."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .elf import Plan, inside, plan as elf_plan

# Official postgres:16-alpine, PostgreSQL 16.16, linux/arm64.
IMAGE = "postgres@sha256:0c39272ad29a6727398a3544a91ccdcc54752fd9224c56c9554638a8c02b8fac"

# Build on the host without platform headers. Only the musl loader running this
# specific profile sees this adapter. It never changes Android linker settings.
# Each launch has a new private data directory, one postmaster and forked
# children. This deliberately cannot attach to another cluster or recover one.
_ADAPTER = r"""
typedef unsigned long size_t;
typedef struct stream FILE;
extern int *__errno_location(void);
extern unsigned getuid(void), getgid(void);
extern char *getenv(const char *);
extern int pipe(int *), fork(void), close(int), dup2(int, int);
extern int execl(const char *, const char *, ...), waitpid(int, int *, int);
extern void _exit(int);
extern FILE *fdopen(int, const char *);
extern int fclose(FILE *);
extern int strcmp(const char *, const char *);
extern void *mmap(void *, size_t, int, int, int, long);
extern int munmap(void *, size_t);
#define errno (*__errno_location())

/* Android has no /etc/passwd entry for the shell UID. Preserve the real IDs. */
struct passwd {
    char *name, *passwd;
    unsigned uid, gid;
    char *gecos, *dir, *shell;
};
struct passwd *getpwuid(unsigned uid) {
    static struct passwd p;
    if (uid != getuid()) return 0;
    p = (struct passwd) {"postgres", "x", uid, getgid(), "", getenv("HOME"), "/system/bin/sh"};
    return &p;
}
int getpwuid_r(unsigned uid, struct passwd *p, char *buf, size_t len, struct passwd **result) {
    struct passwd *q = getpwuid(uid);
    if (q) *p = *q;
    *result = q ? p : 0;
    return 0;
}

/* With shared_memory_type=mmap, PG still allocates a small SysV header.
 * Only fork inheritance is needed in a fresh, never-reused PGDATA. */
static void *header;
static size_t length;
int shmget(int key, size_t size, int flags) {
    if ((flags & 03000) != 03000 || !size || size > 65536 || header) {
        errno = 38; /* ENOSYS for other SysV use */
        return -1;
    }
    void *p = mmap(0, size, 3, 0x21, -1, 0); /* RW, MAP_SHARED | MAP_ANONYMOUS */
    if (p == (void *)-1) return -1;
    header = p;
    length = size;
    return 1;
}
void *shmat(int id, const void *addr, int flags) {
    if (id == 1 && header && !addr && !flags) return header;
    errno = 22;
    return (void *)-1;
}
int shmdt(const void *addr) {
    if (addr != header || !header) { errno = 22; return -1; }
    int rc = munmap(header, length);
    header = 0;
    return rc;
}
int shmctl(int id, int cmd, void *info) {
    if (id == 1 && cmd == 0) return 0; /* IPC_RMID, last unmap releases the header */
    errno = 38;
    return -1;
}

/* initdb uses a single synchronous pipe at a time. Its musl popen and
 * system expect /bin/sh, while an Android shell lives in /system/bin. */
static int child;
static int finish(int pid) {
    int status, r;
    do r = waitpid(pid, &status, 0); while (r < 0 && errno == 4);
    return r == pid ? status : -1;
}
static void run(const char *cmd) {
    if (!strcmp(cmd, "locale -a")) cmd = "echo C";
    execl("/system/bin/sh", "sh", "-c", cmd, (char *)0);
    _exit(127);
}
int system(const char *cmd) {
    if (!getenv("JOGAK_INIT") || !cmd) { errno = 38; return -1; }
    int pid = fork();
    if (pid == 0) run(cmd);
    return pid < 0 ? -1 : finish(pid);
}
FILE *popen(const char *cmd, const char *mode) {
    if (!getenv("JOGAK_INIT") || child) { errno = 38; return 0; }
    int fd[2], write = mode[0] == 'w';
    if (pipe(fd) < 0) return 0;
    int pid = fork();
    if (pid == 0) {
        close(fd[write]);
        if (dup2(fd[!write], !write) < 0) _exit(127);
        close(fd[!write]);
        run(cmd);
    }
    close(fd[!write]);
    FILE *stream = pid > 0 ? fdopen(fd[write], mode) : 0;
    if (stream) child = pid;
    else { close(fd[write]); if (pid > 0) finish(pid); }
    return stream;
}
int pclose(FILE *stream) {
    int pid = child;
    if (!pid) { errno = 22; return -1; }
    child = 0;
    fclose(stream);
    return finish(pid);
}
"""


def _build_adapter(parent: Path) -> Path:
    compiler = shutil.which("clang")
    linker = shutil.which("ld.lld")
    if not linker:
        candidates = sorted((Path.home() / ".rustup/toolchains").glob(
            "stable-*/lib/rustlib/*/bin/gcc-ld/ld.lld"))
        linker = next((str(p) for p in candidates if os.access(p, os.X_OK)), None)
    if not compiler or not linker:
        raise RuntimeError("PostgreSQL requires clang and ld.lld (also included in stable Rust)")
    # parent is JogakCloud's private, per-invocation temporary directory.
    work = Path(tempfile.mkdtemp(prefix="pg-", dir=parent))
    obj, library = work / "android.o", work / "android.so"
    build = subprocess.run([compiler, "--target=aarch64-linux-musl", "-fPIC", "-ffreestanding",
                            "-Os", "-c", "-x", "c", "-", "-o", str(obj)],
                           input=_ADAPTER, text=True, capture_output=True, timeout=20)
    if build.returncode:
        raise RuntimeError("PostgreSQL adapter compilation failed: " + build.stderr[:300])
    link = subprocess.run([linker, "-shared", "-z", "noexecstack", str(obj), "-o", str(library)],
                          text=True, capture_output=True, timeout=20)
    if link.returncode:
        raise RuntimeError("PostgreSQL adapter link failed: " + link.stderr[:300])
    return library


def plan(root: Path) -> Plan:
    bundle = elf_plan(root, ["/usr/local/bin/initdb", "/usr/local/bin/postgres"])
    for name in ("postgres.bki", "postgresql.conf.sample", "pg_hba.conf.sample",
                 "pg_ident.conf.sample", "system_constraints.sql", "system_functions.sql",
                 "system_views.sql", "information_schema.sql", "snowball_create.sql",
                 "sql_features.txt", "timezonesets/Default", "extension/plpgsql.control",
                 "extension/plpgsql--1.0.sql"):
        entry = "share/postgresql/" + name
        bundle.files[entry] = inside(root, "/usr/local/" + entry)
    for p in (root / "usr/local/share/postgresql/tsearch_data").glob("*.stop"):
        entry = "share/postgresql/tsearch_data/" + p.name
        bundle.files[entry] = inside(root, "/usr/local/" + entry)
    for name in ("dict_snowball.so", "plpgsql.so"):
        entry = "lib/postgresql/" + name
        bundle.files[entry] = inside(root, "/usr/local/" + entry)
    bundle.files["share/icudt78l.dat"] = inside(root, "/usr/share/icu/78.3/icudt78l.dat")
    bundle.files["lib/android.so"] = _build_adapter(root.parent)
    return bundle


def script(plan: Plan) -> str:
    """Run initdb then one foreground postmaster. Receive secret and ticks on stdin."""
    if not {"postgres", "initdb"} <= plan.commands.keys():
        raise ValueError("Missing PostgreSQL executables")
    return r"""
set -eu
umask 077
export HOME="$PWD" PGDATA="$PWD/data" ICU_DATA="$PWD/share" TZ=GMT
IFS= read -r -t 10 secret
test "${#secret}" -eq 64
pid=
cleanup() {
    trap - EXIT HUP INT TERM
    rm -f password
    if [ -n "$pid" ]; then
        kill -INT "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
printf '%s\n' "$secret" >password
unset secret
mv bin/postgres bin/postgres.real
cat >bin/postgres <<'RUN'
#!/system/bin/sh
exec "$HOME/lib/ld-musl-aarch64.so.1" --library-path "$HOME/lib" --preload "$HOME/lib/android.so" \
    --argv0 "$HOME/bin/postgres" "$HOME/bin/postgres.real" "$@"
RUN
chmod 700 bin/postgres
JOGAK_INIT=1 "$HOME/lib/ld-musl-aarch64.so.1" --library-path "$HOME/lib" --preload "$HOME/lib/android.so" \
    "$HOME/bin/initdb" -D "$PGDATA" -L "$HOME/share/postgresql" --no-locale -E UTF8 --no-sync \
    --auth=scram-sha-256 -U postgres --pwfile="$PWD/password" -c shared_memory_type=mmap \
    -c dynamic_shared_memory_type=mmap -c max_connections=8 -c shared_buffers=8MB \
    -c jit=off -c max_parallel_workers=0 -c timezone=GMT -c log_timezone=GMT \
    </dev/null >init.log 2>&1 || {
        tail -n 8 init.log | grep -vE '[[:xdigit:]]{64}' >&2
        exit 1
    }
rm -f password
"$HOME/bin/postgres" -D "$PGDATA" -h 127.0.0.1 -p "$1" -k "" -c autovacuum=off \
    </dev/null >server.log 2>&1 &
pid=$!
attempt=0
while [ "$attempt" -lt 100 ]; do
    kill -0 "$pid" 2>/dev/null || break
    if grep -q 'database system is ready to accept connections' server.log; then
        echo "READY $pid"
        while IFS= read -r -t 15 pulse; do
            test "$pulse" = tick || exit 0
            kill -0 "$pid" 2>/dev/null || exit 1
        done
        exit 0
    fi
    attempt=$((attempt+1))
    sleep 0.1
done
tail -n 8 server.log | grep -vE '[[:xdigit:]]{64}' >&2
exit 1
"""


def _command(port: int, password: str, args: list[str]) -> tuple[list[str], dict[str, str]]:
    """Use local psql with an explicit loopback destination and no user rc file."""
    if len(args) > 1 or args and args[0].lstrip().startswith(("-", "\\")):
        raise ValueError('Pass a single SQL string, for example "SELECT 1"')
    binary = shutil.which("psql")
    if not binary:
        homes = (Path("/opt/homebrew/opt"), Path("/usr/local/opt"))
        choices = (p for home in homes for package in ("libpq", "postgresql@*")
                   for p in sorted(home.glob(package + "/bin/psql"), reverse=True))
        binary = next((str(p) for p in choices if os.access(p, os.X_OK)), None)
    if not binary:
        raise RuntimeError("Install psql (e.g. brew install libpq) to connect to JogakCloud PostgreSQL")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "PSQL"))}
    env.update(PGPASSWORD=password, PGCONNECT_TIMEOUT="5", PGSSLMODE="disable", PGGSSENCMODE="disable")
    command = [binary, "-X", "-w", "-h", "127.0.0.1", "-p", str(port), "-U", "postgres",
               "-d", "postgres", "-v", "ON_ERROR_STOP=1"]
    if args:
        command.extend(["-At", "-c", args[0]])
    return command, env


def client(port: int, password: str, args: list[str]) -> int:
    command, env = _command(port, password, args)
    return subprocess.run(command, env=env).returncode


def probe(port: int, password: str) -> None:
    command, env = _command(port, password, ["SELECT 1"])
    result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=8)
    if result.returncode or result.stdout.strip() != b"1":
        raise RuntimeError("PostgreSQL did not confirm an authenticated SELECT 1")
