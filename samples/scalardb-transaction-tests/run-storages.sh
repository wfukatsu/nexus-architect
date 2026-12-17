#!/usr/bin/env bash
# Runs the integration tests on storages other than SQLite, each in a container of its own that is
# removed afterwards. Needs Docker and python3; no account and no license.
#
#   ./run-storages.sh                        # all of them
#   ./run-storages.sh cassandra dynamodb     # some: postgresql | cassandra | dynamodb | blob-storage
#
# DynamoDB is DynamoDB Local and blob-storage is Azurite. Cosmos DB is not among them.
set -euo pipefail
cd "$(dirname "$0")"

name=scalardb-transaction-tests-storage
config="$PWD/build/storage.properties"
mkdir -p build
trap 'docker rm --force "$name" >/dev/null 2>&1 || true' EXIT

start() { docker run --detach --rm --name "$name" "$@" >/dev/null; }

# Prints the host port that Docker chose for a container port.
port() { docker port "$name" "$1/tcp" | head -1 | sed 's/.*://'; }

# Runs a command until it succeeds, for at most three minutes.
wait_until() {
  for _ in $(seq 1 90); do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  echo "the container did not become ready. Its last log lines:" >&2
  docker logs "$name" 2>&1 | tail -20 >&2
  return 1
}

# Creates the blob container, which ScalarDB expects to exist.
create_blob_container() {
  python3 - "$@" <<'PY'
import base64, email.utils, hashlib, hmac, sys, urllib.request
port, account, key, container = sys.argv[1:]
date, version = email.utils.formatdate(usegmt=True), "2021-08-06"
to_sign = "PUT" + "\n" * 12 + f"x-ms-date:{date}\nx-ms-version:{version}\n/{account}/{account}/{container}\nrestype:container"
signature = base64.b64encode(hmac.new(base64.b64decode(key), to_sign.encode(), hashlib.sha256).digest()).decode()
urllib.request.urlopen(urllib.request.Request(
    f"http://127.0.0.1:{port}/{account}/{container}?restype=container", method="PUT",
    headers={"x-ms-date": date, "x-ms-version": version, "Content-Length": "0",
             "Authorization": f"SharedKey {account}:{signature}"}))
PY
}

prepare() {
  case "$1" in
    postgresql)
      start --publish 127.0.0.1::5432 --env POSTGRES_PASSWORD=postgres postgres:17
      # Over TCP: the server that initializes the database listens on its socket only.
      wait_until docker exec "$name" pg_isready --host 127.0.0.1 --username postgres
      cat >"$config" <<EOF
scalar.db.storage=jdbc
scalar.db.contact_points=jdbc:postgresql://127.0.0.1:$(port 5432)/postgres
scalar.db.username=postgres
scalar.db.password=postgres
EOF
      ;;
    cassandra)
      start --publish 127.0.0.1::9042 --env MAX_HEAP_SIZE=1G --env HEAP_NEWSIZE=200M cassandra:4.1
      wait_until docker exec "$name" cqlsh --execute 'SELECT release_version FROM system.local'
      cat >"$config" <<EOF
scalar.db.storage=cassandra
scalar.db.contact_points=127.0.0.1
scalar.db.contact_port=$(port 9042)
scalar.db.username=cassandra
scalar.db.password=cassandra
EOF
      ;;
    dynamodb)
      start --publish 127.0.0.1::8000 amazon/dynamodb-local:latest
      wait_until curl --silent "http://127.0.0.1:$(port 8000)/"
      cat >"$config" <<EOF
scalar.db.storage=dynamo
scalar.db.contact_points=us-east-1
scalar.db.username=local
scalar.db.password=local
scalar.db.dynamo.endpoint_override=http://127.0.0.1:$(port 8000)
EOF
      ;;
    blob-storage)
      local key
      key="$(printf 'a key for this container only' | base64)"
      start --publish 127.0.0.1::10000 --env "AZURITE_ACCOUNTS=local:$key" \
        mcr.microsoft.com/azure-storage/azurite:latest azurite-blob --blobHost 0.0.0.0 --skipApiVersionCheck
      wait_until create_blob_container "$(port 10000)" local "$key" scalardb
      cat >"$config" <<EOF
scalar.db.storage=blob-storage
scalar.db.contact_points=http://127.0.0.1:$(port 10000)/local/scalardb
scalar.db.username=local
scalar.db.password=$key
EOF
      ;;
  esac
}

if [ $# -eq 0 ]; then set -- postgresql cassandra dynamodb blob-storage; fi
for storage in "$@"; do
  case "$storage" in
    postgresql | cassandra | dynamodb | blob-storage) ;;
    *) echo "usage: ./run-storages.sh [postgresql|cassandra|dynamodb|blob-storage]..." >&2; exit 2 ;;
  esac
done

failed=""
for storage in "$@"; do
  echo "== $storage"
  docker rm --force "$name" >/dev/null 2>&1 || true
  prepare "$storage"
  if ! SCALARDB_TEST_CONFIG="$config" ./gradlew integrationTest --console=plain; then
    failed="$failed $storage"
  fi
done
if [ -n "$failed" ]; then
  echo "failed on:$failed" >&2
  exit 1
fi
