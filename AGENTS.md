# Repository instructions

- Work within the requested roadmap phase. Implement later phases only when the
  user requests them.
- Use English for technical documentation, identifiers, comments, and commit
  messages. Preserve the original brief under `development/prompts/`.
- Use the existing checkout. Preserve user changes and keep generated files,
  lab state, captures, and credentials out of commits. Keep visibility and
  licensing decisions with the repository owner.
- Treat `inventory/devices.yml` and `inventory/links.yml` as the design inputs
  for node and link data. When changing them, update the addressing plan,
  topology diagram, architecture, and affected acceptance criteria together.
- Keep infrastructure based on Linux and open-source tools. Review release
  provenance and pin build inputs and image digests before use.
- Keep LDP and SR-MPLS distinct. Verify the selected transport in the forwarding
  plane and validate positive and negative tenant cases before claiming a
  working VPN service.
- After architecture edits, parse both YAML inventories, check node and interface
  uniqueness, validate IPv4 membership and routing-context reuse, compare the
  diagram to the link graph, and verify local documentation links.
- For runtime changes, follow the corresponding acceptance criteria in
  `docs/test-plan.md`. Report exact checks executed and the outcome, including
  blocked checks and the host/runtime used. Use observed evidence for lab and
  performance claims.

- Treat the inventories and templates as the source for generated FRR
  configurations, daemon files, and the base topology. Compare with
  `make check-generated` and refresh reference files only through
  `make sync-generated`. Keep deployed snapshots and local generated
  builds out of commits.

- Use the explicit offline Pytest paths for ordinary regression work.
  Run parser and runtime acceptance through their separate opt-in
  targets. Require authorization for live operations and preserve
  evidence status and deployment ownership during cleanup.

- Run setup system operations only when explicitly authorized. Keep local
  acceptance keys, receipts, logs and packet captures outside tracked files.
  Stable release decisions require a full, matching live evidence record.
