# R13 — Patrimoine et Occupation des Salles (PUI-UBMA)

Plateforme de gestion du patrimoine immobilier et d'occupation des salles pour **l'Université Badji Mokhtar Annaba (PUI-UBMA)** (`bithack-4thlayer`).

## Stack Technique

- **Frontend :** Next.js (App Router, TypeScript strict, Tailwind CSS v4, thème Obsidienne `#090A0E` / Contraste élevé, multilingue `FR` / `AR` RTL / `EN`)
- **Backend & ORM :** Python 3.12 · SQLAlchemy 2.0 (async `asyncpg`) · Alembic + Next.js Route Handlers / OpenAPI 3.1
- **Base de données :** PostgreSQL 16 + extensions `btree_gist` & `pgcrypto` (contrainte d'exclusion `EXCLUDE USING gist` garantissant zéro double réservation)
- **Cache & Temps Réel :** Redis 7 (cache catalogue `<300ms`, idempotence, SSE pub/sub)
- **Notifications (Dev) :** Mailpit SMTP (`127.0.0.1:1025`, Web UI `http://127.0.0.1:8025`)
- **IA :** Vercel AI SDK + Zod (Copilot `K`, Domino Relocator, Vision Triage)
