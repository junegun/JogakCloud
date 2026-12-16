package dev.jogak.cloud.setup;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.StandardOpenOption;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;

/** Streams a pinned input into app-private staging. Provision verifies SHA-256 before use. */
final class Downloads {
    private static final Pattern BLOB = Pattern.compile(
        "https://registry-1\\.docker\\.io/v2/library/(nginx|redis|mysql|postgres|ubuntu|debian|alpine)/blobs/sha256:[0-9a-f]{64}");
    private static final Pattern APK = Pattern.compile(
        "https://dl-cdn\\.alpinelinux\\.org/alpine/v3\\.22/(?:community|main)/aarch64/[A-Za-z0-9][A-Za-z0-9+_.~-]*\\.apk");
    private static final Pattern DEB = Pattern.compile(
        "https://packages\\.termux\\.dev/apt/termux-(?:main|glibc)/pool/(?:[A-Za-z0-9][A-Za-z0-9+_.:~-]*/){1,5}[A-Za-z0-9][A-Za-z0-9+_.:~-]*\\.deb");
    private static final Pattern TOKEN = Pattern.compile(
        "\"(?:token|access_token)\"\\s*:\\s*\"([A-Za-z0-9._~+/-]{1,8192}={0,2})\"");
    private static final String AUTH = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/";
    private static final int ATTEMPTS = 3;
    private static final int REDIRECTS = 5;
    private static final long LIMIT = TimeUnit.MINUTES.toNanos(10);
    private final Map<String,Token> tokens = new HashMap<>();

    private static final class Token {
        final String value;
        final long created = System.nanoTime();
        Token(String value) { this.value = value; }
    }

    // Never propagate exception messages from the transport: they can contain signed URLs.
    private static final class Failure extends IOException {
        private static final long serialVersionUID = 1L;
        final boolean retry;
        Failure(String message, boolean retry) { super(message); this.retry = retry; }
    }

    private static void check(long start) throws Failure {
        if (Thread.currentThread().isInterrupted()) throw new Failure("Download cancelled", false);
        if (System.nanoTime() - start > LIMIT) throw new Failure("Download timed out", true);
    }

    private static boolean allowed(URI target, String initial) {
        String host = target.getHost();
        if (!"https".equalsIgnoreCase(target.getScheme()) || host == null || target.getRawUserInfo() != null
            || target.getRawFragment() != null || (target.getPort() != -1 && target.getPort() != 443)) return false;
        if (host.equals(initial)) return true;
        // The signed object URL is issued by Docker Hub, not by the APK manifest.
        return initial.equals("registry-1.docker.io") &&
            (host.equals("production.cloudflare.docker.com") || host.equals("production.cloudfront.docker.com")
             || host.matches("docker-images-prod\\.[a-f0-9]{32}\\.r2\\.cloudflarestorage\\.com"));
    }

    private static HttpsURLConnection request(String url, String token, long start) throws IOException {
        URI target = URI.create(url);
        String initial = target.getHost();
        for (int hop = 0; hop <= REDIRECTS; hop++) {
            check(start);
            if (!allowed(target, initial)) throw new Failure("Unexpected download destination", false);
            HttpsURLConnection connection = (HttpsURLConnection)target.toURL().openConnection();
            boolean keep = false;
            try {
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(30000);
                connection.setUseCaches(false);
                connection.setInstanceFollowRedirects(false);
                connection.setRequestProperty("User-Agent", "JogakCloud-Setup/1");
                connection.setRequestProperty("Accept-Encoding", "identity");
                if (hop == 0 && token != null)
                    connection.setRequestProperty("Authorization", "Bearer " + token);
                int code = connection.getResponseCode();
                if (code == 200) {
                    keep = true;
                    return connection;
                }
                if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                    String location = connection.getHeaderField("Location");
                    if (location == null || location.length() > 16384 || initial.equals("auth.docker.io"))
                        throw new Failure("Invalid download redirect", false);
                    target = target.resolve(location);
                } else {
                    boolean retry = (code == 401 && token != null) || code == 408 || code == 429 || code >= 500;
                    throw new Failure("Download HTTP " + code, retry);
                }
            } finally {
                if (!keep) connection.disconnect();
            }
        }
        throw new Failure("Too many download redirects", false);
    }

    private synchronized String token(String repo, boolean renew, long start) throws IOException {
        Token cached = tokens.get(repo);
        if (!renew && cached != null && System.nanoTime() - cached.created < TimeUnit.SECONDS.toNanos(180))
            return cached.value;
        HttpsURLConnection connection = request(AUTH + repo + ":pull", null, start);
        try (InputStream in = connection.getInputStream()) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            for (int n; (n = in.read(chunk)) != -1;) {
                check(start);
                if (buffer.size() + n > 65536) throw new Failure("Invalid registry response", false);
                buffer.write(chunk, 0, n);
            }
            Matcher found = TOKEN.matcher(new String(buffer.toByteArray(), StandardCharsets.UTF_8));
            if (!found.find()) throw new Failure("Missing registry token", false);
            Token fresh = new Token(found.group(1));
            tokens.put(repo, fresh);
            return fresh.value;
        } finally {
            connection.disconnect();
        }
    }

    private static void update(Provision.Progress progress, long count, long size, String label) throws Failure {
        try { progress.update(count, size, label); }
        catch (IOException cancelled) { throw new Failure("Download cancelled", false); }
    }

    private static void copy(HttpsURLConnection connection, long expected, File temp, String label,
                             long start, Provision.Progress progress) throws IOException {
        long length = connection.getContentLengthLong();
        if (length >= 0 && length != expected) throw new Failure("Unexpected download size", false);
        try (InputStream in = connection.getInputStream();
             OutputStream out = Files.newOutputStream(temp.toPath(), StandardOpenOption.CREATE,
                 StandardOpenOption.TRUNCATE_EXISTING, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS)) {
            byte[] block = new byte[65536];
            long count = 0, reported = 0;
            for (int n; (n = in.read(block)) != -1;) {
                check(start);
                if (n > expected - count) throw new Failure("Download too large", false);
                out.write(block, 0, n);
                count += n;
                if (count < expected && count - reported >= 262144) {
                    update(progress, count, expected, label);
                    reported = count;
                }
            }
            if (count != expected) throw new Failure("Incomplete download", true);
        }
        update(progress, expected, expected, label);
    }

    void fetch(String url, long expected, File temp, Provision.Progress progress) throws IOException {
        if (url == null || url.length() > 1024 || expected <= 0) throw new Failure("Invalid download input", false);
        Matcher blob = BLOB.matcher(url);
        String repo = blob.matches() ? blob.group(1) : null;
        String decoded = url.replace("%2B", "+").replace("%2b", "+").replace("%3A", ":").replace("%3a", ":");
        if (repo == null && !APK.matcher(decoded).matches() && !DEB.matcher(decoded).matches())
            throw new Failure("Unknown download source", false);
        String label = decoded.substring(decoded.lastIndexOf('/') + 1);
        boolean complete = false;
        try {
            for (int attempt = 0; ; attempt++) {
                long start = System.nanoTime();
                check(start);
                update(progress, 0, expected, label);
                Failure error;
                try {
                    String bearer = repo == null ? null : token(repo, attempt > 0, start);
                    // Prefer Termux's official CDN. The origin uses the same checksum pin.
                    String source = attempt == 0
                        ? url.replace("https://packages.termux.dev/", "https://packages-cf.termux.dev/")
                        : url;
                    HttpsURLConnection connection = request(source, bearer, start);
                    try { copy(connection, expected, temp, label, start, progress); }
                    finally { connection.disconnect(); }
                    complete = true;
                    return;
                } catch (Failure e) { error = e; }
                catch (SocketTimeoutException e) { error = new Failure("Download timed out", true); }
                catch (SSLException e) { error = new Failure("Download TLS error", false); }
                catch (IllegalArgumentException e) { error = new Failure("Invalid download redirect", false); }
                catch (IOException e) { error = new Failure("Download failed", true); }
                boolean tryOrigin = attempt == 0 && DEB.matcher(decoded).matches()
                        && !error.getMessage().equals("Download cancelled");
                if ((!error.retry && !tryOrigin) || attempt + 1 >= ATTEMPTS) throw error;
                try { Thread.sleep(1000L << attempt); }
                catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new Failure("Download cancelled", false);
                }
            }
        } finally {
            if (!complete) temp.delete();
        }
    }
}
