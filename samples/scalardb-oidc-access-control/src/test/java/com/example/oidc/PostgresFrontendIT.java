package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** E1-E9. The PostgreSQL frontend of the same node, with a password or a token as the password. */
@DisplayName("E. PostgreSQL frontend with access control")
class PostgresFrontendIT {

  @BeforeAll
  static void fixture() throws SQLException {
    Fixture.ensure();
  }

  static void refusedAtLogin(String user, String password) {
    assertThatThrownBy(
            () -> {
              try (Connection c = Env.postgres(user, password)) {
                Env.query(c, Fixture.PLAIN);
              }
            })
        .isInstanceOf(SQLException.class)
        .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("28P01"));
  }

  @Test
  @DisplayName("E1 A PostgreSQL client logs in with a ScalarDB user name and password and holds that user's privileges and ABAC tag")
  void passwordLogin() throws SQLException {
    try (Connection c = Env.postgres("pw_user", "pw")) {
      assertThat(Env.column(Env.query(c, Fixture.DOCS), "id")).contains("pub").doesNotContain("c_eu", "s_eu");
      assertThatThrownBy(() -> Env.query(c, Fixture.PLAIN))
          .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("42501"))
          .hasMessageContaining("DB-AUTH-10008");
    }
    refusedAtLogin("pw_user", "wrong");
  }

  @Test
  @DisplayName("E2 An access token given as the password authenticates, and its scalardb_abac claim narrows the session")
  void tokenAsPassword() throws SQLException {
    try (Connection c = Env.postgres("svc_user", Env.token("eu-reader"))) {
      assertThat(Env.column(Env.query(c, Fixture.DOCS), "id"))
          .contains("pub", "c_eu", "c_fra", "c_hr_eu")
          .doesNotContain("c_fin_eu", "c_na", "s_eu");
    }
  }

  @Test
  @DisplayName("E3 With a token, the user name the client sends is ignored: the session is the token's user, even under a name that does not exist")
  void startupUserNameIsIgnored() throws SQLException {
    String token = Env.token("eu-reader");
    for (String name : new String[] {"eu_user", "no_such_user"}) {
      try (Connection c = Env.postgres(name, token)) {
        // c_hr_eu needs the HR compartment, which svc_user's token carries and eu_user never holds.
        assertThat(Env.column(Env.query(c, Fixture.DOCS), "id")).contains("c_hr_eu");
      }
    }
  }

  @Test
  @DisplayName("E4 A token the node would refuse fails the login as a wrong password (28P01): wrong audience, no ABAC claim, or an OIDC user's made-up password")
  void badTokenFailsLogin() {
    refusedAtLogin("svc_user", Env.token("wrong-audience"));
    refusedAtLogin("svc_user", Env.token("no-abac-claim"));
    refusedAtLogin("svc_user", "made-up-password");
  }

  @Test
  @DisplayName("E5 A claim that exceeds the user's tag passes the login and fails at the first statement on the policy's table (42501, DB-ABAC-10048)")
  void excessClaimFailsAtTheStatement() throws SQLException {
    try (Connection c = Env.postgres("eu_user", Env.token("excess-level"))) {
      assertThatThrownBy(() -> Env.query(c, Fixture.DOCS))
          .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("42501"))
          .hasMessageContaining("DB-ABAC-10048");
    }
  }

  @Test
  @DisplayName("E6 The token is fixed for the session and checked on use: once it expires, the open session is refused (28000) and must reconnect")
  void sessionDiesWithTheToken() throws Exception {
    try (Connection c = Env.postgres("svc_user", Env.token("short-lived"))) {
      assertThat(Env.query(c, Fixture.PLAIN)).isNotEmpty();
      Thread.sleep(7000);
      assertThatThrownBy(() -> Env.query(c, Fixture.PLAIN))
          .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("28000"))
          .hasMessageContaining("DB-AUTH-10006");
    }
  }

  @Test
  @DisplayName("E7 Writes through the frontend follow the claim: the default row tag is the claim's, an explicit tag outside it is refused (42501, DB-ABAC-10036)")
  void writesFollowTheClaim() throws SQLException {
    try (Connection c = Env.postgres("svc_user", Env.token("na-writer"));
        Statement s = c.createStatement()) {
      String id = Fixture.id("e7-na");
      s.execute("INSERT INTO oidcns.docs (id, body) VALUES ('" + id + "', 'x')");
      assertThat(Fixture.adminValue("oidcns.docs", id, "doc_tag")).isEqualTo("C::NA");
      assertThatThrownBy(() -> s.execute("INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('" + Fixture.id("e7-eu") + "', 'x', 'C::EU')"))
          .satisfies(e -> assertThat(((SQLException) e).getSQLState()).isEqualTo("42501"))
          .hasMessageContaining("DB-ABAC-10036");
    }
  }

  @Test
  @DisplayName("E8 An UPDATE of a row outside the claim reports 0 rows and changes nothing")
  void updateOutsideTheClaimReportsZeroRows() throws SQLException {
    try (Connection c = Env.postgres("svc_user", Env.token("na-writer"));
        Statement s = c.createStatement()) {
      assertThat(s.executeUpdate("UPDATE oidcns.docs SET body = 'changed' WHERE id = 'c_hr_eu'")).isZero();
    }
    assertThat(Fixture.adminValue("oidcns.docs", "c_hr_eu", "body")).isEqualTo("x");
  }

  @Test
  @DisplayName("E9 The superuser logs in through the frontend with its password and reads every row")
  void superuserReadsEverything() throws SQLException {
    try (Connection c = Env.postgres("admin", "admin")) {
      assertThat(Env.column(Env.query(c, Fixture.DOCS), "id")).contains("pub", "c_na", "s_eu", "c_fin_eu");
    }
  }
}
