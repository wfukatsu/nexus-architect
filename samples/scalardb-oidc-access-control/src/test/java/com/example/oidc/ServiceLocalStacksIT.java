package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.example.oidc.ProbeApplication.Credential;
import com.example.oidc.ProbeApplication.CredentialDataSource;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.List;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.jdbc.core.JdbcAggregateTemplate;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * G1-G7. The service-local pattern of samples/scalardb-interface-patterns (its group A) with
 * access control on: Spring Data JPA, Spring Data JDBC and MyBatis over the PostgreSQL frontend,
 * logged in as a ScalarDB user with a password or with an end user's token.
 */
@SpringBootTest(classes = ProbeApplication.class)
@DisplayName("G. Service-local stacks (JPA, Spring Data JDBC, MyBatis) with access control")
class ServiceLocalStacksIT {
  @Autowired TransactionTemplate tx;
  @Autowired DocRepository docs;
  @Autowired OrderRepository orders;
  @Autowired JdbcAggregateTemplate jdbcAggregates;
  @Autowired RowMapper mapper;

  @BeforeAll
  static void fixture() throws SQLException {
    Fixture.ensure();
  }

  static Credential token(String client) {
    return new Credential("svc_user", Env.token(client));
  }

  @Test
  @DisplayName("G1 Spring Data JPA as a password user: save and findById commit, and a rolled-back transaction leaves no row")
  void jpaAsPasswordUser() throws SQLException {
    String kept = Fixture.id("g1-kept");
    String dropped = Fixture.id("g1-dropped");
    String readBack =
        tx.execute(
            status -> {
              orders.save(new OrderRow(kept, "x"));
              return orders.findById(kept).orElseThrow().getBody();
            });
    tx.executeWithoutResult(
        status -> {
          orders.saveAndFlush(new OrderRow(dropped, "x"));
          status.setRollbackOnly();
        });
    assertThat(readBack).isEqualTo("x");
    assertThat(Fixture.exists("ordns.orders", kept)).isTrue();
    assertThat(Fixture.exists("ordns.orders", dropped)).isFalse();
  }

  @Test
  @DisplayName("G2 JPA, Spring Data JDBC and MyBatis share one transaction of that user and commit together")
  void threeStacksAsPasswordUser() throws SQLException {
    String jpa = Fixture.id("g2-jpa");
    String jdbc = Fixture.id("g2-jdbc");
    String myBatis = Fixture.id("g2-mybatis");
    tx.executeWithoutResult(
        status -> {
          orders.saveAndFlush(new OrderRow(jpa, "x"));
          jdbcAggregates.insert(new OrderRecord(jdbc, "x"));
          mapper.insertOrder(myBatis, "x");
        });
    for (String id : List.of(jpa, jdbc, myBatis)) {
      assertThat(Fixture.exists("ordns.orders", id)).isTrue();
    }
  }

  @Test
  @DisplayName("G3 A statement on a table the user holds no privilege on fails the Spring transaction (DB-AUTH-10008), and its earlier writes roll back")
  void missingPrivilegeRollsBackTheTransaction() throws SQLException {
    String order = Fixture.id("g3-order");
    String stock = Fixture.id("g3-stock");
    assertThatThrownBy(
            () ->
                tx.executeWithoutResult(
                    status -> {
                      orders.saveAndFlush(new OrderRow(order, "x"));
                      mapper.insertStock(stock, "x");
                    }))
        .hasStackTraceContaining("DB-AUTH-10008");
    assertThat(Fixture.exists("ordns.orders", order)).isFalse();
    assertThat(Fixture.exists("invns.stock", stock)).isFalse();
  }

  @Test
  @DisplayName("G4 One repository, one application: findAll returns different rows per end user when each request logs in with that user's token")
  void repositoryReadsFollowTheToken() {
    List<String> eu =
        CredentialDataSource.as(
            token("eu-reader"), () -> docs.findAll().stream().map(Doc::getId).toList());
    List<String> na =
        CredentialDataSource.as(
            token("na-writer"), () -> docs.findAll().stream().map(Doc::getId).toList());
    List<String> naMyBatis = CredentialDataSource.as(token("na-writer"), mapper::docIds);
    assertThat(eu).contains("pub", "c_eu", "c_hr_eu").doesNotContain("c_na", "s_eu", "c_fin_eu");
    assertThat(na).contains("pub", "c_na").doesNotContain("c_eu", "c_hr_eu", "s_eu");
    assertThat(naMyBatis).contains("pub", "c_na").doesNotContain("c_eu", "c_hr_eu", "s_eu");
  }

  @Test
  @DisplayName("G5 A JPA save under a token tags the row from the claim, although the entity does not map the data tag column")
  void jpaSaveIsTaggedFromTheClaim() throws SQLException {
    String id = Fixture.id("g5-doc");
    CredentialDataSource.as(
        token("na-writer"),
        () -> tx.execute(status -> docs.saveAndFlush(new Doc(id, "x"))));
    assertThat(Fixture.adminValue("oidcns.docs", id, "doc_tag")).isEqualTo("C::NA");
  }

  @Test
  @DisplayName("G6 A row outside the claim does not exist for the stack: findById is empty and an UPDATE reports 0 rows")
  void rowOutsideTheClaimDoesNotExist() throws SQLException {
    boolean found =
        CredentialDataSource.as(token("na-writer"), () -> docs.findById("c_hr_eu").isPresent());
    int updated =
        CredentialDataSource.as(
            token("na-writer"), () -> mapper.updateDoc("c_hr_eu", "changed-by-g6"));
    assertThat(found).isFalse();
    assertThat(updated).isZero();
    assertThat(Fixture.adminValue("oidcns.docs", "c_hr_eu", "body")).isEqualTo("x");
  }

  @Test
  @DisplayName("G7 A connection pool logs in once: every borrower gets the pool's token and claim, and the pool stops serving when that token expires")
  void poolKeepsOneIdentity() throws Exception {
    HikariConfig config = new HikariConfig();
    config.setJdbcUrl("jdbc:postgresql://" + Env.HOST + ":" + Env.PG_PORT + "/scalardb?sslmode=disable");
    config.setUsername("svc_user");
    config.setPassword(Env.token("short-lived"));
    config.setMaximumPoolSize(2);
    config.setConnectionTimeout(3000);
    config.setInitializationFailTimeout(-1);
    try (HikariDataSource pool = new HikariDataSource(config)) {
      try (Connection first = pool.getConnection();
          Connection second = pool.getConnection()) {
        assertThat(Env.query(first, Fixture.PLAIN)).isNotEmpty();
        assertThat(Env.query(second, Fixture.PLAIN)).isNotEmpty();
      }
      Thread.sleep(7000);
      assertThatThrownBy(
              () -> {
                try (Connection later = pool.getConnection()) {
                  Env.query(later, Fixture.PLAIN);
                }
              })
          .isInstanceOf(SQLException.class);
    }
  }
}
