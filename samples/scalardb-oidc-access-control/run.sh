#!/usr/bin/env bash
# For each deployment pattern: start Keycloak and ScalarDB Cluster in Docker with access control
# and OIDC on, run every probe against them, write
# docs/scalardb-access-control-verification/<version>-oidc-<pattern>.md, and remove the containers.
#
#   op run --env-file license.env -- ./run.sh              # both patterns, the version in gradle.properties
#   op run --env-file license.env -- ./run.sh separated    # one pattern: shared | separated
#   SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run.sh
#
# Needs in the environment (see license.env.example): SCALARDB_LICENSE_KEY and
# SCALARDB_LICENSE_CHECK_CERT_PEM, for a licence that includes the ABAC option. Optional:
# SCALARDB_CLUSTER_IMAGE and SCALARDB_COORDINATOR_IMAGE (image names without the tag),
# KEYCLOAK_VERSION, KEEP_CLUSTER=1 to leave the last pattern's containers up.
set -euo pipefail
cd "$(dirname "$0")"

if [ -z "${SCALARDB_LICENSE_KEY:-}" ] || [ -z "${SCALARDB_LICENSE_CHECK_CERT_PEM:-}" ]; then
  echo "SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM must be set; see license.env.example." >&2
  exit 2
fi

case "${1:-both}" in
  both) patterns="shared separated" ;;
  shared | separated) patterns="$1" ;;
  *) echo "usage: ./run.sh [shared|separated]" >&2; exit 2 ;;
esac

SCALARDB_VERSION="${SCALARDB_VERSION:-$(sed -n 's/^scalardbVersion=//p' gradle.properties)}"
SCALARDB_CLUSTER_IMAGE="${SCALARDB_CLUSTER_IMAGE:-ghcr.io/scalar-labs/scalardb-cluster-node-with-abac-byol-premium}"
KEYCLOAK_VERSION="${KEYCLOAK_VERSION:-26.2}"
# A certificate kept as one line carries its line breaks as the two characters \n, which is what
# a properties file wants; through the environment the node needs the real line breaks.
SCALARDB_LICENSE_CHECK_CERT_PEM="$(printf '%b' "$SCALARDB_LICENSE_CHECK_CERT_PEM")"
export SCALARDB_VERSION SCALARDB_CLUSTER_IMAGE SCALARDB_LICENSE_CHECK_CERT_PEM KEYCLOAK_VERSION

# Group I applies what the toolkit's generator writes for example-design.json: the statements,
# with each password placeholder filled by a fixture value, and the claims, which become the
# tokens of the realm's design-<profile> clients. The realm is built before Keycloak starts.
tool="../../tools/lib/scalardb_access_control.py"
mkdir -p build
python3 "$tool" . check file=example-design.json
python3 "$tool" . sql file=example-design.json | sed -E "s/'\\$\{[A-Z0-9_]+\}'/'pw'/" > build/generated-design.sql
python3 "$tool" . claims file=example-design.json > build/design-claims.json
python3 keycloak/make_realm.py claims=build/design-claims.json

compose() { docker compose --file "docker-compose.$pattern.yml" "$@"; }

down() {
  if [ "${KEEP_CLUSTER:-}" != "1" ]; then
    compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  fi
}

# Waits until a container's log shows the line that says its port is open.
wait_for() {
  local service="$1" line="$2" id
  id="$(compose ps --quiet "$service")"
  for _ in $(seq 1 120); do
    if docker logs "$id" 2>&1 | grep -q "$line"; then
      return 0
    fi
    if [ "$(docker inspect --format '{{.State.Running}}' "$id")" != "true" ]; then
      break
    fi
    sleep 2
  done
  echo "$service did not start ($line). Its last log lines:" >&2
  docker logs "$id" 2>&1 | tail -20 >&2
  return 1
}

# Waits until Keycloak serves the realm's discovery document on the published port.
wait_for_realm() {
  for _ in $(seq 1 120); do
    if curl --silent --fail --output /dev/null \
      "http://127.0.0.1:18089/realms/scalardb-probe/.well-known/openid-configuration"; then
      return 0
    fi
    sleep 2
  done
  echo "Keycloak did not serve the realm. Its last log lines:" >&2
  docker logs "$(compose ps --quiet keycloak)" 2>&1 | tail -20 >&2
  return 1
}

failed=0
for pattern in $patterns; do
  echo "== ScalarDB $SCALARDB_VERSION, $pattern pattern, $SCALARDB_CLUSTER_IMAGE, Keycloak $KEYCLOAK_VERSION"
  trap down EXIT
  compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  compose up --detach --quiet-pull

  wait_for_realm
  if [ "$pattern" = shared ]; then
    wait_for scalardb-cluster "PostgreSQL frontend listening"
  else
    wait_for order-cluster "PostgreSQL frontend listening"
    wait_for inventory-cluster "PostgreSQL frontend listening"
    wait_for transaction-coordinator "Transaction Coordinator node for main services started"
  fi

  # The probes all run (a failing one is a finding); report.py turns the results into the verdict.
  rm -rf build/test-results/probe
  PROBE_PATTERN="$pattern" ./gradlew probe --console=plain
  python3 report.py "version=$SCALARDB_VERSION" "pattern=$pattern" \
    "image=$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" "keycloak=$KEYCLOAK_VERSION" || failed=1
  down
  trap - EXIT
done
exit "$failed"
