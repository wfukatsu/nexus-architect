package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.service.TransactionFactory;
import com.scalar.db.sql.TransactionMode;
import java.lang.reflect.Method;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.SQLSyntaxErrorException;
import java.sql.Statement;
import java.util.Arrays;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * G1-G4. From 3.20 the application no longer drives two-phase commit. The interface it programs
 * against has one commit, whichever deployment pattern is underneath: prepare and validate are
 * gone from the libraries, and on separated clusters the Transaction Coordinator runs the
 * two-phase protocol on the application's behalf (B1 and B2 are that, when run on that pattern).
 */
@DisplayName("G. The application-facing interface is single-phase")
class SinglePhaseInterfaceIT {

  @BeforeAll
  static void schema() {
    Cluster.ensureSchema();
  }

  static Set<String> publicMethods(Class<?> type) {
    return Arrays.stream(type.getMethods())
        .filter(m -> m.getDeclaringClass() != Object.class)
        .map(Method::getName)
        .collect(Collectors.toCollection(TreeSet::new));
  }

  @Test
  @DisplayName(
      "G1 The two-phase commit API is not in the client libraries, and TransactionFactory"
          + " hands out only the transaction manager and the global transaction manager")
  void twoPhaseCommitApiIsGone() {
    for (String removed :
        new String[] {
          "com.scalar.db.api.TwoPhaseCommitTransactionManager",
          "com.scalar.db.api.TwoPhaseCommitTransaction",
          "com.scalar.db.sql.SqlTwoPhaseCommitTransactionManager",
          "com.scalar.db.sql.SqlTwoPhaseCommitTransaction",
          "com.scalar.db.cluster.client.ClusterClientTwoPhaseCommitTransactionManager",
        }) {
      assertThatThrownBy(() -> Class.forName(removed))
          .as(removed)
          .isInstanceOf(ClassNotFoundException.class);
    }
    assertThat(publicMethods(TransactionFactory.class))
        .containsExactlyInAnyOrder(
            "create", "getTransactionManager", "getGlobalTransactionManager", "getTransactionAdmin");
    assertThat(publicMethods(DistributedTransactionManager.class)).doesNotContain("join", "resume");
  }

  @Test
  @DisplayName(
      "G2 A global transaction is controlled by commit and rollback alone, and a branch by end:"
          + " neither has prepare or validate")
  void oneCommitAndNoPrepare() {
    assertThat(publicMethods(GlobalTransaction.class))
        .containsExactlyInAnyOrder("getId", "commit", "rollback", "abort");
    assertThat(publicMethods(BranchTransaction.class))
        .contains("end", "getGlobalTransactionId")
        .doesNotContain("prepare", "validate", "commit", "rollback", "abort");
  }

  @Test
  @DisplayName(
      "G3 ScalarDB SQL has two transaction modes, TRANSACTION and GLOBAL_TRANSACTION:"
          + " TWO_PHASE_COMMIT_TRANSACTION is refused")
  void sqlHasNoTwoPhaseCommitMode() {
    assertThat(TransactionMode.values())
        .extracting(Enum::name)
        .containsExactlyInAnyOrder("TRANSACTION", "GLOBAL_TRANSACTION");
    assertThatThrownBy(() -> Cluster.INVENTORY.scalarDbSql("TWO_PHASE_COMMIT_TRANSACTION").close())
        .isInstanceOf(SQLException.class)
        .hasMessageContaining("TWO_PHASE_COMMIT_TRANSACTION");
  }

  @Test
  @DisplayName("G4 ScalarDB SQL refuses the PREPARE and VALIDATE statements as syntax errors")
  void sqlHasNoPrepareOrValidate() throws Exception {
    for (String statement : new String[] {"PREPARE", "VALIDATE"}) {
      try (Connection c = Cluster.INVENTORY.scalarDbSql("TRANSACTION");
          Statement s = c.createStatement()) {
        s.execute("BEGIN");
        assertThatThrownBy(() -> s.execute(statement))
            .as(statement)
            .isInstanceOf(SQLSyntaxErrorException.class)
            .hasMessageContaining("DB-SQL-10026");
        s.execute("ROLLBACK");
      }
    }
  }
}
