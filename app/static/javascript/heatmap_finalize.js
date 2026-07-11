/* Owner-only finalize flow — loaded only when is_owner && event_id.
   "Pick final time/day" arms picking mode; the mode scripts route grid
   clicks to finalizeSelect() instead of painting.

   - times/day_times grids: first tap = start slot, second tap on the same
     day at/after the start = end slot → exact from→to range.
   - days calendars: single-day pick.
   - Top-3 quick picks (mode script's finalizeQuickPicks()) pre-fill the
     selection; polling is frozen while picking (see heatmap_core.js). */

let finalizePicking = false;
let finalizeStart = null;
let finalizeEnd = null;

(function () {
  const btn         = document.getElementById('finalize-btn');
  const confirmWrap = document.getElementById('finalize-confirm');
  const chosenEl    = document.getElementById('finalize-chosen');
  const confirmBtn  = document.getElementById('finalize-confirm-btn');
  const picksEl     = document.getElementById('finalize-picks');
  const undoBtn     = document.getElementById('unfinalize-btn');
  const grid        = document.getElementById('grid') || document.getElementById('calendar');
  const isTimesGrid = !!document.getElementById('grid'); // times/day_times vs days calendar
  if (!btn) return;

  const armedLabel = btn.textContent;

  function clearRangeMarks() {
    document.querySelectorAll('.finalize-range').forEach(el => el.classList.remove('finalize-range'));
  }

  function markRange() {
    clearRangeMarks();
    if (!finalizeStart) return;
    if (!isTimesGrid) {
      const el = document.querySelector(`.day[data-key="${finalizeStart}"]`);
      if (el) el.classList.add('finalize-range');
      return;
    }
    const [d, s1] = finalizeStart.split('-').map(Number);
    const s2 = finalizeEnd ? Number(finalizeEnd.split('-')[1]) : s1;
    for (let s = s1; s <= s2; s++) {
      const el = document.querySelector(`.cell[data-key="${d}-${s}"]`);
      if (el) el.classList.add('finalize-range');
    }
  }

  function updateChosen() {
    if (!finalizeStart) {
      chosenEl.textContent = isTimesGrid ? 'Tap a start slot…' : 'Tap a day…';
    } else if (isTimesGrid) {
      const [d, s1] = finalizeStart.split('-').map(Number);
      const s2 = finalizeEnd ? Number(finalizeEnd.split('-')[1]) : s1;
      chosenEl.textContent = `${dayName(d)} ${slotFullLabel(s1)} → ${slotFullLabel(s2 + 1)}`;
    } else {
      chosenEl.textContent = keyLabel(finalizeStart);
    }
    markRange();
  }

  function renderQuickPicks() {
    if (!picksEl) return;
    picksEl.innerHTML = '';
    if (typeof finalizeQuickPicks !== 'function') return;
    finalizeQuickPicks().forEach((p, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'finalize-pick-btn';
      b.textContent = `${i + 1}. ${p.label}`;
      b.addEventListener('click', () => {
        finalizeStart = p.startKey;
        finalizeEnd   = isTimesGrid ? p.endKey : null;
        updateChosen();
      });
      picksEl.appendChild(b);
    });
  }

  function exitPicking() {
    finalizePicking = false;
    finalizeStart = null;
    finalizeEnd = null;
    clearRangeMarks();
    btn.textContent = armedLabel;
    btn.classList.remove('active');
    confirmWrap.classList.add('hidden');
    if (grid) grid.classList.remove('finalize-picking');
  }

  btn.addEventListener('click', () => {
    if (finalizePicking) { exitPicking(); return; }
    finalizePicking = true;
    btn.textContent = 'Cancel';
    btn.classList.add('active');
    renderQuickPicks();
    updateChosen();
    confirmWrap.classList.remove('hidden');
    if (grid) grid.classList.add('finalize-picking');
  });

  // called by the mode script when a cell/day is clicked while picking
  window.finalizeSelect = function (key) {
    if (!isTimesGrid) {
      finalizeStart = key;   // days calendar: single pick
      finalizeEnd = null;
      updateChosen();
      return;
    }
    if (!finalizeStart || finalizeEnd) {
      // fresh selection (or restart after a completed range)
      finalizeStart = key;
      finalizeEnd = null;
    } else {
      const [d1, s1] = finalizeStart.split('-').map(Number);
      const [d2, s2] = key.split('-').map(Number);
      if (d1 === d2 && s2 >= s1) finalizeEnd = key;
      else { finalizeStart = key; finalizeEnd = null; } // other day / backwards → restart
    }
    updateChosen();
  };

  async function postFinalize(body) {
    const res = await fetch(`/event/${EVENT_ID}/finalize`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify(body)
    });
    return res.ok ? res.json() : null;
  }

  confirmBtn.addEventListener('click', async () => {
    if (!finalizeStart) return;
    const body = { slot_key: finalizeStart };
    if (isTimesGrid) {
      const s1 = Number(finalizeStart.split('-')[1]);
      const s2 = finalizeEnd ? Number(finalizeEnd.split('-')[1]) : s1;
      body.duration_minutes = (s2 - s1 + 1) * SLOT_MINUTES;
    }
    const data = await postFinalize(body);
    if (data && data.ok) {
      updateFinalBanner(data.final);
      exitPicking();
    }
  });

  if (undoBtn) {
    undoBtn.addEventListener('click', async () => {
      const data = await postFinalize({ slot_key: '' });
      if (data && data.ok) updateFinalBanner(null);
    });
  }

  // days-mode owners: toggle the zoom (time-finder) launcher form
  const zoomBtn = document.getElementById('zoom-btn');
  if (zoomBtn) {
    zoomBtn.addEventListener('click', () =>
      document.getElementById('zoom-form').classList.toggle('hidden'));
  }
})();
