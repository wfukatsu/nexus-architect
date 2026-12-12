package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Result;
import com.scalar.db.api.Scan;
import com.scalar.db.cluster.client.AuthOperationAttributes;
import com.scalar.db.cluster.client.OidcJwtAccessTokenHolder;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** D1-D8. How a token reaches the cluster on the CRUD API and ScalarDB SQL, and what it binds. */
@DisplayName("D. Passing the token: CRUD API and ScalarDB SQL")
class InterfacesIT {
  static DistributedTransactionManager manager;

  @BeforeAll
  static void start() throws SQLException {
    Fixture.ensure();
    manager = Env.crudOidc();
  }

  @AfterAll
  static void stop() {
    manager.close();
  }

  static Scan allDocs(Map<String, String> attributes) {
    return Scan.newBuilder().namespace("oidcns").table("docs").all().attributes(attributes).build();
  }

  static List<String> ids(DistributedTransaction tx) throws Exception {
    List<String> ids = new ArrayList<>();
    for (Result r : tx.scan(allDocs(Map.of()))) {
      ids.add(r.getText("id"));
    }
    return ids;
  }

  static List<String> scan() throws Exception {
    DistributedTransaction tx = manager.begin();
    List<String> ids = ids(tx);
    tx.commit();
    return ids;
  }

  @Test
  @DisplayName("D1 The CRUD API enforces the same narrowing: one manager, the token set per call with OidcJwtAccessTokenHolder")
  void crudApiNarrows() throws Exception {
    String eu = Env.token("eu-reader");
    String na = Env.token("na-writer");
    assertThat(OidcJwtAccessTokenHolder.executeWithToken(eu, InterfacesIT::scan))
        .contains("pub", "c_eu", "c_fra", "c_hr_eu")
        .doesNotContain("c_fin_eu", "c_na", "s_eu");
    assertThat(OidcJwtAccessTokenHolder.executeWithToken(na, InterfacesIT::scan))
        .contains("pub", "c_na")
        .doesNotContain("c_eu", "c_hr_eu", "s_eu");
  }

  @Test
  @DisplayName("D2 The holder is per thread: two threads on one manager with different tokens never see each other's rows")
  void holderIsPerThread() throws Exception {
    String eu = Env.token("eu-reader");
    String na = Env.token("na-writer");
    ExecutorService pool = Executors.newFixedThreadPool(2);
    try {
      Callable<Boolean> asEu =
          () -> {
            for (int i = 0; i < 25; i++) {
              List<String> ids = OidcJwtAccessTokenHolder.executeWithToken(eu, InterfacesIT::scan);
              if (ids.contains("c_na") || !ids.contains("c_eu")) {
                return false;
              }
            }
            return true;
          };
      Callable<Boolean> asNa =
          () -> {
            for (int i = 0; i < 25; i++) {
              List<String> ids = OidcJwtAccessTokenHolder.executeWithToken(na, InterfacesIT::scan);
              if (ids.contains("c_eu") || !ids.contains("c_na")) {
                return false;
              }
            }
            return true;
          };
      Future<Boolean> first = pool.submit(asEu);
      Future<Boolean> second = pool.submit(asNa);
      assertThat(first.get()).isTrue();
      assertThat(second.get()).isTrue();
    } finally {
      pool.shutdownNow();
    }
  }

  @Test
  @DisplayName("D3 The holder cannot be nested (DB-CLUSTER-10065), and a call outside it has no token (DB-CLUSTER-10066)")
  void holderCannotBeNested() {
    String eu = Env.token("eu-reader");
    assertThatThrownBy(
            () ->
                OidcJwtAccessTokenHolder.executeWithToken(
                    eu, () -> OidcJwtAccessTokenHolder.executeWithToken(eu, InterfacesIT::scan)))
        .hasMessageContaining("DB-CLUSTER-10065");
    assertThatThrownBy(InterfacesIT::scan).hasMessageContaining("DB-CLUSTER-10066");
  }

  @Test
  @DisplayName("D4 Without the holder, the token travels as attributes on begin, and the transaction's later operations use it")
  void tokenAsAttributesOnBegin() throws Exception {
    Map<String, String> attributes = new HashMap<>();
    AuthOperationAttributes.setOidcJwt(attributes, Env.token("eu-reader"));
    DistributedTransaction tx = manager.begin(attributes);
    List<String> ids = ids(tx);
    tx.commit();
    assertThat(ids).contains("c_eu").doesNotContain("c_na", "s_eu");
  }

  @Test
  @DisplayName("D5 ScalarDB SQL takes the token per statement in a WITH clause, or fixed for the connection as a property")
  void sqlTokenPerStatementOrConnection() throws SQLException {
    String eu = Env.token("eu-reader");
    try (Connection c = Env.sqlOidc()) {
      assertThat(
              Env.column(
                  Env.query(
                      c,
                      Fixture.DOCS
                          + " WITH 'auth-type' = 'oidc_jwt' AND 'auth-oidc-jwt-access-token' = '"
                          + eu
                          + "'"),
                  "id"))
          .contains("c_eu")
          .doesNotContain("c_na");
    }
    try (Connection c = Env.sqlOidc(eu)) {
      assertThat(Env.column(Env.query(c, Fixture.DOCS), "id")).contains("c_eu").doesNotContain("c_na");
    }
  }

  @Test
  @DisplayName("D6 The claim is evaluated per operation, not per transaction: a transaction begun under a narrow token reads everything once a wider token is supplied")
  void claimIsPerOperation() throws Exception {
    String eu = Env.token("eu-reader");
    String full = Env.token("full");
    DistributedTransaction tx = OidcJwtAccessTokenHolder.executeWithToken(eu, () -> manager.begin());
    List<String> wide = OidcJwtAccessTokenHolder.executeWithToken(full, () -> ids(tx));
    OidcJwtAccessTokenHolder.executeWithToken(eu, tx::commit);
    assertThat(wide).contains("c_na", "s_eu", "c_fin_eu");
  }

  @Test
  @DisplayName("D7 A transaction is not bound to the user who began it: another user's token operates on it, with that user's own access")
  void transactionIsNotBoundToItsUser() throws Exception {
    String full = Env.token("full");
    String other = Env.token("eu-user");
    DistributedTransaction tx = OidcJwtAccessTokenHolder.executeWithToken(full, () -> manager.begin());
    List<String> seen = OidcJwtAccessTokenHolder.executeWithToken(other, () -> ids(tx));
    OidcJwtAccessTokenHolder.executeWithToken(full, tx::rollback);
    assertThat(seen).contains("pub", "c_eu").doesNotContain("c_hr_eu", "c_na", "s_eu");
  }

  @Test
  @DisplayName("D8 A missing privilege on the CRUD API is DB-AUTH-10008, where ScalarDB SQL says DB-SQL-10021")
  void crudPrivilegeError() {
    String reader = Env.token("rbac-reader");
    assertThatThrownBy(() -> OidcJwtAccessTokenHolder.executeWithToken(reader, InterfacesIT::scan))
        .hasMessageContaining("DB-AUTH-10008");
  }
}
