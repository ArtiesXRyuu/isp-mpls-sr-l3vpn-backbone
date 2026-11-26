.DEFAULT_GOAL := help

PROFILE ?=
profile_option = $(if $(PROFILE),--profile "$(PROFILE)")

.PHONY: help validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls destroy

help:
	@printf '%s\n' 'Targets: validate validate-frr preflight deploy status test-base test-isis test-ldp test-l3vpn test-sr-mpls destroy' \
		'Deploy with PROFILE=base (default), PROFILE=isis, PROFILE=ldp, PROFILE=ldp-vpn, or PROFILE=sr-mpls.'

validate:
	python3 scripts/validate_topology.py
	python3 scripts/validate_sr_mpls.py
	python3 scripts/test_sr_mpls_offline.py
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

destroy:
	python3 scripts/lab.py destroy $(profile_option)
