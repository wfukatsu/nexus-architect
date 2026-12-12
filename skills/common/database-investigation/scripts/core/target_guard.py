"""Which host a run may connect to: the production refusal.

Shared by the live investigation (`core.connection`) and the migrate-* schema extractors
(`core.extraction`), so that both refuse the same hosts. How the session is opened — TLS, read-only
— is the adapters' business. Standard library only.

A production host is recognised by its name, not by a label the caller attaches to the run:
a name segment `prod`, `production` or `prd`, or a match against `NEXUS_PRODUCTION_HOSTS`
(comma-separated shell patterns such as `db-main-*.example.internal,10.20.*`). A host that
matches is refused unless the caller acknowledges it explicitly. A production host that matches
neither is not recognised: list it in `NEXUS_PRODUCTION_HOSTS`.
"""
import fnmatch
import os
import re

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}
_SEGMENT = re.compile(r"(^|[.\-_])(prod|production|prd)(\d*)([.\-_]|$)", re.I)


class ProductionTarget(ValueError):
    """The host is recognised as production and the run did not acknowledge it."""


class InsecureTransport(ValueError):
    """A remote host was given without the certificate needed to verify it."""


def is_local(host):
    return str(host).strip().lower() in LOCAL_HOSTS


def production_reason(host, environ=None):
    """Why `host` is taken to be production, or None."""
    environ = os.environ if environ is None else environ
    name = str(host).strip().lower()
    for pattern in (p.strip().lower() for p in environ.get("NEXUS_PRODUCTION_HOSTS", "").split(",")):
        if pattern and fnmatch.fnmatchcase(name, pattern):
            return "listed in NEXUS_PRODUCTION_HOSTS"
    if not is_local(name) and _SEGMENT.search(name):
        return "its name has a production segment"
    return None


def require_non_production(host, acknowledged, environ=None):
    """Raise ProductionTarget unless the host is not production or the caller acknowledged it.

    `acknowledged` must be the boolean True: a string, 1 or any other truthy value does not count.
    Returns the reason when an acknowledged production host goes ahead, else None.
    """
    reason = production_reason(host, environ)
    if reason and acknowledged is not True:
        raise ProductionTarget("the host is recognised as production (%s)" % reason)
    return reason


def truthy(value):
    return str(value or "").strip().lower() == "true"
