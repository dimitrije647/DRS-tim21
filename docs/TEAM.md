# Team and Responsibilities

**Team:** DRS Tim 21 — Luka, Milos, Dusan, Dimitrije
**Course:** Distributed Computer Systems (DRS) 2026/2027

Each member owns their features **end to end**: backend (models, migrations, services,
routes, Celery tasks, Socket.IO events, tests) and frontend (pages, components, API calls,
types) for their area. The planned workload is roughly **25% per member**.

Everyone works on the single `main` branch ([GIT_WORKFLOW.md](GIT_WORKFLOW.md)).
How to work in parallel, shared files and the migration rule: [DEPENDENCIES.md](DEPENDENCIES.md).

Deadlines, milestones and checkpoints are set by the course teaching assistants and are
not defined in this repository.

## Luka — Authentication, users and administration

- Registration and login
- JWT authentication
- Failed login protection using Redis
- Logout and JWT blacklist
- User profiles
- User roles
- Author verification requests
- Administration
- Related email and real-time notifications

## Milos — Fishing locations and interactions

- Fishing location management
- Location ownership and permissions
- Ratings
- Comments
- Favorites
- Popular locations
- Public author profiles
- Related caching and cache invalidation

## Dusan — Catch records, notifications and reports

- Catch diary
- Catch management
- Record catches
- Location following
- Real-time catch notifications
- Administrative statistics
- PDF reports
- Background report generation

## Dimitrije — Weather, infrastructure and integration

- Weather API integration
- Fishing suitability algorithm
- Timeout and circuit breaker
- Weather caching and fallback
- Background weather processing
- Docker infrastructure
- Integration and cross-machine testing

## Code ownership

### Frontend feature directories (`client/src/features/`)

| Directory | Owner | Contents |
| --- | --- | --- |
| `auth/` | Luka | registration, login, logout, token handling |
| `users/` | Luka | own profile, profile image, author verification request |
| `admin/` | Luka | user administration, verification review |
| `locations/` | Milos | list, details, create/edit/delete, public catch preview, planned map |
| `authors/`, `rankings/` | Milos | public author profiles, Popular Locations and Top Authors |
| `interactions/` | Milos | ratings, comments, favorites |
| `catches/` | Dusan | catch diary, record catches, following |
| `notifications/` | Dusan | real-time notification handling and display |
| `reports/` | Dusan | admin statistics, PDF reports |
| `weather/` | Dimitrije | forecast and fishing suitability |

### Backend (`engine/app/`)

| Area | Owner | Files (planned names) |
| --- | --- | --- |
| Auth, users, admin, author requests | Luka | `models/user.py` ✅, `models/author_request.py`, `routes/auth.py`, `routes/users.py`, `routes/admin.py`, `utils/auth.py` ✅, `tasks/notifications.py` |
| Locations, species, interactions | Milos | `models/location.py` ✅, `models/interactions.py`, `routes/locations.py`, `routes/interactions.py`, `routes/authors.py`, `schemas/location.py` ✅ |
| Catches, following, stats, reports | Dusan | `models/catch.py`, `routes/catches.py`, `routes/reports.py`, `sockets/locations.py`, `tasks/reports.py` |
| Weather, infrastructure | Dimitrije | `services/weather_service.py`, `routes/weather.py`, `tasks/weather.py`, Docker, CI, `config.py` |

✅ = already exists in the shared foundation.

### Database tables and Redis namespaces

Table owners: [DATABASE.md](DATABASE.md). Redis namespaces: [REDIS.md](REDIS.md).
