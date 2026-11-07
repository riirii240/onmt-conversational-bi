.PHONY: install lint test run monitoring docker

install:
	pip install -e ".[dev]"
	pre-commit install

lint:
	ruff check src tests
	mypy src

test:
	pytest --cov=onmt_assistant

run:
	uvicorn onmt_assistant.api.main:app --reload

monitoring:
	onmt-monitoring

docker:
	docker compose up --build
