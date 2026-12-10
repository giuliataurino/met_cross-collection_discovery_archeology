.PHONY: test run
test:
	PYTHONPATH=src python -m pytest -q tests
run:
	PYTHONPATH=src python -m met_arch_discovery.pipeline
