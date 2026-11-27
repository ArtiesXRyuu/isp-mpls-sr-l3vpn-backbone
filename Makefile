.DEFAULT_GOAL := help

PROFILE ?=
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

.PHONY: help validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy

help:
	@printf '%s\n' 'Targets: validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls test-resilience test-resilience-offline compare-resilience recover-fault destroy' \
		'Deploy with PROFILE=base (default), PROFILE=isis, PROFILE=ldp, PROFILE=ldp-vpn, or PROFILE=sr-mpls.'

validate:
	python3 scripts/validate_topology.py
	python3 scripts/validate_sr_mpls.py
	python3 scripts/test_sr_mpls_offline.py
	python3 scripts/test_resilience_offline.py
	python3 -m py_compile scripts/*.py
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
	python3 scripts/validate_sr_mpls.py --check-frr

preflight:
	bash scripts/preflight.sh

deploy:
	python3 scripts/lab.py deploy $(profile_option)

status:
	python3 scripts/lab.py status $(profile_option)

test-base:
	python3 scripts/lab.py test-base $(profile_option)

test-isis:
	python3 scripts/test_isis.py $(profile_option)

test-ldp:
	python3 scripts/test_ldp.py $(profile_option)

test-l3vpn:
	python3 scripts/test_l3vpn.py $(profile_option)

test-sr-mpls:
	python3 scripts/test_sr_mpls.py $(profile_option)

test-resilience:
	python3 scripts/test_resilience.py $(profile_option) $(resilience_options)

test-resilience-offline:
	python3 scripts/test_resilience_offline.py

compare-resilience:
	python3 scripts/compare_resilience.py $(resilience_options)

recover-fault:
	python3 scripts/test_resilience.py --recover $(profile_option)

destroy:
	python3 scripts/lab.py destroy $(profile_option)
