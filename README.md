# R13 — PUI-UBMA

Gestion du patrimoine et des réservations de salles pour l'Université Badji Mokhtar Annaba (`bithack-4thlayer`)

## Stack

- **Front** : Next.js (App Router, TS strict, Tailwind v4), thème sombre Obsidienne (`#090A0E`), FR / AR (RTL) / EN.
- **Back** : FastAPI (Python 3.12), SQLAlchemy 2.0 async (`asyncpg`), Alembic. Auth : Argon2id, JWT (`HS256`), TOTP (`pyotp`) et Cloudflare Turnstile.
- **Data** : PostgreSQL 16 (`btree_gist` / `pgcrypto` pour empêcher les doubles réservations en base) + Redis 7 (cache, idempotence, SSE).

## Comptes de test

Mot de passe  : `12345678`

- `admin@univ-annaba.dz` (`ADMIN`) — Super-admin (MFA obligatoire)
- `a3@univ-annaba.dz` (`A3`) — Personnel ATS / maintenance (MFA obligatoire)
- `n1@univ-annaba.dz` (`N1`) — Chef de département, Bloc A (MFA obligatoire)
- `n2@univ-annaba.dz` (`N2`) — Vice-Doyen, Faculté de Technologie (MFA obligatoire)
- `n3@univ-annaba.dz` (`N3`) — Rectorat (MFA obligatoire)
- `a1@univ-annaba.dz` (`A1`) — Étudiant (JWT direct)
- `a2@univ-annaba.dz` (`A2`) — Enseignant (JWT direct)
- `n4@univ-annaba.dz` (`N4`) — Directeur de labo, Bloc B (JWT direct)
