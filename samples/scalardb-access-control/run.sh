#!/usr/bin/env bash
# Start ScalarDB Cluster in Docker with authentication, authorization and attribute-based access
# control on, run every probe against it, write docs/scalardb-access-control-verification/<version>.md,
# and remove the containers.
#
#   op run --env-file license.env -- ./run.sh              # the version in gradle.properties
#   SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run.sh
#
# Needs in the environment (see license.env.example): SCALARDB_LICENSE_KEY and
# SCALARDB_LICENSE_CHECK_CERT_PEM, of a licence that includes the Enterprise Premium Option for
# attribute-based access control. Optional: SCALARDB_CLUSTER_IMAGE (image name without the tag),
# KEEP_CLUSTER=1 to leave the containers up.
set -euo pipefail
cd "$(dirname "$0")"

if [ -z "${SCALARDB_LICENSE_KEY:-}" ] || [ -z "${SCALARDB_LICENSE_CHECK_CERT_PEM:-}" ]; then
  echo "SCALARDB_LICENSE_KEY and SCALARDB_LICENSE_CHECK_CERT_PEM must be set; see license.env.example." >&2
  exit 2
fi

SCALARDB_VERSION="${SCALARDB_VERSION:-$(sed -n 's/^scalardbVersion=//p' gradle.properties)}"
SCALARDB_CLUSTER_IMAGE="${SCALARDB_CLUSTER_IMAGE:-ghcr.io/scalar-labs/scalardb-cluster-node-with-abac-byol-premium}"
# A certificate kept as one line carries its line breaks as the two characters \n, which is what
# a properties file wants; through the environment the node needs the real line breaks.
SCALARDB_LICENSE_CHECK_CERT_PEM="$(printf '%b' "$SCALARDB_LICENSE_CHECK_CERT_PEM")"
export SCALARDB_VERSION SCALARDB_CLUSTER_IMAGE SCALARDB_LICENSE_CHECK_CERT_PEM

down() {
  if [ "${KEEP_CLUSTER:-}" != "1" ]; then
    docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  fi
}

echo "== ScalarDB $SCALARDB_VERSION, $SCALARDB_CLUSTER_IMAGE"
trap down EXIT
# The probes create users, roles and policies, so every run starts from an empty database.
docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
docker compose up --detach --quiet-pull

id="$(docker compose ps --quiet scalardb-cluster)"
started=0
for _ in $(seq 1 90); do
  if docker logs "$id" 2>&1 | grep -q "node for main services started"; then
    started=1
    break
  fi
  if [ "$(docker inspect --format '{{.State.Running}}' "$id")" != "true" ]; then
    break
  fi
  sleep 2
done
if [ "$started" != 1 ]; then
  echo "scalardb-cluster did not start. Its last log lines:" >&2
  docker logs "$id" 2>&1 | tail -20 >&2
  exit 1
fi

# Group F applies what the toolkit's generator writes for example-design.json: the statements,
# with each password placeholder filled, and the tables they refer to.
tool=../../tools/lib/scalardb_access_control.py
mkdir -p build
python3 "$tool" . check file=example-design.json
python3 "$tool" . sql file=example-design.json | sed -E "s/'\\$\{[A-Z0-9_]+\}'/'pw'/" > build/generated-design.sql
python3 -c "import json; print('\n'.join(t['name'] for t in json.load(open('example-design.json'))['tables']))" > build/design-tables.txt

# The probes all run (a failing one is a finding); report.py turns the results into the verdict.
./gradlew probe --console=plain
python3 report.py "version=$SCALARDB_VERSION" "image=$SCALARDB_CLUSTER_IMAGE:$SCALARDB_VERSION"
