/* Times mode — weekly time-slot grid. Shared engine lives in heatmap_core.js. */

const ALL_DAY_NAMES = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];

// Parse active days from template-injected EVENT_DAYS (e.g. "0,2,4")
const ACTIVE_DAYS = EVENT_DAYS.split(',').map(Number).filter(n => n >= 0 && n <= 6);
const DAY_NAMES   = ACTIVE_DAYS.map(i => ALL_DAY_NAMES[i]);

// Parse time range from template-injected EVENT_TIME_FROM / EVENT_TIME_TO
function parseHour(timeStr) { return parseInt(timeStr.split(':')[0], 10); }
function parseMinute(timeStr) { return parseInt(timeStr.split(':')[1], 10); }

const START_HOUR   = parseHour(EVENT_TIME_FROM);
const START_MINUTE = parseMinute(EVENT_TIME_FROM);
const END_HOUR     = parseHour(EVENT_TIME_TO);
const END_MINUTE   = parseMinute(EVENT_TIME_TO);

const SLOTS_PER_HOUR = 4; // 15-min slots
const START_SLOT  = START_HOUR * SLOTS_PER_HOUR + Math.floor(START_MINUTE / 15);
const END_SLOT    = END_HOUR   * SLOTS_PER_HOUR + Math.floor(END_MINUTE   / 15);
const TOTAL_SLOTS = END_SLOT - START_SLOT;

function inviteParams() {
  return { type: 'week', days: EVENT_DAYS, timeFrom: EVENT_TIME_FROM, timeTo: EVENT_TIME_TO };
}

// key: "dayIndex-absoluteSlot" — dayIndex is original 0-6, slot is absolute (not relative)
function slotKey(day, slot) {
  return `${day}-${START_SLOT + slot}`;
}

function slotToTime(slot) {
  const totalMins = (START_SLOT + slot) * 15;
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
  const totalMins = absoluteSlot * 15;
  const h = Math.floor(totalMins / 60);
  const m = totalMins % 60;
  const suffix = h < 12 ? 'am' : 'pm';
  const hour   = h === 0 ? 12 : h <= 12 ? h : h - 12;
  return `${hour}:${String(m).padStart(2,'0')} ${suffix}`;
}

function keyLabel(key) {
  const [d, s] = key.split('-').map(Number);
  return `${ALL_DAY_NAMES[d]}, ${slotFullLabel(s)}`;
}

// Drag state
let isDragging = false;
let dragMode   = 'add'; // 'add' or 'remove'

const myPrev = {};

function applyCell(el) {
  const k = el.dataset.key;
  if (!k) return;

  const prevParticipantCount = participantCount;

  if (dragMode === 'add') {
    if (myData[k]) {
      // deselect — restore to exactly what it was before
      groupData[k]   = myPrev[k] ?? Math.max(0, (groupData[k] || 0) - 1);
      delete myData[k];
      delete myPrev[k];
      peopleData[k]  = (peopleData[k] || []).filter(n => n !== 'You');
      if (userIsParticipant && Object.keys(myData).length === 0) {
        participantCount--;
        userIsParticipant = false;
      }
    } else {
      myPrev[k]      = groupData[k] || 0;
      myData[k]      = true;
      groupData[k]   = (groupData[k] || 0) + 1;
      peopleData[k]  = ['You', ...(peopleData[k] || [])];
      if (!userIsParticipant) {
        participantCount++;
        userIsParticipant = true;
      }
    }
  } else {
    if (!myData[k]) return;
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

function render() {
  const container = document.getElementById('grid');
  if (!container) return;

  // Set grid columns: 1 time-label + N day columns
  container.style.gridTemplateColumns = `60px repeat(${ACTIVE_DAYS.length}, 1fr)`;

  let html = '';

  // Corner spacer + day headers (only active days)
  html += `<div class="corner"></div>`;
  DAY_NAMES.forEach(d => { html += `<div class="day-header">${d}</div>`; });

  // Rows: one per slot within the time range
  for (let s = 0; s < TOTAL_SLOTS; s++) {
    html += `<div class="time-label">${slotLabel(s)}</div>`;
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

  // Prevent text selection while dragging
  container.addEventListener('mousedown', e => e.preventDefault());

  container.addEventListener('mousedown', e => {
    if (!e.target.dataset.key) return;
    isDragging = true;
    applyCell(e.target);
  });

  container.addEventListener('mouseover', e => {
    if (isDragging && e.target.dataset.key) applyCell(e.target);
    if (e.target.dataset.key) showPanel(e.target.dataset.key);
  });

  container.addEventListener('mouseleave', clearPanel);
}

function updatePopular() {
  const valueEl = document.getElementById('popular-value');
  const countEl = document.getElementById('popular-count');

  const entries = Object.entries(groupData).filter(([, v]) => v > 0);
  if (entries.length === 0) {
    valueEl.textContent = '—';
    countEl.textContent = '';
    return;
  }

  const maxCount = Math.max(...entries.map(([, v]) => v));

  // group top slots by day
  const byDay = {};
  for (const [k] of entries.filter(([, v]) => v === maxCount)) {
    const [d, s] = k.split('-').map(Number);
    (byDay[d] = byDay[d] || []).push(s);
  }

  // find all consecutive runs within each day
  const streaks = [];
  for (const [day, slots] of Object.entries(byDay)) {
    const d = Number(day);
    slots.sort((a, b) => a - b);
    let run = [slots[0]];
    for (let i = 1; i < slots.length; i++) {
      if (slots[i] === slots[i - 1] + 1) {
        run.push(slots[i]);
      } else {
        streaks.push({ day: d, slots: run });
        run = [slots[i]];
      }
    }
    streaks.push({ day: d, slots: run });
  }

  // pick longest streak; tie goes to first found
  const best = streaks.reduce((a, b) => b.slots.length > a.slots.length ? b : a);

  if (best.slots.length === 1) {
    valueEl.textContent = `${ALL_DAY_NAMES[best.day]}, ${slotFullLabel(best.slots[0])}`;
  } else {
    const start = slotFullLabel(best.slots[0]);
    const end   = slotFullLabel(best.slots[best.slots.length - 1] + 1);
    valueEl.textContent = `${ALL_DAY_NAMES[best.day]}, ${start} → ${end}`;
  }
  countEl.textContent = `${maxCount} ${maxCount === 1 ? 'person' : 'people'}`;
}

document.addEventListener('mouseup', () => {
  if (isDragging) saveAvailability();
  isDragging = false;
});

document.addEventListener('DOMContentLoaded', () => {
  render();
  initListeners();
  updatePopular();
  if (EVENT_ID) loadAvailability();
});
