# Release readiness

The candidate source identifies itself as `v1.0.0-rc.1`. The release
gate runs code, offline and pinned parser checks independently and
verifies the newest full runtime attempt for the checked-out revision.
Campaign start time determines order for new reports. Smoke, no-resilience
and single-profile reports are ignored by the release gate. A failed,
stale or mismatched newest full attempt blocks qualification. An unreadable
report also blocks qualification because its scope cannot be determined.
An absent, expired, dirty, incomplete, or modified record leaves
stable readiness open and the command returns nonzero.

The runtime runner seals a successful full campaign only after its
final cleanup check. The gate requires five owned baseline
deployments, the separate VPN comparison deployments, and 72 distinct
trials across F01–F12, the two VPN profiles and three repetitions.
It checks release revision, exact inventory and generated configuration
hashes, pinned image, owned deployment and trial identities, profile
health, correlated packet evidence, and fault restoration. Evidence is
valid for 30 days from the campaign start.
The gate replays transport and VPN packet correlation against recorded
RIB, LFIB, interface and service-label observations. It checks PE ingress
and wrong-tenant captures, and recomputes loss and recovery for every
trial from the original monotonic probe events and recorded observation
windows. Full runs created before this evidence format need a new run. A later or different
revision requires its own run.

The receipt contains per-file SHA-256 digests and a local HMAC under
an owner-only key at `runtime/.acceptance-key`. The gate rechecks
the current source and all retained files. Keep the key private and
retain the original campaign and runtime directories. The HMAC gives
integrity under a trusted host and owner. It does not establish remote
attestation or defend against a compromised account with key access.

A passing gate is evidence for a separate release decision. The gate
does not change Git refs or publish artifacts. Resolve the dependency
advisories and review the recorded limitations before claiming a
stable, operational release. [Audit](final-audit.md) · [Linux quick start](linux-quickstart.md)
