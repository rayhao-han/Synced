# Synced – Claude Project Instructions

## Working Directory (CRITICAL)
Always edit files in `/Users/rayhao/code/Synced/`. Never edit files inside any worktree path (e.g. `.claude/worktrees/*/`). The user reviews changes live in VSCode and will not see edits made anywhere else.

Never stage or commit changes unless explicitly asked.

## Git Hygiene
`.claude/` is in `.gitignore` and must never be committed. If `.claude/` appears staged before a commit, flag it and remove it with `git rm -r --cached .claude/` before proceeding.

## Running Locally
```bash
FLASK_APP=app:create_app flask run --debug
```
Uses `Config` (SQLite, rate limiting disabled). The `/run` skill automates this.

## Configuration Classes
Two configs in `app/config.py`:

| Class | Used by | Database | Rate limiting |
|---|---|---|---|
| `Config` | local dev (`flask run`) | SQLite (`app.db`) | Disabled |
| `DeploymentConfig` | Vercel (`app/synced.py`) | Neon PostgreSQL | Enabled |

`create_app()` defaults to `Config`. Vercel loads `DeploymentConfig` via `app/synced.py`. Never confuse the two when diagnosing bugs — a local fix may not apply to production and vice versa.

## Vercel / Neon Deployment Checklist
Any change to `app/models.py` that adds or modifies a column **must** be followed by applying the migration to Neon before redeploying, or Vercel will break (SQLAlchemy queries will reference columns that don't exist in PostgreSQL).

Steps:
1. Generate migration locally: `flask db migrate -m "description"`
2. Apply to Neon:
```bash
DATABASE_URL="postgresql://..." SECRET_KEY="any-value" FLASK_APP="app.synced:flask_app" flask db upgrade
```
3. Then redeploy to Vercel.

If Neon's `alembic_version` table is missing (DB was created outside migrations), stamp first:
```bash
flask db stamp <initial-revision-id>
flask db upgrade
```

## Vercel Platform Limits (Hobby Plan)
- **Cron jobs**: Hobby plan only supports **once-per-day** crons. Any cron expression that runs more frequently (e.g. `*/4 * * * *`) will **fail deployment**. Never add sub-daily crons to `vercel.json` on Hobby.
- **Keep-alive alternative**: Use UptimeRobot (free) to ping `/ping` every 5 minutes instead of Vercel crons.
- **Vercel region**: `vercel.json` has `"regions": ["syd1"]` to co-locate with Neon's `ap-southeast-2` region. Don't remove this.

## Performance Notes
Main latency sources on the current Vercel + Neon setup:
1. **Neon auto-suspend** (free tier): DB suspends after 5 min idle, adds 3–5s to first request. Mitigated by UptimeRobot pinging `/ping` every 5 min.
2. **Vercel cold starts**: Python + Flask is a heavy import chain for serverless. Kept warm by the same keep-alive ping.
3. **NullPool**: Required for serverless — creates a fresh TCP connection per request. Already using Neon's pooler endpoint (hostname contains `-pooler`).

The `/ping` route (`routes.py`) does a `SELECT 1` against Neon and returns `{"ok": true}`. It is rate-limit exempt. Do not remove it.

If performance is still unacceptable, the real fix is migrating to **Railway** (persistent server + built-in PostgreSQL, no cold starts, no NullPool needed).

## Known Issues
- **Flask-Limiter has no storage backend**: Uses in-memory storage — doesn't work across Vercel serverless instances. All users on the same instance share one rate-limit bucket. Fix: configure a Redis `storage_uri` in `DeploymentConfig`. Future improvement.

## Stack Reference
- **Flask** with Blueprint pattern (`app/blueprints.py`, `main` blueprint)
- **Flask-Login** for auth (`@login_required`, `login_manager.login_view = "main.login_page"`)
- **Flask-WTF** for CSRF + forms
- **Flask-Limiter** for rate limiting (`RATELIMIT_ENABLED` config key)
- **Flask-Migrate + Alembic** for DB migrations
- **SQLAlchemy with NullPool** (required for Vercel serverless)
- **Neon PostgreSQL** in production, **SQLite** locally
- **Jinja2** templates with `.html.jinja` extension
- **Vercel** deployment via `api/index.py` → `app/synced.py`
