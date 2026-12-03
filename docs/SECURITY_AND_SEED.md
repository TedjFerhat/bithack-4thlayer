# SECURITY_AND_SEED.md — Server-Side Security, MFA, RBAC & Idempotent UBMA Seed Contract

## 1. Defense-in-Depth Security Architecture

All security invariants are enforced **strictly server-side** in the FastAPI backend (`apps/api/`) before any business mutation or token issuance. Client-side UI guards exist solely for ergonomics and never substitute for backend checks.

```mermaid
sequenceDiagram
  participant Client as Web / Mobile Client
  participant API as FastAPI Auth Boundary (/api/v1/auth/*)
  participant CF as Cloudflare Turnstile siteverify
  participant DB as PostgreSQL 16 (users + audit_logs)
  participant Redis as Redis 7 (MFA Replay + Refresh Store)

  Client->>API: POST /api/v1/auth/login {email, password, turnstile_token}
  API->>API: 1. Enforce @univ-annaba.dz (HTTP 403 on mismatch)
  API->>CF: 2. POST /turnstile/v0/siteverify (HTTP 403 on failure)
  API->>DB: 3. Verify active user + Argon2id/bcrypt hash (HTTP 401 on failure)
  alt Elevated role (A3, N1, N2, N3) OR user.totp_enabled == true
    API->>DB: Write audit_logs (auth.login_mfa_challenged)
    API-->>Client: 200 {mfa_required: true, mfa_setup_required: !totp_enabled, mfa_token}
    opt First-time MFA enrollment (mfa_setup_required == true)
      Client->>API: POST /api/v1/auth/mfa/setup (Bearer mfa_token)
      API->>DB: Persist pyotp Base32 totp_secret + audit_logs
      API-->>Client: 200 {secret, otpauth_uri, qr_png_base64}
    end
    Client->>API: POST /api/v1/auth/mfa/verify {code} (Bearer mfa_token)
    API->>Redis: Atomic TOTP replay guard + rate-limit check
    API->>DB: Validate 6-digit code (valid_window=1), set totp_enabled=true + audit_logs
    API-->>Client: 200 {access_token, refresh_token, user}
  else Standard role (A1, A2, N4) with totp_enabled == false
    API->>DB: Write audit_logs (auth.login_succeeded)
    API-->>Client: 200 {mfa_required: false, access_token, refresh_token, user}
  end
```

---

## 2. Environment Configuration Contract (`.env.example`)

Implementation must append the following keys to `.env.example` (and local `.env`):

```ini
NEXT_PUBLIC_TURNSTILE_SITE_KEY=1x00000000000000000000AA
TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA
TURNSTILE_VERIFY_URL=https://challenges.cloudflare.com/turnstile/v0/siteverify
JWT_ALGORITHM=HS256
JWT_ISSUER=ubma-r13-api
JWT_AUDIENCE=ubma-r13-client
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
MFA_CHALLENGE_EXPIRE_MINUTES=5
TOTP_ISSUER_NAME=UBMA-R13-Patrimo
```

- Cloudflare's official test sitekey (`1x00000000000000000000AA`) and test secret key (`1x0000000000000000000000000000000AA`) pass live server-side verification against `https://challenges.cloudflare.com/turnstile/v0/siteverify` in local and Docker demo environments, while allowing zero-code cutover to production Turnstile keys.
- No bypass header, magic token, or feature flag skipping Turnstile verification may exist in application code.

---

## 3. Server-Side Security Layers

### 3.1 Layer 1 — Institutional Email Domain Lock (`@univ-annaba.dz`)
- **Normalization:** Trim whitespace and lowercase (`normalized_email = raw_email.strip().lower()`) prior to validation, lookup, or persistence.
- **Validation Pattern:** `^[a-z0-9._%+-]+@univ-annaba\.dz$` (case-insensitive input, stored lowercase).
- **Enforcement Endpoints:** `POST /api/v1/auth/login` and `POST /api/v1/auth/register` **before** Turnstile verification or database password lookup.
- **Rejection Contract:** Return **`HTTP 403 Forbidden`**:
  ```json
  {
    "detail": {
      "code": "DOMAIN_FORBIDDEN",
      "message": "Accès strictement réservé aux comptes institutionnels @univ-annaba.dz."
    }
  }
  ```
  Write an `audit_logs` record (`action = 'auth.domain_rejected'`, `actor_id = NULL`, `entity_type = 'user'`, `entity_id = '00000000-0000-0000-0000-000000000000'`).
- **Self-Registration Role Restriction:** `POST /api/v1/auth/register` never accepts caller-supplied `role` or `unit_id` privilege claims; newly self-registered accounts are always created with `role = 'A1'` and `is_active = true`. Elevated roles (`A2`–`N4`) are provisioned only via `seed.py` or `N3`-authorized user management.

### 3.2 Layer 2 — Cloudflare Turnstile CAPTCHA (`siteverify`)
- **Required Field:** `turnstile_token: str` (`min_length=1`, `max_length=2048`) on both `POST /api/v1/auth/login` and `POST /api/v1/auth/register`.
- **Verification Call:** Server-side `POST` (`httpx.AsyncClient(timeout=5.0)`) to `TURNSTILE_VERIFY_URL` (`https://challenges.cloudflare.com/turnstile/v0/siteverify`) with payload:
  ```json
  {
    "secret": "<TURNSTILE_SECRET_KEY>",
    "response": "<turnstile_token>",
    "remoteip": "<client_ip>"
  }
  ```
- **Failure Contract:**
  - Missing/blank `turnstile_token`: `HTTP 422` / `HTTP 400`.
  - `siteverify` returns `{"success": false, ...}` or upstream network failure: return **`HTTP 403 Forbidden`** (`code = "TURNSTILE_VERIFICATION_FAILED"`) and write `audit_logs` (`action = 'auth.turnstile_failed'`).

### 3.3 Layer 3 — Password Hashing & JWT Contract
- **Password Hashing:** Argon2id primary (`argon2-cffi` / `pwdlib`), with constant-time verification and dummy verification against a precomputed hash when `email` is not found to prevent user-enumeration timing side channels. Never log plaintext passwords, hashes, TOTP secrets, or JWT strings.
- **Strict Token Separation (`HS256`, fixed `iss` & `aud`):**
  Every JWT carries an explicit `token_use` claim verified before authorization:

  | Token Kind | `token_use` | TTL | Issued At | Accepted By |
  | :--- | :--- | :--- | :--- | :--- |
  | MFA Challenge JWT | `"mfa_challenge"` | `5 min` | Step 1 login when MFA required | **Only** `/api/v1/auth/mfa/setup` and `/api/v1/auth/mfa/verify` |
  | Access JWT | `"access"` | `30 min` | Step 1 (non-MFA standard roles) or Step 2 (`/mfa/verify`) | All protected `/api/v1/*` endpoints |
  | Refresh JWT | `"refresh"` | `7 days` | Paired with Access JWT (`jti` stored in Redis `auth:refresh:{jti}`) | **Only** `/api/v1/auth/refresh` and `/api/v1/auth/logout` |

### 3.4 Layer 4 — Google Authenticator TOTP MFA (`pyotp`)

#### Database Migration (`20261203_0002_add_user_totp_mfa.py`, `down_revision = "20261203_0001"`)
Add two columns to `users`:

```sql
ALTER TABLE users
  ADD COLUMN totp_secret VARCHAR(64) NULL,
  ADD COLUMN totp_enabled BOOLEAN NOT NULL DEFAULT false;
```

Update `apps/api/app/models/users.py`:
- `totp_secret: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)`
- `totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))`

#### Role MFA Policy
- **Mandatory MFA Roles (`ELEVATED_MFA_ROLES`):** `'A3'`, `'N1'`, `'N2'`, `'N3'`.
  - Even if an elevated account somehow holds a non-MFA token, `get_current_user` rejects access (`HTTP 403`, `code = "MFA_REQUIRED"`) unless `claims["mfa_verified"] is True` and `user.totp_enabled is True`.
- **Standard Roles (`STANDARD_ROLES`):** `'A1'`, `'A2'`, `'N4'`.
  - If `user.totp_enabled == false`: `POST /api/v1/auth/login` immediately returns full `access_token` + `refresh_token` (`mfa_required: false`).
  - Optional opt-in: authenticated `A1`/`A2`/`N4` users may call `POST /api/v1/auth/mfa/setup` followed by `POST /api/v1/auth/mfa/verify` using their Bearer `access_token`. Once `user.totp_enabled == true`, subsequent logins follow the two-step MFA challenge flow (`mfa_required: true, mfa_setup_required: false`).

#### Two-Step MFA Endpoint Specifications

1. **`POST /api/v1/auth/login`**
   - Request: `{ "email": "n2@univ-annaba.dz", "password": "<password>", "turnstile_token": "<token>" }`
   - Response when MFA is required (`HTTP 200`):
     ```json
     {
       "mfa_required": true,
       "mfa_setup_required": true,
       "mfa_token": "<5-min HS256 JWT with token_use=mfa_challenge>",
       "access_token": null,
       "refresh_token": null,
       "token_type": "bearer",
       "user": null
     }
     ```
   - Response when MFA is not required (`HTTP 200`):
     ```json
     {
       "mfa_required": false,
       "mfa_setup_required": false,
       "mfa_token": null,
       "access_token": "<30-min access JWT>",
       "refresh_token": "<7-day refresh JWT>",
       "token_type": "bearer",
       "user": {
         "id": "<uuid>",
         "email": "a1@univ-annaba.dz",
         "full_name": "A1",
         "role": "A1",
         "unit_id": "<uuid>",
         "totp_enabled": false
       }
     }
     ```

2. **`POST /api/v1/auth/mfa/setup`**
   - Auth: `Authorization: Bearer <mfa_token | access_token>`.
   - Guard: If `user.totp_enabled == true`, reject with **`HTTP 409 Conflict`** (`code = "MFA_ALREADY_ENABLED"`) so a compromised password alone can never overwrite an already-enrolled TOTP secret.
   - Behavior:
     - Generate Base32 secret via `pyotp.random_base32()` (`32` chars).
     - Build URI via `pyotp.totp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="UBMA-R13-Patrimo")`.
     - Render PNG QR image via `qrcode` into memory buffer and Base64-encode (`qr_png_base64`).
     - Persist `user.totp_secret = secret` (`user.totp_enabled` stays `false` until `/mfa/verify` succeeds) + write `audit_logs` (`action = 'auth.mfa_setup'`).
   - Response (`HTTP 200`):
     ```json
     {
       "secret": "JBSWY3DPEHPK3PXP...",
       "otpauth_uri": "otpauth://totp/UBMA-R13-Patrimo:n2%40univ-annaba.dz?secret=...&issuer=UBMA-R13-Patrimo",
       "qr_png_base64": "iVBORw0KGgoAAAANSUhEUgAA..."
     }
     ```

3. **`POST /api/v1/auth/mfa/verify`**
   - Auth: `Authorization: Bearer <mfa_token | access_token>`.
   - Request: `{ "code": "123456" }` (strict `^\d{6}$`).
   - Behavior:
     - Enforce Redis brute-force window (`auth:mfa_fail:{user.id}`, max `5` failures per `300s` → `HTTP 429`).
     - Verify `pyotp.TOTP(user.totp_secret).verify(code, valid_window=1)`.
     - Enforce single-use replay lock in Redis (`SET auth:totp_used:{user.id}:{code} 1 NX EX 90`); if key already exists, reject with `HTTP 401`.
     - Set `user.totp_enabled = true`, write `audit_logs` (`action = 'auth.mfa_verified'`), and return full `access_token` (`mfa_verified: true`) + `refresh_token` + `user`.

---

## 4. Server-Side RBAC Matrix (`require_roles(...)` & Organisational Scope)

Every protected endpoint declares an explicit FastAPI dependency `Depends(require_roles(...))` plus resource/unit scope verification against `property_units`:

| Capability / Domain Action | `A1` | `A2` | `A3` | `N1` | `N2` | `N3` | `N4` | Scope & Enforcement Rule |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Catalog & Calendar Read (`M1`, `M3`)** | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | All authenticated active users |
| **Room Booking (`POST /api/v1/reservations`)** | `usage_libre` ONLY | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | `labo_pedagogique` ONLY | `A1` requesting non-`usage_libre` → `403`; `N4` requesting non-labo room → `403` |
| **Booking Validation / Rejection / Domino Arbitrage** | `403` | `403` | Maint. Reloc | Dept Scope | Faculty Scope | Global | Labo Scope | `A1`, `A2` strictly `403`; `N1`/`N2`/`N4` checked against `rooms.unit_id` / `building_id` subtree |
| **Fault Reporting (`MA-01` / Snap-to-Ticket)** | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW | All authenticated roles (`A1`..`N4`) can create `declare` tickets |
| **Maintenance Planning, Closure, `R7` Costs & Quotes** | `403` | `403` | Global | Dept Scope | Faculty Scope | Global | `403` | Strictly blocked (`403`) for `A1`, `A2`, `N4` |
| **Room & Patrimoine CRUD (`POST/PATCH/DELETE /rooms`, `/units`)** | `403` | `403` | Global | Dept Scope | Faculty Scope | Global | `403` | Strictly blocked (`403`) for `A1`, `A2`, `N4` |
| **Priority Rules Configuration (`/api/v1/priority-rules`)** | `403` | `403` | `403` | `403` | `403` | **ALLOW** | `403` | **`N3` only** (`403` for all other roles) |

### Scope Resolution Rule (`N1` & `N2`)
- A room belongs to `building_id` and `unit_id` in `property_units`.
- `N3` and `A3` have global scope across `UBMA`.
- `N2` (`unit_id = FAC-TECH`) is authorized on all buildings/rooms whose `unit_id` or `building_id` descends from `user.unit_id`.
- `N1` (`unit_id = BLOC-A`) is authorized on rooms where `room.building_id == user.unit_id` or `room.unit_id` descends from `user.unit_id`.

### Mandatory Audit Trail Taxonomy (`audit_logs`)
Every security event and privileged mutation writes an immutable row to `audit_logs`:
- Authentication & MFA: `auth.register`, `auth.domain_rejected`, `auth.turnstile_failed`, `auth.login_failed`, `auth.login_succeeded`, `auth.login_mfa_challenged`, `auth.mfa_setup`, `auth.mfa_verify_failed`, `auth.mfa_verified`, `auth.rbac_denied`.
- Patrimoine & Scheduling: `room.created`, `room.updated`, `room.status_changed`, `priority_rule.updated`, `reservation.created`, `reservation.confirmed`, `reservation.rejected`, `reservation.cancelled`, `arbitrage.approved`, `arbitrage.rejected`, `maintenance.created`, `maintenance.updated`, `maintenance.closed`.

---

## 5. UBMA Demo Accounts Specification

All 7 canonical demo accounts use the exact password **`12345678`** (hashed with Argon2id/bcrypt at seed time) and strictly identifier-only `full_name` values (zero personal names):

| `email` | `full_name` | `role` | Password (Plaintext Input) | Attached `property_units.code` | MFA Policy at Login |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `a1@univ-annaba.dz` | `A1` | `'A1'` | `12345678` | `FAC-TECH` | Immediate JWT (`totp_enabled = false`, optional MFA) |
| `a2@univ-annaba.dz` | `A2` | `'A2'` | `12345678` | `BLOC-A` | Immediate JWT (`totp_enabled = false`, optional MFA) |
| `a3@univ-annaba.dz` | `A3` | `'A3'` | `12345678` | `UBMA` | **Mandatory TOTP MFA** (`mfa_required: true`) |
| `n1@univ-annaba.dz` | `N1` | `'N1'` | `12345678` | `BLOC-A` | **Mandatory TOTP MFA** (`mfa_required: true`) |
| `n2@univ-annaba.dz` | `N2` | `'N2'` | `12345678` | `FAC-TECH` | **Mandatory TOTP MFA** (`mfa_required: true`) |
| `n3@univ-annaba.dz` | `N3` | `'N3'` | `12345678` | `UBMA` | **Mandatory TOTP MFA** (`mfa_required: true`) |
| `n4@univ-annaba.dz` | `N4` | `'N4'` | `12345678` | `BLOC-B` | Immediate JWT (`totp_enabled = false`, optional MFA) |

- **Idempotency Note on Re-Seed:** Upserting `users` on `email` updates `full_name`, `role`, `unit_id`, and `is_active = true`, while **preserving** an existing non-null `totp_secret` and `totp_enabled` flag so enrolled demo devices remain paired across restarts.

---

## 6. Idempotent UBMA Seed Dataset Contract (`apps/api/app/seed.py`)

Running `python -m app.seed` twice in succession must complete with zero errors and produce the **exact same row counts** (`5` property units, `7` demo users, `40` rooms, `5` priority rules, `150` confirmed reservations, `10` maintenance tickets).

### 6.1 Patrimoine Hierarchy (`5` `property_units`, Upserted by `code`)

| `code` | `type` | `parent` (`code`) | `name` | `surface_m2` | `construction_year` | `condition_state` | `estimated_value` (DZD) |
| :--- | :--- | :--- | :--- | ---: | :---: | :--- | ---: |
| `UBMA` | `'universite'` | `NULL` | `Université Badji Mokhtar Annaba` | `420000.00` | `1975` | `'bon'` | `18500000000.00` |
| `FAC-TECH` | `'faculte'` | `UBMA` | `Faculté de Technologie` | `68500.00` | `1982` | `'bon'` | `4200000000.00` |
| `BLOC-A` | `'batiment'` | `FAC-TECH` | `Bloc A — Enseignement` | `14200.00` | `1985` | `'bon'` | `980000000.00` |
| `BLOC-B` | `'batiment'` | `FAC-TECH` | `Bloc B — Laboratoires & TP` | `16800.00` | `1994` | `'moyen'` | `1350000000.00` |
| `BLOC-C` | `'batiment'` | `FAC-TECH` | `Bloc C — Amphithéâtres & Conférences` | `19500.00` | `2008` | `'bon'` | `1620000000.00` |

### 6.2 `40` Rooms Inventory (`rooms`, Upserted by `code`)

- **Total Rooms:** **`40`** (`38` with `status = 'disponible'`, **EXACTLY `2`** with `status = 'maintenance'`).
- **All 7 `room_space_type` values represented:**

| Building (`building_id` & `unit_id`) | `space_type` | Count | Codes | `nominal_capacity` / `max_capacity` Range | Equipment & Demo Guarantees |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `BLOC-C` | `'amphitheatre'` | `6` | `C-AMPHI-01` .. `C-AMPHI-06` | `120–220` / `140–250` | All `6` `disponible`; `C-AMPHI-01`..`04` have `vp: true, clim: true, pmr: true, reseau: true` (`C-AMPHI-01` max `250`) |
| `BLOC-A` | `'td'` | `12` | `A-TD-101` .. `A-TD-106`, `A-TD-201` .. `A-TD-206` | `30–55` / `35–60` | `A-TD-101`..`A-TD-106` (`max_capacity`: `45, 50, 55, 60, 40, 50`) ALL have `vp: true, pmr: true, reseau: true`; **`A-TD-206` (`45`) has `status = 'maintenance'`** |
| `BLOC-B` | `'tp'` | `8` | `B-TP-101` .. `B-TP-104`, `B-TP-201` .. `B-TP-204` | `20–30` / `24–35` | `vp: true, reseau: true` (`B-TP-101`..`102` `pmr: true`); **`B-TP-204` (`25`) has `status = 'maintenance'`** |
| `BLOC-B` | `'labo_pedagogique'` | `6` | `B-LABO-01` .. `B-LABO-06` | `15–25` / `15–30` | `responsible_user_id = N4.id`; `vp: true, clim: true, reseau: true` (`B-LABO-01`..`02` `pmr: true`, `B-LABO-01` min `15`) |
| `BLOC-A` & `BLOC-C` | `'reunion'` | `4` | `A-REU-01`, `A-REU-02`, `C-REU-01`, `C-REU-02` | `20–45` / `25–50` | `C-REU-01` (`45`) & `C-REU-02` (`50`) have `vp: true, tbi: true, clim: true, pmr: true, reseau: true` |
| `BLOC-C` | `'visioconference'` | `2` | `C-VISIO-01`, `C-VISIO-02` | `40–50` / `45–60` | All 5 equipment flags `true` (`vp, tbi, clim, pmr, reseau`), `max_capacity = 45` and `60` |
| `BLOC-C` | `'espace_sportif'` | `2` | `C-SPORT-01`, `C-SPORT-02` | `70–130` / `80–150` | `pmr: true`, `status = 'disponible'` |

- **Maintenance Status Invariant:** Only `A-TD-206` and `B-TP-204` have `status = 'maintenance'` (`COUNT(*) FILTER (WHERE status = 'maintenance') == 2`).
- **Jury Demo `40–60` Seat `VP + PMR` Pool:** `10` `disponible` rooms (`A-TD-101`..`106`, `C-REU-01`..`02`, `C-VISIO-01`..`02`) satisfy `max_capacity BETWEEN 40 AND 60 AND equipment @> '{"vp": true, "pmr": true}'::jsonb`.

### 6.3 `5` Priority Rules (`priority_rules`, Upserted by `usage_type`)

| `usage_type` | `rank` | `auto_approve` | `updated_by` |
| :--- | :---: | :---: | :--- |
| `'cours_regulier'` | `1` | `true` | `n3@univ-annaba.dz` |
| `'examen'` | `2` | `false` | `n3@univ-annaba.dz` |
| `'evenement'` | `3` | `false` | `n3@univ-annaba.dz` |
| `'reunion'` | `4` | `false` | `n3@univ-annaba.dz` |
| `'usage_libre'` | `5` | `false` | `n3@univ-annaba.dz` |

### 6.4 `150` Non-Overlapping Confirmed Reservations (`reservations`, Upserted by `idempotency_key`)

- **Idempotency Keys:** Deterministic keys `'SEED-RES-001'` through `'SEED-RES-150'` leveraging `uq_reservations_idempotency_key`.
- **Time Horizon:** Computed relative to the start (Monday `00:00` `Africa/Algiers`, `UTC+01:00`) of the **current week (`Week 0`, Mon–Sat)** and **next week (`Week +1`, Mon–Sat)** across four canonical non-overlapping daily academic blocks:
  - Slot 1: `08:00–10:00` (`+01:00`)
  - Slot 2: `10:00–12:00` (`+01:00`)
  - Slot 3: `13:00–15:00` (`+01:00`)
  - Slot 4: `15:00–17:00` (`+01:00`)
- **Strict Constraints:**
  - All `150` rows have `status = 'confirmee'` and target only the `38` `disponible` rooms (`0` confirmed bookings on `A-TD-206` or `B-TP-204`).
  - Every `(room_id, week_day, slot_index)` tuple is drawn without replacement so `excl_reservations_confirmed_overlap` holds with zero collisions.
- **Mandatory Demo Scenarios Embedded in the `150` Reservations:**
  1. **Jury Exam-Overrides-Meeting Scenario (`SEED-RES-001` .. `SEED-RES-008`):**
     - Confirmed `usage_type = 'reunion'` (`priority_rank = 4`, `headcount = 38`, `required_equipment = {"vp": true, "pmr": true}`, `requester = a2@univ-annaba.dz`) placed in `A-TD-101` (`max_capacity = 45`) and `C-REU-01` (`max_capacity = 45`) on `10:00–12:00` across upcoming weekdays of Week 0 and Week +1, while keeping peer `45–60` seat `vp+pmr` rooms (`A-TD-102`, `A-TD-103`, `C-REU-02`, `C-VISIO-01`) **unoccupied** at `10:00–12:00` so submitting an `examen` (`priority_rank = 2`, `headcount = 40`, `vp: true`) on `A-TD-101` triggers an instant conflict-free Domino Relocation proposal!
  2. **Add-on B 4-Hour Exam Escalation Anchor (`SEED-RES-009` .. `SEED-RES-020`):**
     - Confirmed `usage_type = 'examen'` (`priority_rank = 2`, `source = 'R2'`) scheduled in `C-AMPHI-01` and `C-AMPHI-02` across daily slots so Vision Triage (`exam_escalation_flag`) can be demonstrated immediately.
  3. **Overall Usage-Type Breakdown Across All `150` Slots (`SEED-RES-001` .. `SEED-RES-150`, inclusive of `001..020` above):**
     - `85` `'cours_regulier'` (`rank = 1`, `source = 'R2'`, `requester = a2` / `n1`),
     - `20` `'examen'` (`rank = 2`, `source = 'R2'`, `requester = n2`, including `SEED-RES-009`..`020`),
     - `12` `'evenement'` (`rank = 3`, `source = 'R6'`, `requester = n3`),
     - `18` `'reunion'` (`rank = 4`, `source = 'UI'`, `requester = a2` / `n1` / `n2`, including `SEED-RES-001`..`008`),
     - `15` `'usage_libre'` (`rank = 5`, `source = 'UI'`, `requester = a1`).
     *(Exact total: `85 + 20 + 12 + 18 + 15 = 150` confirmed reservations.)*

### 6.5 `10` Maintenance Tickets (`maintenance_tickets`, Upserted by `ticket_number`)

Distributed across all `5` lifecycle statuses (`2` tickets per status) with realistic DZD quotes/costs and `R7` budget states:

| `ticket_number` | `room.code` | `reporter` | `status` | `urgency` | `progress_pct` | `provider_type` | `quote_amount` (DZD) | `final_cost` (DZD) | `r7_budget_status` | `exam_escalation_flag` |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- | ---: | ---: | :--- | :---: |
| `MNT-UBMA-0001` | `C-AMPHI-01` | `A2` | `'declare'` | `'critique'` | `0` | `'interne'` | `NULL` | `NULL` | `'pending'` | `true` |
| `MNT-UBMA-0002` | `A-TD-103` | `A1` | `'declare'` | `'basse'` | `0` | `'interne'` | `NULL` | `NULL` | `'pending'` | `false` |
| `MNT-UBMA-0003` | `C-AMPHI-03` | `A3` | `'planifie'` | `'haute'` | `20` | `'externe'` | `145000.00` | `NULL` | `'approved'` | `false` |
| `MNT-UBMA-0004` | `B-LABO-02` | `N4` | `'planifie'` | `'moyenne'` | `25` | `'interne'` | `38000.00` | `NULL` | `'approved'` | `false` |
| `MNT-UBMA-0005` | `A-TD-206` | `A3` | `'en_cours'` | `'haute'` | `60` | `'externe'` | `210000.00` | `NULL` | `'approved'` | `false` |
| `MNT-UBMA-0006` | `B-TP-204` | `A3` | `'en_cours'` | `'haute'` | `55` | `'interne'` | `65000.00` | `NULL` | `'approved'` | `false` |
| `MNT-UBMA-0007` | `A-TD-201` | `A2` | `'resolu'` | `'moyenne'` | `100` | `'interne'` | `28000.00` | `26500.00` | `'approved'` | `false` |
| `MNT-UBMA-0008` | `C-VISIO-01` | `N2` | `'resolu'` | `'haute'` | `100` | `'externe'` | `95000.00` | `92000.00` | `'approved'` | `false` |
| `MNT-UBMA-0009` | `B-TP-101` | `N1` | `'cloture'` | `'moyenne'` | `100` | `'interne'` | `19000.00` | `19000.00` | `'approved'` | `false` |
| `MNT-UBMA-0010` | `C-SPORT-02` | `A3` | `'cloture'` | `'basse'` | `100` | `'externe'` | `320000.00` | `NULL` | `'rejected'` | `false` |
