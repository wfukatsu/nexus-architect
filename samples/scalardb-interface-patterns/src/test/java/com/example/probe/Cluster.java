package com.example.probe;

import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Get;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.api.Result;
import com.scalar.db.io.Key;
import com.scalar.db.service.TransactionFactory;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Optional;
import java.util.Properties;

/**
 * Where each service's ScalarDB Cluster is, the clients that reach it, and the tables the probes
 * share. The probes never name a topology: on the shared-cluster pattern both services resolve to
 * the same node, on the two-node pattern to two nodes of one cluster, and on the separated-cluster
 * pattern each resolves to its own cluster and the clients route transaction control to the
 * Transaction Coordinator. ./run.sh and ./run-k8s.sh set the environment.
 */
final class Cluster {

  static final String ORDER_NS = "order_svc";
  static final String INVENTORY_NS = "inventory_svc";

  private static final String HOST = env("SCALARDB_HOST", "localhost");
  static final boolean SEPARATED = env("PROBE_TOPOLOGY", "shared").startsWith("separated");
  /** One cluster of two nodes on Kubernetes: each service's ports lead to a different node. */
  static final boolean TWO_NODES = env("PROBE_TOPOLOGY", "shared").equals("shared-2node");
  /** On Kubernetes, two nodes per cluster: the shared-2node and separated-2node patterns. */
  static final boolean KUBERNETES = env("PROBE_TOPOLOGY", "shared").endsWith("-2node");
  /** A database server per service and one for the Coordinator tables: the separated-dbs pattern. */
  static final boolean SEPARATE_DATABASES = env("PROBE_TOPOLOGY", "shared").equals("separated-dbs");
  /** Wire encryption on every hop: the separated-tls pattern. */
  static final boolean TLS = env("PROBE_TOPOLOGY", "shared").endsWith("-tls");
  /** The authority that signed the servers' certificate, and one that signed nothing. */
  static final String CA_PATH = env("PROBE_CA_PATH", "cluster/tls/certs/ca.pem");
  static final String OTHER_CA_PATH = env("PROBE_OTHER_CA_PATH", "cluster/tls/certs/other-ca.pem");
  /** A name the servers' certificate carries; the probes dial localhost, which it does not. */
  static final String AUTHORITY = "scalardb.test";
  static final String COORDINATOR_PORT = env("COORDINATOR_PORT", "60065");

  static final Service ORDER =
      new Service(
          "order-cluster", ORDER_NS, env("ORDER_GRPC_PORT", "60053"), env("ORDER_PG_PORT", "15432"));
  static final Service INVENTORY =
      new Service(
          "inventory-cluster",
          INVENTORY_NS,
          env("INVENTORY_GRPC_PORT", "60053"),
          env("INVENTORY_PG_PORT", "15432"));

  private static boolean schemaReady;

  private Cluster() {}

  /** One microservice: the namespace it owns and the ScalarDB Cluster it connects to. */
  static final class Service {
    private final String clusterId;
    private final String namespace;
    private final String grpcPort;
    private final String pgPort;
    private TransactionFactory factory;

    private Service(String clusterId, String namespace, String grpcPort, String pgPort) {
      this.clusterId = clusterId;
      this.namespace = namespace;
      this.grpcPort = grpcPort;
      this.pgPort = pgPort;
    }

    /** The loopback port of this service's cluster node, for a probe that dials it itself. */
    String grpcPort() {
      return grpcPort;
    }

    /** The loopback port of this service's PostgreSQL frontend. */
    String pgPort() {
      return pgPort;
    }

    /** A PostgreSQL-driver connection to this service's frontend; the database is its namespace. */
    Connection postgres() throws SQLException {
      return postgres(TLS ? "sslmode=verify-ca&sslrootcert=" + CA_PATH : "sslmode=disable");
    }

    /** A PostgreSQL-driver connection with the given ssl parameters, for the wire-encryption probes. */
    Connection postgres(String sslParameters) throws SQLException {
      return postgres(namespace, sslParameters);
    }

    /** A connection to this service's frontend with another namespace as the database. */
    Connection postgresOn(String database) throws SQLException {
      return postgres(database, "sslmode=disable");
    }

    private Connection postgres(String database, String sslParameters) throws SQLException {
      return DriverManager.getConnection(
          "jdbc:postgresql://" + HOST + ":" + pgPort + "/" + database + "?" + sslParameters,
          "probe",
          "unused");
    }

    /** A connection of ScalarDB's own SQL JDBC driver, in the given transaction mode. */
    Connection scalarDbSql(String transactionMode) throws SQLException {
      StringBuilder url =
          new StringBuilder("jdbc:scalardb:?scalar.db.sql.connection_mode=cluster")
              .append("&scalar.db.sql.cluster_mode.contact_points=indirect:").append(HOST)
              .append("&scalar.db.sql.cluster_mode.contact_port=").append(grpcPort)
              .append("&scalar.db.sql.default_transaction_mode=").append(transactionMode);
      if (SEPARATED) {
        url.append("&scalar.db.cluster.id=").append(clusterId)
            .append("&scalar.db.sql.cluster_mode.transaction_coordinator.enabled=true")
            .append("&scalar.db.sql.cluster_mode.transaction_coordinator.contact_points=indirect:")
            .append(HOST)
            .append("&scalar.db.sql.cluster_mode.transaction_coordinator.contact_port=")
            .append(COORDINATOR_PORT);
      }
      if (TLS) {
        url.append("&scalar.db.cluster.tls.enabled=true")
            .append("&scalar.db.cluster.tls.ca_root_cert_path=").append(CA_PATH)
            .append("&scalar.db.cluster.tls.override_authority=").append(AUTHORITY);
      }
      return DriverManager.getConnection(url.toString());
    }

    private Properties clientProperties(boolean throughCoordinator) {
      Properties p = plainClientProperties(throughCoordinator);
      if (TLS) {
        // Applied to the connection to the cluster and to the Transaction Coordinator alike.
        p.setProperty("scalar.db.cluster.tls.enabled", "true");
        p.setProperty("scalar.db.cluster.tls.ca_root_cert_path", CA_PATH);
        p.setProperty("scalar.db.cluster.tls.override_authority", AUTHORITY);
      }
      return p;
    }

    /** The client settings with no wire-encryption setting at all, for the probes to vary. */
    Properties plainClientProperties(boolean throughCoordinator) {
      Properties p = new Properties();
      p.setProperty("scalar.db.transaction_manager", "cluster");
      p.setProperty("scalar.db.contact_points", "indirect:" + HOST);
      p.setProperty("scalar.db.contact_port", grpcPort);
      if (throughCoordinator) {
        // The only difference between the patterns, and it is configuration.
        p.setProperty("scalar.db.cluster.id", clusterId);
        p.setProperty("scalar.db.cluster.client.transaction_coordinator.enabled", "true");
        p.setProperty(
            "scalar.db.cluster.client.transaction_coordinator.contact_points", "indirect:" + HOST);
        p.setProperty(
            "scalar.db.cluster.client.transaction_coordinator.contact_port", COORDINATOR_PORT);
      }
      return p;
    }

    private synchronized TransactionFactory factory() {
      if (factory == null) {
        factory = TransactionFactory.create(clientProperties(SEPARATED));
      }
      return factory;
    }

    /** A manager that talks to this service's cluster only, as on the shared-cluster pattern. */
    GlobalTransactionManager newGlobalTransactionManagerWithoutCoordinator() {
      return TransactionFactory.create(clientProperties(false)).getGlobalTransactionManager();
    }

    /** One per service that takes part in a Microservice Transaction, as the API guide asks. */
    GlobalTransactionManager newGlobalTransactionManager() {
      return factory().getGlobalTransactionManager();
    }

    /** Ordinary transactions inside this service's own cluster. */
    DistributedTransactionManager newTransactionManager() {
      return factory().getTransactionManager();
    }

    /** Reads one row in its own CRUD transaction: what a ScalarDB client sees as committed. */
    Optional<Result> committed(String table, String keyColumn, String key) throws Exception {
      return committed(newTransactionManager(), table, keyColumn, key);
    }

    /**
     * The same read by a client with no Transaction Coordinator setting, as a service-local client
     * has: this service's cluster answers alone, whether the Coordinator is up or not.
     */
    Optional<Result> committedByTheClusterAlone(String table, String keyColumn, String key)
        throws Exception {
      return committed(
          TransactionFactory.create(clientProperties(false)).getTransactionManager(),
          table,
          keyColumn,
          key);
    }

    private Optional<Result> committed(
        DistributedTransactionManager manager, String table, String keyColumn, String key)
        throws Exception {
      try {
        DistributedTransaction tx = manager.beginReadOnly();
        try {
          Optional<Result> row =
              tx.get(
                  Get.newBuilder()
                      .namespace(namespace)
                      .table(table)
                      .partitionKey(Key.ofText(keyColumn, key))
                      .build());
          tx.commit();
          return row;
        } catch (Exception e) {
          tx.rollback();
          throw e;
        }
      } finally {
        manager.close();
      }
    }

    private void execute(String... statements) {
      try (Connection c = postgres();
          Statement s = c.createStatement()) {
        for (String sql : statements) {
          s.execute(sql);
        }
      } catch (SQLException e) {
        throw new IllegalStateException(
            "Could not create the probe schema on " + clusterId + ". Is ./run.sh's cluster up?", e);
      }
    }
  }

  /** Creates the namespaces and tables through each frontend's own DDL, once per JVM. */
  static synchronized void ensureSchema() {
    if (schemaReady) {
      return;
    }
    ORDER.execute(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE FRONTEND METADATA TABLES",
        "CREATE SCHEMA IF NOT EXISTS " + ORDER_NS,
        "CREATE TABLE IF NOT EXISTS order_svc.orders ("
            + "order_id TEXT PRIMARY KEY, item_id TEXT, quantity INT, status TEXT,"
            + " amount NUMERIC(10,2))");
    INVENTORY.execute(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE FRONTEND METADATA TABLES",
        "CREATE SCHEMA IF NOT EXISTS " + INVENTORY_NS,
        "CREATE TABLE IF NOT EXISTS inventory_svc.stock (item_id TEXT PRIMARY KEY, quantity INT)",
        "CREATE TABLE IF NOT EXISTS inventory_svc.reservations ("
            + "reservation_id TEXT PRIMARY KEY, item_id TEXT, quantity INT)",
        "CREATE TABLE IF NOT EXISTS inventory_svc.labels ("
            + "label_id TEXT PRIMARY KEY, code TEXT UNIQUE, note TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS inventory_svc.tickets ("
            + "ticket_id SERIAL PRIMARY KEY, note TEXT)");
    schemaReady = true;
  }

  private static String env(String name, String fallback) {
    String value = System.getenv(name);
    return value == null || value.isEmpty() ? fallback : value;
  }
}
