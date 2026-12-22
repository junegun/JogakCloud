package dev.jogak.cloud;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

/** Exercise the real LAN handler with HTTP bytes in memory, after the TLS boundary. */
public final class PanelLanTest {
    private static final String HOST = "192.0.2.1:18443";
    private static final String LEGACY = "/private-link/";
    private static final String API = "X-JogakCloud: 1\r\n";
    private static final String ORIGIN = "Origin: https://" + HOST + "\r\n";
    private static final String POST = ORIGIN + API;
    private final AtomicLong clock = new AtomicLong();
    private final LanAccess access = new LanAccess(clock::get);
    private final CloudService service = new CloudService();
    private final Panel panel;
    private String tokenPath = LEGACY;

    private PanelLanTest() throws Exception {
        // Fail before constructing Panel if its listener stops using our no-op test double.
        check(Panel.class.getDeclaredField("server").getType() == ServerSocket.class);
        panel = new Panel(service);
    }

    private static final class Client extends Socket {
        final ByteArrayOutputStream output = new ByteArrayOutputStream();
        final InputStream input;
        final InetAddress address;

        Client(String request, int peer) throws Exception {
            input = new ByteArrayInputStream(request.getBytes(StandardCharsets.US_ASCII));
            address = InetAddress.getByAddress(new byte[]{(byte) 192, 0, 2, (byte) peer});
        }

        @Override public InetAddress getInetAddress() { return address; }
        @Override public InputStream getInputStream() { return input; }
        @Override public OutputStream getOutputStream() { return output; }
        @Override public void setSoTimeout(int timeout) {}
    }

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private String send(int expected, String request, String headers) throws Exception {
        return send(expected, request, headers, HOST, 2);
    }

    private String send(int expected, String request, String headers, String host, int peer) throws Exception {
        Client client = new Client(request + " HTTP/1.1\r\nHost: " + host + "\r\n" + headers + "\r\n", peer);
        panel.handleLan(client, HOST, () -> tokenPath, access);
        String response = client.output.toString("UTF-8");
        // Never include the request or response in test failures.
        if (!response.startsWith("HTTP/1.1 " + expected + " "))
            throw new AssertionError("Expected HTTP " + expected);
        check(response.contains("\r\nCache-Control: no-store\r\n"));
        int split = response.indexOf("\r\n\r\n");
        check(split > 0);
        int bytes = response.substring(split + 4).getBytes(StandardCharsets.UTF_8).length;
        check(response.contains("\r\nContent-Length: " + bytes + "\r\n"));
        return response;
    }

    private static String cookie(String response) {
        for (String line : response.split("\r\n")) {
            if (!line.startsWith("Set-Cookie: ")) continue;
            List<String> parts = Arrays.asList(line.substring(12).split("; *"));
            check(parts.containsAll(Arrays.asList("Secure", "HttpOnly", "SameSite=Strict", "Path=/")));
            check(!line.contains("Domain="));
            return parts.get(0);
        }
        throw new AssertionError("Missing session cookie");
    }

    private void anonymous() throws Exception {
        String page = send(200, "GET /", "");
        check(page.endsWith(LanLogin.template().replace("@SCRIPT_NONCE@", Engine.token())));
        check(page.contains("script-src 'nonce-" + Engine.token() + "'"));
        check(!page.contains(LEGACY) && !page.contains("Set-Cookie:"));
        send(403, "GET /", "", "wrong.invalid", 2);
        send(403, "GET /status", "");
        send(401, "GET /status", API);
        send(401, "POST /start/nginx", POST);
        access.issue(false);
        String valid = "X-Jogak-Code: " + access.code() + "\r\n";
        send(403, "POST /login", API + valid);
        send(403, "POST /login", ORIGIN + valid);
        send(403, "POST /login", "Origin: https://wrong.invalid\r\n" + API + valid);
        send(403, "POST /login", POST + valid, "wrong.invalid", 2);
        send(400, "POST /login", POST + valid + "Content-Length: 1\r\n");
        send(400, "POST /login", POST + valid + "Transfer-Encoding: chunked\r\n");
        String wrong = send(403, "POST /login", POST + "X-Jogak-Code: invalid\r\n");
        check(!wrong.contains("Set-Cookie:") && access.count() == 0);
        check(!access.code().isEmpty() && service.actions == 0 && service.statuses == 0);
    }

    private String login(boolean control, String previous) throws Exception {
        access.issue(control);
        String attempt = POST + "X-Jogak-Code: " + access.code() + "\r\n";
        String response = send(200, "POST /login", attempt + previous);
        String issued = cookie(response);
        check(issued.matches("__Host-JogakSession=[0-9a-f]{64}") && response.contains("Max-Age=28800"));
        send(403, "POST /login", attempt);
        check(access.count() == 1);
        String headers = "Cookie: extra=test; " + issued + "\r\n";
        check(send(200, "GET /", headers).endsWith("Private dashboard</html>"));
        String status = send(200, "GET /status", API + headers);
        check(status.contains("\"session\":true") && status.contains("\"readOnly\":" + !control));
        send(401, "GET /status", API + headers, HOST, 3);
        send(401, "GET /status", API + "Cookie: " + issued + "; " + issued + "\r\n");
        send(403, "GET /status", headers);
        return headers;
    }

    private void permissions() throws Exception {
        String view = login(false, "");
        send(403, "POST /start/nginx", POST + view);
        send(403, "POST /stop/mysql", POST + view);
        check(service.actions == 0);
        String controller = login(true, view);
        send(401, "GET /status", API + view);
        send(403, "POST /start/nginx", API + controller);
        send(403, "POST /start/nginx", "Origin: http://" + HOST + "\r\n" + API + controller);
        send(202, "POST /start/nginx", POST + controller);
        check(service.actions == 1 && "start/nginx".equals(service.lastAction));
        send(202, "POST /stop/mysql", POST + controller);
        check(service.actions == 2 && "stop/mysql".equals(service.lastAction));
        for (String route : new String[]{"studio/exec", "archive/save", "boot/on", "wifi/on",
                                          "wifi/invite/control", "wifi/revoke", "share/redis/on",
                                          "recovery/network/on", "recovery/ssh/on", "recovery/updates/off",
                                          "recovery/watchdog/on", "recovery/browsers/off", "power/mode/on", "power/wake/off", "power/trial/on"}) {
            send(404, "POST /" + route, POST + controller);
            send(404, "POST " + LEGACY + route, POST);
        }
        String logout = send(200, "POST /logout", POST + controller);
        check(cookie(logout).equals("__Host-JogakSession=") && logout.contains("Max-Age=0"));
        send(401, "GET /status", API + controller);
        check(access.count() == 0);
        String revoked = login(true, "");
        access.revoke();
        send(401, "POST /start/nginx", POST + revoked);
        String expired = login(false, "");
        clock.set(8 * 60 * 60_000L);
        send(401, "GET /status", API + expired);
        check(send(200, "GET /", expired).endsWith(LanLogin.template().replace("@SCRIPT_NONCE@", Engine.token())));
        check(service.actions == 2);
    }

    private void rememberedBrowser() throws Exception {
        String headers = POST + "X-Jogak-Remember: 1\r\n";
        access.issue(false);
        String attempt = headers + "X-Jogak-Code: " + access.code() + "\r\n";
        check(!send(200, "GET /", "").contains("id='remember'"));
        send(403, "POST /login", attempt);
        check(!access.code().isEmpty());

        TrustedBrowsers trust = new TrustedBrowsers(new TrustedBrowsers.Store() {
            String text = "";
            public String read() { return text; }
            public boolean write(String value) { text = value; return true; }
        }, "network", clock::get);
        access.setTrusted(trust);
        check(send(200, "GET /", "").contains("id='remember' type='checkbox' autocomplete='off'>"));
        tokenPath = null;
        check(!send(200, "GET /", "").contains("id='remember'"));
        send(403, "POST /login", attempt);
        tokenPath = LEGACY;
        String granted = send(200, "POST /login", attempt);
        check(granted.contains("Max-Age=2592000") && access.count() == 1);
        send(403, "POST /login", attempt);
        String view = "Cookie: " + cookie(granted) + "\r\n";
        check(send(200, "GET /status", API + view, HOST, 3).contains("\"readOnly\":true"));
        send(403, "POST /start/nginx", POST + view);
        tokenPath = null;
        send(401, "GET /status", API + view);
        tokenPath = LEGACY;
        clock.addAndGet(9 * 60 * 60_000L);
        send(200, "GET /status", API + view);
        send(200, "POST /logout", POST + view);
        send(401, "GET /status", API + view);
        check(trust.count() == 0);
        access.issue(true);
        String second = send(200, "POST /login", headers + "X-Jogak-Code: " + access.code() + "\r\n");
        String control = "Cookie: " + cookie(second) + "\r\n";
        check(send(200, "GET /status", API + control).contains("\"readOnly\":false"));
        send(404, "POST /recovery/watchdog/on", POST + control);
        send(404, "POST /recovery/browsers/off", POST + control);
        send(404, "POST /power/trial/on", POST + control);
        send(404, "POST /power/mode/off", POST + control);
        send(404, "POST /power/wake/on", POST + control);
        check(access.revoke());
        send(401, "GET /status", API + control);
        access.setTrusted(null);
    }

    private void privateLink() throws Exception {
        check(send(200, "GET " + LEGACY, "").endsWith("Private dashboard</html>"));
        String status = send(200, "GET " + LEGACY + "status", API);
        check(status.contains("\"remote\":true") && !status.contains("\"session\""));
        send(202, "POST " + LEGACY + "start/redis", POST);
        check("start/redis".equals(service.lastAction));
        send(401, "GET /different-link/status", API);
    }

    private void routedSubnet() throws Exception {
        // Lan passes no private link when the peer is on another allowed subnet.
        tokenPath = null;
        send(401, "GET " + LEGACY + "status", API);
        send(401, "POST " + LEGACY + "start/redis", POST);
        check(send(200, "GET /", "").endsWith(LanLogin.template().replace("@SCRIPT_NONCE@", Engine.token())));
        String view = login(false, "");
        send(403, "POST /start/nginx", POST + view);
        send(404, "POST " + LEGACY + "start/redis", POST + view);
    }

    public static void main(String[] args) throws Exception {
        PanelLanTest test = new PanelLanTest();
        try {
            test.anonymous();
            test.permissions();
            test.privateLink();
            test.rememberedBrowser();
            test.routedSubnet();
            System.out.println("LAN dashboard HTTP handler checks passed");
        } finally {
            test.panel.close();
        }
    }
}
