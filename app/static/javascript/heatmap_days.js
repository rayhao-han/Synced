/* Days mode — month calendar grid. Shared engine lives in heatmap_core.js. */

const MONTH_NAMES = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December'
];

const DAY_NAMES = ['Su','Mo','Tu','We','Th','Fr','Sa'];

const today = new Date();

function parseDateLocal(str) {
  const [y, m, d] = str.split('-').map(Number);
  return new Date(y, m - 1, d);
}

const rangeFrom = EVENT_DATE_FROM ? parseDateLocal(EVENT_DATE_FROM) : today;
const rangeTo   = EVENT_DATE_TO   ? parseDateLocal(EVENT_DATE_TO)   : (() => {
  const d = new Date(today); d.setDate(d.getDate() + 30); return d;
})();

let range = { from: rangeFrom, to: rangeTo };

let viewYear  = range.from.getFullYear();
let viewMonth = range.from.getMonth();

function inviteParams() {
  return { type: 'days', from: EVENT_DATE_FROM, to: EVENT_DATE_TO };
}

function dateKey(y, m, d) {
  return `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function fmtDate(date) {
  return date.toISOString().split('T')[0];
}

function isInRange(y, m, d) {
  const dt = new Date(y, m, d);
  return dt >= range.from && dt <= range.to;
}

function keyLabel(key) {
  const [y, m, d] = key.split('-');
  return new Date(+y, +m - 1, +d).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}

function changeMonth(dir) {
  viewMonth += dir;
  if (viewMonth > 11) { viewMonth = 0; viewYear++; }
  if (viewMonth < 0)  { viewMonth = 11; viewYear--; }
  render();
}

// Toggle entire day when header clicked
function toggleDay(el) {
  const k = el.dataset.key;
  if (el.dataset.inrange !== 'true') return;

  // owner is picking the final day — route the click to the finalize panel
  if (typeof finalizePicking !== 'undefined' && finalizePicking) {
    finalizeSelect(k);
    return;
  }

  if (myData[k]) {
    delete myData[k];
    groupData[k] = Math.max(0, (groupData[k] || 0) - 1);
    peopleData[k] = (peopleData[k] || []).filter(n => n !== 'You');
    if (userIsParticipant && Object.keys(myData).length === 0) {
      participantCount--;
      userIsParticipant = false;
    }
  } else {
    myData[k]    = true;
    groupData[k] = (groupData[k] || 0) + 1;
    peopleData[k] = ['You', ...(peopleData[k] || [])];
    if (!userIsParticipant) {
      participantCount++;
      userIsParticipant = true;
    }
  }

  render();
  updatePopular();
  saveAvailability();
}

// Clear all selections for this user
function clearAll() {
  const keys = Object.keys(myData);
  if (!keys.length) return;
  // Decrement group counts and remove user from people data for all currently selected days
  for (const k of keys) {
    groupData[k]  = Math.max(0, (groupData[k] || 0) - 1);
    peopleData[k] = (peopleData[k] || []).filter(n => n !== 'You');
    delete myData[k];
  }
  // Update participant count and flag
  if (userIsParticipant) {
    participantCount--;
    userIsParticipant = false;
  }
  // Re-render and save changes
  render();
  updatePopular();
  saveAvailability();
}

// Cap the calendar width so the aspect-ratio day cells never overflow the
// height budget. STABILITY CONTRACT: measurements are scroll-independent
// (desktop shell: the flex-given #calendar box; mobile: document offset),
// so re-renders (poll, month nav) always compute the same size for the
// same month + window.
function fitCalendar() {
  const grid = document.querySelector('#calendar .day-grid');
  if (!grid) return;
  const rows = Math.ceil((grid.children.length - 7) / 7); // minus dow headers
  if (rows <= 0) return;
  const gap = 4, dowH = 24, navH = 54;

  let available;
  if (window.matchMedia('(min-width: 900px)').matches) {
    const container = document.getElementById('calendar');
    available = container.clientHeight - navH;
  } else {
    const docTop = grid.getBoundingClientRect().top + window.scrollY;
    const viewportH = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    available = viewportH - docTop - 40;
  }

  const maxCell = Math.floor((available - dowH - gap * rows) / rows);
  if (maxCell >= 24) {
    grid.style.maxWidth = `${maxCell * 7 + gap * 6}px`;
    grid.style.margin = '0 auto';
  } else {
    grid.style.maxWidth = '';
    grid.style.margin = '';
  }
}

function render() {
  const container = document.getElementById('calendar');
  if (!container) return;

  const firstDay   = new Date(viewYear, viewMonth, 1).getDay();
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
  const todayKey   = fmtDate(new Date());

  let html = '';

  html += `<div class="month-nav">
    <button onclick="changeMonth(-1)">&#8249;</button>
    <span>${MONTH_NAMES[viewMonth]} ${viewYear}</span>
    <button onclick="changeMonth(1)">&#8250;</button>
  </div>`;

  html += `<div class="day-grid">`;

  DAY_NAMES.forEach(d => { html += `<div class="dow">${d}</div>`; });

  for (let i = 0; i < firstDay; i++) {
    html += `<div class="day empty"></div>`;
  }

  for (let d = 1; d <= daysInMonth; d++) {
    const k       = dateKey(viewYear, viewMonth, d);
    const inRange = isInRange(viewYear, viewMonth, d);
    const count   = groupData[k] || 0;
    const bg        = cellBackground(k);
    // --white-soft flips with the theme: light text on classic's dark heat,
    // dark text on dark mode's bright heat
    const textColor = !myView && participantCount && count / participantCount > 0.5 ? 'var(--white-soft)' : '';
    const classes = [
      'day',
      inRange       ? 'in-range'     : 'out-of-range',
      myData[k]     ? 'mine'         : '',
      k === todayKey ? 'today'       : ''
    ].filter(Boolean).join(' ');

    html += `<div class="${classes}" style="background:${bg};color:${textColor}" data-key="${k}" data-inrange="${inRange}" onclick="toggleDay(this)">${d}</div>`;
  }

  html += `</div>`;

  container.innerHTML = html;

  // Hover: update sidebar panel
  container.querySelectorAll('.day:not(.empty):not(.out-of-range)').forEach(el => {
    el.addEventListener('mouseenter', () => showPanel(el.dataset.key));
    el.addEventListener('mouseleave', clearPanel);
  });

  fitCalendar();
}

function nextDayOf(key) {
  const [y, m, d] = key.split('-').map(Number);
  const next = new Date(y, m - 1, d + 1);
  return dateKey(next.getFullYear(), next.getMonth(), next.getDate());
}

// top-3 same-count streaks of consecutive days — feeds the Top Days panel
function computeTopStreaks() {
  const entries = Object.entries(groupData)
    .filter(([, v]) => v > 0)
    .sort(([a], [b]) => a < b ? -1 : 1);
  if (entries.length === 0) return [];

  const streaks = [];
  let run = null;
  for (const [k, v] of entries) {
    if (run && nextDayOf(run.end) === k && v === run.count) {
      run.end = k;
      run.len++;
    } else {
      if (run) streaks.push(run);
      run = { start: k, end: k, count: v, len: 1 };
    }
  }
  streaks.push(run);

  // rank: most people, then longest, then earliest
  streaks.sort((a, b) =>
    b.count - a.count ||
    b.len - a.len ||
    (a.start < b.start ? -1 : 1));

  return streaks.slice(0, 3).map(st => ({
    startKey: st.start,
    endKey:   st.end,
    count:    st.count,
    label: st.len === 1
      ? keyLabel(st.start)
      : `${keyLabel(st.start)} → ${keyLabel(st.end)}`,
  }));
}

// finalize picks a SINGLE day — offer the top 3 individual days by count
function finalizeQuickPicks() {
  return Object.entries(groupData)
    .filter(([, v]) => v > 0)
    .sort(([ka, va], [kb, vb]) => vb - va || (ka < kb ? -1 : 1))
    .slice(0, 3)
    .map(([k, v]) => ({ startKey: k, endKey: null, count: v, label: keyLabel(k) }));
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

let fitTimer;
window.addEventListener('resize', () => {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(fitCalendar, 100);
});

document.addEventListener('DOMContentLoaded', () => {
  if (EVENT_ID) {
    loadAvailability();
  } else {
    render();
    updatePopular();
  }

  // desktop shell: refit when the card's box genuinely changes (banner
  // appearing, window resize) — never from scroll or the poll
  if (window.ResizeObserver && window.matchMedia('(min-width: 900px)').matches) {
    const card = document.querySelector('.calendar-card');
    if (card) new ResizeObserver(() => fitCalendar()).observe(card);
  }
});
