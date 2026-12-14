package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * The Kubernetes side of the two-node patterns. `run-k8s.sh` forwards each client's ports to one
 * pod of the deployment it uses, which stays up for the whole run; the probes that lose, drain or
 * cut off a node do it to the other pod of that deployment. On the shared pattern the inventory
 * service's ports lead to whichever other node is ready.
 */
final class Kube {

  /** A deployment of two pods: the label that selects them and the pod that is never touched. */
  record Workload(String deployment, String selector, String keptPod) {}

  private static final String CONTEXT = System.getenv("PROBE_KUBE_CONTEXT");

  /** The one cluster of the shared pattern. */
  static final Workload SHARED =
      new Workload(
          "scalardb-cluster-node",
          "app.kubernetes.io/app=scalardb-cluster",
          System.getenv("PROBE_KEPT_NODE_POD"));
  /** The separated pattern on Kubernetes: a cluster per service and the Transaction Coordinator. */
  static final Workload ORDER_CLUSTER =
      new Workload(
          "order-cluster-scalardb-cluster-node",
          "app.kubernetes.io/instance=order-cluster",
          System.getenv("PROBE_KEPT_ORDER_POD"));
  static final Workload INVENTORY_CLUSTER =
      new Workload(
          "inventory-cluster-scalardb-cluster-node",
          "app.kubernetes.io/instance=inventory-cluster",
          System.getenv("PROBE_KEPT_INVENTORY_POD"));
  static final Workload COORDINATOR =
      new Workload(
          "transaction-coordinator",
          "app=transaction-coordinator",
          System.getenv("PROBE_KEPT_COORDINATOR_POD"));

  private Kube() {}

  /** Removes the inventory service's node without notice, as a crash would. */
  static void loseTheOtherNode() throws Exception {
    loseTheOther(SHARED);
  }

  /** Removes the pod that no client is forwarded to, without notice, as a crash would. */
  static void loseTheOther(Workload workload) throws Exception {
    kubectl("delete", theOther(workload), "--grace-period=0", "--force");
  }

  /**
   * Asks the other node to stop, as a rollout or a node drain does: it gets SIGTERM and the grace
   * period of its pod. Returns at once; the node goes on shutting down.
   */
  static String drainTheOtherNode() throws Exception {
    String pod = theOther(SHARED);
    kubectl("delete", pod, "--wait=false");
    return pod;
  }

  /** Whether the pod is still there: a pod that was asked to stop is, until it has stopped. */
  static boolean exists(String pod) throws Exception {
    return kubectl("get", pod, "--ignore-not-found", "-o", "name").contains(pod);
  }

  /** Seconds until the pod is gone, counted from the call. */
  static long secondsUntilGone(String pod) throws Exception {
    long began = System.nanoTime();
    while (exists(pod)) {
      TimeUnit.MILLISECONDS.sleep(500);
    }
    return TimeUnit.NANOSECONDS.toSeconds(System.nanoTime() - began);
  }

  /** How often the containers of the shared cluster's two nodes have been started again. */
  static int nodeRestarts() throws Exception {
    int restarts = 0;
    for (String count :
        kubectl("get", "pods", "-l", SHARED.selector(), "-o",
            "jsonpath={range .items[*]}{.status.containerStatuses[0].restartCount}{\"\\n\"}{end}")) {
      restarts += Integer.parseInt(count);
    }
    return restarts;
  }

  /** Waits until the Deployment has replaced the lost node and its replacement is ready. */
  static void awaitTwoNodes() throws Exception {
    awaitTwo(SHARED);
  }

  static void awaitTwo(Workload workload) throws Exception {
    kubectl("rollout", "status", "deployment/" + workload.deployment(), "--timeout=300s");
    for (int attempt = 0; attempt < 150; attempt++) {
      // A pod that is being drained still counts until it is gone.
      if (kubectl("get", "pods", "-l", workload.selector(), "-o", "name").size() == 2
          && running(workload).size() == 2) {
        return;
      }
      TimeUnit.SECONDS.sleep(2);
    }
    throw new IllegalStateException("not two pods of " + workload.deployment() + " within five minutes");
  }

  /**
   * Stops the PostgreSQL server at once, without a checkpoint, as a crash would. The kubelet
   * starts the container again and the server recovers its data from the pod's volume.
   */
  static void loseTheDatabase() throws Exception {
    kubectl("exec", "deployment/backend", "--", "bash", "-c", "kill -QUIT 1");
  }

  static void awaitTheDatabase() throws Exception {
    for (int attempt = 0; attempt < 150; attempt++) {
      try {
        kubectl("exec", "deployment/backend", "--", "psql", "-U", "postgres", "-d", "scalardb", "-c", "select 1");
        return;
      } catch (AssertionError e) {
        TimeUnit.SECONDS.sleep(2);
      }
    }
    throw new IllegalStateException("the database did not answer within five minutes");
  }

  /**
   * Drops every packet between the two nodes of the shared cluster, both ways, on the Kubernetes
   * node they run on. Each node still reaches the database, the Kubernetes API and its clients.
   */
  static void splitTheNodes() throws Exception {
    betweenTheNodes("-I");
  }

  /** Lets the two nodes reach each other again. */
  static void healTheNodes() throws Exception {
    betweenTheNodes("-D");
  }

  private static void betweenTheNodes(String action) throws Exception {
    List<String> addresses =
        kubectl("get", "pods", "-l", SHARED.selector(), "-o",
            "jsonpath={range .items[*]}{.status.podIP}{\"\\n\"}{end}");
    assertThat(addresses).as("the addresses of the two nodes").hasSize(2);
    for (int from = 0; from < 2; from++) {
      run(List.of("minikube", "--profile", CONTEXT, "ssh", "--", "sudo", "iptables", action, "FORWARD",
          "-s", addresses.get(from), "-d", addresses.get(1 - from), "-j", "DROP"), 60);
    }
  }

  private static String theOther(Workload workload) throws Exception {
    List<String> others = running(workload);
    others.remove("pod/" + workload.keptPod());
    assertThat(others).as("one pod of %s beside %s", workload.deployment(), workload.keptPod()).hasSize(1);
    return others.get(0);
  }

  /** The pods of the workload that nobody has asked to stop. */
  private static List<String> running(Workload workload) throws Exception {
    List<String> pods = new ArrayList<>();
    for (String line :
        kubectl("get", "pods", "-l", workload.selector(), "--no-headers", "-o",
            "custom-columns=NAME:.metadata.name,STOPPING:.metadata.deletionTimestamp")) {
      String[] columns = line.split("\\s+");
      if (columns.length == 2 && columns[1].equals("<none>")) {
        pods.add("pod/" + columns[0]);
      }
    }
    return pods;
  }

  private static List<String> kubectl(String... args) throws Exception {
    List<String> command = new ArrayList<>(List.of("kubectl", "--context", CONTEXT));
    command.addAll(List.of(args));
    return run(command, 330);
  }

  private static List<String> run(List<String> command, int seconds) throws Exception {
    Process process = new ProcessBuilder(command).redirectErrorStream(true).start();
    List<String> lines = new ArrayList<>();
    try (BufferedReader reader =
        new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
      for (String line = reader.readLine(); line != null; line = reader.readLine()) {
        if (!line.isBlank() && !line.startsWith("Warning:")) {
          lines.add(line.trim());
        }
      }
    }
    String what = command.get(0) + " " + command.get(command.get(0).equals("kubectl") ? 3 : 1);
    assertThat(process.waitFor(seconds, TimeUnit.SECONDS)).as("%s finished", what).isTrue();
    assertThat(process.exitValue()).as("%s: %s", what, lines).isZero();
    return lines;
  }
}
