---
name: run
description: >
  Start the Synced Flask dev server locally and open it in the browser.
  Use this skill whenever the user wants to run, start, launch, or preview the
  Synced app — including phrases like "run the app", "start the server",
  "launch synced locally", "check my changes", "show me the app", "test this",
  "spin it up", or any request to see the app running in a browser.
  Always trigger proactively when the user asks to verify a UI change.
---

# Run Synced Locally

Starts the Synced Flask dev server at http://localhost:5000 and opens it in the browser.

## Steps

### 1 — Kill any existing server on port 5000

```bash
lsof -ti :5000 | xargs kill -9 2>/dev/null; sleep 0.5
```

No output is fine — means nothing was running.

### 2 — Start Flask in the background

```bash
cd /Users/rayhao/code/Synced && FLASK_APP=app:create_app flask run --debug > /tmp/synced.log 2>&1 &
echo "PID: $!"
```

Save the PID from the output — mention it to the user so they can stop the server later.

### 3 — Wait for the server to be ready

Poll until the login redirect comes back (usually 2–3 seconds):

```bash
for i in $(seq 1 20); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5000/ 2>/dev/null)
  if [ "$CODE" = "302" ] || [ "$CODE" = "200" ]; then echo "ready"; break; fi
  sleep 0.5
done
```

If the loop exits without printing "ready", check the log:

```bash
tail -20 /tmp/synced.log
```

### 4 — Open the browser

```bash
open http://localhost:5000
```

### 5 — Tell the user

Confirm the server is running and share:
- URL: http://localhost:5000
- Stop command: `lsof -ti :5000 | xargs kill`
- Logs: `tail -f /tmp/synced.log`
- Python file changes auto-reload (Flask debug mode); CSS/JS/template changes just need a browser refresh

## Config context

- Uses the base `Config` class (no `DATABASE_URL` or `SECRET_KEY` env var needed)
- SQLite database lives at `app.db` in the project root
- `SECRET_KEY` defaults to `"dev-only-change-me"` — fine for local dev
