package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** B1-B8. What a privilege covers, and how grants travel. */
@DisplayName("B. Privileges")
class PrivilegesIT {

  @BeforeAll
  static void schema() throws SQLException {
    Db.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS priv",
        "CREATE TABLE IF NOT EXISTS priv.orders (id TEXT PRIMARY KEY, v INT)",
        "CREATE TABLE IF NOT EXISTS priv.ledger (id TEXT PRIMARY KEY, v INT)",
        "CREATE USER priv_reader WITH PASSWORD 'pw'",
        "CREATE USER priv_writer WITH PASSWORD 'pw'",
        "CREATE USER priv_granter WITH PASSWORD 'pw'",
        "CREATE USER priv_target WITH PASSWORD 'pw'",
        "CREATE USER priv_ns WITH PASSWORD 'pw'",
        "CREATE USER priv_revoked WITH PASSWORD 'pw'",
        "GRANT SELECT ON priv.orders TO priv_reader",
        "GRANT SELECT, INSERT, UPDATE ON priv.orders TO priv_writer",
        "GRANT SELECT ON priv.orders TO priv_granter WITH GRANT OPTION",
        "GRANT SELECT ON NAMESPACE priv TO priv_ns",
        "GRANT SELECT ON priv.orders TO priv_revoked");
    Db.settle();
  }

  @Test
  @DisplayName("B1 A privilege on one table reaches that table only")
  void privilegeIsPerTable() throws SQLException {
    assertThat(Db.query("priv_reader", "pw", "SELECT * FROM priv.orders")).isNotNull();
    assertThatThrownBy(() -> Db.query("priv_reader", "pw", "SELECT * FROM priv.ledger"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName(
      "B2 INSERT cannot be granted without UPDATE (DB-SQL-10028): there is no insert-only or append-only grant")
  void noInsertOnlyGrant() {
    assertThatThrownBy(() -> Db.admin("GRANT INSERT ON priv.ledger TO priv_reader"))
        .isInstanceOf(SQLException.class)
        .hasMessageContaining("DB-SQL-10028");
  }

  @Test
  @DisplayName("B3 UPDATE cannot be granted to a user who lacks SELECT on the table: there is no write-only grant")
  void noWriteWithoutRead() {
    assertThatThrownBy(() -> Db.admin("GRANT INSERT, UPDATE ON priv.ledger TO priv_reader"))
        .isInstanceOf(SQLException.class);
  }

  @Test
  @DisplayName("B4 SELECT, INSERT and UPDATE together write a row; DELETE is a separate privilege")
  void writeNeedsTheTripleAndDeleteIsSeparate() throws SQLException {
    Db.run("priv_writer", "pw", "UPSERT INTO priv.orders VALUES ('b4', 1)");
    assertThatThrownBy(() -> Db.run("priv_writer", "pw", "DELETE FROM priv.orders WHERE id = 'b4'"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("B5 Data privileges give no schema power: CREATE TABLE and TRUNCATE are refused")
  void dataPrivilegesAreNotSchemaPrivileges() {
    assertThatThrownBy(() -> Db.run("priv_writer", "pw", "CREATE TABLE priv.extra (id TEXT PRIMARY KEY)"))
        .hasMessageContaining("DB-SQL-10021");
    assertThatThrownBy(() -> Db.run("priv_writer", "pw", "TRUNCATE TABLE priv.orders"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("B6 A namespace-level grant covers every table of the namespace, a table created later included")
  void namespaceGrantCoversLaterTables() throws SQLException {
    assertThat(Db.query("priv_ns", "pw", "SELECT * FROM priv.ledger")).isNotNull();
    Db.setup("CREATE TABLE IF NOT EXISTS priv.later (id TEXT PRIMARY KEY, v INT)");
    Db.settle();
    assertThat(Db.query("priv_ns", "pw", "SELECT * FROM priv.later")).isNotNull();
  }

  @Test
  @DisplayName(
      "B7 A user with the grant option passes on only what they hold; without it, DB-SQL-10022")
  void grantOptionPassesOnlyOwnPrivileges() throws SQLException {
    Db.run("priv_granter", "pw", "GRANT SELECT ON priv.orders TO priv_target");
    Db.settle();
    assertThat(Db.query("priv_target", "pw", "SELECT * FROM priv.orders")).isNotNull();
    assertThatThrownBy(() -> Db.run("priv_granter", "pw", "GRANT SELECT ON priv.ledger TO priv_target"))
        .isInstanceOf(SQLException.class);
    assertThatThrownBy(() -> Db.run("priv_reader", "pw", "GRANT SELECT ON priv.orders TO priv_target"))
        .isInstanceOf(SQLException.class);
  }

  @Test
  @DisplayName(
      "B8 A revoke is in force once the node's privilege cache has expired (1 s here, 60 s by default)")
  void revokeIsInForceAfterTheCache() throws SQLException {
    assertThat(Db.query("priv_revoked", "pw", "SELECT * FROM priv.orders")).isNotNull();
    Db.admin("REVOKE SELECT ON priv.orders FROM priv_revoked");
    boolean servedAfterRevoke;
    try {
      Db.query("priv_revoked", "pw", "SELECT * FROM priv.orders");
      servedAfterRevoke = true;
    } catch (SQLException e) {
      servedAfterRevoke = false;
    }
    // Not asserted: on the one node that ran the revoke it has been immediate; another node
    // serves its cached copy until expiry.
    System.out.println("B8-OBSERVED served right after revoke on the same node: " + servedAfterRevoke);
    Db.settle();
    assertThatThrownBy(() -> Db.query("priv_revoked", "pw", "SELECT * FROM priv.orders"))
        .hasMessageContaining("DB-SQL-10021");
  }
}
