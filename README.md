# R13 — Patrimoine et Occupation des Salles (PUI-UBMA)

Plateforme de gestion du patrimoine et d'occupation des salles pour **l'Université Badji Mokhtar Annaba (PUI-UBMA)** (`bithack-4thlayer`).

## Stack Technique
- **Frontend & API :** Next.js (App Router, TypeScript strict, Tailwind CSS v4, OpenAPI 3.1)
- **Base de données :** PostgreSQL 16 + Drizzle ORM + extension `btree_gist`
- **Cache & Temps Réel :** Redis 7 (cache catalogue <300ms, idempotence, SSE pub/sub)
- **Notifications:** Mailpit SMTP (`127.0.0.1:1025`, UI `http://127.0.0.1:8025`)
- **IA :** Vercel AI SDK + deepseek/grok
