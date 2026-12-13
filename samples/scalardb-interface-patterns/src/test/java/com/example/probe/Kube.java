package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * The Kubernetes side of the two-node pattern. `run-k8s.sh` forwards the order service's ports to
 * one node, which stays up for the whole run, and the inventory service's ports to whichever other
 * node is ready; the probes that lose a node lose that other one.
 */
final class Kube {

  private static final String CONTEXT = System.getenv("PROBE_KUBE_CONTEXT");
  private static final String KEPT_NODE = System.getenv("PROBE_KEPT_NODE_POD");
  private static final String NODES = "app.kubernetes.io/app=scalardb-cluster";

  private Kube() {}

  /** Removes the inventory service's node without notice, as a crash would. */
  static void loseTheOtherNode() throws Exception {
    List<String> others = new ArrayList<>(kubectl("get", "pods", "-l", NODES, "-o", "name"));
    others.remove("pod/" + KEPT_NODE);
    assertThat(others).as("one node beside %s", KEPT_NODE).hasSize(1);
    kubectl("delete", others.get(0), "--grace-period=0", "--force");
  }

  /** Waits until the Deployment has replaced the lost node and its replacement is ready. */
  static void awaitTwoNodes() throws Exception {
    kubectl("rollout", "status", "deployment/scalardb-cluster-node", "--timeout=300s");
  }

  private static List<String> kubectl(String... args) throws Exception {
    List<String> command = new ArrayList<>(List.of("kubectl", "--context", CONTEXT));
    command.addAll(List.of(args));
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
    assertThat(process.waitFor(330, TimeUnit.SECONDS)).as("kubectl %s finished", args[0]).isTrue();
    assertThat(process.exitValue()).as("kubectl %s: %s", args[0], lines).isZero();
    return lines;
  }
}
