.PHONY: up down shell venv check-ollama check-chroma test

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

check-chroma:
	docker compose exec app python scripts/check_chroma.py

test:
	docker compose exec app pytest