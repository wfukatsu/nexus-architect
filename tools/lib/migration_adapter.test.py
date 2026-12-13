#!/usr/bin/env python3
"""Executable check of the verification adapters (@rules/migration/system-migration-verification.md §12,
/architect:generate-migration-adapters).

Two stand-in systems are started for this suite: a legacy order desk driven through a command line
over one SQLite schema, and a target order service driven through an authenticated HTTP API over
another. They share no identifier, no column and no status code. The same scenario files are run
against both through `migration-adapters.json`, and the checks hold the runtime to what it
promises: the same business scenario on both, nothing computed inside an adapter, no observation
dropped, a reset that is verified, a failure to reach the system never read as the system's answer,
production and real outbound effects denied by default, and credentials taken from the environment
and masked.

    python3 tools/lib/migration_adapter.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_adapter as A  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "generate-migration-adapters")
CURRENT = M.schema_versions()[-1]
TOKEN = "tok-" + "7d1f2c9a8b4e"
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="migration-adapter-")
SERVERS = []


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def stage(adapters=True, fixture="baseline"):
    """The order-desk project; with `adapters`, its adapters, both systems and the scenario files."""
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURES, fixture, "migration"), os.path.join(project, M.BASE))
    os.makedirs(os.path.join(project, "work"))
    for name in ("traceability.json", "pipeline-progress.json", "context.md"):
        shutil.copy(os.path.join(FIXTURES, fixture, name), os.path.join(project, "work", name))
    if adapters:
        shutil.copy(os.path.join(FIXTURES, "adapters", "migration-adapters.json"), os.path.join(project, M.BASE))
        for name in ("systems", "sql", "scenarios"):
            shutil.copytree(os.path.join(FIXTURES, "adapters", name), os.path.join(project, name))
        manifest = read(project, "migration_manifest")
        manifest["artifacts"].append("migration_adapters")
        write(project, "migration_manifest", manifest)
    return project


def read(project, name):
    with open(M.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    with open(M.artifact_path(project, name), "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)


def start(project):
    """Initialise both systems of a staged project and start the target; the environment to reach them."""
    env = dict(os.environ, ORDER_DESK_PYTHON=sys.executable, ORDER_TARGET_TOKEN=TOKEN,
               ORDER_DESK_LEGACY_DB=os.path.join(project, "legacy.db"), ORDER_TARGET_DB=os.path.join(project, "target.db"))
    for app, db in (("legacy_app.py", "legacy.db"), ("target_app.py", "target.db")):
        subprocess.run([sys.executable, os.path.join(project, "systems", app), os.path.join(project, db), "init"], check=True)
    server = subprocess.Popen([sys.executable, os.path.join(project, "systems", "target_app.py"),
                               os.path.join(project, "target.db"), "serve", "0"], stdout=subprocess.PIPE, text=True, env=env)
    SERVERS.append(server)
    env["ORDER_TARGET_URL"] = "http://127.0.0.1:" + server.stdout.readline().strip()
    return env


def adapter(project, env, adapter_id, change=None):
    document = read(project, "migration_adapters")
    spec = next(entry for entry in document["adapters"] if entry["id"] == adapter_id)
    if change:
        change(spec)
    return A.Adapter(spec, document["canonical"], env=env, base_dir=project)


def scenario(project, name):
    with open(os.path.join(project, "scenarios", name + ".json"), encoding="utf-8") as handle:
        return json.load(handle)


def binding(spec, kind, name):
    key = {"actions": "action", "state": "entity", "effects": "effect", "prepare": "entity"}[kind]
    return next(entry for entry in spec[kind] if entry[key] == name)


def rejects(label, mutate, expect, manifest=None):
    project = stage()
    document = read(project, "migration_adapters")
    mutate(document)
    write(project, "migration_adapters", document)
    if manifest:
        current = read(project, "migration_manifest")
        manifest(current)
        write(project, "migration_manifest", current)
    errors = M.validate_project(project)
    check(label, any(expect in error for error in errors), errors[:3] or "no violation reported")


def legacy(document):
    return document["adapters"][0]


def target(document):
    return document["adapters"][1]


def run(*argv, env=None):
    out = io.StringIO()
    saved = dict(os.environ)
    os.environ.update(env or {})
    try:
        with contextlib.redirect_stdout(out):
            code = A.main(list(argv))
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return code, out.getvalue()


# ---------------------------------------------------------------------------------------------

def check_same_scenario(project, env):
    print("One scenario, two systems with different APIs and schemas")
    check("the project with its adapters validates", not M.validate_project(project), M.validate_project(project))
    place = scenario(project, "place-and-cancel")
    old = A.run_scenario(adapter(project, env, "ADP-001"), place)
    new = A.run_scenario(adapter(project, env, "ADP-002"), place)
    check("both systems complete the same scenario file",
          (old["status"], new["status"]) == ("completed", "completed"), (old.get("blocked_reason"), new.get("blocked_reason")))
    check("both started from the scenario's initial state, read back and compared",
          old["initial_state_verified"] and new["initial_state_verified"])
    check("the steps come back in the same canonical shape",
          [(s["name"], s["action"], s["outcome"], sorted(s["response"])) for s in old["steps"]]
          == [(s["name"], s["action"], s["outcome"], sorted(s["response"])) for s in new["steps"]]
          == [("place", "place_order", "ok", ["order_ref", "total"]), ("cancel", "cancel_order", "ok", ["status"])])
    check("each system keeps its own identifiers: the second step used the id its own first step returned",
          old["steps"][0]["response"]["order_ref"] == "1000" and new["steps"][0]["response"]["order_ref"] == "PO-1"
          and old["state"]["order"][0]["status"] == new["state"]["order"][0]["status"] == "cancelled")
    check("different status codes become one canonical value", old["steps"][1]["response"] == new["steps"][1]["response"]
          == {"status": "cancelled"})
    check("the state has the same entities and fields on both sides",
          {name: sorted(rows[0]) for name, rows in old["state"].items() if rows}
          == {name: sorted(rows[0]) for name, rows in new["state"].items() if rows})
    check("integer cents and decimal text both arrive as exact decimal strings",
          old["state"]["order"][0]["total"] == "10" and new["state"]["order"][0]["total"] == "10.01"
          and old["state"]["stock"] == new["state"]["stock"] == [{"item": "A-1", "unit_price": "3.335", "on_hand": 10}])
    check("the adapters did not hide the systems' real difference: the totals differ, and it shows",
          old["steps"][0]["response"]["total"] != new["steps"][0]["response"]["total"])
    check("an effect only one system has is observed there", new["effects"]["order_event"] == [
        {"type": "OrderPlaced", "order_ref": "PO-1"}])
    check("and on the other it is marked not observed, not left out or empty",
          old["effects"]["order_event"] == {A.NOT_OBSERVED: "The legacy system publishes no events"}
          and old["not_observed"] == ["effects.order_event"] and new["not_observed"] == [])

    hold = scenario(project, "credit-hold")
    old = A.run_scenario(adapter(project, env, "ADP-001"), hold)
    new = A.run_scenario(adapter(project, env, "ADP-002"), hold)
    check("an exit code and an HTTP status become the same canonical error class",
          old["steps"] == new["steps"] == [{"name": "place", "action": "place_order", "outcome": "error", "error": "credit_hold"}])
    check("a refused action is a completed scenario with its state observed, not a blocked one",
          old["status"] == new["status"] == "completed" and old["state"]["order"] == new["state"]["order"] == [])
    check("reset works: the earlier scenario left nothing behind",
          old["state"]["stock"][0]["on_hand"] == 10 and new["effects"]["order_event"] == [])
    again = A.run_scenario(adapter(project, env, "ADP-001"), place)
    check("a rerun after reset gives the same identifiers: the sequence is reset too",
          again["steps"][0]["response"]["order_ref"] == "1000")


def check_no_dropped_observation(project, env):
    print("No observation is dropped, and nothing is computed")
    place = scenario(project, "place-order")

    def forget_ignore(spec):
        binding(spec, "actions", "place_order")["response"].pop("ignore")

    result = A.run_scenario(adapter(project, env, "ADP-002", forget_ignore), place)
    check("a returned field the adapter neither projects nor ignores stops the run",
          result["status"] == "blocked" and "_links.self" in result["blocked_reason"]
          and "an observation is not dropped" in result["blocked_reason"], result.get("blocked_reason"))

    def forget_column(spec):
        binding(spec, "state", "customer")["projection"].pop("ignore")

    result = A.run_scenario(adapter(project, env, "ADP-001", forget_column), place)
    check("so does a state column that is neither", result["status"] == "blocked" and "fax_no" in result["blocked_reason"])

    def wrong_path(spec):
        fields = binding(spec, "actions", "place_order")["response"]
        fields["fields"][1]["from"] = "amount"
        fields["ignore"].append({"path": "total", "reason": "test"})

    result = A.run_scenario(adapter(project, env, "ADP-002", wrong_path), place)
    check("a field the system did not return is marked not observed, never defaulted",
          result["status"] == "completed" and A.NOT_OBSERVED in result["steps"][0]["response"]["total"]
          and "steps[0].response.total" in result["not_observed"], result)

    def short_map(spec):
        binding(spec, "state", "order")["projection"]["fields"][4]["map"] = [{"raw": "X", "canonical": "cancelled"}]

    result = A.run_scenario(adapter(project, env, "ADP-001", short_map), place)
    check("a raw value the map does not translate stops the run: it is not passed through",
          result["status"] == "blocked" and 'status has the value "N", which its map does not translate' in result["blocked_reason"],
          result.get("blocked_reason"))

    def unclassified(spec):
        binding(spec, "actions", "place_order")["errors"] = []

    result = A.run_scenario(adapter(project, env, "ADP-001", unclassified), scenario(project, "credit-hold"))
    check("an error the adapter has no class for is reported unclassified, with what the system said",
          result["steps"][0]["outcome"] == "error" and result["steps"][0]["error"] == "unclassified"
          and "CREDIT_HOLD" in result["steps"][0]["raw"], result["steps"])

    rejects("a canonical field an adapter leaves out",
            lambda d: binding(legacy(d), "state", "order")["projection"]["fields"].pop(),
            "ADP-001 entity order: canonical field total is neither projected nor declared unobservable")
    rejects("a canonical action with no binding", lambda d: target(d)["actions"].pop(),
            "ADP-002: canonical action cancel_order has no binding")
    rejects("a canonical entity nobody observes", lambda d: target(d)["state"].pop(0),
            "ADP-002: canonical entity customer is not observed")
    rejects("a canonical effect nobody observes", lambda d: legacy(d)["effects"].clear(),
            "ADP-001: canonical effect order_event is not observed")
    rejects("an unsupported action with no reason",
            lambda d: target(d)["actions"].__setitem__(1, {"action": "cancel_order"}), "needs calls and a response projection")
    rejects("a projected field that is not in the canonical model",
            lambda d: binding(legacy(d), "state", "stock")["projection"]["fields"].append({"field": "margin", "from": "stock"}),
            "margin is not a field of the canonical model")
    for label, sql in (("arithmetic", "select item_id, unit_price, stock - 1 as stock from items"),
                       ("a CASE", "select item_id, unit_price, case when stock < 0 then 0 else stock end as stock from items"),
                       ("a function", "select item_id, round(unit_price, 2) as unit_price, stock from items"),
                       ("an aggregate", "select item_id, unit_price, sum(stock) as stock from items")):
        rejects("%s in a query that observes state" % label,
                lambda d, sql=sql: binding(legacy(d), "state", "stock")["call"].update(sql=sql),
                "ADP-001 entity stock: a query that observes state is a plain column list")
    rejects("an expression in a substitution",
            lambda d: binding(legacy(d), "actions", "place_order")["calls"][0]["args"].__setitem__(3, "${input.quantity * 2}"),
            "is not a substitution an adapter may make")
    rejects("a row substitution outside prepare",
            lambda d: binding(legacy(d), "actions", "place_order")["calls"][0]["args"].__setitem__(3, "${row.quantity}"),
            "${row.quantity} is not a substitution an adapter may make")
    rejects("an observation made with a POST",
            lambda d: binding(target(d), "effects", "order_event")["call"].update(method="POST"),
            "an HTTP call that observes is a GET")
    rejects("a map that translates one raw value twice",
            lambda d: binding(target(d), "state", "order")["projection"]["fields"][4]["map"].append({"raw": "PLACED", "canonical": "open"}),
            "the map of status translates one raw value twice")
    rejects("a scale on something that is not a decimal",
            lambda d: binding(legacy(d), "state", "stock")["projection"]["fields"][2].update(scale=2),
            "on_hand has a scale, which only a decimal cast reads")
    rejects("an error class outside the canonical model",
            lambda d: binding(legacy(d), "actions", "place_order")["errors"][0].update(error="frozen"),
            "error class frozen is not in the canonical model")
    rejects("an error rule that would match everything",
            lambda d: binding(legacy(d), "actions", "place_order")["errors"][0].update(when={}),
            "an error rule with an empty `when` would match everything")
    rejects("a call on a transport the adapter does not have",
            lambda d: legacy(d)["reset"][0].update(transport="ssh"), "transport ssh is not one of the adapter's transports")
    rejects("an action bound to contracts that do not exist",
            lambda d: d["canonical"]["actions"][0].update(contracts=["BCT-404"]), "contracts cites BCT-404")
    check("a decimal is never read through a float",
          A._cast(1000, "decimal", "x", 2) == "10" and A._cast("10.010", "decimal", "x") == "10.01"
          and A._cast("3.335", "decimal", "x") == "3.335")
    try:
        A._cast(10.01, "decimal", "x")
        check("a float offered as a decimal is refused", False)
    except A.AdapterError as exc:
        check("a float offered as a decimal is refused", "cannot be read as decimal" in str(exc))


def check_reset_and_failure(project, env):
    print("Reset, initial state and failures")
    place = scenario(project, "place-order")

    def no_reset(spec):
        spec["reset"] = [{"transport": "db", "sql": "select cust_id from customers"}]

    A.run_scenario(adapter(project, env, "ADP-001"), place)
    result = A.run_scenario(adapter(project, env, "ADP-001", no_reset), place)
    check("a reset that does not reset is caught before anything is executed",
          result["status"] == "blocked" and result["steps"] == [] and not result["initial_state_verified"]
          and ("initial state mismatch" in result["blocked_reason"] or "transport error" in result["blocked_reason"]),
          result.get("blocked_reason"))

    def half_prepare(spec):
        binding(spec, "prepare", "stock")["call"]["params"][2] = "0"

    result = A.run_scenario(adapter(project, env, "ADP-002", half_prepare), place)
    check("a system that did not start where the scenario says is blocked, not compared",
          result["status"] == "blocked" and "initial state mismatch: stock" in result["blocked_reason"]
          and result["steps"] == [], result.get("blocked_reason"))

    dead = dict(env, ORDER_TARGET_URL="http://127.0.0.1:9")
    result = A.run_scenario(adapter(project, dead, "ADP-002"), place)
    check("a system that cannot be reached is a transport error, not a business error",
          result["status"] == "blocked" and result["blocked_reason"].startswith("transport error")
          and not any(step.get("outcome") == "error" for step in result["steps"]), result)

    def missing_executable(spec):
        spec["transports"][0]["command"][1] = "systems/gone.py"

    result = A.run_scenario(adapter(project, env, "ADP-001", missing_executable), place)
    check("a command that cannot start is not read as the system refusing: it comes back unclassified, with the reason",
          result["steps"][0]["outcome"] == "error" and result["steps"][0]["error"] == "unclassified"
          and "gone.py" in result["steps"][0]["raw"], result["steps"])

    def no_database(spec):
        spec["transports"][1]["database"] = "elsewhere.db"

    result = A.run_scenario(adapter(project, env, "ADP-001", no_database), place)
    check("a database that is not there blocks the run", result["status"] == "blocked"
          and "database file does not exist" in result["blocked_reason"], result.get("blocked_reason"))

    def unsupported(spec):
        spec["actions"][1] = {"action": "cancel_order", "unsupported": "Cancelling is done by an operator in the target"}

    result = A.run_scenario(adapter(project, env, "ADP-002", unsupported), scenario(project, "place-and-cancel"))
    check("an unsupported action blocks the scenario with its reason",
          result["status"] == "blocked" and "Cancelling is done by an operator" in result["blocked_reason"]
          and result["steps"][-1]["outcome"] == "unsupported", result)

    bad = copy.deepcopy(place)
    bad["initial_state"]["order"] = [{"order_ref": "1", "customer": "C-100", "item": "A-1", "quantity": 1,
                                      "status": "placed", "total": "3.34"}]
    result = A.run_scenario(adapter(project, env, "ADP-001"), bad)
    check("an initial state the adapter cannot prepare blocks the run",
          result["status"] == "blocked" and "the adapter cannot prepare it" in result["blocked_reason"])
    document = read(project, "migration_adapters")
    check("a scenario using an action the model does not have is refused before it runs",
          A.scenario_errors({"id": "x", "steps": [{"action": "refund_order", "input": {}}]}, document["canonical"])
          == ["step 1: refund_order is not a canonical action"])
    check("a scenario leaving an input out is refused",
          "the input of place_order is exactly" in A.scenario_errors(
              {"id": "x", "steps": [{"action": "place_order", "input": {"customer": "C-100"}}]}, document["canonical"])[0])
    check("a step cannot use the result of a later step",
          "does not come before it" in A.scenario_errors(
              {"id": "x", "steps": [{"action": "cancel_order", "input": {"order_ref": "${steps.place.response.order_ref}"}}]},
              document["canonical"])[0])
    check("the committed scenarios fit the canonical model",
          all(not A.scenario_errors(scenario(project, name), document["canonical"])
              for name in ("place-and-cancel", "place-order", "credit-hold")))


def check_credentials_and_defaults(project, env):
    print("Credentials from the environment; production and real effects denied by default")
    committed = open(os.path.join(FIXTURES, "adapters", "migration-adapters.json"), encoding="utf-8").read()
    check("the committed adapters carry no secret and no address: both are environment references",
          not M.scan_text(committed) and TOKEN not in committed and "${env:ORDER_TARGET_TOKEN}" in committed
          and "${env:ORDER_TARGET_URL}" in committed and "127.0.0.1" not in committed)
    place = scenario(project, "place-order")
    result = A.run_scenario(adapter(project, env, "ADP-002"), place)
    check("the token reached the system: the authenticated call succeeded", result["status"] == "completed")
    check("and is nowhere in what the runtime returned", TOKEN not in json.dumps(result))
    without = {key: value for key, value in env.items() if key != "ORDER_TARGET_TOKEN"}
    result = A.run_scenario(adapter(project, without, "ADP-002"), place)
    check("an unset credential fails the run; there is no fallback",
          result["status"] == "blocked" and "ORDER_TARGET_TOKEN is not set" in result["blocked_reason"])
    wrong = dict(env, ORDER_TARGET_TOKEN="tok-" + "000000000000")
    result = A.run_scenario(adapter(project, wrong, "ADP-002"), place)
    flat = json.dumps(result)
    check("a rejected credential is reported without repeating it",
          "tok-000000000000" not in flat and (result["status"] == "blocked" or "unclassified" in flat), flat[:300])

    def echo(spec):
        # A system that repeats the secret it was given, in an answer the adapter has no class for.
        spec["transports"].append({"name": "loud", "kind": "cli", "command": [
            "${env:ORDER_DESK_PYTHON}", "-c", "import sys; sys.stderr.write('denied for ' + sys.argv[1]); sys.exit(9)"]})
        binding(spec, "actions", "place_order")["calls"] = [{"transport": "loud", "args": ["${env:ORDER_TARGET_TOKEN}"]}]
        binding(spec, "actions", "place_order")["errors"] = []

    result = A.run_scenario(adapter(project, dict(env), "ADP-001", echo), place)
    flat = json.dumps(result)
    check("a secret the system repeats back is masked in the observation",
          TOKEN not in flat and "denied for [env:ORDER_TARGET_TOKEN]" in flat, flat[:400])

    def echo_then_block(spec):
        echo(spec)
        binding(spec, "actions", "cancel_order").clear()
        binding(spec, "actions", "place_order")  # still bound; the second step is the one that blocks
        spec["actions"][1].update(action="cancel_order", unsupported="Not available in this test")

    result = A.run_scenario(adapter(project, dict(env), "ADP-001", echo_then_block), scenario(project, "place-and-cancel"))
    flat = json.dumps(result)
    check("and in a run that ends blocked, the steps before the block are masked as well",
          result["status"] == "blocked" and TOKEN not in flat, flat[:400])

    rejects("a literal token in a header",
            lambda d: binding(target(d), "actions", "place_order")["calls"][0]["headers"].update(Authorization="Bearer abc123"),
            "header Authorization carries a credential and is not an ${env:NAME} reference")
    rejects("a credential inside a URL",
            lambda d: target(d)["transports"][0].update(base_url="http://svc:pw@127.0.0.1:8080"),
            "base_url carries a credential")
    rejects("an adapter for production", lambda d: target(d).update(environment="production"), "environment")
    rejects("an offline adapter pointed at another host",
            lambda d: target(d)["transports"][0].update(base_url="https://orders.example.com"),
            "orders.example.com is not loopback")
    rejects("a staging adapter pointed at a host it does not list",
            lambda d: (target(d).update(environment="staging"),
                       target(d)["transports"][0].update(base_url="https://orders.example.com")),
            "any other host has to be listed in allowed_hosts")
    listed = stage()
    document = read(listed, "migration_adapters")
    target(document).update(environment="staging")
    target(document)["transports"][0].update(base_url="https://orders.staging.example.com",
                                             allowed_hosts=["orders.staging.example.com"])
    write(listed, "migration_adapters", document)
    check("a staging adapter may name the staging host it lists", not M.validate_project(listed), M.validate_project(listed))
    elsewhere = dict(env, ORDER_TARGET_URL="http://192.0.2.10:8080")
    result = A.run_scenario(adapter(project, elsewhere, "ADP-002"), place)
    check("an address that arrives through the environment is held to the same rule at run time",
          result["status"] == "blocked" and "192.0.2.10 is not loopback" in result["blocked_reason"], result.get("blocked_reason"))
    rejects("a real outbound effect without authorization",
            lambda d: legacy(d)["outbound"][0].update(mode="real"),
            "ADP-001: outbound fax modem is real, and the manifest authorizes no production mutation")
    rejects("an adapter placed in production sources",
            lambda d: target(d).update(location="order-service/src/main/java/acl"), "is not a verification location")
    rejects("an adapter that is not for verification", lambda d: target(d).update(purpose="integration"), "purpose")
    rejects("a location outside the project", lambda d: target(d).update(location="../shared/adapters"),
            "is not a verification location")
    result = A.run_scenario(adapter(project, env, "ADP-001", lambda spec: binding(spec, "prepare", "stock")["call"].update(
        sql="insert into items (item_id, unit_price, stock) values ('${row.item}', '3.335', 10)", params=[])), place)
    check("a value substituted into SQL text is refused: values go through parameters",
          result["status"] == "blocked" and "through params" in result["blocked_reason"], result.get("blocked_reason"))


def check_versions():
    print("Schema version 5 and the projects before it")
    check("the adapters exist from version 5", M.BY_NAME["migration_adapters"].since == 5 and CURRENT >= 5)
    project = stage(adapters=False, fixture="baseline-v4")
    errors = M.validate_project(project)
    check("a version 4 project validates as it is", not errors, errors)
    _, on_disk, _ = M.read_artifacts(project)
    check("no adapters are made up for it", "migration_adapters" not in on_disk and sorted(on_disk.values()) == [4] * 7)
    rewritten, errors = M.upgrade_project(project)
    check("it upgrades its seven files and adds none",
          not errors and len(rewritten) == 7 and not os.path.exists(M.artifact_path(project, "migration_adapters"))
          and not M.validate_project(project), errors)
    for fixture in ("baseline-v1", "baseline-v2", "baseline-v3"):
        check("%s is carried through every step to version %d" % (fixture, CURRENT),
              not M.validate_project(stage(adapters=False, fixture=fixture)))
    undeclared = stage()
    manifest = read(undeclared, "migration_manifest")
    manifest["artifacts"].remove("migration_adapters")
    write(undeclared, "migration_manifest", manifest)
    check("adapters the manifest does not declare are a violation", bool(M.validate_project(undeclared)))
    check("adapters stay out of the traceability graph", not any(n["id"].startswith("ADP-") for n in M.trace_nodes(
        M.read_artifacts(stage())[0])))
    check("ADP- ids are allocated like the others", M.next_id(stage(), "ADP-") == "ADP-003")


def check_skill():
    """The skill's prose and the runtime stating the same thing."""
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    for command in ('system_migration_artifacts.py" stamp . generate-migration-adapters in_progress',
                    'system_migration_artifacts.py" validate .', 'migration_adapter.py" check .',
                    'migration_adapter.py" run . adapter='):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §12" in skill)
    check("the skill names the four operations of the protocol",
          all("**%s**" % word in skill for word in ("reset", "prepare", "execute", "observe")))
    schema = M.load_schema("migration_adapters", CURRENT)
    kinds = schema["$defs"]["transport"]["properties"]["kind"]["enum"]
    check("the skill names every transport kind and every outbound mode the schema allows",
          all("`%s`" % kind in skill for kind in kinds)
          and all("`%s`" % mode in skill for mode in schema["$defs"]["adapter"]["properties"]["outbound"]["items"]["properties"]["mode"]["enum"]))
    check("an adapter is kept apart from the production anti-corruption layer",
          "anti-corruption layer" in skill and "`src/main`" in skill)
    check("credentials come from the environment", "${env:NAME}" in skill and "never written into the adapter" in skill)
    check("an adapter does not compute", "An adapter does not compute" in skill)
    with open(os.path.join(SKILL, "reference", "adapter-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
    errors = M.schema_errors(example, schema) or A.spec_errors(example)
    check("the shape the skill is told to copy is valid against the schema and the rule", not errors, errors)
    check("the shape names the shipped schema version and shows both systems",
          "schemas/v%d/migration-adapters.schema.json" % CURRENT in shape and example["schema_version"] == CURRENT
          and [entry["system"] for entry in example["adapters"]] == ["legacy", "target"])
    with open(os.path.join(REPO, "rules", "migration", "system-migration-verification.md"), encoding="utf-8") as handle:
        rule = handle.read()
    check("the rule names the artifact, its prefix and both commands",
          "`migration-adapters.json`" in rule and "`ADP-`" in rule and "migration_adapter.py check" in rule
          and "migration_adapter.py run" in rule)


def check_cli(project, env):
    print("Command line")
    code, out = run("check", project)
    check("check summarises the adapters", code == 0 and "2 adapter(s) for legacy and target; 2 action(s), 3 entity(ies), 1 effect(s)" in out, out)
    path = os.path.join(project, "scenarios", "place-order.json")
    code, out = run("run", project, "adapter=ADP-001", "scenario=" + path,
                    "out=reports/10_migration/evidence/adapters/place-order-legacy.json", env=env)
    written = os.path.join(project, M.BASE, "evidence", "adapters", "place-order-legacy.json")
    check("run prints the observation, writes it where asked and exits 0",
          code == 0 and os.path.isfile(written) and json.load(open(written)) == json.loads(out)
          and json.loads(out)["status"] == "completed", out[:300])
    code, out = run("run", project, "adapter=ADP-002", "scenario=" + path, env=dict(env, ORDER_TARGET_URL="http://127.0.0.1:9"))
    check("a blocked run exits 1", code == 1 and json.loads(out)["status"] == "blocked", out[:200])
    code, out = run("run", project, "adapter=ADP-001", "scenario=" + path, "out=../elsewhere.json", env=env)
    check("run writes nowhere outside the project", code == 2 and "inside the project" in out, out[-200:])
    check("an adapter that does not exist exits 2", run("run", project, "adapter=ADP-009", "scenario=" + path, env=env)[0] == 2)
    check("run without a scenario exits 2", run("run", project, "adapter=ADP-001")[0] == 2)
    code, out = run("check", stage(adapters=False))
    check("check on a project with no adapters exits 1", code == 1 and "there is no adapter to run" in out, out)
    broken = stage()
    document = read(broken, "migration_adapters")
    target(document)["actions"].pop()
    write(broken, "migration_adapters", document)
    code, out = run("run", broken, "adapter=ADP-001", "scenario=" + path, env=env)
    check("nothing is run on adapters that do not validate", code == 1 and "nothing was run" in out, out[:200])


def main():
    try:
        project = stage()
        env = start(project)
        check_same_scenario(project, env)
        check_no_dropped_observation(project, env)
        check_reset_and_failure(project, env)
        check_credentials_and_defaults(project, env)
        check_versions()
        check_skill()
        check_cli(project, env)
    finally:
        for server in SERVERS:
            server.terminate()
            server.wait(timeout=10)
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
