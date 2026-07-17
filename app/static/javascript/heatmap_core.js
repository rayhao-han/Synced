/* Shared heatmap engine — state, heat colours, availability API calls,
   hover panel, and the create-flow invite redirect.
   Loaded before the mode script (heatmap_times.js / heatmap_days.js),
   which must define: render(), updatePopular(), keyLabel(key), inviteParams(). */

const groupData  = {};
const myData     = {};
const peopleData = {}; // key -> string[]

let participantCount  = 0;
let userIsParticipant = false;
let myView            = false;

// Heat colours come from the --heat-* CSS variables so future colour themes
// restyle the grid without touching JS. Falls back to the default palette.
const HEAT_STOPS = (() => {
  const styles   = getComputedStyle(document.documentElement);
  const fallback = [
    [250, 240, 220], // 0 people
    [245, 216, 138],
    [240, 188,  69],
    [224, 144,  32],
    [192,  96,  16],
    [154,  58,   0], // all people
  ];
  const stops = [];
  for (let i = 0; i < 6; i++) {
    const m = /^#([0-9a-f]{6})$/i.exec(styles.getPropertyValue(`--heat-${i}`).trim());
    if (!m) return fallback;
    const n = parseInt(m[1], 16);
    stops.push([(n >> 16) & 255, (n >> 8) & 255, n & 255]);
  }
  return stops;
})();

function heatCss(i) {
  const [r, g, b] = HEAT_STOPS[i];
  return `rgb(${r},${g},${b})`;
}

function heatColor(count, total) {
  if (!count || !total) return heatCss(0);
  const t    = (count / (total + 4)) * (HEAT_STOPS.length - 1);
  const lo   = Math.floor(t);
  const hi   = Math.min(lo + 1, HEAT_STOPS.length - 1);
  const frac = t - lo;
  const [r1, g1, b1] = HEAT_STOPS[lo];
  const [r2, g2, b2] = HEAT_STOPS[hi];
  return `rgb(${Math.round(r1+(r2-r1)*frac)},${Math.round(g1+(g2-g1)*frac)},${Math.round(b1+(b2-b1)*frac)})`;
}

// background for a cell in either view mode
function cellBackground(key) {
  return myView
    ? (myData[key] ? heatCss(2) : heatCss(0))
    : heatColor(groupData[key] || 0, participantCount);
}

// bumped on every local save; poll responses fetched before a bump are stale
let localVersion = 0;
let saveInFlight = false;
let pollInFlight = false;

// times mode declares `isDragging`; days mode doesn't have a drag concept
function modeIsDragging() {
  return typeof isDragging !== 'undefined' && isDragging;
}

// owner picking a final slot (heatmap_finalize.js) — freeze polling so the
// range highlight and quick picks aren't wiped by a re-render mid-pick
function modeIsFinalizePicking() {
  return typeof finalizePicking !== 'undefined' && finalizePicking;
}

async function fetchAvailability() {
  const res = await fetch(`/event/${EVENT_ID}/availability`);
  return res.json();
}

function applyAvailability(data) {
  for (const k of Object.keys(groupData))  delete groupData[k];
  for (const k of Object.keys(peopleData)) delete peopleData[k];
  for (const k of Object.keys(myData))     delete myData[k];

  participantCount  = data.participant_count || 0;
  userIsParticipant = data.my_slots.length > 0;
  if (!userIsParticipant) {
    participantCount++;   // pre-count this user so first click doesn't rescale all colours
    userIsParticipant = true;
  }
  for (const key of data.my_slots)                        myData[key]    = true;
  for (const [k, v] of Object.entries(data.group_data))  groupData[k]   = v;
  for (const [k, v] of Object.entries(data.people_data)) peopleData[k]  = v;

  // mode scripts can reset their local bookkeeping (times mode clears myPrev)
  if (typeof onAvailabilityRefresh === 'function') onAvailabilityRefresh();

  // the locked-in banner rides along with availability data
  updateFinalBanner(data.final || null);
}

function updateFinalBanner(final) {
  const banner = document.getElementById('final-banner');
  if (!banner) return;
  if (!final) {
    banner.classList.add('hidden');
    return;
  }
  document.getElementById('final-display').textContent = final.display;
  document.getElementById('final-gcal').href = final.gcal_url;
  document.getElementById('final-ics').href  = final.ics_url;
  banner.classList.remove('hidden');
}

async function loadAvailability() {
  if (!EVENT_ID) return;
  applyAvailability(await fetchAvailability());

  // apply slots selected during create-flow (saved before redirect, before event had an ID)
  const pending = sessionStorage.getItem('pending_slots');
  if (pending) {
    sessionStorage.removeItem('pending_slots');
    const slots = JSON.parse(pending);
    for (const k of slots) {
      if (!myData[k]) {
        myData[k]     = true;
        groupData[k]  = (groupData[k] || 0) + 1;
        peopleData[k] = ['You', ...(peopleData[k] || [])];
      }
    }
    if (slots.length > 0) saveAvailability();
  }

  render();
  updatePopular();
}

// near-live updates: refresh group data every POLL_MS while the page is
// visible, without ever clobbering an in-progress paint or unsaved change
const POLL_MS = 10000;

async function refreshAvailability() {
  if (!EVENT_ID || document.hidden || modeIsDragging() || modeIsFinalizePicking() || saveInFlight || pollInFlight) return;
  pollInFlight = true;
  const versionAtFetch = localVersion;
  try {
    const data = await fetchAvailability();
    // discard if the user painted or a drag/pick started while the request flew
    if (versionAtFetch !== localVersion || modeIsDragging() || modeIsFinalizePicking() || saveInFlight) return;
    applyAvailability(data);
    render();
    updatePopular();
  } catch (e) {
    // transient network error — next tick will retry
  } finally {
    pollInFlight = false;
  }
}

function chipToast(amount) {
  const el = document.createElement('div');
  el.className = 'chip-toast';
  el.textContent = `+${amount} 🪙`;
  document.body.appendChild(el);
  requestAnimationFrame(() => el.classList.add('show'));
  setTimeout(() => {
    el.classList.remove('show');
    setTimeout(() => el.remove(), 300);
  }, 2200);
}

async function saveAvailability() {
  if (!EVENT_ID) return;
  localVersion++;
  saveInFlight = true;
  try {
    const res = await fetch(`/event/${EVENT_ID}/availability`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify({ slots: Object.keys(myData) })
    });
    if (res.ok) {
      const data = await res.json();
      if (data.chips_awarded > 0) chipToast(data.chips_awarded);
    }
  } finally {
    saveInFlight = false;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  if (EVENT_ID) setInterval(refreshAvailability, POLL_MS);
});

document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refreshAvailability();
});

// day→time zoom: tag the calendar card as the shared element just before
// navigating — the browser then morphs this card into the child page's
// .zoom-card (cross-document view transition; no-op where unsupported)
function armZoomTransition() {
  const card = document.querySelector('.calendar-card');
  if (card) card.style.viewTransitionName = 'day-zoom';
}

document.addEventListener('click', e => {
  if (e.target.closest && e.target.closest('[data-zoom-nav]')) armZoomTransition();
});

document.addEventListener('submit', e => {
  if (e.target.matches && e.target.matches('[data-zoom-nav]')) armZoomTransition();
});

function toggleMyPicks() {
  myView = !myView;
  document.getElementById('btn-my-picks').classList.toggle('active', myView);
  render();
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

function showPanel(key) {
  const panel   = document.getElementById('hover-panel');
  const titleEl = document.getElementById('panel-title');
  const listEl  = document.getElementById('panel-list');
  const people  = peopleData[key] || [];

  titleEl.textContent = keyLabel(key);
  listEl.innerHTML = people.length
    ? people.map(n => `<li class="${n === 'You' ? 'panel-you' : ''}">${escapeHtml(n)}</li>`).join('')
    : `<li class="panel-empty">no responses yet</li>`;
  panel.classList.add('visible');
}

function clearPanel() {
  document.getElementById('hover-panel').classList.remove('visible');
}

function goToInvite() {
  const btn = document.getElementById('go-to-code');
  btn.disabled = true;
  btn.textContent = 'Creating…';
  if (window.showPageLoader) window.showPageLoader();
  // persist selections so they survive the redirect to the new event page
  sessionStorage.setItem('pending_slots', JSON.stringify(Object.keys(myData)));
  const params = new URLSearchParams({
    name:           EVENT_NAME,
    location:       EVENT_LOCATION,
    details:        EVENT_DETAILS,
    creation_token: CREATION_TOKEN,
    ...inviteParams()
  });
  // optional friend-group auto-invite chosen on the create page
  if (typeof GROUP_ID !== 'undefined' && GROUP_ID) params.set('groupId', GROUP_ID);
  window.location.href = '/event/code?' + params.toString();
}

// "Clear all" guard — a single misclick used to wipe every pick, so we confirm
// first. clearAll() (the real work) lives in the mode script and is untouched.
function confirmClearAll() {
  if (Object.keys(myData).length === 0) return;   // nothing to clear — no dialog
  const modal = document.getElementById('clear-confirm');
  if (modal) modal.classList.remove('hidden');
}

function closeClearConfirm() {
  const modal = document.getElementById('clear-confirm');
  if (modal) modal.classList.add('hidden');
}

function doClearAll() {
  closeClearConfirm();
  clearAll();
}

// Escape dismisses the confirm dialog
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeClearConfirm();
});
