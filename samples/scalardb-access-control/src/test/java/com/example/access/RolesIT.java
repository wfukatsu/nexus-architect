package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** C1-C5. Roles: grouping, hierarchy and who may hand a role on. */
@DisplayName("C. Roles")
class RolesIT {

  @BeforeAll
  static void schema() throws SQLException {
    Db.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS rolens",
        "CREATE TABLE IF NOT EXISTS rolens.orders (id TEXT PRIMARY KEY, v INT)",
        "CREATE TABLE IF NOT EXISTS rolens.stock (id TEXT PRIMARY KEY, v INT)",
        "CREATE ROLE role_order_reader",
        "CREATE ROLE role_stock_reader",
        "CREATE ROLE role_clerk",
        "GRANT SELECT ON rolens.orders TO ROLE role_order_reader",
        "GRANT SELECT ON rolens.stock TO ROLE role_stock_reader",
        "GRANT ROLE role_order_reader TO ROLE role_clerk",
        "CREATE USER role_direct WITH PASSWORD 'pw'",
        "CREATE USER role_inherit WITH PASSWORD 'pw'",
        "CREATE USER role_steward WITH PASSWORD 'pw'",
        "CREATE USER role_newcomer WITH PASSWORD 'pw'",
        "GRANT ROLE role_order_reader TO role_direct",
        "GRANT ROLE role_clerk TO role_inherit",
        "GRANT ROLE role_stock_reader TO role_steward WITH ADMIN OPTION");
    Db.settle();
  }

  @Test
  @DisplayName("C1 A user holds the privileges of a role granted to them, and nothing else")
  void roleCarriesPrivileges() throws SQLException {
    assertThat(Db.query("role_direct", "pw", "SELECT * FROM rolens.orders")).isNotNull();
    assertThatThrownBy(() -> Db.query("role_direct", "pw", "SELECT * FROM rolens.stock"))
        .hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("C2 A role granted to a role passes its privileges down the hierarchy")
  void roleHierarchyInherits() throws SQLException {
    assertThat(Db.query("role_inherit", "pw", "SELECT * FROM rolens.orders")).isNotNull();
  }

  @Test
  @DisplayName("C3 A grant that would make the role hierarchy a cycle is refused")
  void cycleIsRefused() {
    assertThatThrownBy(() -> Db.admin("GRANT ROLE role_clerk TO ROLE role_order_reader"))
        .isInstanceOf(SQLException.class);
  }

  @Test
  @DisplayName(
      "C4 A non-superuser grants a role only with the admin option on it; the option lets them hand the role to anyone")
  void adminOptionDecidesWhoGrantsARole() throws SQLException {
    Db.run("role_steward", "pw", "GRANT ROLE role_stock_reader TO role_newcomer");
    Db.settle();
    assertThat(Db.query("role_newcomer", "pw", "SELECT * FROM rolens.stock")).isNotNull();
    assertThatThrownBy(() -> Db.run("role_direct", "pw", "GRANT ROLE role_order_reader TO role_newcomer"))
        .isInstanceOf(SQLException.class);
  }

  @Test
  @DisplayName("C5 Dropping a role removes its privileges from every user who held it")
  void droppingARoleRemovesItsPrivileges() throws SQLException {
    Db.setup(
        "CREATE ROLE role_temp",
        "GRANT SELECT ON rolens.stock TO ROLE role_temp",
        "CREATE USER role_temp_user WITH PASSWORD 'pw'",
        "GRANT ROLE role_temp TO role_temp_user");
    Db.settle();
    assertThat(Db.query("role_temp_user", "pw", "SELECT * FROM rolens.stock")).isNotNull();
    Db.admin("DROP ROLE role_temp");
    Db.settle();
    assertThatThrownBy(() -> Db.query("role_temp_user", "pw", "SELECT * FROM rolens.stock"))
        .hasMessageContaining("DB-SQL-10021");
  }
}
