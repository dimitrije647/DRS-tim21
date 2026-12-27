# Database Architecture

PostgreSQL 18, accessed only through SQLAlchemy models in `engine/app/models/` and
changed only through Alembic migrations in `engine/migrations/versions/`.

**Status legend:** ✅ implemented · 📝 planned (designed here,
implemented by the owner with their own migration).

| Table | Status | Owner | Purpose |
| --- | --- | --- | --- |
| `users` | ✅ | Luka | Accounts, profile data, role |
| `fish_species` | ✅ | Milos | Reference list of species |
| `fishing_locations` | ✅ | Milos | Fishing locations published by authors |
| `location_fish_species` | ✅ | Milos | Target species of a location (many-to-many) |
| `author_verification_requests` | 📝 | Luka | Angler → author upgrade requests |
| `location_ratings` | ✅ | Milos | One 1–5 rating per user and location |
| `location_comments` | ✅ | Milos | Titled comments with an optional catch image reference |
| `favorite_locations` | ✅ | Milos | User's favorite locations |
| `location_followers` | 📝 | Dusan | Users following a location for catch notifications |
| `catch_records` | ✅ | Dusan | Catch diary entries |

## ER diagram

```mermaid
erDiagram
    users ||--o{ fishing_locations : "authors (RESTRICT)"
    users ||--o{ author_verification_requests : "requests (CASCADE)"
    users |o--o{ author_verification_requests : "reviews (SET NULL)"
    users ||--o{ location_ratings : "rates (CASCADE)"
    users ||--o{ location_comments : "writes (CASCADE)"
    users ||--o{ favorite_locations : "favorites (CASCADE)"
    users ||--o{ location_followers : "follows (CASCADE)"
    users ||--o{ catch_records : "records (CASCADE)"
    fishing_locations ||--o{ location_fish_species : "targets (CASCADE)"
    fish_species ||--o{ location_fish_species : "targeted by (RESTRICT)"
    fishing_locations ||--o{ location_ratings : "has (CASCADE)"
    fishing_locations ||--o{ location_comments : "has (CASCADE)"
    fishing_locations ||--o{ favorite_locations : "in (CASCADE)"
    fishing_locations ||--o{ location_followers : "followed by (CASCADE)"
    fishing_locations |o--o{ catch_records : "caught at (SET NULL)"
    fish_species ||--o{ catch_records : "species (RESTRICT)"

    users {
        int id PK
        varchar first_name
        varchar last_name
        varchar email UK "lowercase"
        varchar password_hash "scrypt hash"
        date date_of_birth
        varchar gender "MALE | FEMALE | OTHER"
        varchar country
        varchar street
        varchar street_number
        varchar role "ANGLER | AUTHOR | ADMIN"
        varchar profile_image_url "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    fish_species {
        int id PK
        varchar name UK
        varchar scientific_name UK "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    fishing_locations {
        int id PK
        int author_id FK
        varchar name
        text description "nullable"
        numeric latitude "-90..90"
        numeric longitude "-180..180"
        varchar water_type
        varchar recommended_season
        varchar recommended_time_of_day
        numeric recommended_duration_hours
        varchar difficulty
        smallint recommended_anglers
        text equipment_and_bait "nullable"
        varchar fishing_technique "nullable"
        varchar image_url "nullable"
        varchar_array tags
        timestamptz created_at
        timestamptz updated_at
    }
    location_fish_species {
        int location_id PK, FK
        int fish_species_id PK, FK
    }
    author_verification_requests {
        int id PK
        int user_id FK
        varchar status "PENDING | APPROVED | REJECTED"
        text motivation
        text admin_comment "nullable"
        int reviewed_by_id FK "nullable"
        timestamptz reviewed_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    location_ratings {
        int id PK
        int location_id FK
        int user_id FK
        smallint score "1..5"
        timestamptz created_at
        timestamptz updated_at
    }
    location_comments {
        int id PK
        int location_id FK
        int user_id FK
        text title
        text content
        varchar image_url "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    favorite_locations {
        int user_id PK, FK
        int location_id PK, FK
        timestamptz created_at
    }
    location_followers {
        int user_id PK, FK
        int location_id PK, FK
        timestamptz created_at
    }
    catch_records {
        int id PK
        int user_id FK
        int location_id FK "nullable"
        int fish_species_id FK
        numeric weight_kg
        numeric length_cm "nullable"
        timestamptz caught_at
        text notes "nullable"
        varchar image_url "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
```

## Conventions (all tables)

- **Primary keys:** `id` integer identity, except pure link tables (composite PK).
- **Timestamps:** `created_at` / `updated_at` are `timestamptz` in UTC
  (`TimestampMixin`), filled by the application and by `DEFAULT now()`.
- **Enumerations:** `VARCHAR(20)` + named CHECK constraint (`string_enum()` in
  `app/models/enums.py`), not native PostgreSQL enums, so adding a value is a simple migration.
- **Constraint names** follow the naming convention in `app/extensions.py`
  (`pk_<table>`, `fk_<table>_<column>_<referred_table>`, `uq_<table>_<column>`,
  `ck_<table>_<name>`, `ix_<table>_<column>`). Never rely on autogenerated names.
- **Text limits:** names 80–120 characters, URLs/references 500, free text `TEXT`
  (length rules are validated in the API).
- **Files** (profile and location images, PDFs) are never stored in the database,
  only a reference (`*_url`).
- **Money/measurements:** `NUMERIC`, never floating point, serialised to JSON as numbers.

## Implemented tables

### `users` ✅

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `first_name`, `last_name` | varchar(80) | no | |
| `email` | varchar(255) | no | **unique** (`uq_users_email`); trimmed + lowercased by the model; CHECK `email = lower(email)` |
| `password_hash` | varchar(255) | no | Werkzeug scrypt hash (`User.set_password` / `check_password`); plaintext is never stored |
| `date_of_birth` | date | no | |
| `gender` | varchar(20) | no | CHECK: `MALE`, `FEMALE`, `OTHER` |
| `country` | varchar(80) | no | |
| `street` | varchar(120) | no | |
| `street_number` | varchar(20) | no | string: allows `12a`, `bb` |
| `role` | varchar(20) | no | CHECK: `ANGLER`, `AUTHOR`, `ADMIN`; **default `ANGLER`** (app and DB); index `ix_users_role` |
| `profile_image_url` | varchar(500) | yes | reference only |
| `created_at`, `updated_at` | timestamptz | no | UTC |

Ownership: a user owns their own profile. Only ADMINs change roles or delete users.

### `fish_species` ✅

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `name` | varchar(80) | no | **unique**, English common name |
| `scientific_name` | varchar(120) | yes | **unique** |
| `created_at`, `updated_at` | timestamptz | no | |

Reference data used by locations (target species) and catches. Managed by ADMINs.
A species that is still referenced cannot be deleted (RESTRICT).

### `fishing_locations` ✅

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `author_id` | integer | no | FK → `users.id` **ON DELETE RESTRICT**; index |
| `name` | varchar(120) | no | CHECK not blank |
| `description` | text | yes | |
| `latitude` | numeric(9,6) | no | CHECK `BETWEEN -90 AND 90` |
| `longitude` | numeric(9,6) | no | CHECK `BETWEEN -180 AND 180` |
| `water_type` | varchar(20) | no | `RIVER`, `LAKE`, `RESERVOIR`, `POND`, `CANAL`, `SEA`; index |
| `recommended_season` | varchar(20) | no | `SPRING`, `SUMMER`, `AUTUMN`, `WINTER`, `ALL_YEAR` |
| `recommended_time_of_day` | varchar(20) | no | `DAWN`, `MORNING`, `AFTERNOON`, `EVENING`, `NIGHT`, `ANY_TIME` |
| `recommended_duration_hours` | numeric(4,1) | no | CHECK `> 0 AND <= 720` |
| `difficulty` | varchar(20) | no | `EASY`, `MEDIUM`, `HARD`; index |
| `recommended_anglers` | smallint | no | CHECK `BETWEEN 1 AND 50` |
| `equipment_and_bait` | text | yes | |
| `fishing_technique` | varchar(200) | yes | |
| `image_url` | varchar(500) | yes | reference only |
| `tags` | varchar(40)[] | no | default `{}`; normalised lowercase, unique, max 10; **GIN index** |
| `created_at`, `updated_at` | timestamptz | no | |

Target species are in `location_fish_species`; tags are a PostgreSQL array because
they are free-form labels without their own attributes (filter with `tags @> ARRAY['boat required']`).

Only an `AUTHOR` may create a location. Only its publisher (`author_id`) may edit or
delete it, with no administrator exception.

Public author profiles derive publication counts and rating statistics at read
time. A left join to `location_ratings` counts distinct locations and averages
individual scores. A separate query selects the heaviest catch at the author's
current locations, so multiple catches cannot multiply rating rows. A catch
detached by location deletion no longer qualifies. No profile counters are stored.

### `location_fish_species` ✅

| Column | Type | Notes |
| --- | --- | --- |
| `location_id` | integer | PK, FK → `fishing_locations.id` **ON DELETE CASCADE** |
| `fish_species_id` | integer | PK, FK → `fish_species.id` **ON DELETE RESTRICT**; index |

## Location interactions ✅

Migration `45590543c0ac` adds the tables mapped by `Rating`, `Comment` and
`Favorite` in `app/models/interactions.py`. Rating, comment and favorite endpoints are implemented.
Both `User` and `FishingLocation` expose lazy `ratings`, `comments` and `favorites`
collections. Each interaction references its `user` and `location`.

### `location_ratings` (Milos) ✅

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `location_id` | integer | no | FK → `fishing_locations.id` ON DELETE CASCADE |
| `user_id` | integer | no | FK → `users.id` ON DELETE CASCADE; index |
| `score` | smallint | no | CHECK `BETWEEN 1 AND 5` |
| `created_at`, `updated_at` | timestamptz | no | |

Constraints: **unique** `(location_id, user_id)` (one rating per user; PUT updates it).
The API prevents rating one’s own location regardless of role. PUT uses PostgreSQL
`ON CONFLICT` on this pair. Counts and averages are computed from ratings at read
time, with no additional columns on `fishing_locations`.

### `location_comments` (Milos) ✅

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `location_id` | integer | no | FK → `fishing_locations.id` ON DELETE CASCADE |
| `user_id` | integer | no | FK → `users.id` ON DELETE CASCADE |
| `title` | text | no | CHECK contains a non-whitespace character |
| `content` | text | no | Same CHECK. The API limits content to 2000 characters |
| `image_url` | varchar(500) | yes | Catch image reference only |
| `created_at`, `updated_at` | timestamptz | no | |

Indexes on `(location_id, created_at)` for pagination and `user_id` for user deletion.
Multiple comments per pair are allowed.
Only the comment author can edit or delete the comment through the API.
Comment creation queues a best-effort email after commit, with no delivery table.
The comment UI and image uploads remain planned.

### `favorite_locations` (Milos) ✅

| Column | Type | Notes |
| --- | --- | --- |
| `user_id` | integer | PK, FK → `users.id` ON DELETE CASCADE |
| `location_id` | integer | PK, FK → `fishing_locations.id` ON DELETE CASCADE; index |
| `created_at` | timestamptz | |

The composite primary key prevents duplicate favorites and supports listing by
user. The separate location index supports counting favorites per location.

## Planned tables 📝

The owner creates the model and its migration (see the migration rule in
[DEPENDENCIES.md](DEPENDENCIES.md#database-migrations)). The design below is the
agreed contract; changes are discussed with whoever consumes the table.

### `author_verification_requests` (Luka)

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `user_id` | integer | no | FK → `users.id` ON DELETE CASCADE; index |
| `status` | varchar(20) | no | `PENDING`, `APPROVED`, `REJECTED`; default `PENDING`; index |
| `motivation` | text | no | why the angler wants to publish locations |
| `admin_comment` | text | yes | reason for the decision |
| `reviewed_by_id` | integer | yes | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | timestamptz | yes | |
| `created_at`, `updated_at` | timestamptz | no | |

Constraints: **partial unique index** `(user_id) WHERE status = 'PENDING'`, so there is
at most one open request per user. Approving sets `users.role = 'AUTHOR'` in the same transaction.

### `location_followers` (Dusan)

| Column | Type | Notes |
| --- | --- | --- |
| `user_id` | integer | PK, FK → `users.id` ON DELETE CASCADE |
| `location_id` | integer | PK, FK → `fishing_locations.id` ON DELETE CASCADE; index (who follows location X) |
| `created_at` | timestamptz | |

### `catch_records` (Dusan) ✅

Migration `b08b6983f7b6` creates the table and its three indexes.

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | integer | no | PK |
| `user_id` | integer | no | FK → `users.id` ON DELETE CASCADE |
| `location_id` | integer | yes | FK → `fishing_locations.id` **ON DELETE SET NULL** (the diary entry survives) |
| `fish_species_id` | integer | no | FK → `fish_species.id` ON DELETE RESTRICT |
| `weight_kg` | numeric(6,3) | no | CHECK `> 0` |
| `length_cm` | numeric(5,1) | yes | CHECK `> 0` |
| `caught_at` | timestamptz | no | CHECK not in the future is validated in the API |
| `notes` | text | yes | private to the owner |
| `image_url` | varchar(500) | yes | |
| `created_at`, `updated_at` | timestamptz | no | |

Indexes: `(user_id, caught_at)` (diary), `(location_id, caught_at)` (location feed),
`(fish_species_id, weight_kg DESC)` (record catches).
Ownership: catches are private to their owner (and ADMINs). Record-catch listings and
follower notifications expose species, weight, length, time, location and angler name,
but never `notes`.

## Deletion behaviour summary

| When deleting… | Effect |
| --- | --- |
| a **user** | Their ratings, comments, favorites, follows, catches and verification requests are deleted (CASCADE). `reviewed_by_id` on requests they reviewed becomes NULL. **Blocked** (RESTRICT) while they still own locations: delete or reassign those first (API returns 409). |
| a **location** | Its species links, ratings, comments, favorites and followers are deleted (CASCADE). Catches keep existing with `location_id = NULL`. |
| a **fish species** | **Blocked** while referenced by a location or a catch. |

## Development seed data

`flask seed-dev` (development only) creates 6 users, 9 species and 7 locations.
See [README.md](../README.md#development-data-and-test-accounts).
