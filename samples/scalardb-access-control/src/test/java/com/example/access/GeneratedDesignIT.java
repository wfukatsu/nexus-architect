package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * F1-F6. The statements that tools/lib/scalardb_access_control.py generates from
 * example-design.json, applied to the cluster, and the design's own verification cases run
 * against the result. ./run.sh writes the two input files before the probes start.
 */
@DisplayName("F. A generated design, applied")
class GeneratedDesignIT {
  static final Path SQL = Path.of("build", "generated-design.sql");
  static final Path TABLES = Path.of("build", "design-tables.txt");
  static int applied;

  @BeforeAll
  static void apply() throws Exception {
    assertThat(SQL).as("run through ./run.sh, which generates this file").exists();
    List<String> setup = new ArrayList<>();
    setup.add("CREATE COORDINATOR TABLES IF NOT EXISTS");
    for (String table : Files.readAllLines(TABLES)) {
      setup.add("CREATE NAMESPACE IF NOT EXISTS " + table.split("\\.")[0]);
      setup.add("CREATE TABLE IF NOT EXISTS " + table + " (id TEXT PRIMARY KEY, body TEXT)");
    }
    Db.setup(setup.toArray(new String[0]));
    List<String> statements = new ArrayList<>();
    for (String line : Files.readAllLines(SQL)) {
      if (!line.isBlank() && !line.startsWith("--")) {
        statements.add(line.replaceAll(";$", ""));
      }
    }
    Db.admin(statements.toArray(new String[0]));
    applied = statements.size();
    Db.admin(
        "INSERT INTO sales.order_notes (id, body, note_tag) VALUES ('fra', 'x', 'INTL::FRA')",
        "INSERT INTO sales.order_notes (id, body, note_tag) VALUES ('na', 'x', 'INTL::NA')",
        "INSERT INTO sales.order_notes (id, body, note_tag) VALUES ('pii_eu', 'x', 'INTL:PII:EU')");
    Db.settle();
  }

  @Test
  @DisplayName("F1 Every generated statement is accepted by ScalarDB SQL in the generated order")
  void generatedStatementsApply() {
    assertThat(applied).isGreaterThan(20);
  }

  @Test
  @DisplayName("F2 AC-001 and AC-002: the order service writes its own table and cannot write the inventory table it may read")
  void serviceAccountIsBounded() throws SQLException {
    Db.run("order_service", "pw", "INSERT INTO sales.orders (id, body) VALUES ('o1', 'x')");
    assertThat(Db.query("order_service", "pw", "SELECT * FROM stock.items")).isNotNull();
    assertThatThrownBy(() -> Db.run("order_service", "pw", "UPDATE stock.items SET body = 'x' WHERE id = 'i1'"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("F3 AC-003 to AC-005: another service, the analytics account and the schema account are refused as designed")
  void otherAccountsAreRefused() {
    assertThatThrownBy(() -> Db.query("inventory_service", "pw", "SELECT * FROM sales.orders"))
        .hasMessageContaining("DB-SQL-10021");
    assertThatThrownBy(() -> Db.run("report_reader", "pw", "UPDATE sales.orders SET body = 'x' WHERE id = 'o1'"))
        .hasMessageContaining("DB-SQL-10021");
    assertThatThrownBy(() -> Db.query("schema_migrator", "pw", "SELECT * FROM sales.orders"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("F4 AC-006 to AC-008: European support reads the French note, not the North American one, not the one with personal data")
  void rowLevelCasesHold() throws SQLException {
    assertThat(Db.column("support_eu", "pw", "SELECT id FROM sales.order_notes", "id"))
        .containsExactly("fra");
  }

  @Test
  @DisplayName("F5 AC-009: the order service inserts a note with an explicit tag inside its write authorization, and a default insert gets its row level")
  void writerTagsRows() throws SQLException {
    Db.run("order_service", "pw", "INSERT INTO sales.order_notes (id, body, note_tag) VALUES ('new', 'x', 'RES:PII:FRA')");
    Db.run("order_service", "pw", "INSERT INTO sales.order_notes (id, body) VALUES ('plain', 'x')");
    assertThat(Db.column(Db.ADMIN, Db.ADMIN_PASSWORD, "SELECT id, note_tag FROM sales.order_notes WHERE id = 'new'", "note_tag"))
        .containsExactly("RES:PII:FRA");
    assertThat(Db.column(Db.ADMIN, Db.ADMIN_PASSWORD, "SELECT id, note_tag FROM sales.order_notes WHERE id = 'plain'", "note_tag"))
        .containsExactly("INTL::");
  }

  @Test
  @DisplayName("F6 AC-010: an account with SELECT on the table and no tag reads no row")
  void untaggedAccountReadsNothing() throws SQLException {
    assertThat(Db.query("report_reader", "pw", "SELECT id FROM sales.order_notes")).isEmpty();
  }
}
