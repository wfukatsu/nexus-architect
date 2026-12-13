#!/usr/bin/env bash
# The two-node pattern: start one ScalarDB Cluster of two nodes on Kubernetes (membership needs the
# Kubernetes API, so Docker Compose cannot do this), run every probe against it with each service
# connected to a different node, write docs/scalardb-interface-verification/<version>-shared-2node.md,
# and delete the Kubernetes cluster.
#
#   op run --env-file license.env -- ./run-k8s.sh
#   SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run-k8s.sh
#
# It creates its own minikube profile and never uses another kube context; the current context of
# your kubeconfig is put back when it ends. Needs minikube, kubectl, helm and Docker, and in the
# environment SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM (see license.env.example).
# Optional: PROBE_KUBE_PROFILE (default nx-scalardb-probes), SCALARDB_CLUSTER_IMAGE (without the
# tag), KEEP_CLUSTER=1 to leave the profile up, and REUSE_CLUSTER=1 to probe the cluster a kept
# profile already runs without deploying it again (the license is then not needed: it is in the
# profile's Secret).
set -euo pipefail
cd "$(dirname "$0")"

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
NODES="app.kubernetes.io/app=scalardb-cluster"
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

echo "== ScalarDB $SCALARDB_VERSION, shared-2node pattern, $SCALARDB_CLUSTER_IMAGE"
deploy() {
  if ! minikube status --profile "$PROFILE" >/dev/null 2>&1; then
    minikube start --profile "$PROFILE" --driver=docker --cpus=4 --memory=5g --wait=all >/dev/null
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
  if docker image inspect "$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" >/dev/null 2>&1; then
    minikube --profile "$PROFILE" image load "$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" >/dev/null
  fi

  kube apply --filename cluster/k8s/backend.yaml >/dev/null
  # The license goes from the environment into a Secret through standard input: never an argument,
  # never a file. A certificate kept as one line carries its line breaks as the two characters \n.
  python3 -c 'import base64, json, os, sys
encode = lambda text: base64.b64encode(text.encode()).decode()
json.dump({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "scalardb-license"},
           "data": {"SCALARDB_LICENSE_KEY": encode(os.environ["SCALARDB_LICENSE_KEY"]),
                    "SCALARDB_LICENSE_CHECK_CERT_PEM":
                        encode(os.environ["SCALARDB_LICENSE_CHECK_CERT_PEM"].replace("\\n", "\n"))}},
          sys.stdout)' | kube apply --filename - >/dev/null
  kube rollout status deployment/backend --timeout=180s >/dev/null

  helm upgrade --install scalardb-cluster scalar-labs/scalardb-cluster --kube-context "$PROFILE" \
    --version "$chart" --values cluster/k8s/values.yaml \
    --set "scalardbCluster.image.repository=$SCALARDB_CLUSTER_IMAGE" \
    --set "scalardbCluster.image.tag=$SCALARDB_VERSION" >/dev/null
  if ! kube rollout status deployment/scalardb-cluster-node --timeout=600s >/dev/null; then
    echo "The two nodes did not become ready. Their last log lines:" >&2
    kube logs --selector "$NODES" --tail=20 --prefix >&2 || true
    exit 1
  fi
}

chart_of_release() {
  helm list --kube-context "$PROFILE" --filter '^scalardb-cluster$' --output json \
    | python3 -c 'import json, sys
for release in json.load(sys.stdin):
    print(release["chart"].rsplit("-", 1)[1])'
}
if [ "${REUSE_CLUSTER:-}" = "1" ]; then
  chart="$(chart_of_release)"
  [ -n "$chart" ] || { echo "REUSE_CLUSTER=1, but profile $PROFILE runs no scalardb-cluster release." >&2; exit 2; }
else
  deploy
fi

ready_nodes() {
  kube get pods --selector "$NODES" --output \
    jsonpath='{range .items[?(@.status.containerStatuses[0].ready==true)]}{.metadata.name}{"\n"}{end}'
}
kept="$(ready_nodes | head -1)"

# The order service reaches the node that stays for the whole run; the inventory service reaches
# whichever other node is ready, so its ports lead to the replacement after a probe loses a node.
kube port-forward "pod/$kept" 60053:60053 15432:5432 >/dev/null 2>&1 &
forwards="$forwards $!"
(
  while :; do
    other="$(ready_nodes | grep -v "^$kept\$" | head -1 || true)"
    if [ -n "$other" ]; then
      kube port-forward "pod/$other" 60054:60053 15433:5432 >/dev/null 2>&1 || true
    fi
    sleep 1
  done
) &
forwards="$forwards $!"
for _ in $(seq 1 60); do
  if nc -z localhost 15432 2>/dev/null && nc -z localhost 15433 2>/dev/null; then break; fi
  sleep 1
done

export PROBE_KUBE_CONTEXT="$PROFILE" PROBE_KEPT_NODE_POD="$kept"
export ORDER_GRPC_PORT=60053 ORDER_PG_PORT=15432 INVENTORY_GRPC_PORT=60054 INVENTORY_PG_PORT=15433
unset PROBE_PG_SSL

# The probes all run (a failing one is a finding); report.py turns the results into the verdict.
PROBE_TOPOLOGY=shared-2node ./gradlew probe --console=plain
python3 report.py "version=$SCALARDB_VERSION" topology=shared-2node \
  "image=$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" "chart=scalar-labs/scalardb-cluster $chart"
