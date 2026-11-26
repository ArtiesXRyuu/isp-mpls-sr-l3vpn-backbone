.DEFAULT_GOAL := help

.PHONY: help validate preflight deploy status test-base destroy

help:
	@printf '%s\n' 'Targets: validate preflight deploy status test-base destroy'

validate:
	python3 scripts/validate_topology.py
	python3 -m py_compile scripts/lab.py
	bash -n scripts/preflight.sh
	sh -n configs/base/daemons
	sh -n configs/base/network.sh
	sh -n configs/hosts/gateway.sh

preflight:
	bash scripts/preflight.sh

deploy:
	python3 scripts/lab.py deploy

status:
	python3 scripts/lab.py status

test-base:
	python3 scripts/lab.py test-base

destroy:
	python3 scripts/lab.py destroy
