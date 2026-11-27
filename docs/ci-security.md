# CI and runtime security

All workflows use `contents: read` and disable checkout credential
persistence. GitHub actions are pinned to full commit IDs verified
against their upstream tags. Hosted jobs cancel superseded checks for
the same ref. Dedicated runtime jobs serialize across the repository
without canceling active work.

| Action | Verified release | Commit |
| --- | --- | --- |
| [Checkout](https://github.com/actions/checkout/releases/tag/v4.2.2) | v4.2.2 | `11bd71901bbe5b1630ceea73d27597364c9af683` |
| [Setup Python](https://github.com/actions/setup-python/releases/tag/v5.6.0) | v5.6.0 | `a26af69be951a213d495a4c3e4e4022e16d87065` |
| [Setup Node.js](https://github.com/actions/setup-node/releases/tag/v4.4.0) | v4.4.0 | `49933ea5288caeca8642d1e84afbd3f7d6820020` |
| [Upload artifact](https://github.com/actions/upload-artifact/releases/tag/v4.6.2) | v4.6.2 | `ea165f8d65b6e75b540449e92b4886f43607fa02` |

Pull requests use the ordinary `pull_request` event on GitHub-hosted
runners. The parser starts the pinned FRR image with networking disabled
and passes generated candidates via standard input. Scripts verify
pinned official release and source hashes before executing downloaded
actionlint and Containerlab binaries. The tar readers select only the
expected executable member. npm uses a lockfile with integrity hashes
and disables dependency lifecycle scripts.

Runtime requires an explicit manual confirmation and a main SHA
verified against the checked-out main history. The selected mode
reaches the shell via an environment variable and passes a fixed
allowlist. Use a dedicated, disposable Linux VM for the labeled runner.
Repository visibility, branch protection and runner registration were
left to the repository owner.

Artifact uploads use explicit report paths and seven-day retention.
The runtime workflow uploads summary files only. The report metadata
records OS and kernel without hostnames and omits environment dumps,
Docker credentials, raw logs, and PCAP files. Existing deployment token,
Docker label, snapshot hash and recovery journal checks still apply to
live teardown. SIGINT, SIGTERM and SIGHUP use the normal cleanup path.
Forced process termination can leave a deployment record or recovery
journal for the operator to inspect on the same host.

[GitHub secure use reference](https://docs.github.com/en/actions/reference/security/secure-use) ·
[Containerlab release](https://github.com/srl-labs/containerlab/releases/tag/v0.72.0) ·
[Actionlint release](https://github.com/rhysd/actionlint/releases/tag/v1.7.7)
