#!/usr/bin/env bash
# The two-node patterns: start ScalarDB Cluster with two nodes per cluster on Kubernetes (membership
# needs the Kubernetes API, so Docker Compose cannot do this), run every probe against it, write
# docs/scalardb-interface-verification/<version>-<pattern>.md, and delete the Kubernetes cluster.
#
#   op run --env-file license.env -- ./run-k8s.sh                  # shared-2node
#   op run --env-file license.env -- ./run-k8s.sh separated-2node
#   SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run-k8s.sh
#
# shared-2node is one cluster of two nodes, each service connected to a different node.
# separated-2node is one cluster of two nodes per service and a Transaction Coordinator of two
# nodes; each client is connected to one node of what it uses, and the probes lose the other.
#
# It creates its own minikube profile and never uses another kube context; the current context of
# your kubeconfig is put back when it ends. Needs minikube, kubectl, helm and Docker, and in the
# environment SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM (see license.env.example).
# Optional: PROBE_KUBE_PROFILE (default nx-scalardb-probes), SCALARDB_CLUSTER_IMAGE and
# SCALARDB_COORDINATOR_IMAGE (without the tag), KEEP_CLUSTER=1 to leave the profile up, and
# REUSE_CLUSTER=1 to probe the cluster a kept profile already runs without deploying it again (the
# license is then not needed: it is in the profile's Secret), and PROBE_TESTS to run only the probe
# classes that match it, as in PROBE_TESTS='*MultiNodeIT' (the result file then holds only those).
set -euo pipefail
cd "$(dirname "$0")"

pattern="${1:-shared-2node}"
case "$pattern" in
  shared-2node) release=scalardb-cluster; memory=5g ;;
  separated-2node) release=order-cluster; memory=6g ;;
  *) echo "usage: ./run-k8s.sh [shared-2node|separated-2node]" >&2; exit 2 ;;
esac

if [ "${REUSE_CLUSTER:-}" != "1" ] \
  && { [ -z "${SCALARDB_LICENSE_KEY:-}" ] || [ -z "${SCALARDB_LICENSE_CHECK_CERT_PEM:-}" ]; }; then
  echo "SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM must be set; see license.env.example." >&2
  exit 2
fi
for tool in minikube kubectl helm docker python3; do
  command -v "$tool" >/dev/null || { echo "run-k8s.sh needs $tool on PATH." >&2; exit 2; }
done

PROFILE="${PROBE_KUBE_PROFILE:-nx-scalardb-probes}"
SCALARDB_VERSION="${SCALARDB_VERSION:-$(sed -n 's/^scalardbVersion=//p' gradle.properties)}"
SCALARDB_CLUSTER_IMAGE="${SCALARDB_CLUSTER_IMAGE:-ghcr.io/scalar-labs/scalardb-cluster-node-byol-premium}"
SCALARDB_COORDINATOR_IMAGE="${SCALARDB_COORDINATOR_IMAGE:-ghcr.io/scalar-labs/scalardb-transaction-coordinator-node}"
kube() { kubectl --context "$PROFILE" "$@"; }

previous_context="$(kubectl config current-context 2>/dev/null || true)"
forwards=""
cleanup() {
  for pid in $forwards; do
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
  if [ "${KEEP_CLUSTER:-}" != "1" ]; then
    minikube delete --profile "$PROFILE" >/dev/null 2>&1 || true
  fi
  if [ -n "$previous_context" ] && [ "$previous_context" != "$PROFILE" ]; then
    kubectl config use-context "$previous_context" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

# Installs one release of the scalardb-cluster chart and waits for its two nodes.
install_cluster() {
  local name="$1" values="$2" deployment="$3"
  helm upgrade --install "$name" scalar-labs/scalardb-cluster --kube-context "$PROFILE" \
    --version "$chart" --values "$values" \
    --set "scalardbCluster.image.repository=$SCALARDB_CLUSTER_IMAGE" \
    --set "scalardbCluster.image.tag=$SCALARDB_VERSION" >/dev/null
  if ! kube rollout status "deployment/$deployment" --timeout=600s >/dev/null; then
    echo "The two nodes of $name did not become ready. Their last log lines:" >&2
    kube logs --selector "app.kubernetes.io/instance=$name" --tail=20 --prefix >&2 || true
    exit 1
  fi
}

echo "== ScalarDB $SCALARDB_VERSION, $pattern pattern, $SCALARDB_CLUSTER_IMAGE"
deploy() {
  if ! minikube status --profile "$PROFILE" >/dev/null 2>&1; then
    minikube start --profile "$PROFILE" --driver=docker --cpus=4 --memory="$memory" --wait=all >/dev/null
  fi

  # The chart whose application version is this ScalarDB version.
  helm repo add scalar-labs https://scalar-labs.github.io/helm-charts >/dev/null 2>&1 || true
  helm repo update scalar-labs >/dev/null
  chart="$(helm search repo scalar-labs/scalardb-cluster --versions --output json \
    | python3 -c 'import json, sys
for chart in json.load(sys.stdin):
    if chart["name"] == "scalar-labs/scalardb-cluster" and chart["app_version"] == sys.argv[1]:
        print(chart["version"]); break' "$SCALARDB_VERSION")"
  if [ -z "$chart" ]; then
    echo "No scalar-labs/scalardb-cluster chart has application version $SCALARDB_VERSION." >&2
    exit 2
  fi

  # An image this machine already holds is copied in, which also serves an image kept in a private registry.
  images="$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION"
  [ "$pattern" = separated-2node ] && images="$images $SCALARDB_COORDINATOR_IMAGE:$SCALARDB_VERSION"
  for image in $images; do
    if docker image inspect "$image" >/dev/null 2>&1; then
      minikube --profile "$PROFILE" image load "$image" >/dev/null
    fi
  done

  # The license goes from the environment into a Secret through standard input: never an argument,
  # never a file. A certificate kept as one line carries its line breaks as the two characters \n.
  python3 -c 'import base64, json, os, sys
encode = lambda text: base64.b64encode(text.encode()).decode()
json.dump({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "scalardb-license"},
           "data": {"SCALARDB_LICENSE_KEY": encode(os.environ["SCALARDB_LICENSE_KEY"]),
                    "SCALARDB_LICENSE_CHECK_CERT_PEM":
                        encode(os.environ["SCALARDB_LICENSE_CHECK_CERT_PEM"].replace("\\n", "\n"))}},
          sys.stdout)' | kube apply --filename - >/dev/null

  if [ "$pattern" = shared-2node ]; then
    kube apply --filename cluster/k8s/backend.yaml >/dev/null
    kube rollout status deployment/backend --timeout=180s >/dev/null
    install_cluster scalardb-cluster cluster/k8s/values.yaml scalardb-cluster-node
  else
    kube apply --filename cluster/k8s-separated/backend.yaml >/dev/null
    kube rollout status deployment/backend --timeout=180s >/dev/null
    install_cluster order-cluster cluster/k8s-separated/order-values.yaml order-cluster-scalardb-cluster-node
    install_cluster inventory-cluster cluster/k8s-separated/inventory-values.yaml inventory-cluster-scalardb-cluster-node
    # The Coordinator image is published for linux/amd64 only as of 3.20.2; an arm64 host runs it
    # under emulation, which is why it gets ten minutes to start.
    sed "s|ghcr.io/scalar-labs/scalardb-transaction-coordinator-node:SCALARDB_VERSION|$SCALARDB_COORDINATOR_IMAGE:$SCALARDB_VERSION|" \
      cluster/k8s-separated/transaction-coordinator.yaml | kube apply --filename - >/dev/null
    if ! kube rollout status deployment/transaction-coordinator --timeout=600s >/dev/null; then
      echo "The Transaction Coordinator did not become ready. Its last log lines:" >&2
      kube logs --selector app=transaction-coordinator --tail=20 --prefix >&2 || true
      exit 1
    fi
  fi
}

chart_of_release() {
  helm list --kube-context "$PROFILE" --filter "^$release\$" --output json \
    | python3 -c 'import json, sys
for release in json.load(sys.stdin):
    print(release["chart"].rsplit("-", 1)[1])'
}
if [ "${REUSE_CLUSTER:-}" = "1" ]; then
  chart="$(chart_of_release)"
  [ -n "$chart" ] || { echo "REUSE_CLUSTER=1, but profile $PROFILE runs no $release release." >&2; exit 2; }
else
  deploy
fi

ready_pods() {
  kube get pods --selector "$1" --output \
    jsonpath='{range .items[?(@.status.containerStatuses[0].ready==true)]}{.metadata.name}{"\n"}{end}'
}
# Forwards loopback ports to one pod for the whole run.
forward() {
  local pod="$1"; shift
  kube port-forward "pod/$pod" "$@" >/dev/null 2>&1 &
  forwards="$forwards $!"
}

unset PROBE_PG_SSL ORDER_DB_PORT INVENTORY_DB_PORT COORDINATOR_DB_PORT
export PROBE_KUBE_CONTEXT="$PROFILE"
if [ "$pattern" = shared-2node ]; then
  NODES="app.kubernetes.io/app=scalardb-cluster"
  kept="$(ready_pods "$NODES" | head -1)"
  # The order service reaches the node that stays for the whole run; the inventory service reaches
  # whichever other node is ready, so its ports lead to the replacement after a probe loses a node.
  forward "$kept" 60053:60053 15432:5432
  (
    while :; do
      other="$(ready_pods "$NODES" | grep -v "^$kept\$" | head -1 || true)"
      if [ -n "$other" ]; then
        kube port-forward "pod/$other" 60054:60053 15433:5432 >/dev/null 2>&1 || true
      fi
      sleep 1
    done
  ) &
  forwards="$forwards $!"
  wait_ports="15432 15433"
  export PROBE_KEPT_NODE_POD="$kept"
  export ORDER_GRPC_PORT=60053 ORDER_PG_PORT=15432 INVENTORY_GRPC_PORT=60054 INVENTORY_PG_PORT=15433
else
  # Each client reaches one pod of what it uses, and that pod stays for the whole run: a load
  # balancer would stand here in a real deployment. The probes lose the other pod.
  order="$(ready_pods app.kubernetes.io/instance=order-cluster | head -1)"
  inventory="$(ready_pods app.kubernetes.io/instance=inventory-cluster | head -1)"
  coordinator="$(ready_pods app=transaction-coordinator | head -1)"
  forward "$order" 60063:60053 15433:5432
  forward "$inventory" 60073:60053 15434:5432
  forward "$coordinator" 60065:60055
  wait_ports="15433 15434 60065"
  export PROBE_KEPT_ORDER_POD="$order" PROBE_KEPT_INVENTORY_POD="$inventory"
  export PROBE_KEPT_COORDINATOR_POD="$coordinator"
  export ORDER_GRPC_PORT=60063 ORDER_PG_PORT=15433 INVENTORY_GRPC_PORT=60073 INVENTORY_PG_PORT=15434
  export COORDINATOR_PORT=60065
fi
for _ in $(seq 1 60); do
  open=1
  for port in $wait_ports; do nc -z localhost "$port" 2>/dev/null || open=0; done
  [ "$open" = 1 ] && break
  sleep 1
done

# The probes all run (a failing one is a finding); report.py turns the results into the verdict.
# shellcheck disable=SC2086
PROBE_TOPOLOGY="$pattern" ./gradlew probe --console=plain ${PROBE_TESTS:+--tests "$PROBE_TESTS"}
python3 report.py "version=$SCALARDB_VERSION" "topology=$pattern" \
  "image=$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" "chart=scalar-labs/scalardb-cluster $chart"
