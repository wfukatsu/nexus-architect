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
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * F1-F7. The cross-service patterns of samples/scalardb-interface-patterns (its groups B, E and G)
 * with access control on: each service is its own ScalarDB user, order_svc with privileges on
 * ordns.orders only and inventory_svc on invns.stock only, each arriving with its own token.
 */
@DisplayName("F. Cross-service transactions with one user per service")
class CrossServiceIT {
  static final AtomicInteger SEQUENCE = new AtomicInteger();
  static GlobalTransactionManager manager;
  static String order;
  static String inventory;

  @BeforeAll
  static void start() throws SQLException {
    Fixture.ensure();
    manager = TransactionFactory.create(Env.crudProperties()).getGlobalTransactionManager();
    order = Env.token("order-svc");
    inventory = Env.token("inventory-svc");
  }

  @AfterAll
  static void stop() {
    manager.close();
  }

  static String id(String prefix) {
    return prefix + "-" + System.nanoTime() + "-" + SEQUENCE.incrementAndGet();
  }

  static Insert row(String namespace, String table, String id) {
    return Insert.newBuilder()
        .namespace(namespace)
        .table(table)
        .partitionKey(Key.ofText("id", id))
        .textValue("body", "x")
        .build();
  }

  static GlobalTransaction beginAsOrder() throws Exception {
    return OidcJwtAccessTokenHolder.executeWithToken(order, () -> manager.begin());
  }

  static void branch(String token, String globalId, Insert insert) throws Exception {
    OidcJwtAccessTokenHolder.executeWithToken(
        token,
        () -> {
          BranchTransaction branch = manager.beginBranch(globalId);
          branch.insert(insert);
          branch.end(BranchTransaction.Status.SUCCESS);
        });
  }

  @Test
  @DisplayName("F1 Branches of two users, each under its own token, commit as one transaction with one commit call")
  void branchesOfTwoUsersCommitTogether() throws Exception {
    String orderId = id("f1-o");
    String itemId = id("f1-i");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    branch(inventory, global.getId(), row("invns", "stock", itemId));
    assertThat(Fixture.exists("ordns.orders", orderId)).as("ending a branch commits nothing").isFalse();
    OidcJwtAccessTokenHolder.executeWithToken(order, global::commit);
    assertThat(Fixture.exists("ordns.orders", orderId)).isTrue();
    assertThat(Fixture.exists("invns.stock", itemId)).isTrue();
  }

  @Test
  @DisplayName("F2 A branch that writes a table its user holds no privilege on is refused (DB-AUTH-10008), and the rollback leaves no row in either service")
  void branchWithoutPrivilegeIsRefused() throws Exception {
    String orderId = id("f2-o");
    String foreignId = id("f2-x");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    assertThatThrownBy(() -> branch(inventory, global.getId(), row("ordns", "orders", foreignId)))
        .hasMessageContaining("DB-AUTH-10008");
    OidcJwtAccessTokenHolder.executeWithToken(order, global::rollback);
    assertThat(Fixture.exists("ordns.orders", orderId)).isFalse();
    assertThat(Fixture.exists("ordns.orders", foreignId)).isFalse();
  }

  @Test
  @DisplayName("F3 A branch under a narrowing token is refused the same way by the policy: a data tag outside the claim (DB-ABAC-10036) fails the branch")
  void branchOutsideTheClaimIsRefused() throws Exception {
    String docId = id("f3-d");
    String na = Env.token("na-writer");
    GlobalTransaction global = beginAsOrder();
    Insert outside =
        Insert.newBuilder()
            .namespace("oidcns")
            .table("docs")
            .partitionKey(Key.ofText("id", docId))
            .textValue("body", "x")
            .textValue("doc_tag", "C::EU")
            .build();
    assertThatThrownBy(() -> branch(na, global.getId(), outside)).hasMessageContaining("DB-ABAC-10036");
    OidcJwtAccessTokenHolder.executeWithToken(order, global::rollback);
    assertThat(Fixture.exists("oidcns.docs", docId)).isFalse();
  }

  @Test
  @DisplayName("F4 Any authenticated user who holds the transaction id can commit the whole transaction: the id is the only handle")
  void anotherUserCanCommit() throws Exception {
    String orderId = id("f4-o");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    OidcJwtAccessTokenHolder.executeWithToken(inventory, global::commit);
    assertThat(Fixture.exists("ordns.orders", orderId)).isTrue();
  }

  @Test
  @DisplayName("F5 The same holds for a rollback: another user's token rolls the transaction back, and the owner's commit then fails (DB-CORE-10043)")
  void anotherUserCanRollBack() throws Exception {
    String orderId = id("f5-o");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    OidcJwtAccessTokenHolder.executeWithToken(inventory, global::rollback);
    assertThatThrownBy(() -> OidcJwtAccessTokenHolder.executeWithToken(order, global::commit))
        .hasMessageContaining("DB-CORE-10043");
    assertThat(Fixture.exists("ordns.orders", orderId)).isFalse();
  }

  @Test
  @DisplayName("F6 ScalarDB SQL in GLOBAL_TRANSACTION mode: BEGIN and a branch under one token, BEGIN BRANCH on another connection under another user's token, one COMMIT")
  void sqlBranchesOfTwoUsers() throws Exception {
    String orderId = id("f6-o");
    String itemId = id("f6-i");
    String url = Env.sqlOidcUrl() + "&scalar.db.sql.default_transaction_mode=GLOBAL_TRANSACTION";
    try (Connection coordinator = DriverManager.getConnection(url);
        Connection participant = DriverManager.getConnection(url);
        Statement cs = coordinator.createStatement();
        Statement ps = participant.createStatement()) {
      String globalId =
          OidcJwtAccessTokenHolder.executeWithToken(
              order,
              () -> {
                cs.execute("BEGIN");
                try (ResultSet r = cs.getResultSet()) {
                  r.next();
                  return r.getString(1);
                }
              });
      OidcJwtAccessTokenHolder.executeWithToken(
          order,
          () -> {
            cs.execute("BEGIN BRANCH '" + globalId + "'");
            cs.execute("INSERT INTO ordns.orders (id, body) VALUES ('" + orderId + "', 'x')");
            cs.execute("END BRANCH WITH SUCCESS");
          });
      OidcJwtAccessTokenHolder.executeWithToken(
          inventory,
          () -> {
            ps.execute("BEGIN BRANCH '" + globalId + "'");
            ps.execute("INSERT INTO invns.stock (id, body) VALUES ('" + itemId + "', 'x')");
            ps.execute("END BRANCH WITH SUCCESS");
          });
      OidcJwtAccessTokenHolder.executeWithToken(order, () -> cs.execute("COMMIT"));
    }
    assertThat(Fixture.exists("ordns.orders", orderId)).isTrue();
    assertThat(Fixture.exists("invns.stock", itemId)).isTrue();
  }

  @Test
  @DisplayName("F7 A SQL branch and a CRUD API branch of different users join one transaction, as without access control")
  void sqlAndCrudBranchesMix() throws Exception {
    String orderId = id("f7-o");
    String itemId = id("f7-i");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    String url = Env.sqlOidcUrl() + "&scalar.db.sql.default_transaction_mode=GLOBAL_TRANSACTION";
    try (Connection participant = DriverManager.getConnection(url);
        Statement ps = participant.createStatement()) {
      OidcJwtAccessTokenHolder.executeWithToken(
          inventory,
          () -> {
            ps.execute("BEGIN BRANCH '" + global.getId() + "'");
            ps.execute("INSERT INTO invns.stock (id, body) VALUES ('" + itemId + "', 'x')");
            ps.execute("END BRANCH WITH SUCCESS");
          });
    }
    OidcJwtAccessTokenHolder.executeWithToken(order, global::commit);
    assertThat(Fixture.exists("ordns.orders", orderId)).isTrue();
    assertThat(Fixture.exists("invns.stock", itemId)).isTrue();
  }

  @Test
  @DisplayName("F8 A branch of a user who logs in with a password joins the same transaction: the authentication methods mix across branches")
  void passwordUserJoinsABranch() throws Exception {
    String orderId = id("f8-o");
    String secondId = id("f8-p");
    GlobalTransaction global = beginAsOrder();
    branch(order, global.getId(), row("ordns", "orders", orderId));
    try (Connection participant =
            DriverManager.getConnection(
                Env.sqlUserpassUrl("local_svc", "pw")
                    + "&scalar.db.sql.default_transaction_mode=GLOBAL_TRANSACTION");
        Statement ps = participant.createStatement()) {
      ps.execute("BEGIN BRANCH '" + global.getId() + "'");
      ps.execute("INSERT INTO ordns.orders (id, body) VALUES ('" + secondId + "', 'x')");
      ps.execute("END BRANCH WITH SUCCESS");
    }
    OidcJwtAccessTokenHolder.executeWithToken(order, global::commit);
    assertThat(Fixture.exists("ordns.orders", orderId)).isTrue();
    assertThat(Fixture.exists("ordns.orders", secondId)).isTrue();
  }
}
