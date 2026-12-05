# R13 — UBMAsys (Patrimoine & Occupation des Salles V2.0)

Plateforme de gestion du patrimoine universitaire , des attributions semestrielles, des réservations, de la maintenance et de l'interopérabilité pour l'Université Badji Mokhtar Annaba (`bithack-4thlayer`).

## what we made here for yall :

- **Modules M1–M9** : Authentification & RBAC/2FA (`M1`), Référentiel Patrimoine & Inventaire R7 (`M2`), Attributions Semestrielles & Amphis Partagés (`M3`), Réservations & Anti-Conflit (`M4`), Calendrier Universitaire (`M5`), Maintenance & Escalade SLA (`M6`), Notifications & Audit (`M7`), Tableaux de Bord `TB-doyen.....-TB-agent` (`M8`), Editioning ANd Exports PDF/Excel & Interopérabilité R1/R2 (`M9`).
- **Règles de gestion RG-01–RG-16** : Périmètres faculté/département/central (`RG-01..RG-03`), anti-double-réservation `btree_gist` (`RG-04`), blocage jours fériés/maintenance (`RG-05..RG-06`), capacité normale vs examen 50% (`SA-04`), taux d'occupation réel vs réservé (`RG-11`), escalade SLA 48h/7j (`RG-12`), traçabilité `audit_logs` (`RG-16`).
- **Workflows W1–W4 & Bonus** : Cycle complet réservation/présence (`W1`), attribution semestrielle & copie S-1 (`W2`), ticket maintenance & SLA (`W3`), arbitrage inter-départemental (`W4`), carte 3D campus `/campus`, passeport QR de salle `/passport/[token]` avec check-in temps réel `RG-11`, accès rapide démo 12 rôles sur `/login`, simulation horloge SLA.

---
make sure u dowanload all these prequisites:

- **Docker Desktop** (pour PostgreSQL 16 `btree_gist` et Redis 7)
- **Python 3.12+**
- **Node.js 20+** & **npm**

### Guide of running
first make sure u have docker and wsl installed 

```bash
docker compose up -d postgres redis
docker compose ps
```


```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

$env:DATABASE_URL="postgresql://pui_ubma:pui_ubma_secret@127.0.0.1:15432/r13_patrimoine"
$env:REDIS_URL="redis://127.0.0.1:6379"

alembic upgrade head
python -m app.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### RUNNING frontend w nextjs  on ""

Dans un second terminal, depuis la **racine** du dépôt :

```bash
npm install
npm run build
npm run start
```

or with Npm run dev

## liste des accounts 

Mot de passe : 12345678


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
| `ADMIN` | `admin@univ-annaba.dz` | Super-administrateur système | **Oui** |

*(Comptes alias également seedés : `a2@univ-annaba.dz`, `a3@univ-annaba.dz`, `n1@univ-annaba.dz`.)*

## the data used :

- **8 faculties and +40 salles 2departement , 3 blocs**
-
- **300 biens d'inventaire R7** 
- **more than 150 réservations** ( des réservations actives aujourd'hui pour le passeport QR, et 
**3 conflits d'arbitrage actifs** prêts pour  `/arbitrage`) **based on the rules gaved in the business model DE RG-04 jusqa rg-10**
- **10 tickets de maintenance** (dont 1 en retard pour la démo horloge SLA et 1 local à 2 pannes/30j pour l'alerte récurrence `MA-05`)


## Stack & Documentation

- **Front** : Next.js 16 (App Router, TypeScript strict, Tailwind v4), mode clair bureautique (carte 3D `/campus` en mode sombre), FR / AR (RTL) / EN.
- **Back** : FastAPI (Python 3.12), SQLAlchemy 2.0 async (`asyncpg`), Alembic, Argon2id + JWT (`HS256`) + TOTP (`pyotp`).
- **Data** : PostgreSQL 16 (`btree_gist`) + Redis 7.
- **Schéma DB** : [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md)
- **Contrat OpenAPI** : [docs/openapi_r13_contract.json](docs/openapi_r13_contract.json)
