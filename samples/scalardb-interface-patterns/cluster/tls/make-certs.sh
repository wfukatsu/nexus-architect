#!/usr/bin/env bash
# Makes the throwaway certificates of the separated-tls pattern under cluster/tls/certs:
#   ca.pem                     the authority the nodes, the Coordinator and the probes trust
#   server.pem, server-key.pem one certificate for the three servers; it names the Compose services
#                              and scalardb.test, and deliberately not localhost
#   other-ca.pem               an authority that signed nothing, for the wrong-authority probe
#   rotated/server.pem, rotated/server-key.pem
#                              a second certificate and key from the same authority, with the same
#                              names: what a renewal hands the servers, for the rotation probe
# Nothing here is a secret worth keeping: the files are remade on every run and never committed.
set -euo pipefail
out="$(cd "$(dirname "$0")" && pwd)/certs"
rm -rf "$out"
mkdir -p "$out"
cd "$out"
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=probe-ca" \
  -keyout ca-key.pem -out ca.pem 2>/dev/null
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=other-ca" \
  -keyout other-ca-key.pem -out other-ca.pem 2>/dev/null
openssl req -newkey rsa:2048 -nodes -subj "/CN=scalardb.test" \
  -keyout server-key-pkcs1.pem -out server.csr 2>/dev/null
printf 'subjectAltName=DNS:scalardb.test,DNS:order-cluster,DNS:inventory-cluster,DNS:transaction-coordinator\n' > san.cnf
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca-key.pem -CAcreateserial -days 30 \
  -extfile san.cnf -out server.pem 2>/dev/null
# gRPC and the frontend both want an unencrypted PKCS#8 key
openssl pkcs8 -topk8 -nocrypt -in server-key-pkcs1.pem -out server-key.pem
mkdir rotated
openssl req -newkey rsa:2048 -nodes -subj "/CN=scalardb.test" \
  -keyout rotated-key-pkcs1.pem -out rotated.csr 2>/dev/null
openssl x509 -req -in rotated.csr -CA ca.pem -CAkey ca-key.pem -CAcreateserial -days 30 \
  -extfile san.cnf -out rotated/server.pem 2>/dev/null
openssl pkcs8 -topk8 -nocrypt -in rotated-key-pkcs1.pem -out rotated/server-key.pem
rm -f ca-key.pem other-ca-key.pem server-key-pkcs1.pem rotated-key-pkcs1.pem server.csr rotated.csr \
  san.cnf ca.srl
# The containers run as another user and read these through a read-only mount
chmod 644 ./*.pem rotated/*.pem
