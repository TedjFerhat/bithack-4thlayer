# R13 — UBMAsys (Patrimoine & Occupation des Salles V2.0)

Plateforme de gestion du patrimoine immobilier, des attributions semestrielles, des réservations, de la maintenance et de l'interopérabilité pour l'Université Badji Mokhtar Annaba (`bithack-4thlayer`).

## Couverture CDC R13 V2.0

- **Modules M1–M9** : Authentification & RBAC/2FA (`M1`), Référentiel Patrimoine & Inventaire R7 (`M2`), Attributions Semestrielles & Amphis Partagés (`M3`), Réservations & Anti-Conflit (`M4`), Calendrier Universitaire (`M5`), Maintenance & Escalade SLA (`M6`), Notifications & Audit (`M7`), Tableaux de Bord `TB-01..TB-04` (`M8`), Exports PDF/Excel `D-01..D-05` & Interopérabilité R1/R2 (`M9`).
- **Règles de gestion RG-01–RG-16** : Périmètres faculté/département/central (`RG-01..RG-03`), anti-double-réservation `btree_gist` (`RG-04`), blocage jours fériés/maintenance (`RG-05..RG-06`), capacité normale vs examen 50% (`SA-04`), taux d'occupation réel vs réservé (`RG-11`), escalade SLA 48h/7j (`RG-12`), traçabilité `audit_logs` (`RG-16`).
- **Workflows W1–W4 & Bonus** : Cycle complet réservation/présence (`W1`), attribution semestrielle & copie S-1 (`W2`), ticket maintenance & SLA (`W3`), arbitrage inter-départemental (`W4`), carte 3D campus `/campus`, accès rapide démo 12 rôles sur `/login`, simulation horloge SLA.

## Démarrage en 1 commande

```bash
docker compose up --build
```

Réinitialiser / re-seeder la base de données (kit R13 V2.0 complet : 8 facultés, 2 salles centrales, 40 salles Technologie, 300 items R7, 150+ réservations, 10 tickets) :

```bash
docker compose exec api python -m app.seed
```

### URLs locales

- **Application Web (Desktop Light Mode)** : `http://localhost:3000`
- **Carte 3D Campus (Dark Mode)** : `http://localhost:3000/campus`
- **API Swagger / OpenAPI** : `http://localhost:8000/api/v1/docs`

## Comptes de démonstration V2.0

Mot de passe unique pour tous les comptes : `12345678`

| Rôle | Email | Périmètre / Fonction | 2FA TOTP |
| :--- | :--- | :--- | :--- |
| `A1` | `a1@univ-annaba.dz` | Étudiant — consultation uniquement (`RG-09`) | Non |
| `A2` | `a2_1@univ-annaba.dz` | Enseignant 1 — Département Informatique | Non |
| `A2` | `a2_2@univ-annaba.dz` | Enseignant 2 — Département Électronique | Non |
| `A3` | `a3_salles@univ-annaba.dz` | Gestionnaire de salles & patrimoine (`gestionnaire_salles`) | Non |
| `A3` | `a3_maint@univ-annaba.dz` | Responsable maintenance (`responsable_maintenance`) | Non |
| `A3` | `a3_agent@univ-annaba.dz` | Agent de maintenance (`agent_maintenance`) | Non |
| `N1` | `n1_info@univ-annaba.dz` | Chef de département — Informatique (`TB-01`) | Non |
| `N1` | `n1_elec@univ-annaba.dz` | Chef de département — Électronique (`TB-01`) | Non |
| `N2` | `n2@univ-annaba.dz` | Doyen / SG — Faculté de Technologie (`TB-03`) | Non |
| `N3` | `n3@univ-annaba.dz` | Rectorat MGx — Salles centrales & Vue globale (`TB-04`) | Non |
| `N4` | `n4@univ-annaba.dz` | Directeur de laboratoire — Département Électronique | Non |
| `ADMIN` | `admin@univ-annaba.dz` | Super-administrateur système | Oui |

*(Comptes alias également seedés : `a2@univ-annaba.dz`, `a3@univ-annaba.dz`, `n1@univ-annaba.dz`.)*

## Stack & Documentation

- **Front** : Next.js 16 (App Router, TypeScript strict, Tailwind v4), mode clair bureautique (carte 3D `/campus` en mode sombre), FR / AR (RTL) / EN.
- **Back** : FastAPI (Python 3.12), SQLAlchemy 2.0 async (`asyncpg`), Alembic, Argon2id + JWT (`HS256`) + TOTP (`pyotp`).
- **Data** : PostgreSQL 16 (`btree_gist`) + Redis 7.
- **Schéma DB** : [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md)
- **Contrat OpenAPI** : [docs/openapi_r13_contract.json](docs/openapi_r13_contract.json)

## Vérification locale

```bash
# Backend (depuis apps/api)
pytest -v

# Frontend (depuis la racine)
npm run build
```
