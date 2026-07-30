/* Times mode — weekly time-slot grid. Shared engine lives in heatmap_core.js. */

const ALL_DAY_NAMES = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];

// Parse active days from template-injected EVENT_DAYS (e.g. "0,2,4")
const ACTIVE_DAYS = EVENT_DAYS.split(',').map(Number).filter(n => n >= 0 && n <= 6);

// day_times zoom children pin their single column to a concrete date label
function dayName(i) {
  return (typeof DAY_LABEL_OVERRIDE !== 'undefined' && DAY_LABEL_OVERRIDE)
    ? DAY_LABEL_OVERRIDE : ALL_DAY_NAMES[i];
}
const DAY_NAMES = ACTIVE_DAYS.map(dayName);

// Parse time range from template-injected EVENT_TIME_FROM / EVENT_TIME_TO
function parseHour(timeStr) { return parseInt(timeStr.split(':')[0], 10); }
function parseMinute(timeStr) { return parseInt(timeStr.split(':')[1], 10); }

const START_HOUR   = parseHour(EVENT_TIME_FROM);
const START_MINUTE = parseMinute(EVENT_TIME_FROM);
const END_HOUR     = parseHour(EVENT_TIME_TO);
const END_MINUTE   = parseMinute(EVENT_TIME_TO);

// SLOT_MINUTES (15/30/60, template-injected) fixes the grid resolution.
// Slot keys are "{day}-{absoluteSlot}" with absoluteSlot = minutes-since-
// midnight / SLOT_MINUTES — only meaningful at this event's granularity.
const START_SLOT  = Math.floor((START_HOUR * 60 + START_MINUTE) / SLOT_MINUTES);
const END_SLOT    = Math.floor((END_HOUR   * 60 + END_MINUTE)   / SLOT_MINUTES);
const TOTAL_SLOTS = END_SLOT - START_SLOT;

function inviteParams() {
  return { type: 'week', days: EVENT_DAYS, timeFrom: EVENT_TIME_FROM,
           timeTo: EVENT_TIME_TO, slotMinutes: String(SLOT_MINUTES) };
}

// key: "dayIndex-absoluteSlot" — dayIndex is original 0-6, slot is absolute (not relative)
function slotKey(day, slot) {
  return `${day}-${START_SLOT + slot}`;
}

function slotToTime(slot) {
  const totalMins = (START_SLOT + slot) * SLOT_MINUTES;
  const h = Math.floor(totalMins / 60);
  const m = totalMins % 60;
  return { h, m };
}

function slotLabel(slot) {
  const { h, m } = slotToTime(slot);
  if (m !== 0) return '';
  const suffix = h < 12 ? 'am' : 'pm';
  const hour   = h === 0 ? 12 : h <= 12 ? h : h - 12;
  return `${hour}:00 ${suffix}`;
}

function slotFullLabel(absoluteSlot) {
  const totalMins = absoluteSlot * SLOT_MINUTES;
  const h = Math.floor(totalMins / 60);
  const m = totalMins % 60;
  const suffix = h < 12 ? 'am' : 'pm';
  const hour   = h === 0 ? 12 : h <= 12 ? h : h - 12;
  return `${hour}:${String(m).padStart(2,'0')} ${suffix}`;
}

function keyLabel(key) {
  const [d, s] = key.split('-').map(Number);
  return `${dayName(d)}, ${slotFullLabel(s)}`;
}

// Drag state — pointer events cover both mouse and touch. The FIRST cell of a
// drag decides the intent (add or remove); dragging then applies that intent
// to every cell crossed, so sweeping over already-selected cells never
// flickers them off (when2meet behavior).
let isDragging  = false;
let dragIntent  = 'add';
let dragVisited = null;

const myPrev = {};

// core calls this after replacing state with fresh server data — the
// remembered pre-selection counts no longer apply
function onAvailabilityRefresh() {
  for (const k of Object.keys(myPrev)) delete myPrev[k];
}

function applyIntent(el, intent) {
  const k = el.dataset.key;
  if (!k) return;
  if (intent === 'add' ? myData[k] : !myData[k]) return; // already in desired state

  const prevParticipantCount = participantCount;

  if (intent === 'add') {
    myPrev[k]      = groupData[k] || 0;
    myData[k]      = true;
    groupData[k]   = (groupData[k] || 0) + 1;
    peopleData[k]  = ['You', ...(peopleData[k] || [])];
    if (!userIsParticipant) {
      participantCount++;
      userIsParticipant = true;
    }
  } else {
    // deselect — restore to exactly what it was before
    groupData[k]   = myPrev[k] ?? Math.max(0, (groupData[k] || 0) - 1);
    delete myData[k];
    delete myPrev[k];
    peopleData[k]  = (peopleData[k] || []).filter(n => n !== 'You');
    if (userIsParticipant && Object.keys(myData).length === 0) {
      participantCount--;
      userIsParticipant = false;
    }
  }

  if (participantCount !== prevParticipantCount) {
    render(); // all cell ratios shift — full re-render
  } else {
    el.className = `cell${myData[k] ? ' mine' : ''}`;
    el.style.background = cellBackground(k);
  }
  updatePopular();
}

function clearAll() {
  const keys = Object.keys(myData);
  if (!keys.length) return;

  for (const k of keys) {
    groupData[k]  = myPrev[k] ?? Math.max(0, (groupData[k] || 0) - 1);
    delete myPrev[k];
    peopleData[k] = (peopleData[k] || []).filter(n => n !== 'You');
    delete myData[k];
  }

  if (userIsParticipant) {
    participantCount--;
    userIsParticipant = false;
  }

  render();
  updatePopular();
  saveAvailability();
}

// Size the grid so the whole thing fits on one screen — sets --cell-h,
// consumed by .cell/.time-label. STABILITY CONTRACT: measurements are
// scroll-independent (desktop shell: the flex-given box; mobile: document
// offset), and sizing runs only on load / resize / container reflow — the
// poll's re-render can never change the grid size.
function fitGrid() {
  const container = document.getElementById('grid');
  if (!container) return;

  const labelW = window.innerWidth <= 600 ? 44 : 60;
  container.style.gridTemplateColumns = `${labelW}px repeat(${ACTIVE_DAYS.length}, 1fr)`;

  const headerH = 28;
  let available;
  if (window.matchMedia('(min-width: 900px)').matches) {
    // fixed app shell: the grid's flex box IS the space budget
    available = container.clientHeight;
  } else {
    // scrolling layout: absolute document offset, immune to scroll position
    const docTop = container.getBoundingClientRect().top + window.scrollY;
    const viewportH = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    available = viewportH - docTop - 32;
  }
  const cellH = Math.max(10, Math.min(34,
    Math.floor((available - headerH) / (TOTAL_SLOTS || 1))));
  container.style.setProperty('--cell-h', `${cellH}px`);
  container.classList.toggle('compact', cellH < 14);
}

function render() {
  const container = document.getElementById('grid');
  if (!container) return;

  let html = '';

  // Corner spacer + day headers (only active days)
  html += `<div class="corner"></div>`;
  DAY_NAMES.forEach(d => { html += `<div class="day-header">${d}</div>`; });

  // Rows: one per slot within the time range
  for (let s = 0; s < TOTAL_SLOTS; s++) {
    html += `<div class="time-label"><span>${slotLabel(s)}</span></div>`;
    ACTIVE_DAYS.forEach(d => {
      const k = slotKey(d, s);
      html += `<div class="cell${myData[k] ? ' mine' : ''}" style="background:${cellBackground(k)}" data-key="${k}"></div>`;
    });
  }

  container.innerHTML = html;
}

function initListeners() {
  const container = document.getElementById('grid');
  if (!container) return;

  container.addEventListener('pointerdown', e => {
    const key = e.target.dataset && e.target.dataset.key;
    if (!key) return;
    // owner is picking the final slot — route the click to the finalize panel
    if (typeof finalizePicking !== 'undefined' && finalizePicking) {
      finalizeSelect(key);
      return;
    }
    e.preventDefault();
    isDragging  = true;
    dragIntent  = myData[key] ? 'remove' : 'add';
    dragVisited = new Set([key]);
    applyIntent(e.target, dragIntent);
  });

  container.addEventListener('pointermove', e => {
    if (isDragging) {
      // touch implicitly captures the pointer to the origin cell, so resolve
      // the cell actually under the finger/cursor
      const el = document.elementFromPoint(e.clientX, e.clientY);
      const key = el && el.dataset && el.dataset.key;
      if (key && !dragVisited.has(key)) {
        dragVisited.add(key);
        applyIntent(el, dragIntent);
      }
      return;
    }
    // hover panel is a mouse affordance; touch users get the top-times panel
    if (e.pointerType === 'mouse' && e.target.dataset && e.target.dataset.key) {
      showPanel(e.target.dataset.key);
    }
  });

  container.addEventListener('pointerleave', clearPanel);
}

function endDrag() {
  if (isDragging) saveAvailability();
  isDragging  = false;
  dragVisited = null;
}

// top-3 same-count streaks, ranked — feeds the Top Times panel AND the
// finalize quick-pick buttons
function computeTopStreaks() {
  const entries = Object.entries(groupData).filter(([, v]) => v > 0);
  if (entries.length === 0) return [];

  // streak = consecutive slots on one day with the SAME count
  const byDay = {};
  for (const [k, v] of entries) {
    const [d, s] = k.split('-').map(Number);
    (byDay[d] = byDay[d] || []).push({ s, v });
  }

  const streaks = [];
  for (const [day, slots] of Object.entries(byDay)) {
    slots.sort((a, b) => a.s - b.s);
    let run = null;
    for (const { s, v } of slots) {
      if (run && s === run.end + 1 && v === run.count) {
        run.end = s;
      } else {
        if (run) streaks.push(run);
        run = { day: Number(day), start: s, end: s, count: v };
      }
    }
    if (run) streaks.push(run);
  }

  // rank: most people, then longest, then earliest in the week/day
  streaks.sort((a, b) =>
    b.count - a.count ||
    (b.end - b.start) - (a.end - a.start) ||
    a.day - b.day ||
    a.start - b.start);

  return streaks.slice(0, 3).map(st => ({
    startKey: `${st.day}-${st.start}`,
    endKey:   `${st.day}-${st.end}`,
    count:    st.count,
    label: st.start === st.end
      ? `${dayName(st.day)} ${slotFullLabel(st.start)}`
      : `${dayName(st.day)} ${slotFullLabel(st.start)} → ${slotFullLabel(st.end + 1)}`,
  }));
}

// finalize quick-picks use the same ranking (range = whole streak)
function finalizeQuickPicks() {
  return computeTopStreaks();
}

function updatePopular() {
  const listEl = document.getElementById('top-times');
  if (!listEl) return;
  const top = computeTopStreaks();
  if (!top.length) {
    listEl.innerHTML = `<li class="panel-empty">no responses yet</li>`;
    return;
  }
  listEl.innerHTML = top.map(st =>
    `<li>${st.label}<span class="tt-count">${st.count} ${st.count === 1 ? 'person' : 'people'}</span></li>`
  ).join('');
}

document.addEventListener('pointerup', endDrag);
document.addEventListener('pointercancel', endDrag);

let fitTimer;
window.addEventListener('resize', () => {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(fitGrid, 100);
});

document.addEventListener('DOMContentLoaded', () => {
  fitGrid();
  render();
  initListeners();
  updatePopular();
  if (EVENT_ID) loadAvailability();

  // desktop shell: refit when the card's box genuinely changes (banner
  // appearing, window resize) — never from scroll or the poll
  if (window.ResizeObserver && window.matchMedia('(min-width: 900px)').matches) {
    const card = document.querySelector('.calendar-card');
    if (card) new ResizeObserver(() => fitGrid()).observe(card);
  }
});
