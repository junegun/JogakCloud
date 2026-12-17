package dev.jogak.cloud;

import java.io.IOException;
import java.io.InputStream;
import java.net.BindException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.Map;
import org.json.JSONObject;

// Test-only replacement for the wildcard import in Panel. Nothing binds or accepts a connection.
final class ServerSocket {
    void setReuseAddress(boolean reuse) {}
    void bind(InetSocketAddress address) throws BindException {}
    void close() throws IOException {}
    boolean isClosed() { return true; }
    int getLocalPort() { throw new AssertionError(); }
    Socket accept() { throw new AssertionError(); }
}

final class Engine {
    static String token() { return "fixtureNonce"; }
    static String asset(CloudService app, String name) {
        if (!"dashboard.html".equals(name)) throw new AssertionError();
        return "<html>Private dashboard</html>";
    }
}

final class CloudService {
    final Studio studio = new Studio();
    int statuses, actions;
    String lastAction;

    JSONObject status(boolean remote) {
        if (!remote) throw new AssertionError("Expected remote status");
        statuses++;
        return new JSONObject().put("settings", new JSONObject().put("remote", true));
    }

    boolean action(String verb, String name) {
        actions++;
        lastAction = verb + "/" + name;
        return true;
    }

    boolean setting(String[] path, String port, String network) { throw new AssertionError(); }
    boolean manageLan(String action) { throw new AssertionError(); }
}

final class Studio {
    JSONObject handle(String route, Map<String, String> headers, InputStream in) {
        throw new AssertionError();
    }
}

final class PairProvider {
    static boolean consume(String token) { throw new AssertionError(); }
}

final class ArchiveTransport {
    static void receive(CloudService service, Socket socket, String action,
                        Map<String, String> headers, InputStream in) {
        throw new AssertionError();
    }
}
