package com.example.access;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import java.util.List;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * D1-D15. Attribute-based access control: one policy over one table.
 *
 * <p>Levels P(10) &lt; C(20) &lt; S(30); compartments HR, FIN; groups EU (parent of FRA) and NA.
 * alice: S, HR and FIN read-write, EU read-write. bob: C, HR read-only, FRA read-write.
 * carol: privileges on the table but no tag. dave: a tag but no privilege on the table.
 */
@DisplayName("D. Attribute-based access control")
class AbacIT {
  static final String ALL = "SELECT id, doc_tag FROM abac.docs";

  @BeforeAll
  static void schema() throws SQLException {
    Db.setup(
        "CREATE COORDINATOR TABLES IF NOT EXISTS",
        "CREATE NAMESPACE IF NOT EXISTS abac",
        "CREATE TABLE IF NOT EXISTS abac.docs (id TEXT PRIMARY KEY, body TEXT)",
        "CREATE USER ab_alice WITH PASSWORD 'pw'",
        "CREATE USER ab_bob WITH PASSWORD 'pw'",
        "CREATE USER ab_carol WITH PASSWORD 'pw'",
        "CREATE USER ab_dave WITH PASSWORD 'pw'",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON abac.docs TO ab_alice",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON abac.docs TO ab_bob",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON abac.docs TO ab_carol");
    Db.admin(
        "CREATE ABAC_POLICY doc_policy WITH DATA_TAG_COLUMN doc_tag",
        "CREATE ABAC_LEVEL P WITH LONG_NAME PUBLIC AND LEVEL_NUMBER 10 IN POLICY doc_policy",
        "CREATE ABAC_LEVEL C WITH LONG_NAME CONFIDENTIAL AND LEVEL_NUMBER 20 IN POLICY doc_policy",
        "CREATE ABAC_LEVEL S WITH LONG_NAME SECRET AND LEVEL_NUMBER 30 IN POLICY doc_policy",
        "CREATE ABAC_COMPARTMENT HR WITH LONG_NAME HUMAN_RESOURCES IN POLICY doc_policy",
        "CREATE ABAC_COMPARTMENT FIN WITH LONG_NAME FINANCE IN POLICY doc_policy",
        "CREATE ABAC_GROUP EU WITH LONG_NAME EUROPE IN POLICY doc_policy",
        "CREATE ABAC_GROUP FRA WITH LONG_NAME FRANCE AND PARENT_GROUP EU IN POLICY doc_policy",
        "CREATE ABAC_GROUP NA WITH LONG_NAME NORTH_AMERICA IN POLICY doc_policy",
        "CREATE ABAC_TABLE_POLICY docs_tp USING POLICY doc_policy AND TABLE abac.docs",
        "SET ABAC_LEVEL S FOR USER ab_alice IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT HR TO USER ab_alice WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT FIN TO USER ab_alice WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "ADD ABAC_GROUP EU TO USER ab_alice WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "SET ABAC_LEVEL C FOR USER ab_bob IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT HR TO USER ab_bob WITH READ_ONLY_ACCESS IN POLICY doc_policy",
        "ADD ABAC_GROUP FRA TO USER ab_bob WITH READ_WRITE_ACCESS IN POLICY doc_policy",
        "SET ABAC_LEVEL S FOR USER ab_dave IN POLICY doc_policy",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('pub', 'x', 'P')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('c_hr_fra', 'x', 'C:HR:FRA')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('c_hr_eu', 'x', 'C:HR:EU')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('s_fin_eu', 'x', 'S:FIN:EU')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('c_na', 'x', 'C::NA')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('c_fra', 'x', 'C::FRA')",
        "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('declass', 'x', 'S:FIN:EU')",
        "INSERT INTO abac.docs (id, body) VALUES ('untagged', 'x')");
    Db.settle();
  }

  static List<Object> ids(String user) throws SQLException {
    return Db.column(user, "pw", ALL, "id");
  }

  static Object adminValue(String id, String column) throws SQLException {
    return Db.query(Db.ADMIN, Db.ADMIN_PASSWORD, "SELECT id, body, doc_tag FROM abac.docs WHERE id = '" + id + "'")
        .get(0)
        .get(column);
  }

  @Test
  @DisplayName("D1 A superuser is not subject to the policy: it reads every row and writes any data tag")
  void superuserBypassesThePolicy() throws SQLException {
    assertThat(Db.column(Db.ADMIN, Db.ADMIN_PASSWORD, ALL, "id"))
        .contains("pub", "c_hr_fra", "c_hr_eu", "s_fin_eu", "c_na", "untagged");
  }

  @Test
  @DisplayName("D2 A user with table privileges but no tag in the policy reads no row and cannot insert (DB-ABAC-10038)")
  void noTagMeansNoAccess() throws SQLException {
    assertThat(ids("ab_carol")).isEmpty();
    assertThatThrownBy(() -> Db.run("ab_carol", "pw", "INSERT INTO abac.docs (id, body) VALUES ('carol', 'x')"))
        .hasMessageContaining("DB-ABAC-10038");
  }

  @Test
  @DisplayName("D3 A tag without the table privilege reads nothing: privileges are checked as well (DB-SQL-10021)")
  void tagDoesNotReplacePrivilege() {
    assertThatThrownBy(() -> ids("ab_dave")).hasMessageContaining("DB-SQL-10021");
  }

  @Test
  @DisplayName("D4 A read needs the row's level or higher, every compartment of the row and one of its groups")
  void readRule() throws SQLException {
    assertThat(ids("ab_alice")).contains("pub", "c_hr_fra", "c_hr_eu", "s_fin_eu").doesNotContain("c_na");
    // bob: level C is below S; FIN is not his compartment.
    assertThat(ids("ab_bob")).contains("pub", "c_hr_fra", "c_fra").doesNotContain("s_fin_eu", "c_na");
  }

  @Test
  @DisplayName("D5 Group access flows from parent to child only: EU reads FRA rows, FRA does not read EU rows")
  void groupInheritanceIsDownward() throws SQLException {
    assertThat(ids("ab_alice")).contains("c_hr_fra");
    assertThat(ids("ab_bob")).doesNotContain("c_hr_eu");
  }

  @Test
  @DisplayName("D6 A row whose data tag is null is invisible to every non-superuser")
  void untaggedRowIsInvisible() throws SQLException {
    assertThat(ids("ab_alice")).doesNotContain("untagged");
    assertThat(ids("ab_bob")).doesNotContain("untagged");
  }

  @Test
  @DisplayName("D7 A write needs write access to the row's compartments: read-only access is refused with DB-ABAC-10038")
  void writeNeedsWriteAccess() throws SQLException {
    assertThatThrownBy(() -> Db.run("ab_bob", "pw", "UPDATE abac.docs SET body = 'bob' WHERE id = 'c_hr_fra'"))
        .hasMessageContaining("DB-ABAC-10038");
    Db.run("ab_bob", "pw", "UPDATE abac.docs SET body = 'bob' WHERE id = 'c_fra'");
    assertThat(adminValue("c_fra", "body")).isEqualTo("bob");
  }

  @Test
  @DisplayName("D8 UPDATE and DELETE of a row the user cannot read succeed without an error and change nothing")
  void writeToInvisibleRowIsASilentNoOp() throws SQLException {
    Db.run("ab_alice", "pw", "UPDATE abac.docs SET body = 'alice' WHERE id = 'c_na'");
    Db.run("ab_bob", "pw", "DELETE FROM abac.docs WHERE id = 'c_hr_eu'");
    assertThat(adminValue("c_na", "body")).isEqualTo("x");
    assertThat(adminValue("c_hr_eu", "body")).isEqualTo("x");
  }

  @Test
  @DisplayName("D9 A row inserted without a data tag gets the user's row tag: the level alone, no compartment or group")
  void defaultRowTagIsLevelOnly() throws SQLException {
    Db.run("ab_alice", "pw", "INSERT INTO abac.docs (id, body) VALUES ('alice_default', 'x')");
    assertThat(adminValue("alice_default", "doc_tag")).isEqualTo("S::");
  }

  @Test
  @DisplayName("D10 An explicit data tag outside the user's write authorization is refused with DB-ABAC-10036")
  void explicitTagIsBounded() {
    assertThatThrownBy(() -> Db.run("ab_bob", "pw", "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('b1', 'x', 'S')"))
        .hasMessageContaining("DB-ABAC-10036");
    assertThatThrownBy(() -> Db.run("ab_bob", "pw", "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('b2', 'x', 'C:HR:FRA')"))
        .hasMessageContaining("DB-ABAC-10036");
    assertThatThrownBy(() -> Db.run("ab_alice", "pw", "INSERT INTO abac.docs (id, body, doc_tag) VALUES ('a1', 'x', 'C::NA')"))
        .hasMessageContaining("DB-ABAC-10036");
  }

  @Test
  @DisplayName("D11 A user who can write a row can lower its data tag, and a lower-level user then reads it: there is no no-write-down rule")
  void writerCanDeclassify() throws SQLException {
    assertThat(ids("ab_bob")).doesNotContain("declass");
    Db.run("ab_alice", "pw", "UPDATE abac.docs SET doc_tag = 'P' WHERE id = 'declass'");
    assertThat(ids("ab_bob")).contains("declass");
  }

  @Test
  @DisplayName("D12 The data tag column cannot be used in a condition (DB-ABAC-10037)")
  void tagColumnIsNotSearchable() {
    assertThatThrownBy(() -> Db.query("ab_alice", "pw", "SELECT id FROM abac.docs WHERE doc_tag = 'P'"))
        .hasMessageContaining("DB-ABAC-10037");
  }

  @Test
  @DisplayName("D13 Only a superuser manages policies and user tags, and a user cannot read another user's tag (DB-AUTH-10009, DB-AUTH-10010)")
  void policyAdministrationIsSuperuserOnly() {
    assertThatThrownBy(() -> Db.run("ab_alice", "pw", "SET ABAC_LEVEL S FOR USER ab_bob IN POLICY doc_policy"))
        .hasMessageContaining("DB-AUTH-10009");
    assertThatThrownBy(() -> Db.run("ab_alice", "pw", "CREATE ABAC_LEVEL Z WITH LONG_NAME Z AND LEVEL_NUMBER 99 IN POLICY doc_policy"))
        .hasMessageContaining("DB-AUTH-10009");
    assertThatThrownBy(() -> Db.query("ab_alice", "pw", "SHOW ABAC_USER_TAG_INFO FOR USER ab_bob IN POLICY doc_policy"))
        .hasMessageContaining("DB-AUTH-10010");
  }

  @Test
  @DisplayName("D14 A read tag on one statement narrows what the user sees for that statement")
  void readTagNarrows() throws SQLException {
    assertThat(Db.column("ab_bob", "pw", ALL + " WITH ABAC_READ_TAG 'P' FOR POLICY doc_policy", "id"))
        .contains("pub")
        .doesNotContain("c_hr_fra", "c_fra");
  }

  @Test
  @DisplayName("D15 An INSERT on the key of a row the user cannot read fails with a conflict, which tells the user the key exists")
  void insertRevealsAnInvisibleKey() throws SQLException {
    String outcome;
    try {
      Db.run("ab_bob", "pw", "INSERT INTO abac.docs (id, body) VALUES ('s_fin_eu', 'x')");
      outcome = "inserted";
    } catch (SQLException e) {
      outcome = e.getSQLState() + " " + e.getMessage();
    }
    System.out.println("D15-OBSERVED " + outcome);
    assertThat(outcome).contains("DB-CORE-20013");
    assertThat(adminValue("s_fin_eu", "doc_tag")).isEqualTo("S:FIN:EU");
  }

  @Test
  @DisplayName("D16 A compartment and a group added AND DEFAULT AND ROW enter the user's row tag, so a default insert carries them")
  void rowOptionEntersTheRowTag() throws SQLException {
    Db.setup("CREATE USER ab_erin WITH PASSWORD 'pw'", "GRANT SELECT, INSERT, UPDATE ON abac.docs TO ab_erin");
    Db.admin(
        "SET ABAC_LEVEL S AND DEFAULT_LEVEL C AND ROW_LEVEL C FOR USER ab_erin IN POLICY doc_policy",
        "ADD ABAC_COMPARTMENT FIN TO USER ab_erin WITH READ_WRITE_ACCESS AND DEFAULT AND ROW IN POLICY doc_policy",
        "ADD ABAC_GROUP NA TO USER ab_erin WITH READ_WRITE_ACCESS AND DEFAULT AND ROW IN POLICY doc_policy");
    Db.settle();
    Db.run("ab_erin", "pw", "INSERT INTO abac.docs (id, body) VALUES ('erin_default', 'x')");
    assertThat(adminValue("erin_default", "doc_tag")).isEqualTo("C:FIN:NA");
  }
}
