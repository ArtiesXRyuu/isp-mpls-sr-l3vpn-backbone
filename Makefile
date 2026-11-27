.DEFAULT_GOAL := help

PROFILE ?=
PYTHON ?= python3
export LAB_PYTHON = $(PYTHON)
REPORT_FORMAT ?= text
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

.PHONY: help validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy validate-inventory generate generate-all check-generated sync-generated collect-state healthcheck test-automation-offline

help:
	@printf '%s\n' 'Targets: validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy' \
		'Automation targets: validate-inventory generate generate-all check-generated sync-generated collect-state healthcheck test-automation-offline' \
		'Deploy with PROFILE=base (default), PROFILE=isis, PROFILE=ldp, PROFILE=ldp-vpn, or PROFILE=sr-mpls.'

validate:
	"$(PYTHON)" scripts/validate_topology.py
	"$(PYTHON)" scripts/validate_sr_mpls.py
	"$(PYTHON)" scripts/test_sr_mpls_offline.py
	"$(PYTHON)" scripts/test_resilience_offline.py
	"$(PYTHON)" scripts/network_automation.py validate-inventory
	"$(PYTHON)" scripts/network_automation.py check-references
	"$(PYTHON)" scripts/test_automation_offline.py
	"$(PYTHON)" -m py_compile scripts/*.py scripts/automation/*.py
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
