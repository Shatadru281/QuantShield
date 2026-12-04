.PHONY: run test benchmark stress dashboard profile
run:
	python scripts/run.py sample
test:
	python scripts/run.py test
benchmark:
	python scripts/run.py benchmark
stress:
	python scripts/run.py stress
dashboard:
	python scripts/run.py dashboard
profile:
	python scripts/run.py profile
