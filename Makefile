.PHONY: install lint typecheck test test-live run docker

install:
	pip install -e ".[dev]"

lint:
	ruff check src tests

typecheck:
	mypy

test:
	COMMS_ENV=test pytest -q -m "not live"

test-live:
	COMMS_ENV=dev pytest -q -m live

run:
	uvicorn comms_agent.api.main:app --reload

docker:
	docker build -t communication-agent .
