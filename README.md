# R13 — Patrimoine et Occupation des Salles (PUI-UBMA)

Plateforme de gestion du patrimoine immobilier et d'occupation des salles pour **l'Université Badji Mokhtar Annaba (PUI-UBMA)** (`bithack-4thlayer`).

## Stack Technique

- **Frontend :** Next.js (App Router, TypeScript strict, Tailwind CSS v4, thème Obsidienne `#090A0E` / Contraste élevé, multilingue `FR` / `AR` RTL / `EN`)
- **Backend & ORM :** Python 3.12 · SQLAlchemy 2.0 (async `asyncpg`) · Alembic + Next.js Route Handlers / OpenAPI 3.1
- **Base de données :** PostgreSQL 16 + extensions `btree_gist` & `pgcrypto` (contrainte d'exclusion `EXCLUDE USING gist` garantissant zéro double réservation)
- **Cache & Temps Réel :** Redis 7 (cache catalogue `<300ms`, idempotence, SSE pub/sub)
- **Notifications (Dev) :** Mailpit SMTP (`127.0.0.1:1025`, Web UI `http://127.0.0.1:8025`)
- **IA :** Vercel AI SDK + Zod (Copilot `⌘K`, Domino Relocator, Vision Triage)

## Démarrage rapide

### 1. Variables d'environnement et infrastructure Docker

```bash
cp .env.example .env
docker compose up -d
```

Services exposés en local (`127.0.0.1`) :
- PostgreSQL 16 : `127.0.0.1:5432`
- Redis 7 : `127.0.0.1:6379`
- Mailpit SMTP / UI : `127.0.0.1:1025` / `http://127.0.0.1:8025`

### 2. Migrations PostgreSQL & Tests de concurrence (`apps/api`)

```bash
cd apps/api
uv venv .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\pytest.exe -v
```

Le test `tests/test_db_concurrency.py` vérifie que sur 5 insertions concurrentes de réservations `confirmee` sur le même créneau et la même salle, **exactement 1 réussit** et **4 échouent** avec `IntegrityError` (contrainte `excl_reservations_confirmed_overlap`).

### 3. Application Web Next.js

```bash
npm install
npm run dev
```

Points de contrôle :
- Interface Web (`FR` / `AR` RTL / `EN`) : `http://127.0.0.1:3000`
- Santé & télémétrie (PostgreSQL + `btree_gist` + `pgcrypto` + Redis) : `http://127.0.0.1:3000/api/health`

## Livrables & Architecture Base de Données

- [docs/DATABASE_SCHEMA.md](./docs/DATABASE_SCHEMA.md) — Spécification complète PostgreSQL 16 (14 enums, 10 tables, contrainte `EXCLUDE USING gist`, indexation `<300ms`, contrats JSONB).
