.PHONY: up down build migrate ingest test test-frontend lint lint-frontend audit-frontend logs

up:
	docker compose up --build -d

down:
	docker compose down

build:
	docker compose build

migrate:
	docker compose exec backend alembic upgrade head

# Full pipeline: load catalog -> merge harvester data -> compute embeddings/categories.
ingest:
	docker compose exec backend python -m scripts.load_catalog
	docker compose exec backend python -m scripts.harvest_novagen
	docker compose exec backend python -m scripts.build_embeddings

test:
	docker compose exec backend pytest

test-frontend:
	docker compose run --rm --entrypoint npm frontend run test

lint:
	docker compose run --rm -v "$(CURDIR)/backend:/app" --entrypoint ruff backend check .

lint-frontend:
	docker compose run --rm --entrypoint npm frontend run lint

audit-frontend:
	docker compose run --rm --entrypoint npm frontend audit

logs:
	docker compose logs -f backend
