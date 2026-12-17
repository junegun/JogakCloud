package dev.jogak.cloud;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigInteger;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.X509Certificate;
import java.security.spec.ECGenParameterSpec;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

import javax.net.ssl.KeyManagerFactory;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.security.auth.x500.X500Principal;

/** One explicit sharing session, bound to the Wi-Fi connection selected at opt-in. */
final class Lan implements Closeable {
    static final int HTTPS = 18443;
    private static final String KEY = "JogakCloud.WiFi.P256";
    private static final Set<String> NAMES = new HashSet<>(
        Arrays.asList("nginx", "redis", "postgres", "mysql"));
    private final Context app;
    private final ConnectivityManager manager;
    private final Panel panel;
    private final Map<String, Engine> engines;
    private volatile Session current;
    private volatile String lastError = "";
    private long generation;

    Lan(Context app, Panel panel, Map<String, Engine> engines) {
        this.app = app.getApplicationContext();
        this.manager = app.getSystemService(ConnectivityManager.class);
        this.panel = panel;
        this.engines = engines;
    }

    boolean enabled() { return current != null; }
    boolean dashboard() { Session s = current; return s != null && s.tls != null; }
    Set<String> services() { Session s = current; return s == null ? Collections.emptySet() : s.names; }
    String host() { Session s = current; return s == null ? "" : s.site.ip.getHostAddress(); }
    String error() { return lastError; }
    String url() {
        Session s = current;
        return s == null || s.tls == null ? "" : "https://" + s.authority + s.prefix;
    }
    String fingerprint() {
        Session s = current;
        return s == null || s.tls == null ? "" : s.tls.fingerprint;
    }

    synchronized boolean manage(String action, TrustedBrowsers saved) {
        Session s = current;
        if (s == null || s.tls == null) return false;
        if ("revoke".equals(action)) {
            boolean cleared = s.access.revoke(saved);
            s.prefix = "/" + Engine.token() + "/";
            return cleared;
        }
        if (!"view".equals(action) && !"control".equals(action)) return false;
        s.access.issue("control".equals(action));
        return !s.access.code().isEmpty();
    }

    synchronized void describe(org.json.JSONObject config, int preferredPort) throws org.json.JSONException {
        Session s = current;
        boolean active = s != null && s.tls != null;
        config.put("url", url()).put("fingerprint", fingerprint()).put("wifiError", lastError)
            .put("dashboardUrl", active ? "https://" + s.authority + "/" : "")
            .put("dashboardPort", active ? s.port : preferredPort)
            .put("allowedNetwork", active ? s.extra.cidr : "")
            .put("accessCode", active ? s.access.code() : "")
            .put("codeSeconds", active ? s.access.remaining() : 0)
            .put("codeControl", active && s.access.control())
            .put("sessionCount", active ? s.access.count() : 0);
    }

    /** Pin an active listener too when the owner opts in after enabling sharing. */
    synchronized boolean pin(String required, TrustedBrowsers browsers) {
        Session s = current;
        if (s == null || required.isEmpty() || !required.equals(WifiTrust.current(app))) return false;
        if (!s.required.isEmpty() && !required.equals(s.required)) return false;
        s.required = required;
        if (s.tls != null) s.access.setTrusted(browsers);
        return true;
    }

    synchronized void unpin() {
        if (current != null) {
            current.access.setTrusted(null);
            current.required = "";
        }
    }

    synchronized boolean pinned() { return current != null && !current.required.isEmpty(); }

    void resume(int port, String required) throws IOException {
        if (required.isEmpty() || !availablePort(port)) throw new IOException();
        Session s = current;
        configure(true, s == null ? Collections.emptySet() : s.names, null, 0, port,
            DashboardNetwork.LOCAL, s == null ? null : s.site, required);
    }

    boolean availablePort(int port) {
        if (port < 1024 || port > 65535 || port == KeyAccess.PORT || port == 17861) return false;
        for (Engine engine : engines.values()) if (port == engine.port) return false;
        return true;
    }

    /** Keep all inherited permissions bound to the site where the owner granted them. */
    void change(String[] path, int port, DashboardNetwork extra) throws IOException {
        Session old = current;
        Set<String> names = old == null ? new HashSet<>() : new HashSet<>(old.names);
        boolean dashboard = old != null && old.tls != null;
        if ("wifi".equals(path[0])) {
            dashboard = "on".equals(path[1]);
            if ("disable".equals(path[1])) names.clear();
        } else {
            if ("on".equals(path[2])) names.add(path[1]);
            else names.remove(path[1]);
            if (dashboard) {
                port = old.port;
                extra = old.extra;
            }
        }
        if (dashboard && !availablePort(port)) throw new IllegalArgumentException();
        configure(dashboard, names, null, 0, port, dashboard ? extra : DashboardNetwork.LOCAL,
            old == null ? null : old.site, old == null ? "" : old.required);
    }

    // An independent session on a second Lan instance. This listener has no
    // web token and sends bytes only to the exact live SSH child we launched.
    void ssh(Process child,int upstream,String required) throws IOException {
        if(child==null||!child.isAlive()||upstream<1024||upstream>65535)throw new IOException();
        configure(false,Collections.emptySet(),child,upstream,HTTPS,DashboardNetwork.LOCAL,null,required);
    }

    private void configure(boolean dashboard,Set<String> services,Process ssh,int upstream,int port,DashboardNetwork extra,Site previous,String required) throws IOException {
        Set<String> selected = Collections.unmodifiableSet(new HashSet<>(services));
        if (!NAMES.containsAll(selected) || !engines.keySet().containsAll(selected))
            throw new IllegalArgumentException("Unknown service");
        final long ticket;
        synchronized (this) {
            close();
            ticket = generation;
        }
        if (!dashboard && selected.isEmpty() && ssh==null) return;
        String reason = "wifi_unavailable";
        try {
            Site site = activeSite();
            reason = "wifi_changed";
            if (previous != null && !previous.matches(site)) throw new IOException(reason);
            if (!required.isEmpty() && !required.equals(WifiTrust.current(app))) throw new IOException(reason);
            reason = "tls_failed";
            Tls tls = dashboard ? new Tls() : null;
            synchronized (this) {
                if (ticket != generation) throw new IOException("cancelled");
                reason = "wifi_changed";
                if (!site.matches(activeSite())) throw new IOException(reason);
                Session s = new Session(site, selected, tls, port, extra);
                s.required = required;
                try {
                    manager.registerDefaultNetworkCallback(s);
                    s.registered = true;
                    if (!s.validSite()) throw new IOException(reason);
                    reason = "port_unavailable";
                    if (dashboard) s.listeners.put("panel", new Listener(s, port, null, null));
                    if (ssh!=null) {
                        s.ssh=ssh;
                        s.upstream=upstream;
                        s.listeners.put("key",new Listener(s,KeyAccess.PORT,null,ssh));
                    }
                    s.syncServices();
                    current = s;
                    for (Listener listener : s.listeners.values()) listener.start();
                    s.timer.scheduleWithFixedDelay(() -> refresh(s), 1, 1, TimeUnit.SECONDS);
                } catch (Exception failure) {
                    current = null;
                    s.stop();
                    throw failure;
                }
            }
        } catch (Exception problem) {
            synchronized (this) {
                if (ticket != generation) throw new IOException("cancelled");
                lastError = reason;
            }
            throw new IOException(reason, problem);
        }
    }

    @Override public synchronized void close() {
        generation++;
        Session s = current;
        current = null;
        if (s != null) s.stop();
        lastError = "";
    }

    private synchronized void disable(Session s, String reason) {
        if (current == s) {
            close();
            lastError = reason;
        }
    }

    void refresh() { refresh(current); }
    private synchronized void refresh(Session s) {
        if (s == null || s != current) return;
        try {
            if (!s.validSite()) throw new IOException();
        } catch (Exception lost) {
            disable(s, "wifi_changed");
            return;
        }
        try {
            if(s.ssh!=null&&!s.ssh.isAlive())throw new IOException();
            s.syncServices();
        } catch (Exception busy) {
            disable(s, "port_unavailable");
        }
    }

    private static boolean wifi(NetworkCapabilities caps) {
        return caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
            && !caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)
            && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN);
    }

    private Site activeSite() throws IOException {
        Network n = manager.getActiveNetwork();
        if (n == null || !wifi(manager.getNetworkCapabilities(n))) throw new IOException();
        LinkProperties properties = manager.getLinkProperties(n);
        if (properties != null && properties.getInterfaceName() != null) {
            for (LinkAddress address : properties.getLinkAddresses()) {
                InetAddress ip = address.getAddress();
                int bits = address.getPrefixLength();
                if (allowed(ip, bits, ip)) return new Site(n, properties.getInterfaceName(), ip, bits);
            }
        }
        throw new IOException("No private IPv4 Wi-Fi address");
    }

    private static int number(InetAddress address) {
        int result = 0;
        for (byte value : address.getAddress()) result = (result << 8) | (value & 255);
        return result;
    }

    /** Reject IPv6, public ranges, network/broadcast addresses and overly broad masks. */
    static boolean allowed(InetAddress ip, int bits, InetAddress peer) {
        if (!(ip instanceof Inet4Address) || !(peer instanceof Inet4Address) || bits > 30) return false;
        int local = number(ip), remote = number(peer);
        int min = (local >>> 24) == 10 ? 8 : (local >>> 20) == 0xac1 ? 12
            : (local >>> 16) == 0xc0a8 ? 16 : 33;
        if (bits < min) return false;
        int mask = -1 << (32 - bits);
        return (local & mask) == (remote & mask) && (remote & ~mask) != 0 && (remote & ~mask) != ~mask;
    }

    private static final class Site {
        final Network network;
        final String iface;
        final InetAddress ip;
        final int bits;
        Site(Network network, String iface, InetAddress ip, int bits) {
            this.network = network;
            this.iface = iface;
            this.ip = ip;
            this.bits = bits;
        }
        boolean matches(Site other) {
            return network.equals(other.network) && iface.equals(other.iface)
                && ip.equals(other.ip) && bits == other.bits;
        }
        boolean matches(LinkProperties props) {
            if (iface.equals(props.getInterfaceName())) {
                for (LinkAddress a : props.getLinkAddresses())
                    if (ip.equals(a.getAddress()) && bits == a.getPrefixLength()) return true;
            }
            return false;
        }
    }

    private static final class Tls {
        final SSLContext context = SSLContext.getInstance("TLS");
        final String fingerprint;
        Tls() throws Exception {
            KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
            keys.load(null);
            if (!keys.containsAlias(KEY)) {
                long now = System.currentTimeMillis();
                KeyPairGenerator generator = KeyPairGenerator.getInstance("EC", "AndroidKeyStore");
                generator.initialize(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_SIGN
                        | KeyProperties.PURPOSE_VERIFY)
                    .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA256)
                    .setCertificateSubject(new X500Principal("CN=JogakCloud"))
                    .setCertificateSerialNumber(new BigInteger(128, new SecureRandom()).setBit(127))
                    .setCertificateNotBefore(new Date(now - TimeUnit.DAYS.toMillis(1)))
                    .setCertificateNotAfter(new Date(now + TimeUnit.DAYS.toMillis(3650)))
                    .build());
                generator.generateKeyPair();
            }
            X509Certificate cert = (X509Certificate) keys.getCertificate(KEY);
            cert.checkValidity();
            cert.verify(cert.getPublicKey());
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(cert.getEncoded());
            StringBuilder text = new StringBuilder();
            for (byte b : hash) {
                if (text.length() != 0) text.append(':');
                text.append(String.format(Locale.ROOT, "%02X", b & 255));
            }
            fingerprint = text.toString();
            KeyManagerFactory factory = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
            factory.init(keys, null);
            context.init(factory.getKeyManagers(), null, null);
        }
    }

    private static ThreadPoolExecutor pool(int limit) {
        return new ThreadPoolExecutor(0, limit, 15, TimeUnit.SECONDS, new SynchronousQueue<>());
    }

    private final class Session extends ConnectivityManager.NetworkCallback {
        final Site site;
        final Set<String> names;
        final Tls tls;
        final String authority;
        final int port;
        final DashboardNetwork extra;
        final LanAccess access = new LanAccess(android.os.SystemClock::elapsedRealtime);
        volatile String required = "";

        boolean validSite() throws IOException {
            String pinned = required;
            return site.matches(activeSite()) && (pinned.isEmpty() || pinned.equals(WifiTrust.current(app)));
        }

        volatile String prefix = "/" + Engine.token() + "/";
        final Map<String, Listener> listeners = new HashMap<>();
        final ScheduledThreadPoolExecutor timer = new ScheduledThreadPoolExecutor(1);
        final ThreadPoolExecutor pages = pool(4), traffic = pool(8), reverse = pool(8);
        Process ssh;
        int upstream;
        boolean registered;

        Session(Site site, Set<String> names, Tls tls, int port, DashboardNetwork extra) {
            this.port = port;
            this.extra = extra;
            this.site = site;
            this.names = names;
            this.tls = tls;
            timer.setRemoveOnCancelPolicy(true);
            authority = site.ip.getHostAddress() + ":" + port;
        }

        @Override public void onAvailable(Network n) {
            if (!site.network.equals(n)) disable(this, "wifi_changed");
        }
        @Override public void onLost(Network n) {
            if (site.network.equals(n)) disable(this, "wifi_changed");
        }
        @Override public void onLosing(Network n, int millis) { onLost(n); }
        @Override public void onBlockedStatusChanged(Network n, boolean blocked) {
            if (blocked) onLost(n);
        }
        @Override public void onCapabilitiesChanged(Network n, NetworkCapabilities caps) {
            if (site.network.equals(n) && !wifi(caps)) disable(this, "wifi_changed");
        }
        @Override public void onLinkPropertiesChanged(Network n, LinkProperties props) {
            if (site.network.equals(n) && !site.matches(props)) disable(this, "wifi_changed");
        }

        void syncServices() throws IOException {
            for (String name : names) {
                Engine engine = engines.get(name);
                Listener old = listeners.get(name);
                Process child = engine.child;
                boolean running = "running".equals(engine.state) && child != null && child.isAlive();
                if (old != null && (!running || child != old.owner || engine.port != old.port)) {
                    old.stop();
                    listeners.remove(name);
                }
                if (running && !listeners.containsKey(name)) {
                    Listener next = new Listener(this, engine.port, engine, child);
                    listeners.put(name, next);
                    if (current == this) next.start();
                }
            }
        }

        void stop() {
            access.close();
            if (registered) {
                try { manager.unregisterNetworkCallback(this); } catch (RuntimeException ignored) {}
            }
            for (Listener listener : listeners.values()) listener.stop();
            if(ssh!=null) {
                release(ssh.getOutputStream());
                if(ssh.isAlive())ssh.destroy();
            }
            timer.shutdownNow();
            pages.shutdownNow();
            traffic.shutdownNow();
            reverse.shutdownNow();
        }
    }

    private static void release(Closeable stream) {
        try { stream.close(); } catch (IOException ignored) {}
    }

    private final class Listener {
        final Session session;
        final int port;
        final Engine engine;
        final Process owner;
        final ServerSocket socket = new ServerSocket();
        final Set<Socket> active = ConcurrentHashMap.newKeySet();

        Listener(Session session, int port, Engine engine, Process owner) throws IOException {
            this.session = session;
            this.port = port;
            this.engine = engine;
            this.owner = owner;
            try {
                if (port < 1024 || port > 65535) throw new IOException("Invalid service port");
                socket.setReuseAddress(true);
                socket.bind(new InetSocketAddress(session.site.ip, port), 12);
            } catch (IOException | RuntimeException error) {
                release(socket);
                throw error;
            }
        }

        boolean valid() {
            if(current!=session||socket.isClosed())return false;
            if(engine==null)return owner==null||owner.isAlive();
            return "running".equals(engine.state)&&engine.child==owner&&owner.isAlive();
        }

        void start() {
            new Thread(() -> {
                while (!socket.isClosed()) {
                    try {
                        Socket peer = socket.accept();
                        boolean local = allowed(session.site.ip, session.site.bits, peer.getInetAddress());
                        if (!valid() || !(local || (owner == null && session.extra.accepts(peer.getInetAddress())))) {
                            release(peer);
                            continue;
                        }
                        active.add(peer);
                        try {
                            (owner == null ? session.pages : session.traffic).execute(() -> serve(peer));
                        } catch (RejectedExecutionException busy) {
                            active.remove(peer);
                            release(peer);
                        }
                    } catch (IOException error) {
                        if (!socket.isClosed()) disable(session, "listener_failed");
                        return;
                    }
                }
            }, "jogak-wifi-" + port).start();
        }

        void serve(Socket peer) {
            try {
                if (!valid() || !session.validSite()) return;
                if (owner == null) {
                    peer.setSoTimeout(6000);
                    // The panel sends one reply and closes. Limit total time even
                    // if a client repeatedly sends partial headers.
                    Future<?> expiry = session.timer.schedule(() -> release(peer), 15, TimeUnit.SECONDS);
                    try (SSLSocket tls = (SSLSocket) session.tls.context.getSocketFactory().createSocket(
                            peer, peer.getInetAddress().getHostAddress(), peer.getPort(), true)) {
                        tls.setUseClientMode(false);
                        tls.setEnabledProtocols(new String[]{"TLSv1.3", "TLSv1.2"});
                        tls.startHandshake();
                        // A routed network may use one-time codes, never the private control link.
                        boolean local = allowed(session.site.ip, session.site.bits, peer.getInetAddress());
                        if (valid() && session.validSite()) panel.handleLan(tls, session.authority, () -> local ? session.prefix : null, session.access);
                    } finally {
                        expiry.cancel(false);
                    }
                } else {
                    proxy(peer);
                }
            } catch (IOException | RuntimeException disconnected) {
                // No URL, peer data, SQL, credentials or exception text is logged.
            } finally {
                active.remove(peer);
                release(peer);
            }
        }

        void proxy(Socket peer) throws IOException {
            Socket local = new Socket();
            active.add(local);
            try {
                if (!valid()) return;
                local.connect(new InetSocketAddress("127.0.0.1", session.ssh==null?port:session.upstream), 2500);
                if (!valid()) return;
                peer.setSoTimeout(120000);
                local.setSoTimeout(120000);
                Future<?> response = session.reverse.submit(() -> {
                    try { relay(local, peer); } catch (IOException ignored) {}
                    finally { release(peer); release(local); }
                });
                relay(peer, local);
                // A client may finish sending before it receives the final response.
                local.shutdownOutput();
                try {
                    response.get(120, TimeUnit.SECONDS);
                } catch (InterruptedException stopped) {
                    Thread.currentThread().interrupt();
                } catch (java.util.concurrent.ExecutionException | java.util.concurrent.TimeoutException ignored) {}
            } finally {
                active.remove(local);
                release(local);
            }
        }

        void relay(Socket from, Socket to) throws IOException {
            InputStream in = from.getInputStream();
            OutputStream out = to.getOutputStream();
            byte[] buffer = new byte[16384];
            int length;
            while ((length = in.read(buffer)) != -1 && valid()) out.write(buffer, 0, length);
        }

        void stop() {
            release(socket);
            for (Socket peer : active) release(peer);
        }
    }
}
