package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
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
 * L1-L3. The separated pattern with two nodes per cluster and two Transaction Coordinator nodes,
 * on Kubernetes. Each client reaches one node of what it uses; L2 and L3 delete the other pod of a
 * participant cluster, or of the Coordinator, while cross-service transactions commit. The
 * separated-2node pattern only.
 */
@DisplayName("L. Separated clusters of two nodes each, and a Transaction Coordinator of two")
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class SeparatedMultiNodeIT {

  private enum Outcome {
    COMMITTED,
    FAILED,
    UNKNOWN
  }

  /** What a failed transaction told its caller, for the run's output. */
  private static final Set<String> FAILURES = ConcurrentHashMap.newKeySet();

  @AfterAll
  static void printFailures() {
    FAILURES.forEach(failure -> System.out.println("L a failed transaction said: " + failure));
  }

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.SEPARATED && Cluster.KUBERNETES, "runs on the separated-2node pattern only");
    Cluster.ensureSchema();
  }

  @Test
  @Order(1)
  @DisplayName(
      "L1 Cross-service transactions commit through one node of each cluster and one"
          + " Transaction Coordinator node, whichever nodes hold them")
  void transactionsCommitAcrossTheNodes() throws Exception {
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      // Sixteen rounds, so that the transactions do not all happen to live on the same nodes.
      for (int round = 0; round < 16; round++) {
        String orderId = Ids.next("l1-order");
        String itemId = Ids.next("l1-item");
        assertThat(transact(orderService, inventoryService, orderId, itemId)).isEqualTo(Outcome.COMMITTED);
        assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isPresent();
        assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
      }
    } finally {
      orderService.close();
      inventoryService.close();
    }
  }

  @Test
  @Order(2)
  @DisplayName(
      "L2 Eight streams of cross-service transactions while one node of a participant cluster is"
          + " lost: every commit reported as successful is there in full, no transaction is half"
          + " applied, and the commits go on")
  void aParticipantNodeLost() throws Exception {
    streamsWhileLosing(Kube.INVENTORY_CLUSTER, "l2");
  }

  @Test
  @Order(3)
  @DisplayName(
      "L3 Eight streams of cross-service transactions while one Transaction Coordinator node is"
          + " lost: every commit reported as successful is there in full, no transaction is half"
          + " applied, and the commits go on")
  void aCoordinatorNodeLost() throws Exception {
    streamsWhileLosing(Kube.COORDINATOR, "l3");
  }

  private static void streamsWhileLosing(Kube.Workload workload, String tag) throws Exception {
    Map<String, String> rows = new LinkedHashMap<>();
    Map<String, Outcome> outcomes = new LinkedHashMap<>();
    List<Long> committedAt = new ArrayList<>();
    AtomicBoolean stop = new AtomicBoolean();
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    Runnable stream =
        () -> {
          while (!stop.get()) {
            String orderId = Ids.next(tag + "-order");
            String itemId = Ids.next(tag + "-item");
            Outcome outcome = transact(orderService, inventoryService, orderId, itemId);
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
    List<Thread> writers = new ArrayList<>();
    for (int i = 0; i < 8; i++) {
      writers.add(new Thread(stream));
    }
    long lostAt;
    try {
      writers.forEach(Thread::start);
      TimeUnit.SECONDS.sleep(5);
      lostAt = System.nanoTime();
      Kube.loseTheOther(workload);
      TimeUnit.SECONDS.sleep(30);
    } finally {
      stop.set(true);
      for (Thread writer : writers) {
        writer.join(TimeUnit.MINUTES.toMillis(3));
      }
      orderService.close();
      inventoryService.close();
      Kube.awaitTwo(workload);
    }

    long longestGap = 0;
    for (int i = 1; i < committedAt.size(); i++) {
      longestGap = Math.max(longestGap, committedAt.get(i) - committedAt.get(i - 1));
    }
    Map<Outcome, Long> counts = new EnumMap<>(Outcome.class);
    outcomes.values().forEach(outcome -> counts.merge(outcome, 1L, Long::sum));
    System.out.println(
        tag.toUpperCase() + " outcomes of the streams: " + counts + "; longest time between two"
            + " successful commits: " + TimeUnit.NANOSECONDS.toMillis(longestGap) + " ms");
    assertThat(committedAt.stream().filter(at -> at < lostAt).count()).as("commits before the loss").isPositive();
    assertThat(committedAt.stream().filter(at -> at > lostAt + TimeUnit.SECONDS.toNanos(15)).count())
        .as("commits later than fifteen seconds after the loss")
        .isPositive();

    int halfApplied = 0;
    int failedButThere = 0;
    for (Map.Entry<String, String> pair : rows.entrySet()) {
      Outcome outcome = outcomes.get(pair.getKey());
      boolean order = settled(Cluster.ORDER, "orders", "order_id", pair.getKey()).isPresent();
      boolean stock = settled(Cluster.INVENTORY, "stock", "item_id", pair.getValue()).isPresent();
      if (order != stock) {
        halfApplied++;
      }
      if (outcome == Outcome.COMMITTED) {
        assertThat(order && stock).as("a commit reported as successful is there in full").isTrue();
      } else if (outcome == Outcome.FAILED && (order || stock)) {
        failedButThere++;
      }
    }
    System.out.println(tag.toUpperCase() + " half applied: " + halfApplied + ", reported failed but there: " + failedButThere);
    assertThat(halfApplied).as("transactions with a row in one service only").isZero();
  }

  /** One cross-service transaction: an order and its stock row. */
  private static Outcome transact(
      GlobalTransactionManager orderService,
      GlobalTransactionManager inventoryService,
      String orderId,
      String itemId) {
    GlobalTransaction global;
    try {
      global = orderService.begin();
    } catch (Exception e) {
      note("begin", e);
      return Outcome.FAILED;
    }
    try {
      BranchTransaction orderBranch = orderService.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 1));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);
    } catch (Exception e) {
      note("a branch", e);
      try {
        global.rollback();
      } catch (Exception ignored) {
        // the node that held it may be gone
      }
      return Outcome.FAILED;
    }
    try {
      global.commit();
      return Outcome.COMMITTED;
    } catch (UnknownTransactionStatusException e) {
      note("commit", e);
      return Outcome.UNKNOWN;
    } catch (Exception e) {
      note("commit", e);
      try {
        global.rollback();
      } catch (Exception ignored) {
        // the node that held it may be gone
      }
      return Outcome.FAILED;
    }
  }

  private static void note(String step, Exception e) {
    FAILURES.add(step + ": " + e.getClass().getSimpleName() + ": "
        + String.valueOf(e.getMessage()).split("\\R")[0].replaceAll("[0-9a-f]{8}-[0-9a-f-]{27}", "<id>"));
  }

  /** Reads a row until the read stops failing: a record an interrupted commit left is settled by it. */
  private static Optional<?> settled(Cluster.Service service, String table, String keyColumn, String key)
      throws Exception {
    Exception last = null;
    for (int attempt = 0; attempt < 90; attempt++) {
      try {
        return service.committed(table, keyColumn, key);
      } catch (Exception e) {
        last = e;
        TimeUnit.SECONDS.sleep(1);
      }
    }
    throw new IllegalStateException("the row of " + key + " was not readable within 90 seconds", last);
  }

  private static void pause(long millis) {
    try {
      TimeUnit.MILLISECONDS.sleep(millis);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
