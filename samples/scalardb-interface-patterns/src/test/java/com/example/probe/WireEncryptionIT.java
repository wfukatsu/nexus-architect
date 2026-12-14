package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.service.TransactionFactory;
import java.io.InputStream;
import java.math.BigInteger;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.List;
import java.util.Properties;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * I1-I10. Wire encryption (TLS) on every hop of the separated-cluster pattern: what a client must
 * set, what a node, the Transaction Coordinator and the PostgreSQL frontend refuse, that none of
 * them asks for a client certificate, and when a replaced server certificate takes effect. The
 * servers' certificate names the Compose services and scalardb.test, not localhost, which is what
 * the probes dial. Runs on the separated-tls pattern only; there every other probe of this sample
 * runs through TLS as well.
 */
@DisplayName("I. Wire encryption")
class WireEncryptionIT {

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.TLS, "runs on the separated-tls pattern only");
    Cluster.ensureSchema();
  }

  private static Properties tls(Properties p, String caPath, String authority) {
    p.setProperty("scalar.db.cluster.tls.enabled", "true");
    p.setProperty("scalar.db.cluster.tls.ca_root_cert_path", caPath);
    if (authority != null) {
      p.setProperty("scalar.db.cluster.tls.override_authority", authority);
    }
    return p;
  }

  /** Begins and commits one empty transaction on the order service's cluster. */
  private static void useCluster(Properties p) throws Exception {
    DistributedTransactionManager manager = TransactionFactory.create(p).getTransactionManager();
    try {
      DistributedTransaction tx = manager.begin();
      tx.commit();
    } finally {
      manager.close();
    }
  }

  @Test
  @DisplayName("I1 A client with the authority's certificate and a name the certificate carries"
      + " uses the cluster")
  void aConfiguredClientConnects() throws Exception {
    useCluster(tls(Cluster.ORDER.plainClientProperties(false), Cluster.CA_PATH, Cluster.AUTHORITY));
  }

  @Test
  @DisplayName("I2 A client with no wire-encryption setting cannot use a cluster that has it on")
  void aPlaintextClientIsRefused() {
    assertThatThrownBy(() -> useCluster(Cluster.ORDER.plainClientProperties(false)))
        .as("plaintext gRPC to a TLS port")
        .isInstanceOf(Exception.class);
  }

  @Test
  @DisplayName("I3 A client that trusts another authority cannot use the cluster")
  void anotherAuthorityIsRefused() {
    assertThatThrownBy(
            () ->
                useCluster(
                    tls(
                        Cluster.ORDER.plainClientProperties(false),
                        Cluster.OTHER_CA_PATH,
                        Cluster.AUTHORITY)))
        .isInstanceOf(Exception.class);
  }

  @Test
  @DisplayName("I4 The host name is checked: dialling a name the certificate does not carry fails"
      + " unless override_authority gives one it does")
  void theHostNameIsChecked() {
    assertThatThrownBy(
            () -> useCluster(tls(Cluster.ORDER.plainClientProperties(false), Cluster.CA_PATH, null)))
        .as("localhost is not in the certificate")
        .isInstanceOf(Exception.class);
  }

  @Test
  @DisplayName("I5 Two clusters' branches commit as one transaction with every hop encrypted")
  void aCrossClusterTransactionCommits() throws Exception {
    String orderId = Ids.next("i5-order");
    String itemId = Ids.next("i5-item");
    GlobalTransactionManager order = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventory = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      GlobalTransaction global = order.begin();
      BranchTransaction orderBranch = order.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventory.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 5));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);
      global.commit();
    } finally {
      order.close();
      inventory.close();
    }
    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isPresent();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
  }

  @Test
  @DisplayName("I6 A client that reaches the cluster over TLS but the Transaction Coordinator in"
      + " plaintext cannot begin a global transaction")
  void theCoordinatorConnectionIsEncryptedToo() {
    Properties p = tls(Cluster.ORDER.plainClientProperties(true), Cluster.CA_PATH, Cluster.AUTHORITY);
    p.setProperty("scalar.db.cluster.client.transaction_coordinator.tls.enabled", "false");
    assertThatThrownBy(
            () -> {
              GlobalTransactionManager manager =
                  TransactionFactory.create(p).getGlobalTransactionManager();
              try {
                manager.begin().rollback();
              } finally {
                manager.close();
              }
            })
        .isInstanceOf(Exception.class);
  }

  @Test
  @DisplayName("I7 The PostgreSQL frontend with ssl.require refuses sslmode=disable and serves"
      + " sslmode=verify-ca")
  void theFrontendRefusesPlaintext() throws Exception {
    assertThatThrownBy(() -> Cluster.ORDER.postgres("sslmode=disable").close())
        .isInstanceOf(java.sql.SQLException.class);
    try (Connection c = Cluster.ORDER.postgres("sslmode=verify-ca&sslrootcert=" + Cluster.CA_PATH);
        Statement s = c.createStatement();
        ResultSet rs = s.executeQuery("SELECT 1")) {
      assertThat(rs.next()).isTrue();
    }
  }

  @Test
  @DisplayName("I8 On the PostgreSQL frontend sslmode=verify-full checks the host name, and"
      + " another authority's certificate is refused")
  void theFrontendCertificateIsVerified() {
    assertThatThrownBy(
            () ->
                Cluster.ORDER
                    .postgres("sslmode=verify-full&sslrootcert=" + Cluster.CA_PATH)
                    .close())
        .as("localhost is not in the certificate")
        .isInstanceOf(java.sql.SQLException.class);
    assertThatThrownBy(
            () ->
                Cluster.ORDER
                    .postgres("sslmode=verify-ca&sslrootcert=" + Cluster.OTHER_CA_PATH)
                    .close())
        .isInstanceOf(java.sql.SQLException.class);
  }

  @Test
  @DisplayName("I9 No server asks a client for a certificate: neither cluster's node, nor the"
      + " Transaction Coordinator, nor a PostgreSQL frontend sends a certificate request in the"
      + " TLS handshake")
  void noServerAsksForAClientCertificate() throws Exception {
    assertThat(Tls.grpc(Cluster.ORDER.grpcPort()).askedForClientCertificate())
        .as("the order service's node")
        .isFalse();
    assertThat(Tls.grpc(Cluster.INVENTORY.grpcPort()).askedForClientCertificate())
        .as("the inventory service's node")
        .isFalse();
    assertThat(Tls.grpc(Cluster.COORDINATOR_PORT).askedForClientCertificate())
        .as("the Transaction Coordinator")
        .isFalse();
    assertThat(Tls.postgres(Cluster.ORDER.pgPort()).askedForClientCertificate())
        .as("the order service's PostgreSQL frontend")
        .isFalse();
    assertThat(Tls.postgres(Cluster.INVENTORY.pgPort()).askedForClientCertificate())
        .as("the inventory service's PostgreSQL frontend")
        .isFalse();
  }

  @Test
  @DisplayName("I10 A node, its PostgreSQL frontend and the Transaction Coordinator go on"
      + " presenting the certificate they started with after the certificate and key files are"
      + " replaced, and present the new one after a restart; a restarted server and one that"
      + " was not restarted commit a transaction together")
  void aReplacedCertificateIsPresentedAfterARestart() throws Exception {
    Path certs = Path.of(Cluster.CA_PATH).getParent();
    BigInteger started = Tls.grpc(Cluster.INVENTORY.grpcPort()).serverCertificate().getSerialNumber();
    BigInteger renewed = serialOf(certs.resolve("rotated").resolve("server.pem"));
    assertThat(renewed).as("the renewed certificate is another certificate").isNotEqualTo(started);

    // What a renewal does: the same authority and names, new files at the paths the servers read.
    for (String file : new String[] {"server.pem", "server-key.pem"}) {
      Files.copy(certs.resolve("rotated").resolve(file), certs.resolve(file), StandardCopyOption.REPLACE_EXISTING);
    }
    for (int second = 0; second < 30; second += 5) {
      TimeUnit.SECONDS.sleep(5);
      assertThat(presented())
          .as("%d seconds after the files were replaced, every server presents the old one", second + 5)
          .containsOnly(started);
    }

    InterruptedCommitIT.docker("restart", InterruptedCommitIT.containerOf("inventory-cluster"));
    InterruptedCommitIT.docker("restart", InterruptedCommitIT.containerOf("transaction-coordinator"));
    // Passes once both restarted servers work, through TLS, with the order service's node.
    InterruptedCommitIT.awaitCrossClusterCommit();
    assertThat(Tls.grpc(Cluster.INVENTORY.grpcPort()).serverCertificate().getSerialNumber())
        .as("the restarted node presents the renewed certificate")
        .isEqualTo(renewed);
    assertThat(Tls.postgres(Cluster.INVENTORY.pgPort()).serverCertificate().getSerialNumber())
        .as("and so does its PostgreSQL frontend")
        .isEqualTo(renewed);
    assertThat(Tls.grpc(Cluster.COORDINATOR_PORT).serverCertificate().getSerialNumber())
        .as("and the restarted Transaction Coordinator")
        .isEqualTo(renewed);
    assertThat(Tls.grpc(Cluster.ORDER.grpcPort()).serverCertificate().getSerialNumber())
        .as("the node that was not restarted still presents the one it started with")
        .isEqualTo(started);
  }

  /** The certificates the inventory node, its frontend and the Transaction Coordinator present. */
  private static List<BigInteger> presented() throws Exception {
    return List.of(
        Tls.grpc(Cluster.INVENTORY.grpcPort()).serverCertificate().getSerialNumber(),
        Tls.postgres(Cluster.INVENTORY.pgPort()).serverCertificate().getSerialNumber(),
        Tls.grpc(Cluster.COORDINATOR_PORT).serverCertificate().getSerialNumber());
  }

  private static BigInteger serialOf(Path certificate) throws Exception {
    try (InputStream in = Files.newInputStream(certificate)) {
      return ((X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(in))
          .getSerialNumber();
    }
  }
}
