# DATABASE_SCHEMA.md — PostgreSQL 16 Blueprint (UBMA R13 Patrimoine & Occupation des Salles)

## 1. Architectural Invariants & Concurrency Guarantees

- **Target Engine:** PostgreSQL `16` (`postgres:16-alpine`).
- **Required Extensions:**
  - `btree_gist` — operator classes (`gist_uuid_ops`) enabling composite GiST exclusion constraints combining scalar equality (`=`) and range overlap (`&&`).
  - `pgcrypto` — cryptographic UUID generation (`gen_random_uuid()`) for primary keys, QR room passports (`qr_passport_token`), and verified reservation passes (`qr_access_token`).
- **Database-Enforced Zero Double Bookings (`SQLSTATE 23P01`):**
  - Confirmed reservations (`status = 'confirmee'`) on the same `room_id` cannot overlap on the half-open interval `[start_time, end_time)`.
  - Half-open `[)` bounds allow back-to-back sessions (e.g., `08:00–10:00` followed immediately by `10:00–12:00` in the same room) with zero false conflicts while blocking any `1s+` intersection even under concurrent transactions.
  - `CHECK (end_time > start_time)` prevents degenerate empty ranges (`[t, t)` evaluates to `'empty'`, which would otherwise bypass `&&`).
- **Strict API Retry Idempotency (`SQLSTATE 23505`):**
  - Partial unique index `uq_reservations_idempotency_key` on `reservations (idempotency_key) WHERE idempotency_key IS NOT NULL` guarantees strictly idempotent retries from `R2` (EDT), `R6` (Manifestations), and UI clients without indexing `NULL` rows.
- **Sub-300ms Query Budget:**
  - Enforced via a GIN index on `rooms.equipment`, composite B-tree catalog/availability indexes on `rooms` and `reservations`, a partial GiST index backing the exclusion constraint, and targeted partial indexes on active workflows (`examen` within 4h, pending arbitrage, unread notifications).

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
  property_units ||--o{ property_units : "parent_id"
  property_units ||--o{ users : "unit_id"
  property_units ||--o{ rooms : "unit_id"
  property_units ||--o{ rooms : "building_id"
  users ||--o{ rooms : "responsible_user_id"
  users ||--o{ priority_rules : "updated_by"
  rooms ||--o{ reservations : "room_id"
  users ||--o{ reservations : "requester_id"
  users ||--o{ reservations : "validated_by"
  reservations ||--o{ arbitrage_proposals : "displaced_reservation_id"
  rooms ||--o{ arbitrage_proposals : "proposed_room_id"
  users ||--o{ arbitrage_proposals : "resolved_by"
  rooms ||--o{ maintenance_tickets : "room_id"
  users ||--o{ maintenance_tickets : "reporter_id"
  users ||--o{ notifications : "user_id"
  users ||--o{ audit_logs : "actor_id"
```

---

## 3. PostgreSQL ENUM Definitions

All 14 domain enumerations are created as native PostgreSQL `ENUM` types prior to table creation:

| PostgreSQL ENUM Name | Allowed Literal Values | Used By |
| :--- | :--- | :--- |
| `property_unit_type` | `'universite'`, `'faculte'`, `'batiment'`, `'bloc'`, `'etage'`, `'local'` | `property_units.type` |
| `user_role` | `'A1'`, `'A2'`, `'A3'`, `'N1'`, `'N2'`, `'N3'`, `'N4'` | `users.role` |
| `room_space_type` | `'amphitheatre'`, `'td'`, `'tp'`, `'labo_pedagogique'`, `'reunion'`, `'visioconference'`, `'espace_sportif'` | `rooms.space_type` |
| `room_status` | `'disponible'`, `'maintenance'` | `rooms.status` |
| `reservation_usage_type` | `'cours_regulier'`, `'examen'`, `'evenement'`, `'reunion'`, `'usage_libre'` | `priority_rules.usage_type`, `reservations.usage_type` |
| `reservation_status` | `'demandee'`, `'confirmee'`, `'en_arbitrage'`, `'refusee'`, `'annulee'` | `reservations.status` |
| `reservation_source` | `'UI'`, `'R2'`, `'R6'` | `reservations.source` |
| `arbitrage_trigger_type` | `'priority_override'`, `'maintenance_block'` | `arbitrage_proposals.trigger_type` |
| `arbitrage_status` | `'pending'`, `'approved'`, `'rejected'` | `arbitrage_proposals.status` |
| `maintenance_urgency` | `'basse'`, `'moyenne'`, `'haute'`, `'critique'` | `maintenance_tickets.urgency` |
| `maintenance_status` | `'declare'`, `'planifie'`, `'en_cours'`, `'resolu'`, `'cloture'` | `maintenance_tickets.status` |
| `maintenance_provider_type` | `'interne'`, `'externe'` | `maintenance_tickets.provider_type` |
| `r7_budget_status` | `'pending'`, `'approved'`, `'rejected'` | `maintenance_tickets.r7_budget_status` |
| `notification_channel` | `'in_app'`, `'email'`, `'sms_mock'` | `notifications.channel` |

### Role Code Mapping (`users.role`)
| Stored ENUM | PUI-UBMA Actor | Scope |
| :--- | :--- | :--- |
| `'A1'` | Étudiant (`A1_ETUDIANT`) | QR Green Pass (`RE-08`), `usage_libre` requests, Snap-to-Ticket fault reporting |
| `'A2'` | Enseignant (`A2_ENSEIGNANT`) | Course/TP/meeting requests, QR Green Pass, Snap-to-Ticket fault reporting |
| `'A3'` | Personnel ATS / Intendance (`A3_ATS`) | Maintenance ticket lifecycle, `R7` quotes, room blocking, relocation execution |
| `'N1'` | Chef de Département (`N1_DEPARTEMENT`) | Department-level schedule & reservation validation |
| `'N2'` | Vice-Doyen / Faculté (`N2_FACULTE`) | Faculty-level validation, amphitheater governance, 1-click Domino Relocation approval |
| `'N3'` | Rectorat / Direction Centrale (`N3_RECTORAT`) | University-wide KPIs, `priority_rules` management, cross-faculty & `R6` arbitrage |
| `'N4'` | Directeur de Laboratoire (`N4_LABO`) | Specialized laboratory (`labo_pedagogique`) validation and equipment oversight |

---

## 4. Complete Canonical PostgreSQL 16 DDL

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TYPE property_unit_type AS ENUM (
  'universite',
  'faculte',
  'batiment',
  'bloc',
  'etage',
  'local'
);

CREATE TYPE user_role AS ENUM (
  'A1',
  'A2',
  'A3',
  'N1',
  'N2',
  'N3',
  'N4'
);

CREATE TYPE room_space_type AS ENUM (
  'amphitheatre',
  'td',
  'tp',
  'labo_pedagogique',
  'reunion',
  'visioconference',
  'espace_sportif'
);

CREATE TYPE room_status AS ENUM (
  'disponible',
  'maintenance'
);

CREATE TYPE reservation_usage_type AS ENUM (
  'cours_regulier',
  'examen',
  'evenement',
  'reunion',
  'usage_libre'
);

CREATE TYPE reservation_status AS ENUM (
  'demandee',
  'confirmee',
  'en_arbitrage',
  'refusee',
  'annulee'
);

CREATE TYPE reservation_source AS ENUM (
  'UI',
  'R2',
  'R6'
);

CREATE TYPE arbitrage_trigger_type AS ENUM (
  'priority_override',
  'maintenance_block'
);

CREATE TYPE arbitrage_status AS ENUM (
  'pending',
  'approved',
  'rejected'
);

CREATE TYPE maintenance_urgency AS ENUM (
  'basse',
  'moyenne',
  'haute',
  'critique'
);

CREATE TYPE maintenance_status AS ENUM (
  'declare',
  'planifie',
  'en_cours',
  'resolu',
  'cloture'
);

CREATE TYPE maintenance_provider_type AS ENUM (
  'interne',
  'externe'
);

CREATE TYPE r7_budget_status AS ENUM (
  'pending',
  'approved',
  'rejected'
);

CREATE TYPE notification_channel AS ENUM (
  'in_app',
  'email',
  'sms_mock'
);

CREATE TABLE property_units (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  parent_id UUID NULL REFERENCES property_units(id) ON DELETE RESTRICT,
  type property_unit_type NOT NULL,
  code VARCHAR(64) NOT NULL UNIQUE,
  name VARCHAR(255) NOT NULL,
  surface_m2 NUMERIC(10, 2) NULL,
  construction_year SMALLINT NULL,
  condition_state VARCHAR(32) NULL,
  estimated_value NUMERIC(15, 2) NULL,
  plan_file_url TEXT NULL,
  CONSTRAINT chk_property_units_no_self_parent CHECK (parent_id IS DISTINCT FROM id),
  CONSTRAINT chk_property_units_surface_non_negative CHECK (surface_m2 IS NULL OR surface_m2 >= 0),
  CONSTRAINT chk_property_units_year_valid CHECK (
    construction_year IS NULL OR (construction_year BETWEEN 1850 AND 2100)
  ),
  CONSTRAINT chk_property_units_value_non_negative CHECK (
    estimated_value IS NULL OR estimated_value >= 0
  )
);

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name VARCHAR(255) NOT NULL,
  role user_role NOT NULL,
  unit_id UUID NULL REFERENCES property_units(id) ON DELETE SET NULL,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE rooms (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code VARCHAR(64) NOT NULL UNIQUE,
  name VARCHAR(255) NOT NULL,
  unit_id UUID NOT NULL REFERENCES property_units(id) ON DELETE RESTRICT,
  building_id UUID NOT NULL REFERENCES property_units(id) ON DELETE RESTRICT,
  floor_level SMALLINT NOT NULL DEFAULT 0,
  space_type room_space_type NOT NULL,
  nominal_capacity INTEGER NOT NULL,
  max_capacity INTEGER NOT NULL,
  equipment JSONB NOT NULL DEFAULT '{"vp": false, "tbi": false, "clim": false, "pmr": false, "reseau": false}'::jsonb,
  responsible_user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
  status room_status NOT NULL DEFAULT 'disponible',
  qr_passport_token UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
  CONSTRAINT chk_rooms_capacity_valid CHECK (
    nominal_capacity > 0 AND max_capacity >= nominal_capacity
  ),
  CONSTRAINT chk_rooms_equipment_flags CHECK (
    jsonb_typeof(equipment) = 'object'
    AND jsonb_typeof(equipment->'vp') = 'boolean'
    AND jsonb_typeof(equipment->'tbi') = 'boolean'
    AND jsonb_typeof(equipment->'clim') = 'boolean'
    AND jsonb_typeof(equipment->'pmr') = 'boolean'
    AND jsonb_typeof(equipment->'reseau') = 'boolean'
  )
);

CREATE TABLE priority_rules (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  usage_type reservation_usage_type NOT NULL UNIQUE,
  rank INTEGER NOT NULL,
  auto_approve BOOLEAN NOT NULL DEFAULT false,
  updated_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_priority_rules_rank_range CHECK (rank BETWEEN 1 AND 5)
);

CREATE TABLE reservations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
  requester_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  start_time TIMESTAMPTZ NOT NULL,
  end_time TIMESTAMPTZ NOT NULL,
  motif TEXT NOT NULL,
  usage_type reservation_usage_type NOT NULL,
  priority_rank INTEGER NOT NULL,
  headcount INTEGER NOT NULL,
  required_equipment JSONB NOT NULL DEFAULT '{}'::jsonb,
  status reservation_status NOT NULL DEFAULT 'demandee',
  rejection_reason TEXT NULL,
  series_id UUID NULL,
  source reservation_source NOT NULL DEFAULT 'UI',
  idempotency_key VARCHAR(128) NULL,
  qr_access_token UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
  validated_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_reservations_time_window CHECK (end_time > start_time),
  CONSTRAINT chk_reservations_priority_rank CHECK (priority_rank BETWEEN 1 AND 5),
  CONSTRAINT chk_reservations_headcount_positive CHECK (headcount > 0),
  CONSTRAINT chk_reservations_required_equipment_object CHECK (
    jsonb_typeof(required_equipment) = 'object'
  ),
  CONSTRAINT excl_reservations_confirmed_overlap EXCLUDE USING gist (
    room_id WITH =,
    tstzrange(start_time, end_time, '[)') WITH &&
  ) WHERE (status = 'confirmee')
);

CREATE TABLE arbitrage_proposals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trigger_type arbitrage_trigger_type NOT NULL,
  trigger_ref_id UUID NOT NULL,
  displaced_reservation_id UUID NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
  proposed_room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
  proposed_start TIMESTAMPTZ NOT NULL,
  proposed_end TIMESTAMPTZ NOT NULL,
  ai_reasoning TEXT NOT NULL,
  status arbitrage_status NOT NULL DEFAULT 'pending',
  resolved_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_arbitrage_proposed_window CHECK (proposed_end > proposed_start)
);

CREATE TABLE maintenance_tickets (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ticket_number VARCHAR(32) NOT NULL UNIQUE,
  room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
  reporter_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
  description TEXT NOT NULL,
  photos JSONB NOT NULL DEFAULT '[]'::jsonb,
  urgency maintenance_urgency NOT NULL DEFAULT 'moyenne',
  status maintenance_status NOT NULL DEFAULT 'declare',
  progress_pct INTEGER NOT NULL DEFAULT 0,
  provider_type maintenance_provider_type NOT NULL DEFAULT 'interne',
  provider_name VARCHAR(255) NULL,
  quote_amount NUMERIC(12, 2) NULL,
  final_cost NUMERIC(12, 2) NULL,
  r7_budget_status r7_budget_status NOT NULL DEFAULT 'pending',
  scheduled_start TIMESTAMPTZ NULL,
  scheduled_end TIMESTAMPTZ NULL,
  ai_triage_result JSONB NULL,
  exam_escalation_flag BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_maintenance_photos_array CHECK (jsonb_typeof(photos) = 'array'),
  CONSTRAINT chk_maintenance_progress_range CHECK (progress_pct BETWEEN 0 AND 100),
  CONSTRAINT chk_maintenance_quote_non_negative CHECK (
    quote_amount IS NULL OR quote_amount >= 0
  ),
  CONSTRAINT chk_maintenance_final_cost_non_negative CHECK (
    final_cost IS NULL OR final_cost >= 0
  ),
  CONSTRAINT chk_maintenance_schedule_window CHECK (
    scheduled_start IS NULL OR scheduled_end IS NULL OR scheduled_end > scheduled_start
  )
);

CREATE TABLE preventive_contracts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  provider_name VARCHAR(255) NOT NULL,
  subject VARCHAR(255) NOT NULL,
  frequency_days INTEGER NOT NULL,
  covered_room_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
  last_check_date DATE NULL,
  next_due_date DATE NOT NULL,
  CONSTRAINT chk_preventive_frequency_positive CHECK (frequency_days > 0),
  CONSTRAINT chk_preventive_covered_rooms_array CHECK (
    jsonb_typeof(covered_room_ids) = 'array'
  )
);

CREATE TABLE notifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  channel notification_channel NOT NULL DEFAULT 'in_app',
  title VARCHAR(255) NOT NULL,
  body TEXT NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  is_read BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_notifications_metadata_object CHECK (jsonb_typeof(metadata) = 'object')
);

CREATE TABLE audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  actor_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
  action VARCHAR(128) NOT NULL,
  entity_type VARCHAR(64) NOT NULL,
  entity_id UUID NOT NULL,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT chk_audit_logs_payload_object CHECK (jsonb_typeof(payload) = 'object')
);
```

---

## 5. Performance & Integrity Indexes (`<300ms` Target)

```sql
CREATE UNIQUE INDEX uq_reservations_idempotency_key
  ON reservations (idempotency_key)
  WHERE idempotency_key IS NOT NULL;

CREATE INDEX idx_rooms_equipment_gin
  ON rooms USING gin (equipment);

CREATE INDEX idx_rooms_catalog_filter
  ON rooms (building_id, space_type, max_capacity, status);

CREATE INDEX idx_reservations_room_time
  ON reservations (room_id, start_time, end_time);

CREATE INDEX idx_rooms_available_capacity
  ON rooms (space_type, max_capacity)
  WHERE status = 'disponible';

CREATE INDEX idx_property_units_parent_id
  ON property_units (parent_id);

CREATE INDEX idx_property_units_type
  ON property_units (type);

CREATE INDEX idx_users_unit_id
  ON users (unit_id);

CREATE INDEX idx_rooms_unit_id
  ON rooms (unit_id);

CREATE INDEX idx_rooms_responsible_user_id
  ON rooms (responsible_user_id);

CREATE INDEX idx_reservations_calendar_window
  ON reservations (start_time, end_time, status);

CREATE INDEX idx_reservations_exam_4h_lookup
  ON reservations (room_id, start_time)
  WHERE status = 'confirmee' AND usage_type = 'examen';

CREATE INDEX idx_reservations_requester_created
  ON reservations (requester_id, created_at DESC);

CREATE INDEX idx_reservations_series_id
  ON reservations (series_id)
  WHERE series_id IS NOT NULL;

CREATE INDEX idx_reservations_pending_queue
  ON reservations (priority_rank ASC, created_at ASC)
  WHERE status IN ('demandee', 'en_arbitrage');

CREATE INDEX idx_arbitrage_proposals_pending
  ON arbitrage_proposals (created_at DESC)
  WHERE status = 'pending';

CREATE INDEX idx_arbitrage_proposals_displaced_id
  ON arbitrage_proposals (displaced_reservation_id);

CREATE INDEX idx_arbitrage_proposals_trigger_ref
  ON arbitrage_proposals (trigger_type, trigger_ref_id);

CREATE INDEX idx_maintenance_tickets_room_status
  ON maintenance_tickets (room_id, status, urgency);

CREATE INDEX idx_maintenance_tickets_reporter_id
  ON maintenance_tickets (reporter_id);

CREATE INDEX idx_preventive_contracts_next_due
  ON preventive_contracts (next_due_date);

CREATE INDEX idx_notifications_user_unread
  ON notifications (user_id, created_at DESC)
  WHERE is_read = false;

CREATE INDEX idx_audit_logs_entity_lookup
  ON audit_logs (entity_type, entity_id, created_at DESC);

CREATE INDEX idx_audit_logs_actor_created
  ON audit_logs (actor_id, created_at DESC)
  WHERE actor_id IS NOT NULL;
```

### Query-to-Index Mapping
| Critical Query Path | Target Latency | Backing Index(es) |
| :--- | :--- | :--- |
| `M1` Multi-criteria room catalog (`building_id`, `space_type`, `max_capacity >= N`, `equipment @> '{"vp": true, "pmr": true}'`) | `< 50 ms` | `idx_rooms_catalog_filter` + `idx_rooms_equipment_gin` (BitmapAnd scan) |
| `M2` Conflict check & `>= 3` compatible alternatives in `[start_time, end_time)` | `< 80 ms` | `idx_rooms_available_capacity` + `excl_reservations_confirmed_overlap` (GiST anti-join) + `idx_reservations_room_time` |
| `M2` / `M5` `R2` & `R6` retry deduplication (`idempotency_key`) | `< 5 ms` | `uq_reservations_idempotency_key` |
| `M3` Day / Week / Month occupancy calendar feed | `< 60 ms` | `idx_reservations_calendar_window` |
| Add-on A Domino Relocator pending proposals & displaced lookup | `< 30 ms` | `idx_arbitrage_proposals_pending` + `idx_arbitrage_proposals_displaced_id` |
| Add-on B Snap-to-Ticket 4-hour upcoming `examen` escalation check | `< 10 ms` | `idx_reservations_exam_4h_lookup` |

---

## 6. Domain Rules, Priority Precedence & JSONB Contracts

### 6.1 Canonical `priority_rules` Seed Values
**Rank `1` is the highest precedence; Rank `5` is the lowest precedence** (`a.priority_rank < b.priority_rank` means `a` preempts `b`):

| `usage_type` | `rank` | `auto_approve` | Preemption Behavior |
| :--- | :---: | :---: | :--- |
| `'cours_regulier'` | `1` | `true` | Highest precedence (`R2` EDT / `N1`). Can trigger `priority_override` on ranks `2..5`. |
| `'examen'` | `2` | `true` | Outranks `'evenement'`, `'reunion'`, `'usage_libre'`. Triggers 4h `critique` maintenance escalation. |
| `'evenement'` | `3` | `false` | Scientific/cultural events (`R6` / `N3`). Outranks `'reunion'` and `'usage_libre'`. |
| `'reunion'` | `4` | `false` | Institutional/pedagogical meetings. Outranks `'usage_libre'`. |
| `'usage_libre'` | `5` | `false` | Lowest precedence; subject to relocation when higher-priority bookings arrive. |

### 6.2 JSONB Column Schemas

1. **`rooms.equipment`** (mandatory 5 boolean flags, validated by `chk_rooms_equipment_flags`):
   ```json
   {
     "vp": true,
     "tbi": false,
     "clim": true,
     "pmr": true,
     "reseau": true
   }
   ```
2. **`reservations.required_equipment`** (subset of boolean flags requested; matched via `rooms.equipment @> reservations.required_equipment`):
   ```json
   {
     "vp": true,
     "pmr": true
   }
   ```
3. **`maintenance_tickets.photos`** (JSON array of uploaded photo entries):
   ```json
   [
     {
       "url": "/uploads/tickets/mnt-2026-0001-1.jpg",
       "mime_type": "image/jpeg",
       "captured_at": "2026-12-03T17:30:00Z"
     }
   ]
   ```
4. **`maintenance_tickets.ai_triage_result`** (Add-on B multimodal Vision Triage output):
   ```json
   {
     "detected_equipment": "vp",
     "fault_category": "optique_lampe_hs",
     "room_usable": false,
     "suggested_urgency": "critique",
     "confidence": 0.94,
     "auto_description_fr": "Vidéoprojecteur plafond hors service (témoin lampe rouge).",
     "r7_budget_reference": "R7-MGX-2026-042"
   }
   ```
5. **`preventive_contracts.covered_room_ids`** (JSON array of `rooms.id` UUID strings):
   ```json
   [
     "3fa85f64-5717-4562-b3fc-2c963f66afa6",
     "7c9e6679-7425-40de-944b-e07fc1f90ae7"
   ]
   ```
6. **`notifications.metadata`**:
   ```json
   {
     "entity_type": "reservation",
     "entity_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
     "room_code": "AMPHI-A",
     "action_url": "/reservations"
   }
   ```
7. **`audit_logs.payload`** (immutable before/after transition snapshot):
   ```json
   {
     "actor_role": "N2",
     "previous_state": { "status": "en_arbitrage", "room_id": "..." },
     "next_state": { "status": "confirmee", "room_id": "..." },
     "reason": "Approved Domino Relocation proposal"
   }
   ```

---

## 7. SQLAlchemy 2.0 & Alembic One-Shot Implementation Notes

To implement all models and the initial migration cleanly in a single pass:

1. **Extension Ordering in Alembic `upgrade()`:**
   - Execute `op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")` and `op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")` **first**, before `op.create_table(...)`.
2. **`ExcludeConstraint` Mapping on `Reservation`:**
   - Use `sqlalchemy.dialects.postgresql.ExcludeConstraint`:
     - `("room_id", "=")`
     - `(sa.func.tstzrange(sa.column("start_time"), sa.column("end_time"), "[)"), "&&")`
     - `name="excl_reservations_confirmed_overlap"`
     - `using="gist"`
     - `where=sa.text("status = 'confirmee'")`
3. **Partial Unique Index on `idempotency_key`:**
   - Map via `sa.Index("uq_reservations_idempotency_key", "idempotency_key", unique=True, postgresql_where=sa.text("idempotency_key IS NOT NULL"))` rather than `unique=True` on the column itself.
4. **Self-Referential & Dual Foreign Keys:**
   - `PropertyUnit.parent`: `remote_side=[PropertyUnit.id]`.
   - `Room` references `property_units.id` twice (`unit_id` and `building_id`) — specify explicit `foreign_keys=[Room.unit_id]` and `foreign_keys=[Room.building_id]` on SQLAlchemy `relationship()` definitions.
   - `Reservation` references `users.id` twice (`requester_id` and `validated_by`) — specify explicit `foreign_keys` on both relationships.
5. **Server Defaults & Timezones:**
   - Use `DateTime(timezone=True)` (`TIMESTAMPTZ`) for every timestamp column and `server_default=sa.text("gen_random_uuid()")` for UUID primary keys and QR tokens (`qr_passport_token`, `qr_access_token`).
   - Update `updated_at` via `onupdate=sa.func.now()` in SQLAlchemy plus `server_default=sa.func.now()`.
6. **Clean `downgrade()` Order:**
   - Drop tables in reverse dependency order (`audit_logs`, `notifications`, `preventive_contracts`, `maintenance_tickets`, `arbitrage_proposals`, `reservations`, `priority_rules`, `rooms`, `users`, `property_units`), then explicitly drop all 14 PostgreSQL `ENUM` types (`DROP TYPE IF EXISTS ...`).
