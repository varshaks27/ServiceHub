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
    services/     Business, authentication, and explicit demo seeding logic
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
python run.py
```

On application startup, ServiceHub creates any missing tables and runs the existing idempotent demo seeder. It adds only missing demo records; it never creates customers, bookings, or reviews, and it preserves existing records. If an existing record conflicts with a demo identity, the app logs a warning and continues without changing that record. The explicit `init-db` and confirmation-protected `seed-demo-data` commands remain available:

```powershell
flask --app run init-db
flask --app run seed-demo-data
flask --app run create-admin
```

The Flask app serves both the frontend and API at `http://127.0.0.1:5000`. Start it in one PowerShell window and open that URL in your browser. Run optional CLI commands from another PowerShell window after the app has initialized the local database.

`init-db` creates missing tables; it is not a schema migration tool. The local database defaults to `backend/instance/servicehub.db`. Do not replace or commit an existing database. The demo seeder adds the ten ServiceHub categories, up to four fictional approved providers, and fifteen clearly marked sample listings with illustrative INR prices. Seeded provider passwords are random hashes and are not usable as demo login credentials.

`flask --app run seed-categories` remains available to add only missing categories. `create-admin` prompts for administrator details and hides the password; public registration cannot create administrator accounts. Seeded provider accounts use random passwords stored only as hashes; no demo login credentials are provided.

The development API listens at `http://127.0.0.1:5000`. In a second PowerShell window, start the static frontend from the project root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://127.0.0.1:5500`. The frontend API client defaults to `http://127.0.0.1:5000/api`. The API allows credentialed requests from the explicit local Flask origins on port 5000 and Live Server origins on port 5500 in `backend/.env.example`.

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

Do not use Flask's development server in production. Configure the Render service to run from `backend/` with:

```sh
gunicorn --workers 1 --bind 0.0.0.0:$PORT run:app
```

Render Free uses an ephemeral filesystem and does not provide a persistent disk. SQLite will work for a small portfolio demonstration, but the Render database file is separate from your local `backend/instance/servicehub.db` and may be lost on redeploys, restarts, or instance replacement. Customer accounts, bookings, reviews, provider changes, and admin changes stored on Render can therefore disappear. The app recreates the schema and missing demo content when it starts, but it cannot restore user-generated records. Keep one worker; do not scale this SQLite deployment horizontally. For durable production data, a persistent disk or managed database would be required, neither of which is part of this Free SQLite setup.

Render runs with `RENDER=true`; ServiceHub then forces the session cookie's `Secure` flag on. Local HTTP development keeps the configurable `SESSION_COOKIE_SECURE=false` default. Cookies remain host-only; no broad cookie domain is set. The frontend is served by Flask at `/`, and the production API uses the same-origin `/api` path.

Required production configuration:

- `SERVICEHUB_SECRET_KEY`: a unique, random secret of at least 32 characters.
- `SERVICEHUB_DEBUG=false`: debug is off by default; keep it off in production.
- `SESSION_COOKIE_SECURE=true`: Render forces this on; set it explicitly on other HTTPS hosts.
- `SERVICEHUB_CORS_ORIGINS`: exact trusted origins. Local Flask and Live Server origins are included in development; Render trusts only its fixed `RENDER_EXTERNAL_URL` by default. Add any custom app domain explicitly. Do not use `*` with credentialed sessions.
- `SERVICEHUB_DATABASE_URI`: optional SQLite URI; defaults to `sqlite:///servicehub.db` in Flask's instance directory. Remove any old non-SQLite value from the Render environment so the app uses this SQLite default. The application rejects other database URL schemes without displaying their value.
- `SESSION_COOKIE_SAMESITE=Lax`: works when frontend and API are same-site. Prefer custom frontend/API subdomains under the same site. Cross-site deployments may require `None` and `Secure`, and browser third-party-cookie restrictions can still affect sessions.

The frontend uses `/api` when Flask serves it in production. For local Live Server, it keeps using `http://127.0.0.1:5000/api`. An explicit API base URL can still override either default by adding a configuration script in `frontend/index.html` before `js/app.js`, for example:

```html
<script>window.SERVICEHUB_API_URL = "https://api.example.com/api";</script>
<script type="module" src="js/app.js"></script>
```

The API validates `Origin` on state-changing `/api` requests. A missing `Origin` may fall back to a same-origin `Referer`; requests with neither are rejected. Local Live Server origins must remain explicitly trusted. Demo prices and services are illustrative, not real offers. The admin account is not created automatically; use the existing `create-admin` command when you have a safe way to run it against the current SQLite database.

## Screenshots

Screenshots are not included yet. Add genuine application captures here when available; no placeholder or sample screenshots are presented as real UI.
