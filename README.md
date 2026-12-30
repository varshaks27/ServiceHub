# ServiceHub

ServiceHub is a local home-services booking platform. Customers discover and book services, providers manage listings and bookings, and administrators moderate users, providers, services, and reviews. The project includes a Flask JSON API and a responsive, vanilla JavaScript single-page frontend.

## Features and roles

- **Customers:** browse and filter approved services, view provider profiles, request bookings, track or cancel eligible bookings, and review completed bookings.
- **Providers:** manage service listings and profiles, respond to booking requests, update booking status, and view booking history.
- **Administrators:** review provider approvals, manage users, services and categories, inspect bookings, and moderate reviews.
- **Public visitors:** browse the service directory, service details, provider profiles, and available reviews.
- **Shared:** session-based authentication, role-protected APIs and pages, responsive light/dark themes, and a health endpoint.

## Technology

- Python 3.10+
- Flask, Flask-SQLAlchemy, Flask-CORS, and SQLite
- HTML5, CSS3, and browser-native JavaScript modules

## Project structure

```text
backend/
  app/
    models/       SQLAlchemy models
    routes/       JSON API endpoints
    services/     Business and authentication logic
  instance/       Local SQLite database (ignored by Git)
  tests/          Backend tests using temporary SQLite databases
  .env.example    Safe local configuration template
  config.py       Environment-driven Flask configuration
  requirements.txt
  run.py          Flask application and CLI entry point
frontend/
  css/style.css   Shared styles, themes, and responsive layouts
  js/api.js       API client and API base URL configuration
  js/app.js       Hash-based SPA, pages, and interactions
  index.html      Frontend entry point
```

## Windows development setup

Install Python 3.10 or later and Git. Open PowerShell in the project root:

```powershell
Set-Location backend
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a private session secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `backend/.env` as `SERVICEHUB_SECRET_KEY`. Do not commit `.env`; `.env.example` contains only safe defaults. PowerShell execution policy may prevent activation; if so, use `backend\.venv\Scripts\python.exe` instead of activating the environment.

### Initialize and run the backend

Run these commands from `backend/` with the virtual environment active:

```powershell
flask --app run init-db
flask --app run seed-categories
flask --app run create-admin
python run.py
```

`init-db` creates missing tables; it is not a schema migration tool. The local database defaults to `backend/instance/servicehub.db`. Do not replace or commit an existing database. `seed-categories` is safe to run again. `create-admin` prompts for administrator details and hides the password; public registration cannot create administrator accounts.

The development API listens at `http://127.0.0.1:5000`. In a second PowerShell window, start the static frontend from the project root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://127.0.0.1:5500`. The frontend API client defaults to `http://127.0.0.1:5000/api`. The API allows credentials and defaults CORS to the two local frontend origins in `backend/.env.example`.

### Tests and syntax checks

Run backend tests from `backend/`:

```powershell
python -m unittest discover -s tests -v
```

Tests use temporary SQLite databases and do not require changing the local project database. With Node.js installed, run from the project root:

```powershell
node --check frontend/js/api.js
node --check frontend/js/app.js
```

## API overview

All API routes use the `/api` prefix. `GET /api/health` is the unauthenticated health check.

- **Authentication:** `/api/auth` — customer/provider registration, login, logout, and current session.
- **Public catalogue:** `/api/categories`, `/api/services`, `/api/reviews`, `/api/providers/<id>`, and `/api/services/<id>`.
- **Customer:** `/api/customer` — dashboard and profile; `/api/customer/bookings` — create/list bookings, details, cancellations, and reviews.
- **Provider:** `/api/provider` — dashboard, profile, and owned service management; `/api/provider/bookings` — incoming and historical bookings and status updates.
- **Administration:** `/api/admin` — dashboard, provider approvals, user/service/category/booking management, and review moderation. These endpoints require an administrator session.

See the route modules in `backend/app/routes/` for request fields, filters, and supported HTTP methods. Browser sessions use credentialed requests; API callers must handle the session cookie and send requests from an allowed CORS origin.

## Deployment readiness

Do not use Flask's development server in production. A straightforward deployment is a Linux web service running Gunicorn plus a persistent disk for the SQLite file. For example, on a host that supports persistent disks, mount the disk at `/var/data`, configure the environment below, and start from `backend/` with:

```sh
gunicorn --workers 1 --bind 0.0.0.0:$PORT run:app
```

Required production configuration:

- `SERVICEHUB_SECRET_KEY`: a unique, random secret of at least 32 characters.
- `SERVICEHUB_DEBUG=false`: debug is off by default; keep it off in production.
- `SESSION_COOKIE_SECURE=true`: required for HTTPS.
- `SERVICEHUB_CORS_ORIGINS`: comma-separated, exact HTTPS origin(s) of the frontend; do not use `*` with credentialed sessions.
- `SERVICEHUB_DATABASE_URI=sqlite:////var/data/servicehub.db`: point SQLite to a persistent mounted path, not an ephemeral application directory.
- `SESSION_COOKIE_SAMESITE=Lax`: works when frontend and API are same-site. Prefer custom frontend/API subdomains under the same site. Cross-site deployments may require `None` and `Secure`, and browser third-party-cookie restrictions can still affect sessions.

The frontend API base URL can be overridden before `js/app.js` loads by adding a configuration script in `frontend/index.html`, for example:

```html
<script>window.SERVICEHUB_API_URL = "https://api.example.com/api";</script>
<script type="module" src="js/app.js"></script>
```

Set that URL to the deployed API and set the API's CORS allowlist to the frontend origin. Initialize a new deployment database once with `flask --app run init-db`, then seed categories and create an administrator. Back up the persistent database. SQLite on a single persistent disk is suited to a small, single-instance deployment; do not horizontally scale multiple app instances against one SQLite file. Move to a managed database before scaling or requiring stronger availability guarantees.

## Screenshots

Screenshots are not included yet. Add genuine application captures here when available; no placeholder or sample screenshots are presented as real UI.
