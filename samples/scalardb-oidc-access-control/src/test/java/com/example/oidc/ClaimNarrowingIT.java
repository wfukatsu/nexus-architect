package com.example.oidc;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.SQLException;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/** C1-C11. What the scalardb_abac claim of a token does to the user's access. */
@DisplayName("C. Narrowing with the scalardb_abac claim")
class ClaimNarrowingIT {

  @BeforeAll
  static void fixture() throws SQLException {
    Fixture.ensure();
  }

  @Test
  @DisplayName("C1 One ScalarDB user, different tokens, different rows: the claim decides what each request reads")
  void sameUserDifferentRows() throws SQLException {
    assertThat(Fixture.ids("full", Fixture.DOCS))
        .contains("pub", "c_eu", "c_fra", "c_hr_eu", "c_fin_eu", "c_na", "s_eu");
    assertThat(Fixture.ids("eu-reader", Fixture.DOCS))
        .contains("pub", "c_eu", "c_fra", "c_hr_eu")
        .doesNotContain("c_fin_eu", "c_na", "s_eu");
    assertThat(Fixture.ids("na-writer", Fixture.DOCS))
        .contains("pub", "c_na")
        .doesNotContain("c_eu", "c_fra", "c_hr_eu", "c_fin_eu", "s_eu");
    assertThat(Fixture.ids("level-only", Fixture.DOCS))
        .contains("pub")
        .doesNotContain("c_eu", "c_fra", "c_hr_eu", "c_fin_eu", "c_na", "s_eu");
  }

  @Test
  @DisplayName("C2 A group in the claim reaches its child groups' rows; a child group in the claim does not reach the parent's")
  void claimGroupsFollowTheHierarchy() throws SQLException {
    assertThat(Fixture.ids("eu-reader", Fixture.DOCS)).contains("c_fra");
    assertThat(Fixture.ids("fra-writer", Fixture.DOCS)).contains("c_fra").doesNotContain("c_eu", "c_hr_eu");
  }

  @Test
  @DisplayName("C3 A compartment or group the claim leaves out is not held: omission means no access, not the user's default")
  void omissionMeansNoAccess() throws SQLException {
    assertThat(Fixture.ids("eu-reader", Fixture.DOCS)).doesNotContain("c_fin_eu");
    assertThat(Fixture.ids("level-only", Fixture.DOCS)).doesNotContain("c_eu", "c_na");
  }

  @Test
  @DisplayName("C4 A claim that asks for more than the user holds is refused: a higher level (DB-ABAC-10048), a group outside the user's (DB-ABAC-10050)")
  void claimCannotWiden() throws SQLException {
    assertThatThrownBy(() -> Fixture.ids("excess-level", Fixture.DOCS)).hasMessageContaining("DB-ABAC-10048");
    assertThatThrownBy(() -> Fixture.ids("excess-group", Fixture.DOCS)).hasMessageContaining("DB-ABAC-10050");
    assertThat(Fixture.ids("eu-user", Fixture.DOCS))
        .contains("pub", "c_eu", "c_fra")
        .doesNotContain("c_hr_eu", "c_na", "s_eu");
  }

  @Test
  @DisplayName("C5 A claim whose write list is not inside its read list is refused (DB-ABAC-10052)")
  void malformedClaimIsRefused() {
    assertThatThrownBy(() -> Fixture.ids("write-not-in-read", Fixture.DOCS)).hasMessageContaining("DB-ABAC-10052");
  }

  @Test
  @DisplayName("C6 The claim is checked only when a statement touches a table of its policy: the same refused token reads a table under no policy")
  void claimIsCheckedLazily() throws SQLException {
    assertThat(Fixture.ids("write-not-in-read", Fixture.PLAIN)).contains("p1");
  }

  @Test
  @DisplayName("C7 An explicit data tag must lie inside the claim's write lists (DB-ABAC-10036), although the user itself could write it")
  void explicitTagIsBoundedByTheClaim() throws SQLException {
    String inside = Fixture.id("c7-na");
    Fixture.run("na-writer", "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('" + inside + "', 'x', 'C::NA')");
    assertThatThrownBy(() -> Fixture.run("na-writer", "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('" + Fixture.id("c7-eu") + "', 'x', 'C::EU')"))
        .hasMessageContaining("DB-ABAC-10036");
    assertThatThrownBy(() -> Fixture.run("fra-writer", "INSERT INTO oidcns.docs (id, body, doc_tag) VALUES ('" + Fixture.id("c7-s") + "', 'x', 'S::FRA')"))
        .hasMessageContaining("DB-ABAC-10036");
    assertThat(Fixture.adminValue("oidcns.docs", inside, "doc_tag")).isEqualTo("C::NA");
  }

  @Test
  @DisplayName("C8 An UPDATE of a row outside the claim succeeds without an error and changes nothing")
  void updateOutsideTheClaimIsASilentNoOp() throws SQLException {
    Fixture.run("na-writer", "UPDATE oidcns.docs SET body = 'changed' WHERE id = 'c_eu'");
    assertThat(Fixture.adminValue("oidcns.docs", "c_eu", "body")).isEqualTo("x");
  }

  @Test
  @DisplayName("C9 A row inserted without a data tag gets the claim's row tag, which defaults to the claim's level and its write lists")
  void defaultRowTagComesFromTheClaim() throws SQLException {
    String na = Fixture.id("c9-na");
    String fra = Fixture.id("c9-fra");
    Fixture.run("na-writer", "INSERT INTO oidcns.docs (id, body) VALUES ('" + na + "', 'x')");
    Fixture.run("fra-writer", "INSERT INTO oidcns.docs (id, body) VALUES ('" + fra + "', 'x')");
    assertThat(Fixture.adminValue("oidcns.docs", na, "doc_tag")).isEqualTo("C::NA");
    assertThat(Fixture.adminValue("oidcns.docs", fra, "doc_tag")).isEqualTo("C:HR:FRA");
  }

  @Test
  @DisplayName("C10 A claim with empty write lists does not make the request read-only: an INSERT succeeds and the row carries the level alone")
  void emptyWriteListsStillInsert() throws SQLException {
    String id = Fixture.id("c10");
    Fixture.run("eu-reader", "INSERT INTO oidcns.docs (id, body) VALUES ('" + id + "', 'x')");
    assertThat(Fixture.adminValue("oidcns.docs", id, "doc_tag")).isEqualTo("C::");
  }

  @Test
  @DisplayName("C11 Read-only access in the claim refuses a write to a row it can read (DB-ABAC-10038)")
  void readOnlyClaimRefusesAWrite() {
    assertThatThrownBy(() -> Fixture.run("eu-reader", "UPDATE oidcns.docs SET body = 'changed' WHERE id = 'c_eu'"))
        .hasMessageContaining("DB-ABAC-10038");
  }

  @Test
  @DisplayName("C12 A claim may not write a group the user holds read-only: it is refused like any claim that widens")
  void claimCannotWriteAReadOnlyGroup() {
    assertThatThrownBy(() -> Fixture.ids("write-readonly-group", Fixture.DOCS))
        .hasMessageContaining("DB-ABAC-100");
  }

  @Test
  @DisplayName("C13 A claim that is present and names no policy reads no row of the policy's table, without an error")
  void claimWithoutThePolicy() throws SQLException {
    assertThat(Fixture.ids("empty-policies", Fixture.DOCS)).isEmpty();
  }
}
