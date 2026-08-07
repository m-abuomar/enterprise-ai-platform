.PHONY: up down shell venv check-ollama test

up:
	docker compose up -d --build

down:
	docker compose down

shell:
	docker compose exec app bash

venv:
	./scripts/setup-venv.sh

check-ollama:
	docker compose exec app python scripts/check_ollama.py

test:
	docker compose exec app pytest