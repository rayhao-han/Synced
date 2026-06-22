# Synced – Claude Project Instructions

## Working Directory (CRITICAL)
Always edit files in `/Users/rayhao/code/Synced/`. Never edit files inside any worktree path (e.g. `.claude/worktrees/*/`). The user reviews changes live in VSCode and will not see edits made anywhere else.

Never stage or commit changes unless explicitly asked.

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

## Known Issues
- **Flask-Limiter has no storage backend**: The limiter uses in-memory storage, which doesn't work correctly across Vercel serverless instances. On Vercel, all users may share the same rate-limit bucket if they hit the same instance. Fix: configure a Redis `storage_uri` in `DeploymentConfig`. Tracked as a future improvement.

- **`heatmap.css` is missing**: Both `heatmap_times.html.jinja` and `heatmap_days.html.jinja` link `css/heatmap.css`, but this file does not exist — only `style.css` does. The browser silently ignores the 404. All heatmap styles currently live in `style.css`. Fix: either create `heatmap.css` or remove the link tags from both templates.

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
