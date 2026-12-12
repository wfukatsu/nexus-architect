package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.api.Insert;
import com.scalar.db.cluster.client.OidcJwtAccessTokenHolder;
import com.scalar.db.io.Key;
import com.scalar.db.service.TransactionFactory;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.List;
import java.util.Properties;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * H1-H6. The separated-cluster pattern of samples/scalardb-interface-patterns (its group F) with
 * access control on: one ScalarDB Cluster per service, each with its own users and its own
 * database, and a Transaction Coordinator between them. Runs only with ./run.sh separated.
 */
@DisplayName("H. Separated clusters and the Transaction Coordinator with access control")
class SeparatedClustersIT {
  /** One service's cluster as the probes reach it. */
  record Site(String grpcPort, String pgPort, String clusterId) {
    String sqlUrl() {
      return "jdbc:scalardb:?scalar.db.sql.connection_mode=cluster"
          + "&scalar.db.sql.cluster_mode.contact_points=indirect:" + Env.HOST
          + "&scalar.db.sql.cluster_mode.contact_port=" + grpcPort
          + "&scalar.db.cluster.auth.enabled=true";
    }

    Connection admin() throws SQLException {
      return DriverManager.getConnection(
          sqlUrl() + "&scalar.db.sql.cluster_mode.username=admin&scalar.db.sql.cluster_mode.password=admin");
    }

    Connection sqlWithToken(String token) throws SQLException {
      return DriverManager.getConnection(
          sqlUrl()
              + "&scalar.db.sql.cluster_mode.auth.type=oidc_jwt"
              + "&scalar.db.sql.cluster_mode.auth.oidc_jwt.access_token=" + token);
    }

    Connection postgres(String database, String user, String password) throws SQLException {
      Properties p = new Properties();
      p.setProperty("user", user);
      p.setProperty("password", password);
      p.setProperty("sslmode", "disable");
      return DriverManager.getConnection(
          "jdbc:postgresql://" + Env.HOST + ":" + pgPort + "/" + database, p);
    }

    void setup(String... statements) throws SQLException {
      try (Connection c = admin();
          Statement s = c.createStatement()) {
        for (String sql : statements) {
          try {
            s.execute(sql);
          } catch (SQLException e) {
            if (!String.valueOf(e.getMessage()).contains("already exists")) {
              throw new SQLException(sql + " -> " + e.getMessage(), e);
            }
          }
        }
      }
    }

    boolean exists(String table, String id) throws SQLException {
      try (Connection c = admin()) {
        return !Env.query(c, "SELECT id FROM " + table + " WHERE id = '" + id + "'").isEmpty();
      }
    }

    /** A manager for this service: its own cluster, and transaction control through the coordinator. */
    GlobalTransactionManager manager() {
      Properties p = new Properties();
      p.setProperty("scalar.db.transaction_manager", "cluster");
      p.setProperty("scalar.db.contact_points", "indirect:" + Env.HOST);
      p.setProperty("scalar.db.contact_port", grpcPort);
      p.setProperty("scalar.db.cluster.auth.enabled", "true");
      p.setProperty("scalar.db.cluster.client.auth.type", "oidc_jwt");
      p.setProperty("scalar.db.cluster.id", clusterId);
      p.setProperty("scalar.db.cluster.client.transaction_coordinator.enabled", "true");
      p.setProperty(
          "scalar.db.cluster.client.transaction_coordinator.contact_points", "indirect:" + Env.HOST);
      p.setProperty("scalar.db.cluster.client.transaction_coordinator.contact_port", COORDINATOR_PORT);
      return TransactionFactory.create(p).getGlobalTransactionManager();
    }
  }

  static final String COORDINATOR_PORT =
      System.getenv().getOrDefault("COORDINATOR_GRPC_PORT", "60096");
  static final Site ORDER =
      new Site(
          System.getenv().getOrDefault("ORDER_GRPC_PORT", "60094"),
          System.getenv().getOrDefault("ORDER_PG_PORT", "15453"),
          "order-cluster");
  static final Site INVENTORY =
      new Site(
          System.getenv().getOrDefault("INVENTORY_GRPC_PORT", "60095"),
          System.getenv().getOrDefault("INVENTORY_PG_PORT", "15454"),
          "inventory-cluster");

  static GlobalTransactionManager orderService;
  static GlobalTransactionManager inventoryService;
  static String order;
  static String inventory;

  @BeforeAll
  static void start() throws SQLException {
    ORDER.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS ordns",
        "CREATE TABLE IF NOT EXISTS ordns.orders (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE USER order_svc AUTH_METHOD OIDC",
        "GRANT SELECT, INSERT, UPDATE ON ordns.orders TO order_svc",
        // A user of the order cluster with no privilege there, for H4.
        "CREATE USER svc_user AUTH_METHOD OIDC");
    INVENTORY.setup(
        "CREATE NAMESPACE IF NOT EXISTS invns",
        "CREATE TABLE IF NOT EXISTS invns.stock (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE USER inventory_svc AUTH_METHOD OIDC",
        "GRANT SELECT, INSERT, UPDATE ON invns.stock TO inventory_svc");
    Env.settle();
    orderService = ORDER.manager();
    inventoryService = INVENTORY.manager();
    order = Env.token("order-svc");
    inventory = Env.token("inventory-svc");
  }

  @AfterAll
  static void stop() {
    orderService.close();
    inventoryService.close();
  }

  static Insert row(String namespace, String table, String id) {
    return Insert.newBuilder()
        .namespace(namespace)
        .table(table)
        .partitionKey(Key.ofText("id", id))
        .textValue("body", "x")
        .build();
  }

  static void branch(GlobalTransactionManager service, String token, String globalId, Insert insert)
      throws Exception {
    OidcJwtAccessTokenHolder.executeWithToken(
        token,
        () -> {
          BranchTransaction branch = service.beginBranch(globalId);
          branch.insert(insert);
          branch.end(BranchTransaction.Status.SUCCESS);
        });
  }

  static GlobalTransaction beginAsOrder() throws Exception {
    return OidcJwtAccessTokenHolder.executeWithToken(order, () -> orderService.begin());
  }

  @Test
  @DisplayName("H1 Each cluster holds its own users: a user created in one does not exist in the other, and its token is refused there (DB-AUTH-10006, 28P01 on the frontend)")
  void usersBelongToOneCluster() throws SQLException {
    List<Object> orderUsers;
    List<Object> inventoryUsers;
    try (Connection c = ORDER.admin()) {
      orderUsers = Env.column(Env.query(c, "SHOW USERS"), "username");
    }
    try (Connection c = INVENTORY.admin()) {
      inventoryUsers = Env.column(Env.query(c, "SHOW USERS"), "username");
    }
    assertThat(orderUsers).contains("order_svc").doesNotContain("inventory_svc");
    assertThat(inventoryUsers).contains("inventory_svc").doesNotContain("order_svc");
    assertThatThrownBy(
            () -> {
              try (Connection c = INVENTORY.sqlWithToken(order)) {
                Env.query(c, "SELECT id FROM invns.stock");
              }
            })
        .hasMessageContaining("DB-AUTH-10006");
    assertThatThrownBy(
            () -> {
              try (Connection c = INVENTORY.postgres("invns", "order_svc", order)) {
                Env.query(c, "SELECT id FROM stock");
              }
            })
        .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("28P01"));
  }

  @Test
  @DisplayName("H2 Branches on two clusters, each under its own cluster's user and token, commit as one transaction through the coordinator")
  void branchesOnTwoClustersCommitTogether() throws Exception {
    String orderId = Fixture.id("h2-o");
    String itemId = Fixture.id("h2-i");
    GlobalTransaction global = beginAsOrder();
    branch(orderService, order, global.getId(), row("ordns", "orders", orderId));
    branch(inventoryService, inventory, global.getId(), row("invns", "stock", itemId));
    assertThat(ORDER.exists("ordns.orders", orderId)).as("ending a branch commits nothing").isFalse();
    OidcJwtAccessTokenHolder.executeWithToken(order, global::commit);
    assertThat(ORDER.exists("ordns.orders", orderId)).isTrue();
    assertThat(INVENTORY.exists("invns.stock", itemId)).isTrue();
  }

  @Test
  @DisplayName("H3 A branch sent to a cluster under a token of the other cluster's user is refused there (DB-AUTH-10006), and the rollback leaves no row in either cluster")
  void branchWithTheOtherClustersUserIsRefused() throws Exception {
    String orderId = Fixture.id("h3-o");
    String itemId = Fixture.id("h3-i");
    GlobalTransaction global = beginAsOrder();
    branch(orderService, order, global.getId(), row("ordns", "orders", orderId));
    assertThatThrownBy(
            () -> branch(inventoryService, order, global.getId(), row("invns", "stock", itemId)))
        .hasMessageContaining("DB-AUTH-10006");
    OidcJwtAccessTokenHolder.executeWithToken(order, global::rollback);
    assertThat(ORDER.exists("ordns.orders", orderId)).isFalse();
    assertThat(INVENTORY.exists("invns.stock", itemId)).isFalse();
  }

  @Test
  @DisplayName("H4 A branch of a user the cluster knows but that holds no privilege on the table is refused (DB-AUTH-10008)")
  void branchWithoutPrivilegeIsRefused() throws Exception {
    String orderId = Fixture.id("h4-o");
    String unprivileged = Env.token("level-only");
    GlobalTransaction global = beginAsOrder();
    assertThatThrownBy(
            () -> branch(orderService, unprivileged, global.getId(), row("ordns", "orders", orderId)))
        .hasMessageContaining("DB-AUTH-10008");
    OidcJwtAccessTokenHolder.executeWithToken(order, global::rollback);
    assertThat(ORDER.exists("ordns.orders", orderId)).isFalse();
  }

  @Test
  @DisplayName("H5 The Transaction Coordinator authenticates nobody: begin, commit and rollback are accepted with a string that is not a token, and such a caller commits another user's transaction by its id")
  void coordinatorAuthenticatesNobody() throws Exception {
    String notAToken = "not-a-token";
    GlobalTransaction empty =
        OidcJwtAccessTokenHolder.executeWithToken(notAToken, () -> orderService.begin());
    OidcJwtAccessTokenHolder.executeWithToken(notAToken, empty::rollback);

    String orderId = Fixture.id("h5-o");
    GlobalTransaction global = beginAsOrder();
    branch(orderService, order, global.getId(), row("ordns", "orders", orderId));
    OidcJwtAccessTokenHolder.executeWithToken(notAToken, global::commit);
    assertThat(ORDER.exists("ordns.orders", orderId)).isTrue();
  }

  @Test
  @DisplayName("H6 Service-local work logs in to the service's own cluster through its PostgreSQL frontend, with the same user and token")
  void serviceLocalLoginOnItsOwnCluster() throws SQLException {
    String orderId = Fixture.id("h6-o");
    try (Connection c = ORDER.postgres("ordns", "order_svc", order);
        Statement s = c.createStatement()) {
      s.execute("INSERT INTO orders (id, body) VALUES ('" + orderId + "', 'x')");
    }
    assertThat(ORDER.exists("ordns.orders", orderId)).isTrue();
  }
}
