package com.example.access;

import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.service.TransactionFactory;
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

/** Connections to the cluster under test as a named ScalarDB user, and around it. */
final class Db {
  static final String HOST = System.getenv().getOrDefault("SCALARDB_HOST", "localhost");
  static final String GRPC_PORT = System.getenv().getOrDefault("SCALARDB_GRPC_PORT", "60083");
  static final String BACKEND_PORT = System.getenv().getOrDefault("BACKEND_PG_PORT", "15442");
  /** The node's auth and ABAC caches are set to 1 s in cluster/scalardb-cluster-node.properties. */
  static final long CACHE_MILLIS = 1000;

  static final String ADMIN = "admin";
  static final String ADMIN_PASSWORD = "admin";

  private Db() {}

  /** A ScalarDB SQL session as the user; each statement is its own transaction. */
  static Connection as(String user, String password) throws SQLException {
    return DriverManager.getConnection(
        "jdbc:scalardb:?scalar.db.sql.connection_mode=cluster"
            + "&scalar.db.sql.cluster_mode.contact_points=indirect:" + HOST
            + "&scalar.db.sql.cluster_mode.contact_port=" + GRPC_PORT
            + "&scalar.db.cluster.auth.enabled=true"
            + "&scalar.db.sql.cluster_mode.username=" + user
            + "&scalar.db.sql.cluster_mode.password=" + password);
  }

  /** The CRUD API as the user, over the Cluster client SDK. */
  static DistributedTransactionManager crud(String user, String password) {
    Properties p = new Properties();
    p.setProperty("scalar.db.transaction_manager", "cluster");
    p.setProperty("scalar.db.contact_points", "indirect:" + HOST);
    p.setProperty("scalar.db.contact_port", GRPC_PORT);
    p.setProperty("scalar.db.cluster.auth.enabled", "true");
    p.setProperty("scalar.db.username", user);
    p.setProperty("scalar.db.password", password);
    return TransactionFactory.create(p).getTransactionManager();
  }

  /** The backend PostgreSQL itself, as its own user: the path that does not pass through ScalarDB. */
  static Connection backend() throws SQLException {
    return DriverManager.getConnection(
        "jdbc:postgresql://" + HOST + ":" + BACKEND_PORT + "/scalardb", "postgres", "postgres");
  }

  /** Runs each statement as the user and fails on the first error. */
  static void run(String user, String password, String... statements) throws SQLException {
    try (Connection c = as(user, password);
        Statement s = c.createStatement()) {
      for (String sql : statements) {
        s.execute(sql);
      }
    }
  }

  static void admin(String... statements) throws SQLException {
    run(ADMIN, ADMIN_PASSWORD, statements);
  }

  /**
   * Setup that may run twice in one cluster's life: a statement that fails because the object
   * already exists is skipped. Anything else is an error.
   */
  static void setup(String... statements) throws SQLException {
    try (Connection c = as(ADMIN, ADMIN_PASSWORD);
        Statement s = c.createStatement()) {
      for (String sql : statements) {
        try {
          s.execute(sql);
        } catch (SQLException e) {
          String m = String.valueOf(e.getMessage()).toLowerCase();
          if (!m.contains("already exists") && !m.contains("already assigned")) {
            throw new SQLException(sql + " -> " + e.getMessage(), e);
          }
        }
      }
    }
  }

  /** The rows a query returns, as column-name to value maps. */
  static List<Map<String, Object>> query(String user, String password, String sql)
      throws SQLException {
    try (Connection c = as(user, password);
        Statement s = c.createStatement();
        ResultSet r = s.executeQuery(sql)) {
      return rows(r);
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

  /** The values of one column of a query's rows. */
  static List<Object> column(String user, String password, String sql, String column)
      throws SQLException {
    List<Object> out = new ArrayList<>();
    for (Map<String, Object> row : query(user, password, sql)) {
      out.add(row.get(column));
    }
    return out;
  }

  /** Waits past the node's auth and ABAC caches, so a grant, revoke or tag change is in force. */
  static void settle() {
    try {
      Thread.sleep(CACHE_MILLIS + 700);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
