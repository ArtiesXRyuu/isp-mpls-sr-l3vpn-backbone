.DEFAULT_GOAL := help

PROFILE ?=
PYTHON ?= $(if $(wildcard .venv/bin/python),$(CURDIR)/.venv/bin/python,python3)
BOOTSTRAP_PYTHON ?= $(PYTHON)
ifneq ($(wildcard artifacts/setup/node/bin/node),)
export PATH := $(CURDIR)/artifacts/setup/node/bin:$(PATH)
endif
ALLOW_SYSTEM ?= 0
ALLOW_DOCKER_SERVICE ?= 0
ALLOW_MODULES ?= 0
export LAB_PYTHON = $(PYTHON)
REPORT_FORMAT ?= text
RESILIENCE ?= none
CONTINUE_ON_FAILURE ?= 0
profile_option = $(if $(PROFILE),--profile "$(PROFILE)")
scenario_option = $(if $(SCENARIO),--scenario $(foreach scenario,$(SCENARIO),"$(scenario)"))
resilience_options = $(scenario_option) \
	$(if $(REPETITIONS),--repetitions "$(REPETITIONS)") \
	$(if $(INTERVAL),--interval "$(INTERVAL)") \
	$(if $(PROBE_TIMEOUT),--probe-timeout "$(PROBE_TIMEOUT)") \
	$(if $(WARMUP),--warmup "$(WARMUP)") \
	$(if $(RECOVERY_WINDOW),--recovery-window "$(RECOVERY_WINDOW)") \
	$(if $(POLL_INTERVAL),--poll-interval "$(POLL_INTERVAL)") \
	$(if $(STABLE_PROBES),--stable-probes "$(STABLE_PROBES)")

.PHONY: help validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy validate-inventory generate generate-all check-generated sync-generated collect-state healthcheck test-automation-offline validate-static lint test-unit test-offline test-regression test-coverage test-ci test-parser validate-workflows test-runtime test-runtime-all acceptance-report

help:
	@printf '%s\n' 'Targets: validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy' \
		'Test targets: lint test-unit test-offline test-regression test-coverage test-ci test-parser test-runtime test-runtime-all acceptance-report' \
		'Automation targets: validate-inventory generate generate-all check-generated sync-generated collect-state healthcheck test-automation-offline' \
		'Setup targets: setup-check setup-plan setup doctor verify-installation release-check' \
		'Deploy with PROFILE=base (default), PROFILE=isis, PROFILE=ldp, PROFILE=ldp-vpn, or PROFILE=sr-mpls.'

validate: validate-static
	"$(PYTHON)" scripts/test_sr_mpls_offline.py
	"$(PYTHON)" scripts/test_resilience_offline.py
	"$(PYTHON)" scripts/test_automation_offline.py

validate-static:
	"$(PYTHON)" scripts/validate_topology.py
	"$(PYTHON)" scripts/validate_sr_mpls.py
	"$(PYTHON)" scripts/network_automation.py validate-inventory
	"$(PYTHON)" scripts/network_automation.py check-references
	"$(PYTHON)" -m py_compile scripts/*.py scripts/automation/*.py tests/unit/*.py conftest.py
	bash -n scripts/preflight.sh
	sh -n configs/base/daemons
	sh -n configs/isis/daemons
	sh -n configs/ldp/daemons
	sh -n configs/l3vpn/daemons
	sh -n configs/sr-mpls/daemons-core
	sh -n configs/sr-mpls/daemons-pe
	sh -n configs/sr-mpls/wait-label-manager.sh
	sh -n configs/ldp/start.sh
	sh -n configs/ldp/network.sh
	sh -n configs/base/network.sh
	sh -n configs/hosts/gateway.sh

validate-frr:
	"$(PYTHON)" scripts/network_automation.py validate-frr

preflight:
	bash scripts/preflight.sh

deploy:
	"$(PYTHON)" scripts/lab.py deploy $(profile_option)

status:
	"$(PYTHON)" scripts/lab.py status $(profile_option)

test-base:
	"$(PYTHON)" scripts/lab.py test-base $(profile_option)

test-isis:
	"$(PYTHON)" scripts/test_isis.py $(profile_option)

test-ldp:
	"$(PYTHON)" scripts/test_ldp.py $(profile_option)

test-l3vpn:
	"$(PYTHON)" scripts/test_l3vpn.py $(profile_option)

test-sr-mpls:
	"$(PYTHON)" scripts/test_sr_mpls.py $(profile_option)

test-resilience:
	"$(PYTHON)" scripts/test_resilience.py $(profile_option) $(resilience_options)

test-resilience-offline:
	"$(PYTHON)" scripts/test_resilience_offline.py

compare-resilience:
	"$(PYTHON)" scripts/compare_resilience.py $(resilience_options)

recover-fault:
	"$(PYTHON)" scripts/test_resilience.py --recover $(profile_option)

destroy:
	"$(PYTHON)" scripts/lab.py destroy $(profile_option)

validate-inventory:
	"$(PYTHON)" scripts/network_automation.py validate-inventory

generate:
	"$(PYTHON)" scripts/network_automation.py generate $(profile_option)

generate-all:
	"$(PYTHON)" scripts/network_automation.py generate

check-generated:
	@"$(PYTHON)" scripts/network_automation.py check-generated $(profile_option) --format "$(REPORT_FORMAT)"

sync-generated:
	"$(PYTHON)" scripts/network_automation.py sync-generated

collect-state:
	@"$(PYTHON)" scripts/network_automation.py collect-state $(profile_option)

healthcheck:
	@"$(PYTHON)" scripts/network_automation.py healthcheck $(profile_option) --format "$(REPORT_FORMAT)"

test-automation-offline:
	"$(PYTHON)" scripts/test_automation_offline.py

lint:
	"$(PYTHON)" scripts/run_tests.py lint

test-unit:
	"$(PYTHON)" scripts/run_tests.py unit

test-offline:
	"$(PYTHON)" scripts/run_tests.py offline

test-regression:
	"$(PYTHON)" scripts/run_tests.py regression

test-coverage:
	"$(PYTHON)" scripts/run_tests.py coverage

test-ci:
	"$(PYTHON)" scripts/run_tests.py ci

test-parser:
	"$(PYTHON)" scripts/run_tests.py parser

validate-workflows:
	"$(PYTHON)" scripts/validate_ci_assets.py workflows

READINESS_TIMEOUT ?= 120
READINESS_INTERVAL ?= 2
readiness_options = --readiness-timeout "$(READINESS_TIMEOUT)" --readiness-interval "$(READINESS_INTERVAL)"

test-runtime:
	"$(PYTHON)" scripts/run_acceptance.py --authorized --profile "$(PROFILE)" $(readiness_options)

test-runtime-all:
	"$(PYTHON)" scripts/run_acceptance.py --authorized --all --resilience "$(RESILIENCE)" $(readiness_options) $(if $(filter 1,$(CONTINUE_ON_FAILURE)),--continue-on-failure)

acceptance-report:
	@"$(PYTHON)" scripts/run_acceptance.py --report


.PHONY: setup-check setup-plan setup setup-system-packages setup-start-docker setup-load-modules doctor verify-installation release-check

setup-check:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py check

setup-plan:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py plan

setup:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py user

setup-system-packages:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py system-packages $(if $(filter 1,$(ALLOW_SYSTEM)),--authorized)

setup-start-docker:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py docker-service $(if $(filter 1,$(ALLOW_DOCKER_SERVICE)),--authorized)

setup-load-modules:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py modules $(if $(filter 1,$(ALLOW_MODULES)),--authorized)

doctor:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py doctor

verify-installation:
	"$(BOOTSTRAP_PYTHON)" scripts/host_setup.py verify

release-check:
	"$(PYTHON)" scripts/release_check.py
