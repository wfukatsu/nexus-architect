# Failure and recovery

For every write model interruption before commit, response loss after commit, unknown outcome,
key expiry, conflict and replay. Identify durable changes, response, recovery actor and a test
oracle for each. Reserve time for commit and response. Do not start a new effect while the
previous outcome is uncertain. Reconcile authoritative records and account for late success.
Describe duplicate prevention after the response and identity retention periods expire.

Enumerate reachable states under adverse conditions, including a known refusal after identity
verification. Test which exits remain when guarded transitions cannot fire. Require an exit or a
documented continuing lifecycle. For a finite resource, define bounded attempts, exhaustion,
escalation and exactly one release at a confirmed terminal transition. An unknown outcome
must retain the claim until reconciliation. A static graph alone cannot prove guard liveness.

Trace successful, failed, concurrent, replayed and uncertain requests through the full journey.
Check each record's owner, unique identity, retention start, unresolved hold and expiry action.
Simulate disabled events, locate isolated states and reject conflicting transitions.
Verify that recovery prerequisites are reachable before cutover and that rollout uses the
rehearsed artifact. Separate a planned hold from a demonstrated recovery.
