package com.example.orders;

import static org.junit.jupiter.api.Assertions.assertThrows;

import com.example.platform.scalardb.GlobalTransactionBoundary;
import com.example.platform.scalardb.LocalTransactionBoundary;
import com.example.platform.tx.Deadline;
import com.example.platform.tx.RetryPolicy;
import com.example.platform.tx.ServiceUnavailableException;
import com.example.platform.tx.TransactionBoundary;
import com.example.platform.tx.TransactionTemplate;
import com.scalar.db.service.TransactionFactory;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.time.Clock;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Properties;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

/**
 * What the transaction kit reports when a real ScalarDB Cluster client has no cluster to talk to. No cluster
 * runs here, so the failures are those before a transaction began.
 */
class UnreachableClusterIT {

    private static final String LOOPBACK = "127.0.0.1";
    private static final Clock CLOCK = Clock.systemUTC();

    /** A server that takes connections and hangs up at once, or keeps them and says nothing. */
    private static final class Server implements AutoCloseable {
        private final ServerSocket socket = new ServerSocket(0, 50, InetAddress.getByName(LOOPBACK));
        private final List<Socket> kept = new ArrayList<>();

        Server(boolean hangsUp) throws IOException {
            Thread accepting = new Thread(() -> {
                try {
                    while (true) {
                        Socket connection = socket.accept();
                        if (hangsUp) connection.close(); else kept.add(connection);
                    }
                } catch (IOException closed) {
                    // the test is over
                }
            });
            accepting.setDaemon(true);
            accepting.start();
        }

        int port() { return socket.getLocalPort(); }

        @Override public void close() throws IOException { socket.close(); }
    }

    private static TransactionFactory clientOf(String host, int port) {
        Properties p = new Properties();
        p.setProperty("scalar.db.transaction_manager", "cluster");
        p.setProperty("scalar.db.contact_points", "indirect:" + host);
        p.setProperty("scalar.db.contact_port", String.valueOf(port));
        p.setProperty("scalar.db.cluster.grpc.deadline_duration_millis", "2000");
        return TransactionFactory.create(p);
    }

    private static void assertUnavailable(String host, int port) throws Exception {
        try (var local = clientOf(host, port).getTransactionManager();
                var global = clientOf(host, port).getGlobalTransactionManager()) {
            for (TransactionBoundary boundary
                    : List.of(new LocalTransactionBoundary(local), new GlobalTransactionBoundary(global))) {
                TransactionTemplate template = new TransactionTemplate(boundary, CLOCK);
                assertThrows(ServiceUnavailableException.class, () -> template.write(
                        "op", RetryPolicy.once(), Deadline.after(CLOCK, Duration.ofSeconds(10)), tx -> tx.id()));
            }
        }
    }

    @Test
    @DisplayName("Nothing listens on the port: the service is unavailable")
    void refused() throws Exception {
        int port;
        try (Server closedAgain = new Server(true)) {
            port = closedAgain.port();
        }
        assertUnavailable(LOOPBACK, port);
    }

    @Test
    @DisplayName("The host name is unknown: the service is unavailable")
    void unknownHost() throws Exception {
        assertUnavailable("no-such-host.invalid", 60053);
    }

    @ParameterizedTest(name = "hangs up={0}")
    @ValueSource(booleans = {true, false})
    @DisplayName("The other side hangs up, or never answers: the service is unavailable")
    void noAnswer(boolean hangsUp) throws Exception {
        try (Server server = new Server(hangsUp)) {
            assertUnavailable(LOOPBACK, server.port());
        }
    }
}
