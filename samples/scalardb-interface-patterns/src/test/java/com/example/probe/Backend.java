package com.example.probe;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Optional;
import java.util.concurrent.TimeUnit;

/**
 * The PostgreSQL server behind the separated clusters, reached directly and not through ScalarDB.
 * The probes of group H use it for two things no ScalarDB client can do: hold a commit at a chosen
 * step, by locking the table its next write goes to, and see the step it has reached, by reading
 * the transaction metadata ScalarDB keeps beside each record and in the Coordinator table.
 */
final class Backend {

  /** The values of the tx_state column (com.scalar.db.api.TransactionState). */
  static final int PREPARED = 1;
  static final int COMMITTED = 3;
  static final int ABORTED = 4;
  /** Not a state: the server that holds the record could not be asked. */
  static final int UNREACHABLE = -1;

  private Backend() {}

  /**
   * A session on the server that holds the database: one server for the three databases, or on
   * the separated-dbs pattern one each (ORDER_DB_PORT, INVENTORY_DB_PORT, COORDINATOR_DB_PORT).
   */
  static Connection open(String database) throws SQLException {
    String port = env(database.toUpperCase().replace("_DB", "") + "_DB_PORT", env("BACKEND_PG_PORT", "15435"));
    return DriverManager.getConnection(
        "jdbc:postgresql://localhost:" + port + "/" + database, "postgres", "postgres");
  }

  private static String env(String name, String fallback) {
    String value = System.getenv(name);
    return value == null || value.isEmpty() ? fallback : value;
  }

  /**
   * Blocks every write to the table until the returned connection is closed; reads go on. A commit
   * whose next step writes there waits, which is what holds it at the step before.
   */
  static Connection blockWrites(String database, String table) throws SQLException {
    Connection connection = open(database);
    connection.setAutoCommit(false);
    try (Statement statement = connection.createStatement()) {
      statement.execute("LOCK TABLE " + table + " IN EXCLUSIVE MODE");
    }
    return connection;
  }

  /**
   * Ends the sessions that wait for a lock in the database, once there is one: their statements
   * never run, as when the process that sent them is lost before the database has them.
   */
  static int terminateLockWaiters(String database) throws Exception {
    for (int attempt = 0; attempt < 100; attempt++) {
      int ended = terminateLockWaitersNow(database);
      if (ended > 0) {
        return ended;
      }
      TimeUnit.MILLISECONDS.sleep(50);
    }
    return 0;
  }

  private static int terminateLockWaitersNow(String database) throws SQLException {
    try (Connection connection = open(database);
        PreparedStatement statement =
            connection.prepareStatement(
                "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity"
                    + " WHERE datname = ? AND wait_event_type = 'Lock'")) {
      statement.setString(1, database);
      try (ResultSet rows = statement.executeQuery()) {
        rows.next();
        return rows.getInt(1);
      }
    }
  }

  /** Waits until the record is there in the prepared state, and returns the id of its transaction. */
  static String awaitPrepared(String database, String table, String keyColumn, String key)
      throws Exception {
    String sql = "SELECT tx_id, tx_state FROM " + table + " WHERE " + keyColumn + " = ?";
    try (Connection connection = open(database);
        PreparedStatement statement = connection.prepareStatement(sql)) {
      statement.setString(1, key);
      for (int attempt = 0; attempt < 600; attempt++) {
        try (ResultSet row = statement.executeQuery()) {
          if (row.next() && row.getInt("tx_state") == PREPARED) {
            return row.getString("tx_id");
          }
        }
        TimeUnit.MILLISECONDS.sleep(50);
      }
    }
    throw new IllegalStateException("no prepared record of " + key + " in " + table + " within 30 seconds");
  }

  /** The state of the record as the database holds it, or empty when there is no record. */
  static Optional<Integer> recordState(String database, String table, String keyColumn, String key)
      throws SQLException {
    String sql = "SELECT tx_state FROM " + table + " WHERE " + keyColumn + " = ?";
    try (Connection connection = open(database);
        PreparedStatement statement = connection.prepareStatement(sql)) {
      statement.setString(1, key);
      try (ResultSet row = statement.executeQuery()) {
        return row.next() ? Optional.of(row.getInt(1)) : Optional.empty();
      }
    }
  }

  /** What the Coordinator table says of the transaction, or empty when it says nothing yet. */
  static Optional<Integer> coordinatorState(String transactionId) throws SQLException {
    try (Connection connection = open("coordinator_db");
        PreparedStatement statement =
            connection.prepareStatement("SELECT tx_state FROM coordinator.state WHERE tx_id = ?")) {
      statement.setString(1, transactionId);
      try (ResultSet row = statement.executeQuery()) {
        return row.next() ? Optional.of(row.getInt(1)) : Optional.empty();
      }
    }
  }

  /** The state, or UNREACHABLE when the server that holds it is down. */
  static Optional<Integer> orUnreachable(java.util.concurrent.Callable<Optional<Integer>> read)
      throws Exception {
    try {
      return read.call();
    } catch (SQLException e) {
      return Optional.of(UNREACHABLE);
    }
  }

  /** Waits until the Coordinator table holds the transaction's state. */
  static int awaitCoordinatorState(String transactionId) throws Exception {
    for (int attempt = 0; attempt < 600; attempt++) {
      Optional<Integer> state = coordinatorState(transactionId);
      if (state.isPresent()) {
        return state.get();
      }
      TimeUnit.MILLISECONDS.sleep(50);
    }
    throw new IllegalStateException("the Coordinator table held no state of " + transactionId + " within 30 seconds");
  }
}
