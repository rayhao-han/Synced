/* Owner-only finalize flow — loaded only when is_owner && event_id.
   "Pick final time" arms picking mode; the mode scripts route the next
   cell/day click to finalizeSelect() instead of painting. */

let finalizePicking = false;
let finalizeKey = null;

(function () {
  const btn         = document.getElementById('finalize-btn');
  const confirmWrap = document.getElementById('finalize-confirm');
  const chosenEl    = document.getElementById('finalize-chosen');
  const confirmBtn  = document.getElementById('finalize-confirm-btn');
  const durationSel = document.getElementById('finalize-duration');
  const undoBtn     = document.getElementById('unfinalize-btn');
  const grid        = document.getElementById('grid') || document.getElementById('calendar');
  if (!btn) return;

  const armedLabel = btn.textContent;

  function exitPicking() {
    finalizePicking = false;
    finalizeKey = null;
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
    chosenEl.textContent = 'Tap a slot on the grid…';
    confirmWrap.classList.remove('hidden');
    if (grid) grid.classList.add('finalize-picking');
  });

  // called by the mode script when a cell/day is clicked while picking
  window.finalizeSelect = function (key) {
    finalizeKey = key;
    chosenEl.textContent = keyLabel(key);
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
    if (!finalizeKey) return;
    const body = { slot_key: finalizeKey };
    if (durationSel) body.duration_minutes = parseInt(durationSel.value, 10);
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
