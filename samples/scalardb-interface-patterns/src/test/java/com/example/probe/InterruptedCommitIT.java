package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * H1-H2. A commit that loses one participant cluster, or the Transaction Coordinator. Each probe
 * stops a container after both branches ended and before the commit, then starts it again and
 * reads both services. Separated clusters only: they stop containers of the stack `run.sh` started.
 */
@DisplayName("H. A participant cluster or the Transaction Coordinator lost before the commit")
class InterruptedCommitIT {

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.SEPARATED, "runs on the separated-cluster pattern only");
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
  private static void awaitCrossClusterCommit() throws InterruptedException {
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

  private static String containerOf(String service) throws Exception {
    List<String> names = docker("ps", "--filter", "name=" + service, "--format", "{{.Names}}");
    assertThat(names).as("one running container of %s", service).hasSize(1);
    return names.get(0);
  }

  private static List<String> docker(String... args) throws Exception {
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
