# Tournament integration and submission freeze

The official four-page PDF gives a problem description and tournament participation statement. It supplies no endpoint, authentication, order schema, market-data format, sequence rules, allowed dependencies, scoring function or exchange specification. QuantShield therefore contains a local `ExchangeAdapter` Protocol and working `SimulatedAdapter`, not an invented official adapter.

When documentation becomes available:

1. Map venue prices to integer ticks and validate all input book levels/timestamps. Set tick value, lot, fees, horizon and capital assumptions from actual rules.
2. Translate public market events into immutable snapshots. Never include opposing identities or generator-private information in strategy features.
3. Route every new/cancel/replace through the risk gateway. Replace must follow the actual venue acknowledgement and priority rules; the current cancel/ack/new policy is conservative.
4. Map fills and terminal acknowledgements to owner-local ordered reports. Recover missing sequences before releasing reservations; reject conflicting executions. If the venue has cumulative rather than incremental fills, convert once at the adapter boundary.
5. Confirm self-trade prevention, market collars, IOC semantics, price limits, cancellation races, final valuation and permitted kill behavior. Re-run conformance tests against supplied fixtures before claiming compatibility.
6. Measure transport-inclusive latency and scoring with real tournament rules. Local PnL is not an official score.

Implement `ExecutionTransport` (`now_ms`, registration, send, cancel) and poll the gateway on an independent heartbeat. Fee validation uses the configured per-fill integer-ppm schedule; translate venue conventions explicitly. Send/cancel exceptions retain reservations because delivery may be uncertain. Report gaps have bounded buffering and heartbeat-enforced timeout; integrity faults require reconciliation beyond ordinary manual recovery. The local simulator does not implement retransmission, persistent journals or a trusted reset procedure for a real venue.

## Metadata and date

Candidate full name, institution/roll and repository URL remain UNSET until supplied. Do not infer them from a Windows path or Git author. The PDF says **Sunday, 5:00 PM IST**, without a date. The requested target **December 6, 2026, 5:00 PM Asia/Kolkata** is consistent with Sunday but remains provisional pending coordinator confirmation. The source has inconsistent illustrative problem numbers; the selected identifier is correctly Problem 3 — Adversarial Market-Making Agent.

## Frozen commit and self-reference

A commit cannot ordinarily contain its own final hash as file content because changing that content changes the hash. `SUBMISSION.md` identifies a solution-version commit that is an ancestor of the final documentation commit. The exact frozen submission SHA is emitted in an external manifest after the final commit. Send that exact 40-character value to the coordinator alongside the repository URL. This is a clearly flagged deviation from a literal self-referential interpretation of the template and needs human review.

Publication is intentionally not performed. To publish when authorized, create an accessible GitHub repository, add its URL as a remote, then push the selected frozen branch and verify the coordinator/reviewers can access it. Do not publish candidate details or grant access without checking the intended recipients. Do not push post-deadline commits to the submitted branch. Ensure the final SHA was created before the confirmed cutoff. Keep subsequent experiments on an unsubmitted branch or separate repository.
