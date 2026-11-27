# Ubuntu 24.04 Linux quick start

Use a dedicated, authorized Ubuntu 24.04 LTS amd64 VM with a local
rootful Docker Engine and a kernel containing VRF and MPLS routing
and IP encapsulation support. The setup automation supports Ubuntu
24.04 only. It uses a wheel lock verified with CPython 3.10 and 3.12.
The source minimum is Python 3.10. Use a currently patched interpreter
in one of the verified series.

## System prerequisites

Install Git and GNU Make from the Ubuntu package manager if the
machine has neither. After cloning the private repository using your
authorized GitHub access, run these from its root directory:

```sh
make setup-plan
make setup-check
sudo make setup-system-packages ALLOW_SYSTEM=1 BOOTSTRAP_PYTHON=/usr/bin/python3
```

Install Docker Engine separately if absent. Review the official Ubuntu
instructions and package-maintainer service behavior for the target
host before authorizing installation. Preserve any existing compatible
Engine. The repository does not install or replace Docker, edit package
sources, or change group membership. Control of the Docker daemon is
root-equivalent. [Official Ubuntu Docker Engine guide](https://docs.docker.com/engine/install/ubuntu/)

Start the installed service and load modules only if required and
authorized. The start command starts the installed service for the
current session without enabling it at boot.

```sh
sudo make setup-start-docker ALLOW_DOCKER_SERVICE=1 BOOTSTRAP_PYTHON=/usr/bin/python3
sudo make setup-load-modules ALLOW_MODULES=1 BOOTSTRAP_PYTHON=/usr/bin/python3
```

## Repository installation and qualification

As the repository owner without root privileges, run:

```sh
make setup BOOTSTRAP_PYTHON=python3.12
make verify-installation
make test-ci
make test-parser
```

Setup installs wheels into `.venv` with the lock hashes, runs npm in
the repository with install scripts disabled, and verifies the local
Containerlab and Actionlint artifacts. If the host lacks a compatible
Node.js (22.12 or later in the 22.x series) and npm pair, setup installs
the verified Node 22 archive under `artifacts/setup/`. Make selects the project
interpreter and locally installed tool paths. An existing incompatible
virtual environment must be moved aside explicitly before rebuilding.

From an authorized administrative context on the dedicated lab host,
run the following with the same checkout and Docker socket. If using a
separate shell for privileged runtime, use the same account or privilege
context for the final gate so it can verify the private receipt key.

```sh
make doctor
make preflight
make test-runtime-all RESILIENCE=smoke
make test-runtime-all RESILIENCE=full
make acceptance-report
make release-check
make status
```

Run against a clean, committed revision. The smoke command is optional
and records one F02 trial per VPN profile. The full command qualifies
all five profiles and 72 resilience trials with measurements. Wait for
verified cleanup between runs. Read [troubleshooting](troubleshooting.md)
if any stage is blocked or a recovery journal remains.
