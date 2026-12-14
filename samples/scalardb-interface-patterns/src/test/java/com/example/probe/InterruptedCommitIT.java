package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.exception.transaction.CrudConflictException;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * H1-H6. A commit that loses one participant cluster, or the Transaction Coordinator. H1 and H2
 * stop a container after both branches ended and before the commit. H3 to H6 lose it inside the
 * commit, at a chosen step: a lock in the database holds the commit there (see Backend) while the
 * container is killed. Each probe then starts the container again and reads both services.
 * Separated clusters only: they stop containers of the stack `run.sh` started.
 */
@DisplayName("H. A participant cluster or the Transaction Coordinator lost before or during the commit")
class InterruptedCommitIT {

  @BeforeAll
  static void schema() {
    assumeTrue(
        Cluster.SEPARATED && !Cluster.KUBERNETES,
        "runs on the separated-cluster patterns that Docker Compose starts");
    Cluster.ensureSchema();
  }

  @Test
  @DisplayName(
      "H1 A commit while one participant's cluster is down fails; after that cluster is back"
          + " neither service holds a row of the transaction, and the Transaction Coordinator"
          + " reaches it again without a restart")
  void aLostParticipantLeavesNoHalfAppliedState() throws Exception {
    String container = containerOf("inventory-cluster");
    String orderId = Ids.next("h1-order");
    String itemId = Ids.next("h1-item");
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      GlobalTransaction global = orderService.begin();
      BranchTransaction orderBranch = orderService.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 5));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);

      docker("stop", container);
      try {
        assertThatThrownBy(global::commit)
            .as("the Coordinator cannot prepare the branch on a cluster that is down")
            .isInstanceOf(Exception.class);
      } finally {
        docker("start", container);
      }
    } finally {
      orderService.close();
      inventoryService.close();
    }

    Optional<?> stock = awaitInventory(itemId);
    Optional<?> order = Cluster.ORDER.committed("orders", "order_id", orderId);
    assertThat(order.isPresent())
        .as("the two services agree: no order without its stock row, no stock row without its order")
        .isEqualTo(stock.isPresent());
    assertThat(order).as("the commit failed, so the order is not there").isEmpty();
    awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "H2 A commit while the Transaction Coordinator is down fails; after it is back neither"
          + " service holds a row of the transaction, and cross-service transactions commit"
          + " again without restarting a client or a cluster")
  void aLostCoordinatorLeavesNoHalfAppliedState() throws Exception {
    String container = containerOf("transaction-coordinator");
    String orderId = Ids.next("h2-order");
    String itemId = Ids.next("h2-item");
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      GlobalTransaction global = orderService.begin();
      BranchTransaction orderBranch = orderService.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 5));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);

      docker("stop", container);
      try {
        assertThatThrownBy(global::commit)
            .as("nothing can commit a global transaction but the Transaction Coordinator")
            .isInstanceOf(Exception.class);
      } finally {
        docker("start", container);
      }
      // The clients that met the outage are the ones that go on: no new manager is made.
      awaitCrossClusterCommit(orderService, inventoryService);
    } finally {
      orderService.close();
      inventoryService.close();
    }

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId))
        .as("the commit failed, so the order is not there")
        .isEmpty();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .as("nor is the stock row")
        .isEmpty();
  }

  /** The step at which a commit is held while a container is lost. */
  enum Step {
    /** Both participants hold prepared records; the Coordinator table says nothing yet. */
    PREPARED,
    /** The Coordinator table says committed; both participants' records are still prepared. */
    COMMIT_STATE_WRITTEN
  }

  /** One interrupted commit: what `commit()` told its caller and what the database held then. */
  record Interrupted(
      String orderId,
      String itemId,
      String transactionId,
      Exception failure,
      long millis,
      Optional<Integer> coordinatorState,
      Optional<Integer> orderRecord,
      Optional<Integer> stockRecord) {}

  @Test
  @DisplayName(
      "H3 A participant's cluster lost after both clusters prepared and before the commit state"
          + " is written: the Transaction Coordinator commits all the same, commit() returns"
          + " success, the other service's row is there at once and the lost cluster's row on"
          + " the first read after it is back")
  void aParticipantLostAfterPrepareDoesNotStopTheCommit() throws Exception {
    String container = containerOf("inventory-cluster");
    Interrupted tx;
    try {
      tx = interruptCommit(container, Step.PREPARED, false, "h3");
    } finally {
      docker("start", container);
    }
    assertCommittedWithoutTheLostParticipant(tx);
    awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "H4 The Transaction Coordinator lost after both clusters prepared, its write of the commit"
          + " state lost with it: commit() throws UnknownTransactionStatusException, a read of"
          + " either row fails with DB-CORE-20017 until the transaction expires, then each"
          + " cluster aborts it without the Coordinator and neither service holds a row")
  void theCoordinatorLostBeforeTheCommitStateAbortsTheTransaction() throws Exception {
    String container = containerOf("transaction-coordinator");
    try {
      Interrupted tx = interruptCommit(container, Step.PREPARED, true, "h4");
      assertThat(tx.failure())
          .as("the caller cannot tell whether the transaction committed")
          .isInstanceOf(UnknownTransactionStatusException.class);
      assertThat(tx.coordinatorState()).as("no commit state was written").isEmpty();
      assertThat(tx.orderRecord()).as("the order record is left prepared").contains(Backend.PREPARED);
      assertThat(tx.stockRecord()).as("the stock record is left prepared").contains(Backend.PREPARED);

      assertThatThrownBy(() -> Cluster.ORDER.committedByTheClusterAlone("orders", "order_id", tx.orderId()))
          .as("a prepared record of a transaction that is not settled yet cannot be read")
          .isInstanceOf(CrudConflictException.class)
          .hasMessageContaining("DB-CORE-20017");
      // The Coordinator is still down: the clusters settle the transaction between themselves.
      long from = System.nanoTime();
      Optional<?> order = awaitSettled(Cluster.ORDER, "orders", "order_id", tx.orderId());
      Optional<?> stock = awaitSettled(Cluster.INVENTORY, "stock", "item_id", tx.itemId());
      System.out.println(
          "H4 the rows were readable again "
              + TimeUnit.NANOSECONDS.toSeconds(System.nanoTime() - from)
              + " s after commit() threw");
      assertThat(order).as("the transaction was aborted: no order").isEmpty();
      assertThat(stock).as("and no stock row").isEmpty();
      assertThat(Backend.coordinatorState(tx.transactionId()))
          .as("the cluster that read the record wrote the aborted state")
          .contains(Backend.ABORTED);
    } finally {
      docker("start", container);
    }
    awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "H5 A participant's cluster lost after the commit state is written and before its record"
          + " is committed: commit() returns success, the other service's row is there at once"
          + " and the lost cluster's row on the first read after it is back")
  void aParticipantLostAfterTheCommitStateIsRecovered() throws Exception {
    String container = containerOf("inventory-cluster");
    Interrupted tx;
    try {
      tx = interruptCommit(container, Step.COMMIT_STATE_WRITTEN, false, "h5");
    } finally {
      docker("start", container);
    }
    assertCommittedWithoutTheLostParticipant(tx);
    awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "H6 The Transaction Coordinator lost after the commit state is written and before the"
          + " participants' records are all committed: commit() throws"
          + " UnknownTransactionStatusException, and both rows are there on the first read,"
          + " with the Coordinator still down")
  void theCoordinatorLostAfterTheCommitStateLeavesACommittedTransaction() throws Exception {
    String container = containerOf("transaction-coordinator");
    try {
      Interrupted tx = interruptCommit(container, Step.COMMIT_STATE_WRITTEN, false, "h6");
      assertThat(tx.failure())
          .as("the caller cannot tell whether the transaction committed")
          .isInstanceOf(UnknownTransactionStatusException.class);
      assertThat(tx.coordinatorState()).as("the commit state is written").contains(Backend.COMMITTED);
      assertThat(tx.stockRecord())
          .as("the Coordinator was lost before it told the inventory cluster to commit its record")
          .contains(Backend.PREPARED);

      assertThat(Cluster.INVENTORY.committedByTheClusterAlone("stock", "item_id", tx.itemId()))
          .as("the cluster that reads the prepared record commits it: the Coordinator table says so")
          .isPresent();
      assertThat(Cluster.ORDER.committedByTheClusterAlone("orders", "order_id", tx.orderId()))
          .as("and the order is there")
          .isPresent();
    } finally {
      docker("start", container);
    }
    awaitCrossClusterCommit();
  }

  /** H3 and H5: the commit went through although one participant's cluster was down for it. */
  private static void assertCommittedWithoutTheLostParticipant(Interrupted tx) throws Exception {
    assertThat(tx.failure()).as("commit() returned without an exception").isNull();
    assertThat(tx.coordinatorState()).as("the commit state is written").contains(Backend.COMMITTED);
    assertThat(tx.orderRecord())
        .as("the order record is committed while the inventory cluster is still down")
        .contains(Backend.COMMITTED);
    assertThat(tx.stockRecord())
        .as("the stock record is still prepared: its cluster was down for the commit")
        .contains(Backend.PREPARED);

    assertThat(awaitInventory(tx.itemId()))
        .as("the first read after the cluster is back commits the prepared record")
        .isPresent();
    assertThat(Cluster.ORDER.committed("orders", "order_id", tx.orderId())).isPresent();
  }

  /**
   * Runs one cross-service transaction up to `commit()`, holds the commit at the given step by
   * blocking the writes of the step after it, kills the container there and lets the commit go
   * on. With `loseTheStateWrite`, the Coordinator's waiting write of the commit state is ended
   * too, as when the Coordinator is lost before the database has the write. The container is
   * left stopped.
   */
  static Interrupted interruptCommit(
      String container, Step step, boolean loseTheStateWrite, String tag) throws Exception {
    String orderId = Ids.next(tag + "-order");
    String itemId = Ids.next(tag + "-item");
    ExecutorService executor = Executors.newSingleThreadExecutor();
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    try {
      GlobalTransaction global = orderService.begin();
      BranchTransaction orderBranch = orderService.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 5));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);

      Future<Optional<Exception>> commit;
      String transactionId;
      long started = System.nanoTime();
      Connection state = Backend.blockWrites("coordinator_db", "coordinator.state");
      try {
        commit =
            executor.submit(
                () -> {
                  try {
                    global.commit();
                    return Optional.empty();
                  } catch (Exception e) {
                    return Optional.of(e);
                  }
                });
        transactionId = Backend.awaitPrepared("inventory_db", "inventory_svc.stock", "item_id", itemId);
        Backend.awaitPrepared("order_db", "order_svc.orders", "order_id", orderId);
        assertThat(Backend.coordinatorState(transactionId))
            .as("the commit is held after prepare: the Coordinator table says nothing yet")
            .isEmpty();
        if (step == Step.PREPARED) {
          docker("kill", container);
          if (loseTheStateWrite) {
            assertThat(Backend.terminateLockWaiters("coordinator_db"))
                .as("the write of the commit state was waiting, and is ended")
                .isEqualTo(1);
          }
        } else {
          try (Connection orders = Backend.blockWrites("order_db", "order_svc.orders");
              Connection stock = Backend.blockWrites("inventory_db", "inventory_svc.stock")) {
            state.close();
            assertThat(Backend.awaitCoordinatorState(transactionId))
                .as("the commit state is written while both records are still prepared")
                .isEqualTo(Backend.COMMITTED);
            docker("kill", container);
          }
        }
      } finally {
        state.close();
      }
      Exception failure = commit.get(3, TimeUnit.MINUTES).orElse(null);
      long millis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - started);
      System.out.println(
          tag.toUpperCase() + " commit() "
              + (failure == null
                  ? "returned"
                  : "threw " + failure.getClass().getSimpleName() + " ("
                      + String.valueOf(failure.getMessage()).split("\\R")[0] + ")")
              + " after " + millis + " ms");
      return new Interrupted(
          orderId,
          itemId,
          transactionId,
          failure,
          millis,
          Backend.orUnreachable(() -> Backend.coordinatorState(transactionId)),
          Backend.orUnreachable(() -> Backend.recordState("order_db", "order_svc.orders", "order_id", orderId)),
          Backend.orUnreachable(
              () -> Backend.recordState("inventory_db", "inventory_svc.stock", "item_id", itemId)));
    } finally {
      executor.shutdownNow();
      orderService.close();
      inventoryService.close();
    }
  }

  /** Reads the row through its cluster alone until the read stops failing, for up to 90 seconds. */
  static Optional<?> awaitSettled(
      Cluster.Service service, String table, String keyColumn, String key) throws Exception {
    Exception last = null;
    for (int attempt = 0; attempt < 90; attempt++) {
      try {
        return service.committedByTheClusterAlone(table, keyColumn, key);
      } catch (Exception e) {
        last = e;
        TimeUnit.SECONDS.sleep(1);
      }
    }
    throw new IllegalStateException("the row of " + key + " was not readable within 90 seconds", last);
  }

  /** Waits up to five minutes until a cross-service transaction commits through these managers. */
  private static void awaitCrossClusterCommit(
      GlobalTransactionManager orderService, GlobalTransactionManager inventoryService)
      throws InterruptedException {
    Exception last = null;
    for (int attempt = 0; attempt < 100; attempt++) {
      try {
        GlobalTransaction global = orderService.begin();
        try {
          BranchTransaction branch = inventoryService.beginBranch(global.getId());
          branch.insert(MicroserviceTransactionIT.stock(Ids.next("h2-after"), 1));
          branch.end(BranchTransaction.Status.SUCCESS);
          global.commit();
          return;
        } catch (Exception e) {
          last = e;
          try {
            global.rollback();
          } catch (Exception ignored) {
            // the transaction may already be gone
          }
        }
      } catch (Exception e) {
        last = e;
      }
      TimeUnit.SECONDS.sleep(3);
    }
    throw new IllegalStateException(
        "no cross-cluster transaction committed within five minutes of the restart", last);
  }

  /**
   * The Transaction Coordinator has to find the restarted cluster again by itself; until it does,
   * a branch on that cluster fails with "Unable to resolve host". Waits up to five minutes, so the
   * probes that run after this one meet a working deployment.
   */
  static void awaitCrossClusterCommit() throws InterruptedException {
    Exception last = null;
    for (int attempt = 0; attempt < 100; attempt++) {
      GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
      GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
      try {
        GlobalTransaction global = orderService.begin();
        try {
          BranchTransaction branch = inventoryService.beginBranch(global.getId());
          branch.insert(MicroserviceTransactionIT.stock(Ids.next("h1-after"), 1));
          branch.end(BranchTransaction.Status.SUCCESS);
          global.commit();
          return;
        } catch (Exception e) {
          last = e;
          try {
            global.rollback();
          } catch (Exception ignored) {
            // the transaction may already be gone
          }
        }
      } catch (Exception e) {
        last = e;
      } finally {
        orderService.close();
        inventoryService.close();
      }
      TimeUnit.SECONDS.sleep(3);
    }
    throw new IllegalStateException(
        "no cross-cluster transaction committed within five minutes of the restart", last);
  }

  /** Reads the inventory row once its cluster answers again, for up to four minutes. */
  private static Optional<?> awaitInventory(String itemId) throws InterruptedException {
    Exception last = null;
    for (int attempt = 0; attempt < 120; attempt++) {
      try {
        Optional<?> row = Cluster.INVENTORY.committed("stock", "item_id", itemId);
        Cluster.INVENTORY.postgres().close(); // the probes that follow use the frontend too
        return row;
      } catch (Exception e) {
        last = e;
        TimeUnit.SECONDS.sleep(2);
      }
    }
    throw new IllegalStateException("the inventory cluster did not come back", last);
  }

  static String containerOf(String service) throws Exception {
    List<String> names = docker("ps", "--filter", "name=" + service, "--format", "{{.Names}}");
    assertThat(names).as("one running container of %s", service).hasSize(1);
    return names.get(0);
  }

  static List<String> docker(String... args) throws Exception {
    List<String> command = new ArrayList<>();
    command.add("docker");
    command.addAll(List.of(args));
    Process process = new ProcessBuilder(command).redirectErrorStream(true).start();
    List<String> lines = new ArrayList<>();
    try (BufferedReader reader =
        new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
      for (String line = reader.readLine(); line != null; line = reader.readLine()) {
        if (!line.isBlank()) {
          lines.add(line.trim());
        }
      }
    }
    assertThat(process.waitFor(120, TimeUnit.SECONDS)).as("docker %s finished", args[0]).isTrue();
    assertThat(process.exitValue()).as("docker %s: %s", args[0], lines).isZero();
    return lines;
  }
}
