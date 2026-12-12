package com.example.oidc;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.service.TransactionFactory;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;

/** The cluster and the OIDC provider under test. */
final class Env {
  static final String HOST = System.getenv().getOrDefault("SCALARDB_HOST", "localhost");
  static final String GRPC_PORT = System.getenv().getOrDefault("SCALARDB_GRPC_PORT", "60093");
  static final String PG_PORT = System.getenv().getOrDefault("SCALARDB_PG_PORT", "15452");
  static final String KEYCLOAK =
      System.getenv().getOrDefault("KEYCLOAK_URL", "http://localhost:18089");
  static final String TOKEN_URL = KEYCLOAK + "/realms/scalardb-probe/protocol/openid-connect/token";
  static final long CACHE_MILLIS = 1000;
  private static final HttpClient HTTP = HttpClient.newHttpClient();
  private static final ObjectMapper JSON = new ObjectMapper();

  private Env() {}

  /** An access token from the realm's client of that name (keycloak/make_realm.py lists them). */
  static String token(String client) {
    try {
      String form =
          "grant_type=password&username=probe-user&password=probe-password&client_id="
              + URLEncoder.encode(client, StandardCharsets.UTF_8);
      HttpResponse<String> response =
          HTTP.send(
              HttpRequest.newBuilder(URI.create(TOKEN_URL))
                  .header("Content-Type", "application/x-www-form-urlencoded")
                  .POST(HttpRequest.BodyPublishers.ofString(form))
                  .build(),
              HttpResponse.BodyHandlers.ofString());
      var node = JSON.readTree(response.body());
      if (!node.has("access_token")) {
        throw new IllegalStateException("no token for client " + client + ": " + response.body());
      }
      return node.get("access_token").asText();
    } catch (java.io.IOException | InterruptedException e) {
      throw new IllegalStateException(e);
    }
  }

  private static String sqlUrl() {
    return "jdbc:scalardb:?scalar.db.sql.connection_mode=cluster"
        + "&scalar.db.sql.cluster_mode.contact_points=indirect:" + HOST
        + "&scalar.db.sql.cluster_mode.contact_port=" + GRPC_PORT
        + "&scalar.db.cluster.auth.enabled=true";
  }

  /** ScalarDB SQL with a user name and password. */
  static Connection sqlAs(String user, String password) throws SQLException {
    return DriverManager.getConnection(sqlUserpassUrl(user, password));
  }

  static String sqlUserpassUrl(String user, String password) {
    return sqlUrl()
        + "&scalar.db.sql.cluster_mode.username=" + user
        + "&scalar.db.sql.cluster_mode.password=" + password;
  }

  static String sqlOidcUrl() {
    return sqlUrl() + "&scalar.db.sql.cluster_mode.auth.type=oidc_jwt";
  }

  /** ScalarDB SQL set up for OIDC tokens; the token comes per thread or per statement. */
  static Connection sqlOidc() throws SQLException {
    return DriverManager.getConnection(sqlOidcUrl());
  }

  /** ScalarDB SQL with one token fixed for the connection's life. */
  static Connection sqlOidc(String token) throws SQLException {
    return DriverManager.getConnection(
        sqlUrl()
            + "&scalar.db.sql.cluster_mode.auth.type=oidc_jwt"
            + "&scalar.db.sql.cluster_mode.auth.oidc_jwt.access_token=" + token);
  }

  /** The CRUD API set up for OIDC tokens. */
  static DistributedTransactionManager crudOidc() {
    return TransactionFactory.create(crudProperties()).getTransactionManager();
  }

  static Properties crudProperties() {
    Properties p = new Properties();
    p.setProperty("scalar.db.transaction_manager", "cluster");
    p.setProperty("scalar.db.contact_points", "indirect:" + HOST);
    p.setProperty("scalar.db.contact_port", GRPC_PORT);
    p.setProperty("scalar.db.cluster.auth.enabled", "true");
    p.setProperty("scalar.db.cluster.client.auth.type", "oidc_jwt");
    return p;
  }

  /** The PostgreSQL frontend, with whatever the client sends as its password. */
  static Connection postgres(String user, String password) throws SQLException {
    Properties p = new Properties();
    p.setProperty("user", user);
    p.setProperty("password", password);
    p.setProperty("sslmode", "disable");
    return DriverManager.getConnection("jdbc:postgresql://" + HOST + ":" + PG_PORT + "/scalardb", p);
  }

  static void admin(String... statements) throws SQLException {
    try (Connection c = sqlAs("admin", "admin");
        Statement s = c.createStatement()) {
      for (String sql : statements) {
        try {
          s.execute(sql);
        } catch (SQLException e) {
          // A probe class that ran earlier in the same cluster created it already.
          if (!String.valueOf(e.getMessage()).contains("already exists")) {
            throw new SQLException(sql + " -> " + e.getMessage(), e);
          }
        }
      }
    }
  }

  /** As admin, with no tolerance: for statements that must each be accepted. */
  static void adminStrict(String... statements) throws SQLException {
    try (Connection c = sqlAs("admin", "admin");
        Statement s = c.createStatement()) {
      for (String sql : statements) {
        try {
          s.execute(sql);
        } catch (SQLException e) {
          throw new SQLException(sql + " -> " + e.getMessage(), e);
        }
      }
    }
  }

  static List<Map<String, Object>> rows(ResultSet r) throws SQLException {
    ResultSetMetaData m = r.getMetaData();
    List<Map<String, Object>> out = new ArrayList<>();
    while (r.next()) {
      Map<String, Object> row = new LinkedHashMap<>();
      for (int i = 1; i <= m.getColumnCount(); i++) {
        row.put(m.getColumnName(i), r.getObject(i));
      }
      out.add(row);
    }
    return out;
  }

  static List<Map<String, Object>> query(Connection c, String sql) throws SQLException {
    try (Statement s = c.createStatement();
        ResultSet r = s.executeQuery(sql)) {
      return rows(r);
    }
  }

  static List<Object> column(List<Map<String, Object>> rows, String name) {
    List<Object> out = new ArrayList<>();
    for (Map<String, Object> row : rows) {
      out.add(row.get(name));
    }
    return out;
  }

  static void settle() {
    try {
      Thread.sleep(CACHE_MILLIS + 700);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
