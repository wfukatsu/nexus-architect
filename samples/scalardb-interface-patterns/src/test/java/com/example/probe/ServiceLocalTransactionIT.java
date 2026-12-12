package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.jdbc.core.JdbcAggregateTemplate;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * A1-A5. A use case that stays inside one service runs on the PostgreSQL ecosystem: the frontend
 * turns each Spring transaction into one ScalarDB transaction.
 */
@SpringBootTest(classes = ProbeApplication.class)
@DisplayName("A. Service-local transactions through the PostgreSQL frontend")
class ServiceLocalTransactionIT {

  @Autowired TransactionTemplate tx;
  @Autowired StockRepository stockRepository;
  @Autowired JdbcAggregateTemplate jdbcAggregates;
  @Autowired StockMapper stockMapper;

  @BeforeAll
  static void schema() {
    Cluster.ensureSchema();
  }

  @Test
  @DisplayName("A1 Spring Data JPA: save and findById commit as one ScalarDB transaction")
  void jpaCommits() throws Exception {
    String item = Ids.next("a1");

    Integer readBack =
        tx.execute(
            status -> {
              stockRepository.save(new Stock(item, 10));
              return stockRepository.findById(item).orElseThrow().getQuantity();
            });

    assertThat(readBack).isEqualTo(10);
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", item))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(10));
  }

  @Test
  @DisplayName("A2 Spring Data JPA: a rolled-back Spring transaction leaves no row")
  void jpaRollsBack() throws Exception {
    String item = Ids.next("a2");

    tx.executeWithoutResult(
        status -> {
          stockRepository.saveAndFlush(new Stock(item, 10));
          status.setRollbackOnly();
        });

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", item)).isEmpty();
  }

  @Test
  @DisplayName("A3 Spring Data JDBC: insert and findById commit as one ScalarDB transaction")
  void springDataJdbcCommits() throws Exception {
    String reservation = Ids.next("a3");

    Reservation readBack =
        tx.execute(
            status -> {
              jdbcAggregates.insert(new Reservation(reservation, "apple", 2));
              return jdbcAggregates.findById(reservation, Reservation.class);
            });

    assertThat(readBack).isEqualTo(new Reservation(reservation, "apple", 2));
    assertThat(
            Cluster.INVENTORY.committed("reservations", "reservation_id", reservation))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(2));
  }

  @Test
  @DisplayName("A4 MyBatis: insert, update and select commit as one ScalarDB transaction")
  void myBatisCommits() throws Exception {
    String item = Ids.next("a4");

    Integer readBack =
        tx.execute(
            status -> {
              stockMapper.insert(item, 10);
              stockMapper.addQuantity(item, -3);
              return stockMapper.quantityOf(item);
            });

    assertThat(readBack).isEqualTo(7);
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", item))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(7));
  }

  @Test
  @DisplayName("A5 JPA, Spring Data JDBC and MyBatis in one Spring transaction roll back together")
  void threeStacksShareOneTransaction() throws Exception {
    String jpaItem = Ids.next("a5-jpa");
    String myBatisItem = Ids.next("a5-mybatis");
    String reservation = Ids.next("a5-jdbc");

    tx.executeWithoutResult(
        status -> {
          stockRepository.saveAndFlush(new Stock(jpaItem, 1));
          stockMapper.insert(myBatisItem, 1);
          jdbcAggregates.insert(new Reservation(reservation, jpaItem, 1));
          status.setRollbackOnly();
        });

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", jpaItem)).isEmpty();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", myBatisItem))
        .isEmpty();
    assertThat(
            Cluster.INVENTORY.committed("reservations", "reservation_id", reservation))
        .isEmpty();
  }
}
