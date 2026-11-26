.DEFAULT_GOAL := help

PROFILE ?=
profile_option = $(if $(PROFILE),--profile "$(PROFILE)")

.PHONY: help validate validate-frr preflight deploy status test-base test-isis destroy

help:
	@printf '%s\n' 'Targets: validate validate-frr preflight deploy status test-base test-isis destroy' \
		'Deploy with PROFILE=base (default) or PROFILE=isis.'

validate:
	python3 scripts/validate_topology.py
	python3 scripts/validate_isis.py
	python3 -m py_compile scripts/*.py
	bash -n scripts/preflight.sh
	sh -n configs/base/daemons
	sh -n configs/isis/daemons
	sh -n configs/base/network.sh
	sh -n configs/hosts/gateway.sh

validate-frr:
	python3 scripts/validate_isis.py --check-frr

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

destroy:
	python3 scripts/lab.py destroy $(profile_option)
