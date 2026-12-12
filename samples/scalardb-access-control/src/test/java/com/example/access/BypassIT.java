package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Get;
import com.scalar.db.api.Result;
import com.scalar.db.io.Key;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** E1-E4. The paths around and beside the SQL interface. */
@DisplayName("E. Other paths to the data")
class BypassIT {

  @BeforeAll
  static void schema() throws SQLException {
    Db.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS bypass",
        "CREATE TABLE IF NOT EXISTS bypass.secrets (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE USER by_tagged WITH PASSWORD 'pw'",
        "CREATE USER by_none WITH PASSWORD 'pw'",
        "GRANT SELECT, INSERT, UPDATE ON bypass.secrets TO by_tagged");
    Db.admin(
        "CREATE ABAC_POLICY by_policy WITH DATA_TAG_COLUMN by_tag",
        "CREATE ABAC_LEVEL LOW WITH LONG_NAME LOW AND LEVEL_NUMBER 10 IN POLICY by_policy",
        "CREATE ABAC_LEVEL HIGH WITH LONG_NAME HIGH AND LEVEL_NUMBER 20 IN POLICY by_policy",
        "CREATE ABAC_TABLE_POLICY by_tp USING POLICY by_policy AND TABLE bypass.secrets",
        "SET ABAC_LEVEL LOW FOR USER by_tagged IN POLICY by_policy",
        "INSERT INTO bypass.secrets (id, body, by_tag) VALUES ('low', 'visible', 'LOW')",
        "INSERT INTO bypass.secrets (id, body, by_tag) VALUES ('high', 'hidden', 'HIGH')");
    Db.settle();
  }

  @Test
  @DisplayName(
      "E1 A connection to the backend database reads every row, whatever its data tag: privileges and policies bind ScalarDB users only")
  void backendConnectionSeesEverything() throws SQLException {
    List<String> seen = new ArrayList<>();
    try (Connection c = Db.backend();
        Statement s = c.createStatement();
        ResultSet r = s.executeQuery("SELECT id, body, by_tag FROM bypass.secrets")) {
      while (r.next()) {
        seen.add(r.getString("id") + "=" + r.getString("body"));
      }
    }
    assertThat(seen).contains("high=hidden", "low=visible");
  }

  @Test
  @DisplayName("E2 The backend database does not hold user passwords in clear text")
  void passwordsAreNotStoredInClear() throws SQLException {
    StringBuilder dump = new StringBuilder();
    try (Connection c = Db.backend();
        Statement s = c.createStatement();
        ResultSet r = s.executeQuery("SELECT row_to_json(u)::text AS j FROM scalardb.users u")) {
      while (r.next()) {
        dump.append(r.getString("j")).append('\n');
      }
    }
    assertThat(dump.toString()).contains("by_tagged").doesNotContain("\"pw\"").doesNotContain(":\"admin\",\"password");
    assertThat(dump.toString()).doesNotContainPattern("password[a-z_]*\":\"pw\"");
  }

  @Test
  @DisplayName("E3 The CRUD API enforces the same privilege: a Get without SELECT is refused with DB-AUTH-10008")
  void crudApiEnforcesPrivileges() throws Exception {
    DistributedTransactionManager manager = Db.crud("by_none", "pw");
    try {
      DistributedTransaction tx = manager.start();
      assertThatThrownBy(() -> tx.get(get("low"))).hasMessageContaining("DB-AUTH-10008");
      tx.abort();
    } finally {
      manager.close();
    }
  }

  @Test
  @DisplayName("E4 The CRUD API enforces the same policy: a Get of a row above the user's level returns nothing")
  void crudApiEnforcesThePolicy() throws Exception {
    DistributedTransactionManager manager = Db.crud("by_tagged", "pw");
    try {
      DistributedTransaction tx = manager.start();
      Optional<Result> low = tx.get(get("low"));
      Optional<Result> high = tx.get(get("high"));
      tx.commit();
      assertThat(low).isPresent();
      assertThat(high).isEmpty();
    } finally {
      manager.close();
    }
  }

  private static Get get(String id) {
    return Get.newBuilder()
        .namespace("bypass")
        .table("secrets")
        .partitionKey(Key.ofText("id", id))
        .build();
  }
}
