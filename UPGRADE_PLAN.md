# Synced Upgrade Plan

Goal: turn Synced from a friends-group tool (~15 users) into a public when2meet
competitor. Priorities: fix what's broken, remove friction from joining, close
the loop (finalise → notify → calendar), differentiate (day→time zoom, friend
groups, unlockable themes), and restructure the code so it stays maintainable.
Timeline: bursty sessions over ~2 weeks. Budget: $0 hosting until income exists.

## Standing decisions (approved / pending)

- **D1 — Hosting: stay on Vercel + Neon.** No single free provider offers
  persistent hosting + Postgres + custom domain in 2026 (Render free sleeps
  with ~1 min cold starts and its free Postgres expires; Railway ≈ $5/mo;
  Fly.io bills). Current $0 setup works with the UptimeRobot keep-alive.
  Revisit Railway (~$5/mo, single provider) once the app earns income.
  Consequence: everything stays serverless-compatible — polling, no websockets.
- **D2 — Stack: keep Flask + Jinja + vanilla JS.** Restructure, don't rewrite.
  Server-rendered pages are the right call for SEO; no build tooling to babysit.
- **D3 — Slot granularity: APPROVED.** Organizer picks 15/30/60 at creation,
  default 30.
- **D4 — Chips as theme currency: APPROVED.** Chips earned from app usage
  (e.g. finalising/finishing an event), grown by gambling, spent on unlockable
  color schemes.
- **No automated tests** (user's explicit call). Each phase is verified
  manually in the running app before it's considered done.
- **No timezone support** (user's call). All times are wall-clock, implicitly
  the organizer's local time.

## Phase 0 — Foundation & fixes

Mostly invisible, but four later features depend on it.

- [x] **Fix logins**: added `remember=True` to `login_user` (login + register)
      with a 30-day remember cookie (`REMEMBER_COOKIE_*` config, secure in
      prod) and `login_manager.refresh_view` so `@fresh_login_required`
      re-prompts instead of 401ing on remembered sessions.
- [x] **Fix password reset**: (1) emails were stored as typed but looked up
      lowercased — any account registered with a capital letter never got a
      reset email; lookups are now case-insensitive and new emails are
      normalised to lowercase on write (register/profile/add_user).
      (2) Expiry check crashed on SQLite (naive vs aware datetime) — naive
      values now coerced to UTC. (3) Send failures were swallowed by a bare
      `except: pass` — now logged via `logger.exception`, and a missing
      RESEND_API_KEY raises a clear error. If prod still fails after deploy,
      check Vercel env (`RESEND_API_KEY`, `APP_BASE_URL=https://syncedapp.au`)
      and that syncedapp.au is a verified domain in Resend.
- [x] **Split `routes.py` (543 lines)**: now `app/routes/` package —
      `auth`, `events`, `availability`, `blackjack`, `misc`, `helpers` — all
      still on the single `main` blueprint so no `url_for`/template changes.
- [x] **CSS variables**: defined the previously-missing `--text-primary`,
      `--text-secondary`, `--border` semantic tokens (blackjack styles
      referenced them undefined). Full colour normalisation of raw hexes
      deferred to Phase 6 when the theme palettes are actually designed —
      avoids churning 2,500 lines twice.
- [x] **Unify the heatmap engines**: shared `heatmap_core.js` (state, heat
      colours, availability API, hover panel, invite redirect) + slim mode
      modules. One merged `heatmap.html.jinja` template replaces the two
      near-identical ones. Heat colours now read from the `--heat-*` CSS
      variables (theme-ready). Also fixed an XSS: member names were injected
      into the hover panel via unescaped innerHTML. Removed dead `setMode()`.
- [x] **SEO basics**: meta description + OpenGraph/Twitter tags in base
      template (WhatsApp link unfurls), theme-color, `/robots.txt`,
      `/sitemap.xml`. Landing-page copy moved to Phase 1 where `/` becomes a
      real public page (today it hard-redirects to /login even when signed in).

## Phase 1 — Frictionless joining (biggest growth lever)

Share link → type a name → paint availability. No password wall.

- [ ] Guest users: `User.email`/`password_hash` become nullable, add
      `is_guest` flag. Guest identity held in a long-lived signed cookie so
      the same device is remembered.
- [ ] Join flow: `/join/<code>` shows name prompt for non-logged-in visitors
      instead of redirecting to login.
- [ ] Upgrade path: banner for guests — "add email + password to secure your
      account" (also required to create events or receive email notifications).
- [ ] Guests cannot create events (event creation is where full accounts happen).
- [ ] Neon migration (nullable columns + flag) before deploy.

## Phase 2 — Heatmap UX overhaul

- [ ] **Fit on one screen**: cell size computed from viewport so the whole
      grid is visible without scrolling (screenshot-able) on mobile + desktop.
- [ ] **Mobile drag-to-paint**: pointer events + `touch-action: none`; tap
      toggles, drag paints. Kills the tap-every-square tedium.
- [ ] **Granularity**: organizer picks 15/30/60 min at creation (default per D3).
      Stored on Event; slot keys derived from it.
- [ ] **Near-live updates**: poll availability every ~10s while the heatmap
      page is open (serverless-safe; trivial load at current scale).
- [ ] **Top times panel**: explicit ranked list of the 3 best slots next to
      the heatmap (currently only discoverable via hover).

## Phase 3 — Close the loop

- [ ] **Finalise**: organizer picks the winning slot; stored on Event
      (`final_date`, `final_time_from/to`, `finalized_at`); banner on the
      event page for everyone.
- [ ] **Notification centre**: new `Notification` table, bell + unread badge
      in the header. Events: finalised, new member joined (organizer only),
      time-phase created (Phase 4).
- [ ] **Email on finalise**: via existing Resend integration (free tier:
      100/day — fine). Only sent to members who have an email (natural nudge
      for guests to add one).
- [ ] **Calendar**: `.ics` download + Google Calendar link once finalised;
      `.ics` attached to the finalise email.
- [ ] Neon migration (Event columns + Notification table).

## Phase 4 — Day → Time zoom (differentiator)

For date-range events only: after the group finds the best day, "zoom in" to
find the time on that day.

- [ ] Organizer picks winning day → creates a linked time-phase
      (`parent_event_id` on Event, date locked to the chosen day, members
      copied over, notification sent to all).
- [ ] Event page shows both phases: day results + time results.
- [ ] Neon migration (`parent_event_id`).

## Phase 5 — Friend groups (differentiator)

- [ ] `Group` + `GroupMember` tables; create group, join via share code
      (reuse the event-code pattern).
- [ ] "Create event for group" → members auto-added + notified.
- [ ] Home page section listing your groups.
- [ ] Neon migration.

## Phase 6 — Delight & retention

- [ ] **Dark mode**: token swap + toggle; preference stored on User (and
      localStorage for guests).
- [ ] **Unlockable color schemes**: 4–6 themes as token sets; unlock via
      chips (D4) or usage milestones.
- [ ] Blackjack stays as-is, isolated in its own blueprint (done in Phase 0).

## Working agreement

- Edit files in `/Users/rayhao/code/Synced/` (never in a worktree); no
  staging/commits unless asked.
- Every schema change follows the CLAUDE.md Neon migration checklist before
  redeploy.
- Each phase is deployable on its own; verify in the running app (`/run`)
  before moving on.
- Order of phases 1 vs 2 is swappable; everything else depends on Phase 0.
