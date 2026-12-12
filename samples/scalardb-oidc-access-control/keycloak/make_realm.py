#!/usr/bin/env python3
"""Writes keycloak/realm.json: one realm, one person, and one client per token shape the probes need.

    python3 keycloak/make_realm.py [claims=<file written by scalardb_access_control.py claims>]

With claims=, each token profile of that design becomes a client named design-<profile> whose
tokens carry exactly the claims the toolkit generated (probe group I).

Every client is public with the password grant, so a probe gets a token with one HTTP call. The
claims are hardcoded per client: which ScalarDB user the token maps to, and how far its
scalardb_abac claim narrows that user's tag. The password below is a fixture for a throwaway
local container, not a credential.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def claim(name, value, json_type="String"):
    return {"name": name, "protocol": "openid-connect", "protocolMapper": "oidc-hardcoded-claim-mapper",
            "config": {"claim.name": name, "claim.value": value, "jsonType.label": json_type,
                       "access.token.claim": "true", "id.token.claim": "false",
                       "userinfo.token.claim": "false"}}


def audience(value):
    return {"name": "audience", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
            "config": {"included.custom.audience": value, "access.token.claim": "true",
                       "id.token.claim": "false"}}


def abac(level, compartments_read=(), compartments_write=(), groups_read=(), groups_write=(), **extra):
    policy = {"level": dict({"max": level}, **extra.get("levels", {})),
              "compartments": {"read": list(compartments_read), "write": list(compartments_write)},
              "groups": {"read": list(groups_read), "write": list(groups_write)}}
    return claim("scalardb_abac", json.dumps({"policies": {"doc_policy": policy}}), "JSON")


def client(client_id, username="svc_user", aud="scalardb", abac_claim=None, at_jwt=True, lifespan=None):
    mappers = [audience(aud)]
    if username:
        mappers.append(claim("scalardb_username", username))
    if abac_claim:
        mappers.append(abac_claim)
    attributes = {"access.token.header.type.rfc9068": "true" if at_jwt else "false"}
    if lifespan:
        attributes["access.token.lifespan"] = str(lifespan)
    return {"clientId": client_id, "enabled": True, "publicClient": True,
            "directAccessGrantsEnabled": True, "standardFlowEnabled": False,
            "attributes": attributes, "protocolMappers": mappers,
            "defaultClientScopes": ["basic"], "optionalClientScopes": []}


FULL = dict(compartments_read=["HR", "FIN"], compartments_write=["HR", "FIN"],
            groups_read=["EU", "NA"], groups_write=["EU", "NA"])
CLIENTS = [
    # svc_user holds S, HR and FIN, EU and NA, all read-write. Each client narrows it differently.
    client("full", abac_claim=abac("S", **FULL)),
    client("eu-reader", abac_claim=abac("C", compartments_read=["HR"], groups_read=["EU"])),
    client("na-writer", abac_claim=abac("C", groups_read=["NA"], groups_write=["NA"])),
    client("fra-writer", abac_claim=abac("C", compartments_read=["HR"], compartments_write=["HR"],
                                         groups_read=["FRA"], groups_write=["FRA"],
                                         levels={"row": "C"})),
    client("level-only", abac_claim=abac("P")),
    client("no-abac-claim"),
    # eu_user holds C and EU read-only; this claim asks for S.
    client("excess-level", username="eu_user", abac_claim=abac("S", groups_read=["EU"])),
    client("excess-group", username="eu_user", abac_claim=abac("C", groups_read=["EU", "NA"])),
    client("eu-user", username="eu_user", abac_claim=abac("C", groups_read=["EU"])),
    client("write-not-in-read", abac_claim=abac("C", groups_write=["EU"])),
    # eu_user holds EU read-only; this claim asks to write it.
    client("write-readonly-group", username="eu_user", abac_claim=abac("C", groups_read=["EU"], groups_write=["EU"])),
    # A claim that is present and names no policy.
    client("empty-policies", abac_claim=claim("scalardb_abac", json.dumps({"policies": {}}), "JSON")),
    # Tokens that must not authenticate.
    client("wrong-audience", aud="another-api", abac_claim=abac("S", **FULL)),
    client("no-username-claim", username=None, abac_claim=abac("S", **FULL)),
    client("unknown-user", username="nobody", abac_claim=abac("S", **FULL)),
    client("as-superuser", username="admin", abac_claim=abac("S", **FULL)),
    client("as-userpass-user", username="pw_user", abac_claim=abac("S", **FULL)),
    client("plain-jwt-typ", at_jwt=False, abac_claim=abac("S", **FULL)),
    client("short-lived", abac_claim=abac("S", **FULL), lifespan=3),
    # Other ScalarDB users, for privileges and for the cross-service probes.
    client("rbac-reader", username="oidc_reader", abac_claim=abac("P")),
    client("order-svc", username="order_svc", abac_claim=abac("P")),
    client("inventory-svc", username="inventory_svc", abac_claim=abac("P")),
    client("dual-user", username="dual_user", abac_claim=abac("P")),
]

for argument in sys.argv[1:]:
    key, _, value = argument.partition("=")
    if key != "claims" or not value:
        sys.exit("make_realm.py takes claims=<file>, got: %s" % argument)
    with open(value, encoding="utf-8") as handle:
        for profile, token in sorted(json.load(handle).items()):
            mappers = [audience(token.pop("aud"))]
            for name, content in sorted(token.items()):
                if isinstance(content, str):
                    mappers.append(claim(name, content))
                else:
                    mappers.append(claim(name, json.dumps(content), "JSON"))
            generated = client("design-" + profile, username=None)
            generated["protocolMappers"] = mappers
            CLIENTS.append(generated)

REALM = {
    "realm": "scalardb-probe", "enabled": True, "sslRequired": "none",
    "accessTokenLifespan": 600,
    "users": [{"username": "probe-user", "enabled": True, "emailVerified": True,
               "firstName": "Probe", "lastName": "User", "email": "probe-user@example.com",
               "credentials": [{"type": "password", "value": "probe-password", "temporary": False}]}],
    "clients": CLIENTS,
}

with open(os.path.join(HERE, "realm.json"), "w", encoding="utf-8") as handle:
    json.dump(REALM, handle, indent=2)
    handle.write("\n")
print("wrote keycloak/realm.json with %d clients" % len(CLIENTS))
