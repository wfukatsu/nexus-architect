#!/usr/bin/env bash
# For each deployment pattern: start ScalarDB Cluster in Docker, run every probe against it,
# write docs/scalardb-interface-verification/<version>-<pattern>.md, and remove the containers.
#
#   op run --env-file license.env -- ./run.sh              # both patterns, the version in gradle.properties
#   op run --env-file license.env -- ./run.sh separated    # one pattern: shared | separated | separated-tls | separated-dbs
#   SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run.sh
#
#   PROBE_STACK=hibernate6 op run --env-file license.env -- ./run.sh shared   # on Spring Boot 3.5
#
# Needs in the environment (see license.env.example): SCALARDB_LICENSE_KEY and
# SCALARDB_LICENSE_CHECK_CERT_PEM. Optional: SCALARDB_CLUSTER_IMAGE and SCALARDB_COORDINATOR_IMAGE
# (image names without the tag), KEEP_CLUSTER=1 to leave the last pattern's containers up, and
# PROBE_STACK=hibernate6 to run the probes on Hibernate 6; the result file is then
# <version>-<pattern>-hibernate6.md.
set -euo pipefail
cd "$(dirname "$0")"

if [ -z "${SCALARDB_LICENSE_KEY:-}" ] || [ -z "${SCALARDB_LICENSE_CHECK_CERT_PEM:-}" ]; then
  echo "SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM must be set; see license.env.example." >&2
  exit 2
fi

case "${1:-both}" in
  both) patterns="shared separated" ;;
  all) patterns="shared separated separated-tls separated-dbs" ;;
  shared | separated | separated-tls | separated-dbs) patterns="$1" ;;
  *) echo "usage: ./run.sh [shared|separated|separated-tls|separated-dbs|all]" >&2; exit 2 ;;
esac

SCALARDB_VERSION="${SCALARDB_VERSION:-$(sed -n 's/^scalardbVersion=//p' gradle.properties)}"
SCALARDB_CLUSTER_IMAGE="${SCALARDB_CLUSTER_IMAGE:-ghcr.io/scalar-labs/scalardb-cluster-node-byol-premium}"
# A certificate kept as one line carries its line breaks as the two characters \n, which is what
# a properties file wants; through the environment the node needs the real line breaks.
SCALARDB_LICENSE_CHECK_CERT_PEM="$(printf '%b' "$SCALARDB_LICENSE_CHECK_CERT_PEM")"
export SCALARDB_VERSION SCALARDB_CLUSTER_IMAGE SCALARDB_LICENSE_CHECK_CERT_PEM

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
  for _ in $(seq 1 90); do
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

failed=0
for pattern in $patterns; do
  echo "== ScalarDB $SCALARDB_VERSION, $pattern pattern, $SCALARDB_CLUSTER_IMAGE"
  trap down EXIT
  compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  if [ "$pattern" = separated-tls ]; then
    cluster/tls/make-certs.sh
  fi
  compose up --detach --quiet-pull

  if [ "$pattern" = shared ]; then
    wait_for scalardb-cluster "PostgreSQL frontend listening"
    export ORDER_GRPC_PORT=60053 ORDER_PG_PORT=15432 INVENTORY_GRPC_PORT=60053 INVENTORY_PG_PORT=15432
  else
    wait_for order-cluster "PostgreSQL frontend listening"
    wait_for inventory-cluster "PostgreSQL frontend listening"
    wait_for transaction-coordinator "Transaction Coordinator node for main services started"
    export ORDER_GRPC_PORT=60063 ORDER_PG_PORT=15433 INVENTORY_GRPC_PORT=60073 INVENTORY_PG_PORT=15434
    export COORDINATOR_PORT=60065
  fi
  # Where the probes of groups H and K reach the database servers themselves.
  if [ "$pattern" = separated-dbs ]; then
    export ORDER_DB_PORT=15436 INVENTORY_DB_PORT=15437 COORDINATOR_DB_PORT=15438
  else
    unset ORDER_DB_PORT INVENTORY_DB_PORT COORDINATOR_DB_PORT
  fi
  if [ "$pattern" = separated-tls ]; then
    export PROBE_PG_SSL="sslmode=verify-ca&sslrootcert=cluster/tls/certs/ca.pem"
  else
    unset PROBE_PG_SSL
  fi

  # The probes all run (a failing one is a finding); report.py turns the results into the verdict.
  PROBE_TOPOLOGY="$pattern" ./gradlew probe --console=plain
  python3 report.py "version=$SCALARDB_VERSION" "topology=$pattern" \
    "image=$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION" ${PROBE_STACK:+"stack=$PROBE_STACK"} || failed=1
  down
  trap - EXIT
done
exit "$failed"
