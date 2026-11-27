# Testing framework

The three existing unittest files remain the authoritative sources
for the 78 existing regressions. Pytest collects them directly along
with `tests/unit/`. The configured file patterns and test paths keep
the live scripts out of normal discovery. Strict marker validation
covers unit, static, offline, regression, parser, integration, runtime,
isolation, resilience, and security. The centralized runner invokes
parser and runtime stages explicitly, outside Pytest.

| Category | Entry point | Resources |
| --- | --- | --- |
| Static | `make validate-static`, `make lint` | Source files, pinned static analysis tools, and Mermaid dependencies |
| Unit and regression | `make test-unit`, `make test-regression` | Python, temporary files, and mocked lab operations |
| Combined offline | `make test-offline`, `make test-ci` | Static checks, Pytest, and deterministic profile builds |
| Coverage | `make test-coverage` | Branch coverage across repository Python scripts |
| Parser and topology | `make test-parser` | Pinned FRR image, checksum-verified Containerlab release and schema, Docker with a local socket |
| Integration and runtime | `make test-runtime PROFILE=base`, `make test-runtime-all` | Explicitly authorized, compatible Linux host and an empty deployment |
| Isolation | Existing VPN profile commands and the offline trace/ownership regressions | Real ingress and egress evidence only in live campaigns |
| Resilience | `make test-runtime-all RESILIENCE=smoke` or `RESILIENCE=full` | Separate live VPN profile trials after health and acceptance |

Runtime test helpers, the parser, and deployment ownership logic are
reused. The centralized runner is under `scripts/` alongside the original
entry points. The test runner and report regressions are in
`tests/unit/`, and generate their fixtures in temporary directories.
The repository has no fixture directory containing synthetic PCAPs or
precomputed runtime verdicts.

## Installation and coverage

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.txt
python -m pip check
npm ci --prefix ci --ignore-scripts --no-audit --no-fund
make test-ci
make test-parser
```

The development lock retains PyYAML 6.0.3, Jinja2 3.1.6, and MarkupSafe
3.0.3, and pins the additional Python tools and their transitive
dependencies to published wheel hashes. The lock supports CPython on
Linux amd64. Use Node.js 22.12 or later in the 22.x series for the CI
assets. The parser and workflow tool release digests are tracked
separately.

Each run stores stage JSON, Markdown, JUnit XML, CSV, and stage logs
under `test-results/<mode>-*/`. Pytest writes its own JUnit report and,
in coverage mode, terminal branch coverage, Coverage XML and Coverage
HTML. Missing evidence fails a stage that requires it. BLOCKED and
NOT RUN appear as skipped entries with reasons in the stage JUnit
report. JSON retains their exact status and null values for missing
times or exit codes. Individual logs and live captures remain local.
The coverage baseline measures offline execution and includes live-only
code in the denominator. A coverage threshold can be set after the
baseline is reviewed.

[CI workflow](ci-cd.md) · [Runtime acceptance](runtime-acceptance.md) · [Validation results](testing-validation.md)
