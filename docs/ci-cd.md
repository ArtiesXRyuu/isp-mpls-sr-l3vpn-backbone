# GitHub Actions validation

[CI pipeline diagram](../diagrams/ci-pipeline.mmd)

| Workflow | Trigger | Work and evidence |
| --- | --- | --- |
| [Static and offline](../.github/workflows/static-validation.yml) | Pull request, push to main, manual | Python 3.10 and 3.12 on GitHub-hosted Ubuntu. Checks source, runs the offline regression and coverage suite, generates all profiles, verifies an independent second build, and checks drift. Uploads stage and Pytest reports, coverage, and offline logs. |
| [Pinned parser and topology](../.github/workflows/parser-validation.yml) | Pull request, push to main, manual | Verifies and pulls the pinned FRRouting linux/amd64 manifest, parses all generated configurations, and tests that an invalid command is rejected. Verifies the official Containerlab release archive and schema and checks all five topology graphs. |
| [Linux runtime](../.github/workflows/runtime-integration.yml) | Authorized manual dispatch on main | Uses a dedicated Linux amd64 runner with the `backbone-lab` label. Verifies the checked-out SHA belongs to main and runs preflight and organized profile acceptance. Uploads only runtime summary files. |

The static and parser pipelines run independently and leave live
acceptance open. Parser download and host prerequisites report BLOCKED
and cause the parser job to return nonzero. A parser rejection of valid
input, an accepted invalid command, a checksum mismatch, or a topology
difference fails the corresponding stage. Dependent stages retain their
NOT RUN status. Hosted jobs use UTC timestamps and short-lived evidence
artifacts. No automatic promotion, approval, or merge is configured.

The manual runtime workflow is implemented. A compatible self-hosted
runner was not registered or enabled in this phase. Local Linux
execution uses the same acceptance command without registration.

The lint stage includes Python and shell syntax, Ruff, ShellCheck,
yamllint, workflow syntax via actionlint, Git whitespace checks,
Markdown local references, Jinja2 rendering, and Mermaid parsing.
The six FRR daemon fragments are sourced by FRR, so only ShellCheck
SC2034 is suppressed for those exact files. Executable shell scripts use
the ordinary ShellCheck rules. Yamllint allows repository-sized pinned
image and action references and treats workflow trigger keys as keys.

[Workflow controls](ci-security.md) · [Validation results](testing-validation.md)
