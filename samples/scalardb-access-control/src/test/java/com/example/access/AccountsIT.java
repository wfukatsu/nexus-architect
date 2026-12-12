package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** A1-A6. What an account is and what any account can see. */
@DisplayName("A. Accounts and authentication")
class AccountsIT {

  @BeforeAll
  static void schema() throws SQLException {
    Db.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS acct",
        "CREATE TABLE IF NOT EXISTS acct.items (id TEXT PRIMARY KEY, v INT)",
        "CREATE USER acct_plain WITH PASSWORD 'plain-pw'",
        "CREATE USER acct_other WITH PASSWORD 'other-pw'",
        "GRANT SELECT ON acct.items TO acct_other");
    Db.settle();
  }

  @Test
  @DisplayName("A1 A wrong password is refused with DB-AUTH-10005")
  void wrongPasswordIsRefused() {
    assertThatThrownBy(() -> Db.query(Db.ADMIN, "not-the-password", "SHOW USERS"))
        .isInstanceOf(SQLException.class)
        .hasMessageContaining("DB-AUTH-10005");
  }

  @Test
  @DisplayName(
      "A2 With authentication on, the superuser admin exists with the password admin until someone changes it")
  void initialSuperuserHasAKnownPassword() throws SQLException {
    assertThat(Db.query(Db.ADMIN, Db.ADMIN_PASSWORD, "SHOW USERS"))
        .anySatisfy(
            row -> {
              assertThat(row.get("username")).isEqualTo("admin");
              assertThat(row.get("isSuperuser")).isEqualTo(true);
            });
  }

  @Test
  @DisplayName("A3 A new user has no privilege: a read of any table is refused with DB-SQL-10021")
  void newUserHasNoPrivilege() {
    assertThatThrownBy(() -> Db.query("acct_plain", "plain-pw", "SELECT * FROM acct.items"))
        .isInstanceOf(SQLException.class)
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("A4 Only a superuser creates users and roles (DB-AUTH-10009)")
  void onlySuperuserCreatesUsersAndRoles() {
    assertThatThrownBy(() -> Db.run("acct_plain", "plain-pw", "CREATE USER acct_x WITH PASSWORD 'x'"))
        .hasMessageContaining("DB-AUTH-10009");
    assertThatThrownBy(() -> Db.run("acct_plain", "plain-pw", "CREATE ROLE acct_r"))
        .hasMessageContaining("DB-AUTH-10009");
  }

  @Test
  @DisplayName(
      "A5 Any authenticated user can list every user, including who is a superuser, and read another user's grants")
  void anyUserSeesUsersAndGrants() throws SQLException {
    assertThat(Db.column("acct_plain", "plain-pw", "SHOW USERS", "username"))
        .contains("admin", "acct_other");
    assertThat(Db.query("acct_plain", "plain-pw", "SHOW GRANTS FOR acct_other"))
        .anySatisfy(row -> assertThat(row.get("name")).isEqualTo("acct.items"));
  }

  @Test
  @DisplayName("A6 A user changes their own password and no one else's")
  void userChangesOnlyOwnPassword() throws SQLException {
    Db.setup("CREATE USER acct_pw WITH PASSWORD 'first-pw'");
    Db.run("acct_pw", "first-pw", "ALTER USER acct_pw WITH PASSWORD 'second-pw'");
    assertThat(Db.column("acct_pw", "second-pw", "SHOW USERS", "username")).contains("acct_pw");
    assertThatThrownBy(
            () -> Db.run("acct_pw", "second-pw", "ALTER USER acct_other WITH PASSWORD 'stolen'"))
        .isInstanceOf(SQLException.class);
    Db.admin("DROP USER acct_pw");
  }
}
