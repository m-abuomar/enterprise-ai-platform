.PHONY: up down shell venv

up:
	docker compose up -d --build

down:
	docker compose down

shell:
	docker compose exec app bash

venv:
	./scripts/setup-venv.sh