#!/usr/bin/env python3
"""Contract test for tools/lib/scalardb_access_control.py — the checker and statement generator
behind /architect:design-scalardb-access-control.

The fixture is samples/scalardb-access-control/example-design.json, the same design whose
generated statements the sample applies to a real ScalarDB Cluster (probes F1-F6), so what this
suite accepts is what a cluster has accepted.

Usage: python3 tools/lib/scalardb_access_control.test.py     (exit 1 on failure)
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(HERE, "scalardb_access_control.py")
EXAMPLE = os.path.join(ROOT, "samples", "scalardb-access-control", "example-design.json")
OIDC_EXAMPLE = os.path.join(os.path.dirname(EXAMPLE), "..", "scalardb-oidc-access-control", "example-design.json")
FAILURES = 0

spec = importlib.util.spec_from_file_location("scalardb_access_control", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def base():
    with open(EXAMPLE, encoding="utf-8") as handle:
        return json.load(handle)


def oidc_base():
    with open(OIDC_EXAMPLE, encoding="utf-8") as handle:
        return json.load(handle)


def oidc_refused(name, mutate, needle):
    design = oidc_base()
    mutate(design)
    found = errors(design)
    check(name, any(needle in text for text in found), found[:3])


def profile(design, name):
    return next(p for p in design["token_profiles"] if p["name"] == name)


def claim(design, name):
    return profile(design, name)["claims"]["ticket_policy"]


def errors(design):
    return tool.check(design).errors


def refused(name, mutate, needle):
    design = base()
    mutate(design)
    found = errors(design)
    check(name, any(needle in text for text in found), found[:3])


def user(design, name):
    return next(u for u in design["users"] if u["name"] == name)


def role(design, name):
    return next(r for r in design["roles"] if r["name"] == name)


def policy(design):
    return design["abac"]["policies"][0]


def main():
    print("the example design")
    findings = tool.check(base())
    check("is accepted with no error", not findings.errors, findings.errors)
    check("warns about the accounts that hold a privilege under the policy and no tag",
          sum("has no tag" in text for text in findings.warnings) == 2, findings.warnings)

    print("authentication")
    refused("auth off", lambda d: d["auth"].update(enabled=False), "auth.enabled must be true")
    refused("wire encryption off", lambda d: d["auth"].update(wire_encryption=False), "wire_encryption")
    refused("the community edition", lambda d: d.update(edition="community"), "Community edition")
    refused("no word on the initial admin", lambda d: d["auth"].update(initial_admin_handling=""),
            "initial_admin_handling")
    refused("no word on revocation delay", lambda d: d["auth"].pop("revocation_delay"), "revocation_delay")

    print("grants ScalarDB refuses")
    refused("INSERT without UPDATE",
            lambda d: role(d, "stock_writer")["grants"][0].update(privileges=["SELECT", "INSERT"]),
            "INSERT and UPDATE are granted together")
    refused("a write without SELECT",
            lambda d: role(d, "stock_writer")["grants"][0].update(privileges=["INSERT", "UPDATE"]),
            "needs SELECT")
    refused("an unknown privilege",
            lambda d: role(d, "order_reader")["grants"][0].update(privileges=["READ"]), "unknown privilege")
    refused("a table the design does not list",
            lambda d: role(d, "order_reader")["grants"].append({"on": "sales.nowhere", "privileges": ["SELECT"]}),
            "does not list")
    refused("a role cycle", lambda d: role(d, "order_reader").update(member_of=["order_writer"]), "cycle")
    refused("an undefined role", lambda d: user(d, "support_eu")["roles"].append({"name": "ghost"}),
            "role ghost is not defined")

    print("least privilege and separation of duties")
    refused("a service account as superuser", lambda d: user(d, "order_service").update(superuser=True),
            "must not be a superuser")
    refused("a service account with a schema privilege",
            lambda d: user(d, "inventory_service")["roles"].append({"name": "schema_owner"}), "schema privilege")
    refused("a service account with an admin option",
            lambda d: user(d, "order_service")["roles"][0].update(admin_option=True), "admin option")
    refused("a service account with a grant option",
            lambda d: role(d, "stock_writer")["grants"][0].update(grant_option=True), "grant option")
    refused("an analytics account that writes",
            lambda d: user(d, "report_reader").update(roles=[{"name": "order_writer"}]),
            "an analytics account writes")

    def cross_write(d):
        user(d, "order_service")["grants"][0].update(privileges=["SELECT", "INSERT", "UPDATE"])
        user(d, "order_service")["cross_service"] = {}
    refused("a cross-service write with no reason", cross_write, "cross_service gives no reason")
    design = base()
    user(design, "order_service")["cross_service"] = {}
    result = tool.check(design)
    check("a cross-service read with no reason is a warning, not an error",
          not result.errors and any("cross_service gives no reason" in w for w in result.warnings),
          result.errors)
    refused("no superuser at all", lambda d: d["users"].pop(0), "no superuser")
    refused("an unclassified table", lambda d: d["tables"][0].update(classification=""), "classification is empty")
    refused("a keyword as a role name", lambda d: role(d, "order_reader").update(name="roles"), "keyword")

    print("attribute-based access control")
    refused("adopted without the option", lambda d: d.update(abac_option=False), "contracted separately")
    refused("adopted without the preview acknowledged",
            lambda d: d["abac"].update(preview_acknowledged=False), "preview_acknowledged")
    refused("a level named with a keyword", lambda d: policy(d)["levels"][0].update(short="INT"), "keyword")
    refused("a short name with a colon", lambda d: policy(d)["compartments"][0].update(short="P:I"), "short name")
    refused("a short name over 30 characters",
            lambda d: policy(d)["groups"][2].update(short="N" * 31), "short name")
    refused("two levels with one number", lambda d: policy(d)["levels"][1].update(number=10), "each used once")
    refused("a group with an undefined parent", lambda d: policy(d)["groups"][1].update(parent="ASIA"),
            "which is not defined")
    refused("a row level above the user's level",
            lambda d: policy(d)["user_tags"][1].update(row_level="RES"), "above the user's level")
    refused("a row compartment that is read-only",
            lambda d: policy(d)["user_tags"][0]["compartments"][0].update(access="READ_ONLY", row=True),
            "needs READ_WRITE")
    refused("no tagging plan", lambda d: policy(d)["tagging"].update(declassification=""),
            "tagging.declassification")

    def reject(d):
        d["abac"] = {"decision": "rejected", "reason": "no option contracted"}
        d["verification"] = [c for c in d["verification"] if "row_tag" not in c]
    refused("row-level need, ABAC rejected, no alternative", reject, "row_level_alternative")
    design = base()
    reject(design)
    design["tables"][1]["row_level_alternative"] = "one table per region, each with its own role"
    check("row-level need, ABAC rejected, alternative stated: accepted", not errors(design), errors(design))
    refused("a row-level table no policy covers",
            lambda d: policy(d).update(applies_to=[{"table": "sales.orders"}]), "no policy applies")

    print("other paths and verification cases")
    refused("no backend database path", lambda d: d["bypass_paths"].pop(0), "backend_database")
    refused("a path with no control", lambda d: d["bypass_paths"][2].update(control=""), "has no control")
    refused("a service account never refused",
            lambda d: d["verification"].pop(2), "no deny case for service account inventory_service")
    refused("a case the design decides the other way",
            lambda d: d["verification"][1].update(expect="allow"), "expects allow, the design gives deny")
    refused("a row-level case with no row tag",
            lambda d: d["verification"][5].pop("row_tag"), "names a row_tag")
    refused("a policy table with no row-level deny",
            lambda d: d.update(verification=[c for c in d["verification"]
                                             if not ("row_tag" in c and c["expect"] == "deny")]),
            "row-level allow")

    print("row-level decisions follow the measured rules")
    pol = policy(base())
    tags = {t["user"]: t for t in pol["user_tags"]}
    decide = lambda who, action, tag: tool.abac_decision(pol, tags.get(who), action, tag)
    check("parent group reads a child group's row (D5)", decide("support_eu", "SELECT", "INTL::FRA") == "allow")
    check("a missing compartment refuses the read (D4)", decide("support_eu", "SELECT", "INTL:PII:EU") == "deny")
    check("a row above the user's level is refused (D4)", decide("support_eu", "SELECT", "RES::EU") == "deny")
    check("read-only access refuses a write (D7)", decide("support_eu", "UPDATE", "INTL::EU") == "deny")
    check("an explicit tag inside the write authorization inserts (D10)",
          decide("order_service", "INSERT", "RES:PII:FRA") == "allow")
    check("no tag means no access (D2)", decide("report_reader", "SELECT", "INTL::") == "deny")
    child_only = {"user": "x", "level": "INTL", "groups": [{"name": "FRA", "access": "READ_WRITE"}]}
    check("a child group does not read the parent's row (D5)",
          tool.abac_decision(pol, child_only, "SELECT", "INTL::EU") == "deny")
    check("an explicit tag naming a group outside the authorization is refused (D10)",
          tool.abac_decision(pol, child_only, "INSERT", "INTL::EU,FRA") == "deny")

    print("generated statements")
    text = tool.sql(base())
    lines = [l for l in text.splitlines() if l and not l.startswith("--")]
    pos = lambda needle: next(i for i, l in enumerate(lines) if needle in l)
    check("users, then roles, then role grants, then policy, then user tags",
          pos("CREATE USER order_service") < pos("CREATE ROLE order_reader")
          < pos("TO ROLE order_reader") < pos("GRANT ROLE order_writer TO order_service")
          < pos("CREATE ABAC_POLICY") < pos("CREATE ABAC_TABLE_POLICY") < pos("SET ABAC_LEVEL"))
    check("a parent group is created before its child", pos("CREATE ABAC_GROUP EU") < pos("CREATE ABAC_GROUP FRA"))
    check("member_of becomes a role granted to the role", "GRANT ROLE order_reader TO ROLE order_writer;" in lines)
    check("a namespace grant is written as one", "GRANT SELECT ON NAMESPACE sales TO ROLE order_reader;" in lines)
    check("passwords are placeholders", "'${ORDER_SERVICE_PASSWORD}'" in text and "admin'" not in text)
    check("the initial admin is not created again", not any(l.startswith("CREATE USER admin") for l in lines))
    design = base()
    policy(design)["user_tags"][0]["groups"][0]["row"] = True
    check("a row entry is added AND DEFAULT AND ROW",
          "ADD ABAC_GROUP EU TO USER order_service WITH READ_WRITE_ACCESS AND DEFAULT AND ROW IN POLICY note_policy;"
          in tool.sql(design))
    design = base()
    design["auth"]["method"] = "OIDC"
    check("OIDC users carry no password", "CREATE USER order_service AUTH_METHOD OIDC;" in tool.sql(design)
          and "PASSWORD" not in "\n".join(l for l in tool.sql(design).splitlines() if not l.startswith("--")))

    print("OIDC: the example design with token profiles")
    findings = tool.check(oidc_base())
    check("is accepted with no error and no warning", not findings.errors and not findings.warnings,
          findings.errors + findings.warnings)
    oidc_refused("a superuser that authenticates with OIDC is refused (O:A6)",
                 lambda d: user(d, "admin").pop("auth_method"), "a superuser cannot authenticate with OIDC")
    oidc_refused("an issuer that is not https is refused",
                 lambda d: d["auth"]["oidc"].update(issuer="http://idp.example.com/realms/x"), "https://")
    for field in ("audience", "username_claim", "claim_source"):
        oidc_refused("an empty auth.oidc.%s is refused" % field,
                     lambda d, f=field: d["auth"]["oidc"].update({f: ""}), "auth.oidc.%s is empty" % field)
    oidc_refused("a token lifetime that is not a positive integer is refused",
                 lambda d: d["auth"]["oidc"].update(token_lifetime_seconds=0), "token_lifetime_seconds")
    oidc_refused("an unknown way of passing the token is refused",
                 lambda d: d["auth"]["oidc"].update(token_passing="cookie"), "token_passing")
    design = oidc_base()
    design["auth"]["oidc"]["token_passing"] = "postgres_password"
    check("a connection-bound token is a warning that names the pool consequence",
          not errors(design) and any("fixed for the connection" in w for w in tool.check(design).warnings))
    oidc_refused("abac_claims must be stated", lambda d: d["auth"]["oidc"].pop("abac_claims"), "abac_claims must be")
    oidc_refused("no control for the token issuer is refused",
                 lambda d: d.update(bypass_paths=[x for x in d["bypass_paths"] if x["id"] != "token_issuer"]),
                 "token_issuer")
    oidc_refused("a claim above the user's level is refused (O:C4)",
                 lambda d: (policy(d)["user_tags"][0].update(level="STD", row_level="STD"),),
                 "above the user's level")
    oidc_refused("a claim reading a group the user does not hold is refused (O:C4)",
                 lambda d: policy(d)["user_tags"][0].update(groups=[{"name": "EMEA", "access": "READ_WRITE"}]),
                 "groups.read ['AMER'] is outside what the user holds")
    oidc_refused("a claim writing a group the user holds read-only is refused (O:C12)",
                 lambda d: policy(d)["user_tags"][0].update(groups=[{"name": "EMEA", "access": "READ_ONLY"},
                                                                   {"name": "AMER", "access": "READ_WRITE"}]),
                 "groups.write ['EMEA'] is outside what the user may write")
    oidc_refused("a claim whose write list is not in its read list is refused (O:C5)",
                 lambda d: claim(d, "auditor")["groups"].update(write=["DE"], read=["AMER"]),
                 "is not in groups.read")
    oidc_refused("a claim level that is not in the policy is refused",
                 lambda d: claim(d, "agent_emea")["level"].update(max="TOP"), "is not a level of the policy")
    oidc_refused("a profile for a policy the design does not have is refused",
                 lambda d: profile(d, "agent_emea")["claims"].update(other_policy={"level": {"max": "STD"}}),
                 "not a policy of the design")
    oidc_refused("a profile with no entry for a policy its user reaches is refused",
                 lambda d: profile(d, "agent_emea").update(claims={}), "the claims have no entry for policy")
    oidc_refused("an OIDC user with no token profile is refused (O:A11)",
                 lambda d: d.update(token_profiles=[]), "has no token profile")
    oidc_refused("a profile for a user that has a password only is refused",
                 lambda d: profile(d, "auditor").update(user="helpdesk_reports"), "not a user that authenticates with OIDC")
    oidc_refused("a profile with no deny case is refused",
                 lambda d: d.update(verification=[c for c in d["verification"]
                                                  if not (c.get("token") == "agent_amer" and c["expect"] == "deny")]),
                 "no deny case for token profile agent_amer")
    oidc_refused("a case on the policy's table without a token, for a user who has no password, is refused",
                 lambda d: d["verification"][0].pop("token"), "names the token profile")
    oidc_refused("a case naming another user's token is refused",
                 lambda d: d["verification"][13].update(token="auditor"), "is not a token profile of user")

    print("OIDC: a case is decided from the claim")
    design = oidc_base()
    tables = tool.by_name(design["tables"])
    users, roles = tool.by_name(design["users"]), tool.by_name(design["roles"])
    covered = {"helpdesk.tickets": "ticket_policy"}
    decide = lambda token, action, tag: tool.decide(
        design, {"user": "helpdesk_api", "token": token, "action": action, "on": "helpdesk.tickets", "row_tag": tag},
        tables, users, roles, covered)
    check("the service user's own tag would allow the row", tool.decide(
        design, {"user": "helpdesk_api", "action": "SELECT", "on": "helpdesk.tickets", "row_tag": "SENS:PAY:AMER"},
        tables, users, roles, covered) == "allow")
    check("the same row is refused under a narrower token (O:C1)", decide("agent_emea", "SELECT", "SENS:PAY:AMER") == "deny")
    check("a group in the claim reaches its child group's row (O:C2)", decide("agent_emea", "SELECT", "STD::DE") == "allow")
    check("a compartment the claim leaves out is not held (O:C3)", decide("agent_emea", "SELECT", "STD:PAY:EMEA") == "deny")
    check("a read-only claim refuses a write (O:C11)", decide("auditor", "UPDATE", "STD::EMEA") == "deny")
    check("an explicit tag outside the claim's write lists is refused (O:C7)",
          decide("payments_emea", "INSERT", "SENS:PAY:AMER") == "deny")
    check("an explicit tag inside them inserts", decide("payments_emea", "INSERT", "SENS:PAY:EMEA") == "allow")

    print("OIDC: generated outputs")
    text = tool.sql(oidc_base())
    check("an OIDC user is created without a password and a password user with one",
          "CREATE USER helpdesk_api AUTH_METHOD OIDC;" in text
          and "CREATE USER helpdesk_reports WITH PASSWORD '${HELPDESK_REPORTS_PASSWORD}';" in text)
    design = oidc_base()
    user(design, "helpdesk_reports")["auth_method"] = ["USERPASS", "OIDC"]
    check("a user with both methods gets both (O:A9)",
          "CREATE USER helpdesk_reports WITH PASSWORD '${HELPDESK_REPORTS_PASSWORD}' AUTH_METHOD USERPASS, OIDC;"
          in tool.sql(design))
    claims = json.loads(tool.claims_json(oidc_base()))
    check("claims has one entry per profile, with the user under the username claim",
          sorted(claims) == ["agent_amer", "agent_emea", "auditor", "payments_emea"]
          and claims["auditor"]["scalardb_username"] == "helpdesk_api" and claims["auditor"]["aud"] == "scalardb")
    check("claims carries the scalardb_abac claim as the node reads it",
          claims["agent_emea"]["scalardb_abac"]["policies"]["ticket_policy"]["groups"] == {"read": ["EMEA"], "write": ["EMEA"]})
    props = tool.properties(oidc_base())
    check("properties names the issuer, the audience, the username claim and the ABAC claim switch",
          all(line in props for line in (
              "scalar.db.cluster.auth.oidc.trusted_issuers=https://idp.example.com/realms/helpdesk",
              "scalar.db.cluster.auth.oidc.audience.name=scalardb",
              "scalar.db.cluster.auth.oidc.username.claim_name=scalardb_username",
              "scalar.db.cluster.auth.oidc.abac.enabled=true")))

    print("every design: the transaction id is a path to close")
    refused("a design with no control for the transaction id is refused (O:F4)",
            lambda d: d.update(bypass_paths=[x for x in d["bypass_paths"] if x["id"] != "transaction_id"]),
            "transaction_id")

    print("command line")
    with tempfile.TemporaryDirectory() as project:
        os.makedirs(os.path.join(project, "work"))
        target = os.path.join(project, "work", "scalardb-access-control.json")
        run = lambda *args: subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True)
        check("a missing design file exits 2", run(project, "check").returncode == 2)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(base(), handle)
        done = run(project, "check")
        check("check exits 0 on the example and prints its warnings",
              done.returncode == 0 and "0 errors, 2 warnings" in done.stdout, done.stdout[-200:])
        check("a relative project path works", subprocess.run(
            [sys.executable, TOOL, ".", "check"], cwd=project, capture_output=True).returncode == 0)
        check("matrix lists the superuser as outside ABAC", "not subject to ABAC" in run(project, "matrix").stdout)
        check("file= reads another file", run(project, "check", "file=" + EXAMPLE).returncode == 0)
        check("an unknown argument exits 2", run(project, "check", "strict=1").returncode == 2)
        check("an unknown command exits 2", run(project, "apply").returncode == 2)
        check("claims on a design with no OIDC user exits 1 and writes nothing",
              run(project, "claims").returncode == 1 and run(project, "claims").stdout == "")
        check("claims and properties print for the OIDC example",
              run(project, "claims", "file=" + OIDC_EXAMPLE).returncode == 0
              and "trusted_issuers" in run(project, "properties", "file=" + OIDC_EXAMPLE).stdout)
        broken = copy.deepcopy(base())
        broken["auth"]["enabled"] = False
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(broken, handle)
        check("check exits 1 on an error", run(project, "check").returncode == 1)
        refuse = run(project, "sql")
        check("sql refuses a design with errors and writes nothing",
              refuse.returncode == 1 and refuse.stdout == "", refuse.stdout[:80])

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
