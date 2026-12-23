"""Execution preferences for a fixed, manifest-backed analysis scope."""
from adapters import PROGRAMS, require

DEFAULT = {"investigate": "codex", "analyze": "claude", "evaluate-mmi": "codex",
           "evaluate-ddd": "claude", "integrate-evaluations": "antigravity", "map-domains": "claude"}
PROMPTS = {
    "balanced": "Use the normal depth of the requested phase.",
    "speed": "Prioritize material findings. Keep explanations short and avoid repeating upstream prose.",
    "quality": "Cross-check facts against source, include counterexamples and explain uncertainties.",
    "cost": "Use compact tables and brief findings. Never repeat the same evidence in full.",
}


def routing(args, names):
    require(set(names) == set(DEFAULT), "review routing for the changed analysis profile")
    routes = DEFAULT.copy()
    if args.scope != "analysis":
        routes["redesign"] = "claude"
    if args.profile == "speed":
        routes = dict.fromkeys(routes, "codex")
    seen = set()
    for item in args.assign:
        phase, _, agent = item.partition(":")
        require(phase in routes and agent in PROGRAMS and phase not in seen,
                "assign each selected phase at most once to claude, codex or antigravity")
        seen.add(phase)
        routes[phase] = agent
    reviewers = []
    if args.scope == "review":
        independent = [a for a in ("codex", "claude", "antigravity") if a != routes["redesign"]]
        reviewers = args.reviewers.split(",") if args.reviewers is not None else (
            independent if args.profile == "quality" else independent[:1])
        require(len(set(reviewers)) == len(reviewers) and set(reviewers) <= set(independent),
                "choose distinct reviewers other than the redesign author")
    else:
        require(args.reviewers is None, "analysis --reviewers needs --scope=review")
    return routes, reviewers


def inputs(profile, phase, deps, earlier):
    # Cost mode avoids sending source again to downstream synthesis and design workers.
    sources = profile != "cost" or phase not in ("integrate-evaluations", "map-domains", "redesign")
    reports = earlier
    if profile in ("speed", "cost"):
        reports = list(deps)
    return dict(source=sources, reports=reports)
