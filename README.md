# R13 — Patrimoine et Occupation des Salles (PUI-UBMA)

Plateforme de gestion du patrimoine immobilier et d'occupation des salles pour **l'Université Badji Mokhtar Annaba (PUI-UBMA)** (`bithack-4thlayer`).

## Stack Technique

- **Frontend :** Next.js (App Router, TypeScript strict, Tailwind CSS v4, thème Obsidienne `#090A0E` / Contraste élevé, multilingue `FR` / `AR` RTL / `EN`)
- **Backend & ORM :** FastAPI · Python 3.12 · SQLAlchemy 2.0 (async `asyncpg`) · Alembic · Argon2id · JWT (`HS256`) · `pyotp` (Google Authenticator TOTP) · Cloudflare Turnstile
- **Base de données :** PostgreSQL 16 + extensions `btree_gist` & `pgcrypto` (contrainte d'exclusion `EXCLUDE USING gist` garantissant zéro double réservation)
- **Cache & Temps Réel :** Redis 7 (cache catalogue `<300ms`, idempotence, anti-replay MFA, SSE pub/sub)
- **Notifications (Dev) :** Mailpit SMTP (`127.0.0.1:1025`, Web UI `http://127.0.0.1:8025`)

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

### 2. Migrations, Seed UBMA & Tests (`apps/api`)

```bash
cd apps/api
uv venv .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\pytest.exe -v
```

Lancer l'API FastAPI :

```bash
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

## Comptes de Démonstration UBMA (`@univ-annaba.dz`)

Mot de passe unique pour tous les comptes de démonstration : **`12345678`**

| Email | Identifiant | Rôle | Périmètre | MFA (Google Authenticator) |
| :--- | :--- | :---: | :--- | :--- |
| `admin@univ-annaba.dz` | `ADMIN` | `ADMIN` | Super-Administrateur (accès total tous modules) | **Obligatoire (TOTP)** |
| `a1@univ-annaba.dz` | `A1` | `A1` | Étudiant (`usage_libre`, QR Pass, signalement) | Optionnel (JWT direct) |
| `a2@univ-annaba.dz` | `A2` | `A2` | Enseignant (cours, réunions, signalement) | Optionnel (JWT direct) |
| `a3@univ-annaba.dz` | `A3` | `A3` | Personnel ATS (maintenance, blocage, relocalisation) | **Obligatoire (TOTP)** |
| `n1@univ-annaba.dz` | `N1` | `N1` | Chef de Département (Bloc A) | **Obligatoire (TOTP)** |
| `n2@univ-annaba.dz` | `N2` | `N2` | Vice-Doyen / Faculté (Faculté de Technologie) | **Obligatoire (TOTP)** |
| `n3@univ-annaba.dz` | `N3` | `N3` | Rectorat (global, règles de priorité, arbitrage) | **Obligatoire (TOTP)** |
| `n4@univ-annaba.dz` | `N4` | `N4` | Directeur de Laboratoire (Bloc B) | Optionnel (JWT direct) |

## Livrables Documentation

- [docs/DATABASE_SCHEMA.md](./docs/DATABASE_SCHEMA.md) — Spécification complète PostgreSQL 16 (14 enums, 10 tables, contrainte `EXCLUDE USING gist`, indexation `<300ms`).
- [docs/SECURITY_AND_SEED.md](./docs/SECURITY_AND_SEED.md) — Contrat de sécurité (verrouillage `@univ-annaba.dz`, Cloudflare Turnstile, TOTP MFA `pyotp`, matrice RBAC, audit logs) et jeu de données UBMA idempotent.
