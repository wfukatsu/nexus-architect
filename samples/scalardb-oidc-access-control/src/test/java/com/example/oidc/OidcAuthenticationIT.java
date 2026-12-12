package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** A1-A12. Which tokens authenticate, and as whom. */
@DisplayName("A. Authentication with an OIDC access token")
class OidcAuthenticationIT {
  static final String REFUSED = "DB-AUTH-10006";

  @BeforeAll
  static void fixture() throws SQLException {
    Fixture.ensure();
  }

  static void refused(String client) {
    assertThatThrownBy(() -> Fixture.ids(client, Fixture.PLAIN))
        .isInstanceOf(SQLException.class)
        .hasMessageContaining(REFUSED);
  }

  @Test
  @DisplayName("A1 A valid token authenticates as the ScalarDB user its username claim names; no password is involved")
  void validTokenAuthenticates() throws SQLException {
    assertThat(Fixture.ids("full", Fixture.PLAIN)).contains("p1");
  }

  @Test
  @DisplayName("A2 A token whose audience does not contain the configured name is refused (DB-AUTH-10006)")
  void wrongAudienceIsRefused() {
    refused("wrong-audience");
  }

  @Test
  @DisplayName("A3 A token without the username claim, or naming a user that does not exist, is refused with the same error")
  void missingOrUnknownUserIsRefused() {
    refused("no-username-claim");
    refused("unknown-user");
  }

  @Test
  @DisplayName("A4 A token with an altered signature, and a string that is not a JWT, are refused")
  void tamperedTokenIsRefused() {
    String token = Env.token("full");
    String tampered =
        token.substring(0, token.length() - 6) + (token.endsWith("AAAAAA") ? "BBBBBB" : "AAAAAA");
    for (String bad : new String[] {tampered, "not-a-jwt"}) {
      assertThatThrownBy(() -> Fixture.query(bad, Fixture.PLAIN)).hasMessageContaining(REFUSED);
    }
  }

  @Test
  @DisplayName("A5 A token whose typ header is not at+jwt is refused by default")
  void plainJwtTypIsRefused() {
    refused("plain-jwt-typ");
  }

  @Test
  @DisplayName("A6 A token that names a superuser is refused: a superuser cannot authenticate with OIDC")
  void superuserCannotUseOidc() {
    refused("as-superuser");
  }

  @Test
  @DisplayName("A7 A user created with a password only cannot be reached with a token")
  void userpassUserCannotUseOidc() {
    refused("as-userpass-user");
  }

  @Test
  @DisplayName("A8 A user created AUTH_METHOD OIDC has no password login (DB-AUTH-10005)")
  void oidcUserHasNoPassword() {
    assertThatThrownBy(
            () -> {
              try (Connection c = Env.sqlAs("svc_user", "anything")) {
                Env.query(c, Fixture.PLAIN);
              }
            })
        .hasMessageContaining("DB-AUTH-10005");
  }

  @Test
  @DisplayName("A9 A user created AUTH_METHOD USERPASS, OIDC authenticates either way")
  void dualUserAuthenticatesBothWays() throws SQLException {
    assertThat(Fixture.ids("dual-user", Fixture.PLAIN)).contains("p1");
    try (Connection c = Env.sqlAs("dual_user", "pw")) {
      assertThat(Env.column(Env.query(c, Fixture.PLAIN), "id")).contains("p1");
    }
  }

  @Test
  @DisplayName("A10 A token is validated on every request: once it expires, an open connection is refused too")
  void expiredTokenIsRefusedOnAnOpenConnection() throws Exception {
    String token = Env.token("short-lived");
    try (Connection c = Env.sqlOidc(token)) {
      assertThat(Env.query(c, Fixture.PLAIN)).isNotEmpty();
      Thread.sleep(7000);
      assertThatThrownBy(() -> Env.query(c, Fixture.PLAIN)).hasMessageContaining(REFUSED);
    }
  }

  @Test
  @DisplayName("A11 With scalar.db.cluster.auth.oidc.abac.enabled, a token without the scalardb_abac claim is refused even for a table under no policy")
  void tokenWithoutAbacClaimIsRefused() {
    refused("no-abac-claim");
  }

  @Test
  @DisplayName("A12 A client configured for OIDC that supplies no token fails before any request is sent (DB-CLUSTER-10066)")
  void noTokenFailsInTheClient() {
    assertThatThrownBy(
            () -> {
              try (Connection c = Env.sqlOidc()) {
                Env.query(c, Fixture.PLAIN);
              }
            })
        .hasMessageContaining("DB-CLUSTER-10066");
  }
}
