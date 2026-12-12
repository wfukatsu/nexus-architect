package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.InvalidDataAccessResourceUsageException;
import org.springframework.transaction.UnexpectedRollbackException;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * D1-D5. Where the frontend is not PostgreSQL, in the ways a service's persistence code has to be
 * written around.
 */
@SpringBootTest(classes = ProbeApplication.class)
@DisplayName("D. PostgreSQL frontend limits that shape the service-local code")
class PostgresFrontendLimitsIT {

  @Autowired TransactionTemplate tx;
  @Autowired StockRepository stockRepository;

  @BeforeAll
  static void schema() {
    Cluster.ensureSchema();
  }

  @Test
  @DisplayName("D1 UNIQUE is accepted in DDL and not enforced: two rows share the value")
  void uniqueIsNotEnforced() throws Exception {
    String code = Ids.next("d1-code");
    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      for (String id : new String[] {Ids.next("d1-a"), Ids.next("d1-b")}) {
        s.executeUpdate(
            "INSERT INTO labels (label_id, code, note) VALUES ('" + id + "', '" + code + "', 'n')");
      }
      try (ResultSet r =
          s.executeQuery("SELECT count(*) FROM labels WHERE code = '" + code + "'")) {
        assertThat(r.next()).isTrue();
        assertThat(r.getInt(1)).isEqualTo(2);
      }
    }
  }

  @Test
  @DisplayName("D2 NOT NULL on a non-key column is not enforced: the row is stored with NULL")
  void notNullIsNotEnforced() throws Exception {
    String id = Ids.next("d2");
    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      s.executeUpdate("INSERT INTO labels (label_id, code) VALUES ('" + id + "', 'c')");
      try (ResultSet r =
          s.executeQuery("SELECT note FROM labels WHERE label_id = '" + id + "'")) {
        assertThat(r.next()).isTrue();
        assertThat(r.getString(1)).isNull();
      }
    }
  }

  @Test
  @DisplayName("D3 SERIAL generates no key: an INSERT that omits it fails with SQLSTATE 23502")
  void serialGeneratesNothing() throws Exception {
    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      assertThatThrownBy(() -> s.executeUpdate("INSERT INTO tickets (note) VALUES ('n')"))
          .isInstanceOfSatisfying(
              SQLException.class, e -> assertThat(e.getSQLState()).isEqualTo("23502"));
    }
  }

  @Test
  @DisplayName(
      "D4 SELECT ... FOR UPDATE takes no lock: the second session is not blocked and the"
          + " later COMMIT fails with 40001")
  void selectForUpdateTakesNoLock() throws Exception {
    String itemId = Ids.next("d4-item");
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 10)));
    String select = "SELECT quantity FROM stock WHERE item_id = '" + itemId + "' FOR UPDATE";
    String update = "UPDATE stock SET quantity = quantity - 1 WHERE item_id = '" + itemId + "'";

    try (Connection first = Cluster.INVENTORY.postgres();
        Connection second = Cluster.INVENTORY.postgres();
        Statement s1 = first.createStatement();
        Statement s2 = second.createStatement()) {
      first.setAutoCommit(false);
      second.setAutoCommit(false);
      // In PostgreSQL the second SELECT would wait for the first session; give it 5 s to show
      // that here it does not.
      s2.setQueryTimeout(5);

      s1.executeQuery(select).close();
      s2.executeQuery(select).close();
      s1.executeUpdate(update);
      s2.executeUpdate(update);
      first.commit();

      assertThatThrownBy(second::commit)
          .isInstanceOfSatisfying(
              SQLException.class, e -> assertThat(e.getSQLState()).isEqualTo("40001"));
    }

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(9));
  }

  @Test
  @DisplayName(
      "D5 JPA: after save, findById works but a derived query fails with DB-CORE-10106 and the"
          + " transaction can only roll back")
  void queryAfterWriteFails() throws Exception {
    String itemId = Ids.next("d5-item");

    assertThatThrownBy(
            () ->
                tx.executeWithoutResult(
                    status -> {
                      stockRepository.save(new Stock(itemId, 10));
                      assertThat(stockRepository.findById(itemId)).isPresent();
                      // Hibernate flushes the pending INSERT, then the scan meets the row this
                      // transaction wrote.
                      assertThatThrownBy(() -> stockRepository.findByQuantityGreaterThan(0))
                          .isInstanceOf(InvalidDataAccessResourceUsageException.class)
                          .hasMessageContaining("DB-CORE-10106");
                    }))
        .isInstanceOf(UnexpectedRollbackException.class);

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isEmpty();
  }
}
