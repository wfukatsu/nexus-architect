package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.scalar.db.cluster.client.OidcJwtAccessTokenHolder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * I1-I3. What tools/lib/scalardb_access_control.py generates from example-design.json: the
 * statements applied to the cluster, the claims put into Keycloak's tokens, and every
 * verification case of the design run against the result. ./run.sh writes the input files and
 * builds the realm from the generated claims before the stack starts.
 */
@DisplayName("I. A generated OIDC design, applied")
class GeneratedDesignIT {
  static final Path SQL = Path.of("build", "generated-design.sql");
  static final Path DESIGN = Path.of("example-design.json");
  static JsonNode design;
  static int applied;

  @BeforeAll
  static void apply() throws Exception {
    assertThat(SQL).as("run through ./run.sh, which generates this file").exists();
    design = new ObjectMapper().readTree(DESIGN.toFile());
    List<String> setup = new ArrayList<>();
    setup.add("CREATE COORDINATOR TABLES IF NOT EXISTS");
    for (JsonNode table : design.get("tables")) {
      String name = table.get("name").asText();
      setup.add("CREATE NAMESPACE IF NOT EXISTS " + name.split("\\.")[0]);
      setup.add("CREATE TABLE IF NOT EXISTS " + name + " (id TEXT PRIMARY KEY, body TEXT)");
    }
    Env.admin(setup.toArray(new String[0]));
    List<String> statements = new ArrayList<>();
    for (String line : Files.readAllLines(SQL)) {
      if (!line.isBlank() && !line.startsWith("--")) {
        statements.add(line.replaceAll(";$", ""));
      }
    }
    Env.adminStrict(statements.toArray(new String[0]));
    applied = statements.size();
    Env.settle();
  }

  /** The table's data tag column, or null when no policy of the design applies to it. */
  static String tagColumn(String table) {
    for (JsonNode policy : design.path("abac").path("policies")) {
      for (JsonNode target : policy.path("applies_to")) {
        if (table.equals(target.path("table").asText())) {
          return policy.get("data_tag_column").asText();
        }
      }
    }
    return null;
  }

  static void execute(JsonNode verification, String sql) throws Exception {
    if (verification.has("token")) {
      String token = Env.token("design-" + verification.get("token").asText());
      try (Connection c = Env.sqlOidc();
          Statement s = c.createStatement()) {
        OidcJwtAccessTokenHolder.executeWithToken(token, () -> s.execute(sql));
      }
    } else {
      try (Connection c = Env.sqlAs(verification.get("user").asText(), "pw");
          Statement s = c.createStatement()) {
        s.execute(sql);
      }
    }
  }

  static List<Object> read(JsonNode verification, String sql) throws Exception {
    if (verification.has("token")) {
      return Fixture.ids("design-" + verification.get("token").asText(), sql);
    }
    try (Connection c = Env.sqlAs(verification.get("user").asText(), "pw")) {
      return Env.column(Env.query(c, sql), "id");
    }
  }

  /** allow or deny, as the cluster answers the case. A write counts as allowed when it took effect. */
  static String outcome(JsonNode verification) throws Exception {
    String table = verification.get("on").asText();
    String action = verification.get("action").asText();
    String column = tagColumn(table);
    String tag = verification.path("row_tag").asText(null);
    String seed = Fixture.id("i-seed");
    String fresh = Fixture.id("i-new");
    if (column != null && tag != null) {
      Env.adminStrict(
          "INSERT INTO " + table + " (id, body, " + column + ") VALUES ('" + seed + "', 'x', '" + tag + "')");
    } else {
      Env.adminStrict("INSERT INTO " + table + " (id, body) VALUES ('" + seed + "', 'x')");
    }
    try {
      switch (action) {
        case "SELECT":
          return read(verification, "SELECT id FROM " + table + " WHERE id = '" + seed + "'").isEmpty()
              ? "deny"
              : "allow";
        case "INSERT":
          execute(
              verification,
              column != null && tag != null
                  ? "INSERT INTO " + table + " (id, body, " + column + ") VALUES ('" + fresh + "', 'x', '" + tag + "')"
                  : "INSERT INTO " + table + " (id, body) VALUES ('" + fresh + "', 'x')");
          return Fixture.exists(table, fresh) ? "allow" : "deny";
        case "UPDATE":
          execute(verification, "UPDATE " + table + " SET body = 'changed' WHERE id = '" + seed + "'");
          return "changed".equals(Fixture.adminValue(table, seed, "body")) ? "allow" : "deny";
        case "DELETE":
          execute(verification, "DELETE FROM " + table + " WHERE id = '" + seed + "'");
          return Fixture.exists(table, seed) ? "deny" : "allow";
        default:
          throw new IllegalArgumentException("the probe does not run action " + action);
      }
    } catch (SQLException refused) {
      // DB-SQL-10021 (privilege), DB-ABAC-10036 and DB-ABAC-10038 (policy) all mean deny.
      return "deny";
    }
  }

  @Test
  @DisplayName("I1 Every generated statement is accepted in the generated order, CREATE USER ... AUTH_METHOD OIDC included")
  void generatedStatementsApply() throws SQLException {
    assertThat(applied).isGreaterThan(15);
    try (Connection c = Env.sqlAs("admin", "admin")) {
      assertThat(Env.column(Env.query(c, "SHOW USERS"), "username")).contains("helpdesk_api", "helpdesk_reports");
    }
  }

  @Test
  @DisplayName("I2 A token built from the generated claims authenticates as the design's service user")
  void generatedClaimsAuthenticate() throws SQLException {
    assertThat(Fixture.ids("design-agent_emea", "SELECT id FROM helpdesk.categories")).isNotNull();
  }

  @Test
  @DisplayName("I3 Every verification case of the design gives on the cluster the outcome the checker computed, per token profile")
  void everyVerificationCaseHolds() throws Exception {
    List<String> mismatches = new ArrayList<>();
    int run = 0;
    for (JsonNode verification : design.get("verification")) {
      String got = outcome(verification);
      run++;
      if (!got.equals(verification.get("expect").asText())) {
        mismatches.add(verification.get("id").asText() + " expects " + verification.get("expect").asText() + ", the cluster gives " + got);
      }
    }
    System.out.println("I3-OBSERVED verification cases run: " + run);
    assertThat(mismatches).isEmpty();
    assertThat(run).isEqualTo(design.get("verification").size());
  }
}
