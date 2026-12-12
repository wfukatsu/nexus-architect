package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** B1-B3. Privileges of a user who came in with a token. */
@DisplayName("B. Privileges under OIDC")
class PrivilegesUnderOidcIT {

  @BeforeAll
  static void fixture() throws SQLException {
    Fixture.ensure();
  }

  @Test
  @DisplayName("B1 The token's user holds exactly that user's privileges: a table without the grant is refused (DB-SQL-10021)")
  void privilegesAreTheUsers() throws SQLException {
    assertThat(Fixture.ids("rbac-reader", Fixture.PLAIN)).contains("p1");
    assertThatThrownBy(() -> Fixture.ids("rbac-reader", Fixture.DOCS)).hasMessageContaining("DB-SQL-10021");
    assertThatThrownBy(() -> Fixture.run("rbac-reader", "INSERT INTO oidcns.plain (id, body) VALUES ('b1', 'x')"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("B2 No token administers: creating a user needs a superuser, and a superuser has no OIDC login (DB-AUTH-10009)")
  void tokenCannotAdminister() {
    assertThatThrownBy(() -> Fixture.run("full", "CREATE USER b2_user AUTH_METHOD OIDC"))
        .hasMessageContaining("DB-AUTH-10009");
  }

  @Test
  @DisplayName("B3 A narrowed token still reads its user's full ABAC tag with SHOW ABAC_USER_TAG_INFO")
  void narrowedTokenSeesTheFullTag() throws SQLException {
    assertThat(Fixture.query(Env.token("level-only"), "SHOW ABAC_USER_TAG_INFO FOR USER svc_user IN POLICY doc_policy"))
        .singleElement()
        .satisfies(row -> assertThat(row.get("readTag")).isEqualTo("S:FIN,HR:EU,NA"));
  }
}
