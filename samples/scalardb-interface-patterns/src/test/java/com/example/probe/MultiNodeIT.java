package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Get;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.exception.transaction.CommitConflictException;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import com.scalar.db.io.Key;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Order;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;

/**
 * J1-J9. One ScalarDB Cluster of two nodes, with membership through the Kubernetes API. The order
 * service's client reaches one node and the inventory service's client the other, so every probe
 * of the other groups already crosses the two; these state what holds between the nodes, and when
 * one of them is lost (J4, J5) or drained (J6, J7), when the database server crashes (J8) and when
 * the nodes cannot reach each other (J9). Two-node pattern only: they delete a pod of the cluster
 * `run-k8s.sh` started, stop its database and add packet rules to its minikube node.
 */
@DisplayName("J. One cluster of two nodes")
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class MultiNodeIT {

  private enum Outcome {
    COMMITTED,
    FAILED,
    UNKNOWN
  }

  /** What a failed commit told its caller, for the run's output. */
  private static final Set<String> FAILURES = ConcurrentHashMap.newKeySet();

  @AfterAll
  static void printFailures() {
    FAILURES.forEach(failure -> System.out.println("J a failed commit said: " + failure));
  }

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.TWO_NODES, "runs on the two-node pattern only");
    Cluster.ensureSchema();
  }

  @Test
  @Order(1)
  @DisplayName(
      "J1 A Microservice Transaction begun through one node takes a branch through the other"
          + " node and commits both, whichever node it began on")
  void aTransactionCrossesNodes() throws Exception {
    GlobalTransactionManager throughOne = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager throughOther = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      // Several rounds each way, so that the transactions do not all happen to live on one node.
      for (int round = 0; round < 8; round++) {
        boolean beginOnOne = round % 2 == 0;
        String orderId = Ids.next("j1-order");
        String itemId = Ids.next("j1-item");
        GlobalTransaction global = (beginOnOne ? throughOne : throughOther).begin();
        BranchTransaction order = throughOne.beginBranch(global.getId());
        order.insert(MicroserviceTransactionIT.order(orderId));
        order.end(BranchTransaction.Status.SUCCESS);
        BranchTransaction stock = throughOther.beginBranch(global.getId());
        stock.insert(MicroserviceTransactionIT.stock(itemId, 1));
        stock.end(BranchTransaction.Status.SUCCESS);
        global.commit();

        assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isPresent();
        assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
      }
    } finally {
      throughOne.close();
      throughOther.close();
    }
  }

  @Test
  @Order(2)
  @DisplayName(
      "J2 A table created through one node's PostgreSQL frontend takes an INSERT through the"
          + " other node's frontend at once")
  void aNewTableIsKnownToTheOtherNode() throws Exception {
    String table = "j2_" + Ids.next("t").replaceAll("[^a-z0-9]", "").substring(0, 12);
    try (Connection one = Cluster.ORDER.postgres();
        Connection other = Cluster.INVENTORY.postgresOn(Cluster.ORDER_NS);
        Statement onOne = one.createStatement();
        Statement onOther = other.createStatement()) {
      onOne.execute("CREATE TABLE order_svc." + table + " (id TEXT PRIMARY KEY, note TEXT)");
      onOther.execute("INSERT INTO order_svc." + table + " (id, note) VALUES ('a', 'first')");
      try (ResultSet rows = onOne.executeQuery("SELECT note FROM order_svc." + table + " WHERE id = 'a'")) {
        assertThat(rows.next()).isTrue();
        assertThat(rows.getString(1)).isEqualTo("first");
      }
      onOne.execute("DROP TABLE order_svc." + table);
    }
  }

  @Test
  @Order(3)
  @DisplayName(
      "J3 Two PostgreSQL sessions on different nodes that update the same row: the second to"
          + " commit fails with SQLSTATE 40001")
  void aConflictIsDetectedAcrossNodes() throws Exception {
    String item = Ids.next("j3");
    try (Connection one = Cluster.INVENTORY.postgres();
        Connection other = Cluster.ORDER.postgresOn(Cluster.INVENTORY_NS)) {
      try (Statement seed = one.createStatement()) {
        seed.execute("INSERT INTO stock (item_id, quantity) VALUES ('" + item + "', 10)");
      }
      one.setAutoCommit(false);
      other.setAutoCommit(false);
      try (Statement first = one.createStatement();
          Statement second = other.createStatement()) {
        first.executeQuery("SELECT quantity FROM stock WHERE item_id = '" + item + "'").close();
        second.executeQuery("SELECT quantity FROM stock WHERE item_id = '" + item + "'").close();
        first.executeUpdate("UPDATE stock SET quantity = 11 WHERE item_id = '" + item + "'");
        second.executeUpdate("UPDATE stock SET quantity = 12 WHERE item_id = '" + item + "'");
        one.commit();
        assertThatThrownBy(other::commit)
            .isInstanceOfSatisfying(
                SQLException.class, e -> assertThat(e.getSQLState()).isEqualTo("40001"));
      }
    }
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", item))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(11));
  }

  @Test
  @Order(4)
  @DisplayName(
      "J4 When a node is lost, the open transactions it held fail at commit with"
          + " CommitConflictException (DB-CLUSTER-20001, or DB-CLUSTER-20000 right after the"
          + " loss) and leave no row, the ones the other node held commit, and new"
          + " transactions commit on the node that is left")
  void openTransactionsOnALostNodeFail() throws Exception {
    Map<String, String> rows = new LinkedHashMap<>();
    Map<String, Outcome> outcomes = new LinkedHashMap<>();
    DistributedTransactionManager manager = Cluster.ORDER.newTransactionManager();
    try {
      List<DistributedTransaction> open = new ArrayList<>();
      for (int i = 0; i < 16; i++) {
        String orderId = Ids.next("j4-order");
        String itemId = Ids.next("j4-item");
        DistributedTransaction tx = manager.begin();
        tx.insert(MicroserviceTransactionIT.order(orderId));
        tx.insert(MicroserviceTransactionIT.stock(itemId, 1));
        open.add(tx);
        rows.put(orderId, itemId);
      }

      Kube.loseTheOtherNode();
      List<String> orderIds = new ArrayList<>(rows.keySet());
      for (int i = 0; i < open.size(); i++) {
        try {
          open.get(i).commit();
          outcomes.put(orderIds.get(i), Outcome.COMMITTED);
        } catch (Exception e) {
          outcomes.put(orderIds.get(i), Outcome.FAILED);
          // 20001: the transaction is not found. 20000: the hop limit is exceeded, which is what
          // the node that is left says while it still counts the lost node as a member.
          assertThat(e)
              .as("the node that is left answers for the one that held the transaction")
              .isInstanceOf(CommitConflictException.class)
              .hasMessageMatching("(?s).*DB-CLUSTER-2000[01].*");
        }
      }
      System.out.println("J4 outcomes of the sixteen open transactions: " + count(outcomes));
      assertThat(outcomes.values())
          .as("sixteen transactions spread over two nodes: some were on each")
          .contains(Outcome.COMMITTED, Outcome.FAILED);

      awaitCommit(manager, "the node that is left", 60);
    } finally {
      manager.close();
      Kube.awaitTwoNodes();
    }
    awaitBothNodes();
    assertAllOrNothing(rows, outcomes);
  }

  @Test
  @Order(5)
  @DisplayName(
      "J5 Eight streams of commits through one node while the other is lost: every commit reported"
          + " as successful is there in full, no transaction is half applied, and the commits"
          + " go on after the loss")
  void commitsInFlightWhenANodeIsLost() throws Exception {
    Map<String, String> rows = new LinkedHashMap<>();
    Map<String, Outcome> outcomes = new LinkedHashMap<>();
    List<Long> committedAt = new ArrayList<>();
    AtomicBoolean stop = new AtomicBoolean();
    DistributedTransactionManager manager = Cluster.ORDER.newTransactionManager();
    Runnable stream =
        () -> {
          while (!stop.get()) {
            String orderId = Ids.next("j5-order");
            String itemId = Ids.next("j5-item");
            Outcome outcome = Outcome.FAILED;
            try {
              DistributedTransaction tx = manager.begin();
              tx.insert(MicroserviceTransactionIT.order(orderId));
              tx.insert(MicroserviceTransactionIT.stock(itemId, 1));
              outcome = commit(tx);
            } catch (Exception e) {
              // begin or an insert failed: nothing was committed
            }
            synchronized (rows) {
              rows.put(orderId, itemId);
              outcomes.put(orderId, outcome);
              if (outcome == Outcome.COMMITTED) {
                committedAt.add(System.nanoTime());
              }
            }
            pause(5);
          }
        };
    // Eight writers, so that commits are in flight on both nodes at the moment one is lost.
    List<Thread> writers = new ArrayList<>();
    for (int i = 0; i < 8; i++) {
      writers.add(new Thread(stream));
    }
    long lostAt;
    try {
      writers.forEach(Thread::start);
      TimeUnit.SECONDS.sleep(3);
      lostAt = System.nanoTime();
      Kube.loseTheOtherNode();
      TimeUnit.SECONDS.sleep(15);
    } finally {
      stop.set(true);
      for (Thread writer : writers) {
        writer.join(TimeUnit.MINUTES.toMillis(3));
      }
      manager.close();
      Kube.awaitTwoNodes();
    }
    awaitBothNodes();

    long longestGap = 0;
    for (int i = 1; i < committedAt.size(); i++) {
      longestGap = Math.max(longestGap, committedAt.get(i) - committedAt.get(i - 1));
    }
    System.out.println(
        "J5 outcomes of the stream: " + count(outcomes) + "; longest time between two successful"
            + " commits: " + TimeUnit.NANOSECONDS.toMillis(longestGap) + " ms");
    assertThat(committedAt.stream().filter(at -> at < lostAt).count())
        .as("commits before the loss")
        .isPositive();
    assertThat(committedAt.stream().filter(at -> at > lostAt + TimeUnit.SECONDS.toNanos(5)).count())
        .as("commits later than five seconds after the loss")
        .isPositive();
    assertAllOrNothing(rows, outcomes);
  }

  @Test
  @Order(6)
  @DisplayName(
      "J6 A node asked to stop, as a rollout or a drain asks it, gives its open transactions no"
          + " time: five seconds on, while the node is still shutting down, they fail at commit"
          + " with CommitConflictException (DB-CLUSTER-20001 or 20000) and leave no row, as"
          + " after a loss")
  void openTransactionsOnADrainedNodeFail() throws Exception {
    Map<String, String> rows = new LinkedHashMap<>();
    Map<String, Outcome> outcomes = new LinkedHashMap<>();
    DistributedTransactionManager manager = Cluster.ORDER.newTransactionManager();
    try {
      List<DistributedTransaction> open = new ArrayList<>();
      for (int i = 0; i < 16; i++) {
        String orderId = Ids.next("j6-order");
        String itemId = Ids.next("j6-item");
        DistributedTransaction tx = manager.begin();
        tx.insert(MicroserviceTransactionIT.order(orderId));
        tx.insert(MicroserviceTransactionIT.stock(itemId, 1));
        open.add(tx);
        rows.put(orderId, itemId);
      }

      String drained = Kube.drainTheOtherNode();
      TimeUnit.SECONDS.sleep(5);
      List<String> orderIds = new ArrayList<>(rows.keySet());
      for (int i = 0; i < open.size(); i++) {
        try {
          open.get(i).commit();
          outcomes.put(orderIds.get(i), Outcome.COMMITTED);
        } catch (Exception e) {
          outcomes.put(orderIds.get(i), Outcome.FAILED);
          assertThat(e)
              .as("the node that stays answers for the one that held the transaction")
              .isInstanceOf(CommitConflictException.class)
              .hasMessageMatching("(?s).*DB-CLUSTER-2000[01].*");
        }
      }
      assertThat(Kube.exists(drained))
          .as("the drained node was still shutting down when the commits were sent")
          .isTrue();
      System.out.println(
          "J6 outcomes of the sixteen open transactions: " + count(outcomes)
              + "; the drained node was gone " + Kube.secondsUntilGone(drained) + " s later");
      assertThat(outcomes.values())
          .as("sixteen transactions spread over two nodes: some were on each")
          .contains(Outcome.COMMITTED, Outcome.FAILED);
    } finally {
      manager.close();
      Kube.awaitTwoNodes();
    }
    awaitBothNodes();
    assertAllOrNothing(rows, outcomes);
  }

  @Test
  @Order(7)
  @DisplayName(
      "J7 Eight streams of commits through one node while the other is drained: the commits go"
          + " on without a gap of ten seconds, the transactions that fail say DB-CLUSTER-20001"
          + " or 20000 and leave no row, and no transaction is half applied")
  void commitsInFlightWhenANodeIsDrained() throws Exception {
    Disturbed streams;
    try {
      streams = streams("j7", Kube::drainTheOtherNode, 100);
    } finally {
      Kube.awaitTwoNodes();
    }
    System.out.println("J7 streams: " + streams.summary());
    awaitBothNodes();
    assertThat(streams.failures)
        .as("what the failed transactions said")
        .allSatisfy(failure -> assertThat(failure).containsPattern("DB-CLUSTER-2000[01]"));
    assertThat(streams.outcomes.values()).as("no commit of unknown status").doesNotContain(Outcome.UNKNOWN);
    assertThat(streams.committedAfter()).as("commits after the drain began").isPositive();
    assertThat(streams.longestGapMillis()).as("longest time between two successful commits, ms").isLessThan(10_000);
    assertAllOrNothing(streams.rows, streams.outcomes);
  }

  @Test
  @Order(8)
  @DisplayName(
      "J8 When the database server crashes and starts again, no node restarts, the commits go on"
          + " within a minute, a transaction caught by the crash fails or succeeds late, and"
          + " no transaction is half applied")
  void commitsInFlightWhenTheDatabaseIsLost() throws Exception {
    int restartsBefore = Kube.nodeRestarts();
    Disturbed streams;
    try {
      streams = streams("j8", Kube::loseTheDatabase, 60);
    } finally {
      Kube.awaitTheDatabase();
    }
    System.out.println("J8 streams: " + streams.summary());
    awaitBothNodes();
    assertThat(Kube.nodeRestarts()).as("restarts of the two nodes' containers").isEqualTo(restartsBefore);
    assertThat(streams.committedAfter()).as("commits after the crash").isPositive();
    assertThat(streams.longestGapMillis()).as("longest time between two successful commits, ms").isLessThan(60_000);
    assertAllOrNothing(streams.rows, streams.outcomes);
  }

  @Test
  @Order(9)
  @DisplayName(
      "J9 While the two nodes cannot reach each other for 45 seconds and Kubernetes still lists"
          + " both, no commit fails: all eight streams come to wait, for more than 30 seconds,"
          + " and go on when the network is back, with nothing lost or half applied")
  void commitsInFlightWhenTheNodesAreSplit() throws Exception {
    Disturbed streams;
    try {
      streams =
          streams(
              "j9",
              () -> {
                Kube.splitTheNodes();
                TimeUnit.SECONDS.sleep(45);
                Kube.healTheNodes();
              },
              45);
    } finally {
      try {
        Kube.healTheNodes();
      } catch (AssertionError alreadyHealed) {
        // the rule is gone
      }
    }
    System.out.println("J9 streams: " + streams.summary());
    awaitBothNodes();
    assertThat(streams.outcomes.values())
        .as("every transaction of the streams")
        .containsOnly(Outcome.COMMITTED);
    assertThat(streams.longestGapMillis()).as("longest time between two successful commits, ms").isGreaterThan(30_000);
    assertThat(streams.committedAfter()).as("commits after the network was back").isPositive();
    assertAllOrNothing(streams.rows, streams.outcomes);
  }

  /** Eight streams of commits through the order service's node, and what happened to each. */
  private static final class Disturbed {
    final Map<String, String> rows = new LinkedHashMap<>();
    final Map<String, Outcome> outcomes = new LinkedHashMap<>();
    final List<long[]> commits = new ArrayList<>(); // {began, ended, outcome ordinal}
    /** What each failed transaction said: the exception and the first line of its message. */
    final Set<String> failures = ConcurrentHashMap.newKeySet();
    long disturbedAt;
    long doneAt;

    long longestGapMillis() {
      long longestGap = 0;
      long last = 0;
      for (long[] commit : commits) {
        if (commit[2] == Outcome.COMMITTED.ordinal()) {
          if (last != 0) {
            longestGap = Math.max(longestGap, commit[1] - last);
          }
          last = commit[1];
        }
      }
      return TimeUnit.NANOSECONDS.toMillis(longestGap);
    }

    long committedAfter() {
      return commits.stream()
          .filter(commit -> commit[0] > doneAt && commit[2] == Outcome.COMMITTED.ordinal())
          .count();
    }

    String summary() {
      long longestGap = 0;
      long last = 0;
      long slowest = 0;
      for (long[] commit : commits) {
        slowest = Math.max(slowest, commit[1] - commit[0]);
        if (commit[2] == Outcome.COMMITTED.ordinal()) {
          if (last != 0) {
            longestGap = Math.max(longestGap, commit[1] - last);
          }
          last = commit[1];
        }
      }
      Map<Outcome, Long> before = new EnumMap<>(Outcome.class);
      Map<Outcome, Long> during = new EnumMap<>(Outcome.class);
      Map<Outcome, Long> after = new EnumMap<>(Outcome.class);
      for (long[] commit : commits) {
        Map<Outcome, Long> bucket = commit[1] < disturbedAt ? before : commit[0] > doneAt ? after : during;
        bucket.merge(Outcome.values()[(int) commit[2]], 1L, Long::sum);
      }
      return "before " + before + ", around the disturbance " + during + ", after " + after
          + "; longest time between two successful commits " + TimeUnit.NANOSECONDS.toMillis(longestGap)
          + " ms; slowest transaction " + TimeUnit.NANOSECONDS.toMillis(slowest) + " ms";
    }
  }

  private interface Disturbance {
    void run() throws Exception;
  }

  /**
   * Runs eight streams of two-row transactions through the order service's node, causes the
   * disturbance three seconds in, and keeps the streams running for the given seconds after it.
   */
  private static Disturbed streams(String tag, Disturbance disturbance, int secondsAfter) throws Exception {
    Disturbed result = new Disturbed();
    AtomicBoolean stop = new AtomicBoolean();
    DistributedTransactionManager manager = Cluster.ORDER.newTransactionManager();
    Runnable stream =
        () -> {
          while (!stop.get()) {
            String orderId = Ids.next(tag + "-order");
            String itemId = Ids.next(tag + "-item");
            Outcome outcome = Outcome.FAILED;
            long began = System.nanoTime();
            try {
              DistributedTransaction tx = manager.begin();
              tx.insert(MicroserviceTransactionIT.order(orderId));
              tx.insert(MicroserviceTransactionIT.stock(itemId, 1));
              outcome = commit(tx, result.failures);
            } catch (Exception e) {
              result.failures.add("before commit: " + e.getClass().getSimpleName() + ": "
                  + String.valueOf(e.getMessage()).split("\\R")[0]);
            }
            synchronized (result) {
              result.rows.put(orderId, itemId);
              result.outcomes.put(orderId, outcome);
              result.commits.add(new long[] {began, System.nanoTime(), outcome.ordinal()});
            }
            pause(5);
          }
        };
    List<Thread> writers = new ArrayList<>();
    for (int i = 0; i < 8; i++) {
      writers.add(new Thread(stream));
    }
    try {
      writers.forEach(Thread::start);
      TimeUnit.SECONDS.sleep(3);
      result.disturbedAt = System.nanoTime();
      disturbance.run();
      result.doneAt = System.nanoTime();
      TimeUnit.SECONDS.sleep(secondsAfter);
    } finally {
      stop.set(true);
      for (Thread writer : writers) {
        writer.join(TimeUnit.MINUTES.toMillis(3));
      }
      manager.close();
    }
    result.failures.forEach(failure -> FAILURES.add(tag + " " + failure.replaceAll("Transaction ID: .*", "")));
    return result;
  }

  private static Map<Outcome, Long> count(Map<String, Outcome> outcomes) {
    Map<Outcome, Long> counts = new EnumMap<>(Outcome.class);
    outcomes.values().forEach(outcome -> counts.merge(outcome, 1L, Long::sum));
    return counts;
  }

  private static Outcome commit(DistributedTransaction tx) {
    return commit(tx, FAILURES);
  }

  private static Outcome commit(DistributedTransaction tx, Set<String> failures) {
    try {
      tx.commit();
      return Outcome.COMMITTED;
    } catch (UnknownTransactionStatusException e) {
      return Outcome.UNKNOWN;
    } catch (Exception e) {
      failures.add(e.getClass().getSimpleName() + ": " + String.valueOf(e.getMessage()).split("\\R")[0]);
      try {
        tx.rollback();
      } catch (Exception ignored) {
        // the node that held it is gone
      }
      return Outcome.FAILED;
    }
  }

  /**
   * Reads every pair of rows through ScalarDB, which settles what an interrupted commit left: a
   * committed transaction has both rows, a failed one neither, and one of unknown status either
   * both or neither.
   */
  private static void assertAllOrNothing(Map<String, String> rows, Map<String, Outcome> outcomes)
      throws Exception {
    DistributedTransactionManager manager = Cluster.ORDER.newTransactionManager();
    try {
      for (Map.Entry<String, String> pair : rows.entrySet()) {
        Outcome outcome = outcomes.get(pair.getKey());
        DistributedTransaction tx = manager.begin();
        boolean order = tx.get(get(Cluster.ORDER_NS, "orders", "order_id", pair.getKey())).isPresent();
        boolean stock = tx.get(get(Cluster.INVENTORY_NS, "stock", "item_id", pair.getValue())).isPresent();
        tx.commit();
        assertThat(order).as("%s transaction: the order row and the stock row agree", outcome).isEqualTo(stock);
        if (outcome == Outcome.COMMITTED) {
          assertThat(order).as("a commit reported as successful is there").isTrue();
        } else if (outcome == Outcome.FAILED) {
          assertThat(order).as("a commit reported as failed left nothing").isFalse();
        }
      }
    } finally {
      manager.close();
    }
  }

  private static Get get(String namespace, String table, String column, String key) {
    return Get.newBuilder()
        .namespace(namespace)
        .table(table)
        .partitionKey(Key.ofText(column, key))
        .build();
  }

  /** Waits until a transaction commits through the given manager, for up to the given seconds. */
  private static void awaitCommit(DistributedTransactionManager manager, String what, int seconds)
      throws InterruptedException {
    Exception last = null;
    for (int attempt = 0; attempt < seconds; attempt++) {
      try {
        DistributedTransaction tx = manager.begin();
        tx.insert(MicroserviceTransactionIT.stock(Ids.next("j-after"), 1));
        tx.commit();
        return;
      } catch (Exception e) {
        last = e;
        TimeUnit.SECONDS.sleep(1);
      }
    }
    throw new IllegalStateException(
        "no transaction committed through " + what + " within " + seconds + " seconds", last);
  }

  /** The probes that follow need the replaced node: its CRUD endpoint and its frontend. */
  private static void awaitBothNodes() throws Exception {
    DistributedTransactionManager throughOther = Cluster.INVENTORY.newTransactionManager();
    try {
      awaitCommit(throughOther, "the node that replaced the lost one", 180);
    } finally {
      throughOther.close();
    }
    SQLException last = null;
    for (int attempt = 0; attempt < 60; attempt++) {
      try {
        Cluster.INVENTORY.postgres().close();
        return;
      } catch (SQLException e) {
        last = e;
        TimeUnit.SECONDS.sleep(1);
      }
    }
    throw new IllegalStateException("the replaced node's PostgreSQL frontend did not answer", last);
  }

  private static void pause(long millis) {
    try {
      TimeUnit.MILLISECONDS.sleep(millis);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
