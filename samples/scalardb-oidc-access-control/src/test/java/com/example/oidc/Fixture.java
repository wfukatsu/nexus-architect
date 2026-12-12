package com.example.oidc;

import com.scalar.db.cluster.client.OidcJwtAccessTokenHolder;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.List;
import java.util.Map;

/**
 * The schema, users and policy every probe group reads, created once per cluster.
 *
 * <p>Policy doc_policy on oidcns.docs: levels P(10) &lt; C(20) &lt; S(30); compartments HR, FIN;
 * groups EU (parent of FRA) and NA. svc_user holds everything read-write and is the user most
 * tokens map to; the token's scalardb_abac claim narrows it (keycloak/make_realm.py).
 */
final class Fixture {
  static final String DOCS = "SELECT id FROM oidcns.docs";
  static final String PLAIN = "SELECT id FROM oidcns.plain";
  private static final java.util.concurrent.atomic.AtomicInteger SEQUENCE =
      new java.util.concurrent.atomic.AtomicInteger();
  private static boolean done;

  private Fixture() {}

  /** A row id no earlier run used, so that the probes can be rerun against a cluster left up. */
  static String id(String prefix) {
    return prefix + "-" + System.currentTimeMillis() + "-" + SEQUENCE.incrementAndGet();
  }

  static synchronized void ensure() throws SQLException {
    if (done || alreadyBuilt()) {
      done = true;
      return;
    }
    Env.admin(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS oidcns",
        "CREATE NAMESPACE IF NOT EXISTS ordns",
        "CREATE NAMESPACE IF NOT EXISTS invns",
        "CREATE TABLE IF NOT EXISTS oidcns.docs (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE TABLE IF NOT EXISTS oidcns.plain (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE TABLE IF NOT EXISTS ordns.orders (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE TABLE IF NOT EXISTS invns.stock (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE USER svc_user AUTH_METHOD OIDC",
        "CREATE USER eu_user AUTH_METHOD OIDC",
        "CREATE USER oidc_reader AUTH_METHOD OIDC",
        "CREATE USER order_svc AUTH_METHOD OIDC",
        "CREATE USER inventory_svc AUTH_METHOD OIDC",
        "CREATE USER pw_user WITH PASSWORD 'pw'",
        "CREATE USER local_svc WITH PASSWORD 'pw'",
        "CREATE USER dual_user WITH PASSWORD 'pw' AUTH_METHOD USERPASS, OIDC",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON oidcns.docs TO svc_user",
        "GRANT SELECT, INSERT, UPDATE ON oidcns.plain TO svc_user",
        "GRANT SELECT, INSERT, UPDATE ON ordns.orders TO svc_user",
        "GRANT SELECT ON oidcns.docs TO eu_user",
        "GRANT SELECT ON oidcns.plain TO oidc_reader",
        "GRANT SELECT ON oidcns.docs TO pw_user",
        "GRANT SELECT ON oidcns.plain TO dual_user",
        "GRANT SELECT, INSERT, UPDATE ON ordns.orders TO order_svc",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ordns.orders TO local_svc",
        "GRANT SELECT, INSERT, UPDATE ON invns.stock TO inventory_svc",
        "CREATE ABAC_POLICY doc_policy WITH DATA_TAG_COLUMN doc_tag",
        "CREATE ABAC_LEVEL P WITH LONG_NAME PUBLIC AND LEVEL_NUMBER 10 IN POLICY doc_policy",
        "CREATE ABAC_LEVEL C WITH LONG_NAME CONFIDENTIAL AND LEVEL_NUMBER 20 IN POLICY doc_policy",
        "CREATE ABAC_LEVEL S WITH LONG_NAME SECRET AND LEVEL_NUMBER 30 IN POLICY doc_policy",
        "CREATE ABAC_COMPARTMENT HR WITH LONG_NAME HUMAN_RESOURCES IN POLICY doc_policy",
        "CREATE ABAC_COMPARTMENT FIN WITH LONG_NAME FINANCE IN POLICY doc_policy",
        "CREATE ABAC_GROUP EU WITH LONG_NAME EUROPE IN POLICY doc_policy",
        "CREATE ABAC_GROUP FRA WITH LONG_NAME FRANCE AND PARENT_GROUP EU IN POLICY doc_policy",
        "CREATE ABAC_GROUP NA WITH LONG_NAME NORTH_AMERICA IN POLICY doc_policy",
        "CREATE ABAC_TABLE_POLICY docs_tp USING POLICY doc_policy AND TABLE oidcns.docs",
        "SET ABAC_LEVEL S FOR USER svc_user IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT HR TO USER svc_user WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT FIN TO USER svc_user WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "ADD ABAC_GROUP EU TO USER svc_user WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "ADD ABAC_GROUP NA TO USER svc_user WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "SET ABAC_LEVEL C FOR USER eu_user IN POLICY doc_policy",
        "ADD ABAC_GROUP EU TO USER eu_user WITH READ_ONLY_ACCESS IN POLICY doc_policy",
        "SET ABAC_LEVEL P FOR USER pw_user IN POLICY doc_policy",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('pub', 'x', 'P')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('c_eu', 'x', 'C::EU')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('c_fra', 'x', 'C::FRA')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('c_hr_eu', 'x', 'C:HR:EU')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('c_fin_eu', 'x', 'C:FIN:EU')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('c_na', 'x', 'C::NA')",
        "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('s_eu', 'x', 'S::EU')",
        "INSERT INTO oidcns.plain (id, body) VALUES ('p1', 'x')");
    Env.settle();
    done = true;
  }

  /** True when an earlier run against the same cluster built the fixture: its last row is there. */
  private static boolean alreadyBuilt() {
    try (Connection c = Env.sqlAs("admin", "admin")) {
      return !Env.query(c, "SELECT id FROM oidcns.plain WHERE id = 'p1'").isEmpty();
    } catch (SQLException e) {
      return false;
    }
  }

  /** The values of the id column of a query run with ScalarDB SQL under the client's token. */
  static List<Object> ids(String client, String sql) throws SQLException {
    return Env.column(query(Env.token(client), sql), "id");
  }

  static List<Map<String, Object>> query(String token, String sql) throws SQLException {
    try (Connection c = Env.sqlOidc()) {
      return OidcJwtAccessTokenHolder.executeWithToken(token, () -> Env.query(c, sql));
    }
  }

  static void run(String client, String... statements) throws SQLException {
    String token = Env.token(client);
    try (Connection c = Env.sqlOidc();
        Statement s = c.createStatement()) {
      for (String sql : statements) {
        OidcJwtAccessTokenHolder.executeWithToken(token, () -> s.execute(sql));
      }
    }
  }

  /** One column of one row as the superuser sees it, or null when there is no such row. */
  static Object adminValue(String table, String id, String column) throws SQLException {
    try (Connection c = Env.sqlAs("admin", "admin")) {
      List<Map<String, Object>> rows =
          Env.query(c, "SELECT * FROM " + table + " WHERE id = '" + id + "'");
      return rows.isEmpty() ? null : rows.get(0).get(column);
    }
  }

  static boolean exists(String table, String id) throws SQLException {
    try (Connection c = Env.sqlAs("admin", "admin")) {
      return !Env.query(c, "SELECT id FROM " + table + " WHERE id = '" + id + "'").isEmpty();
    }
  }
}
