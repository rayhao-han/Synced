/* Theme shop — list, unlock (chips), equip. Palettes are CSS-only
   ([data-theme] token blocks); this just flips the attribute + persists. */

(function () {
  const list = document.getElementById('theme-list');
  if (!list) return;

  function applyTheme(name) {
    if (name === 'classic') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', name);
    try { localStorage.setItem('synced-theme', name); } catch (e) {}
  }

  function syncChipDisplays(chips) {
    // keep blackjack.js's client-side balance honest after an unlock deduct
    if (typeof bj_chips !== 'undefined') bj_chips = chips;
    const el = document.getElementById('bj-chips');
    if (el) el.textContent = chips.toLocaleString();
  }

  async function post(url, body) {
    const res = await fetch(url, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify(body)
    });
    if (!res.ok) return null;
    try {
      return await res.json();
    } catch (e) {
      return null; // e.g. guest redirected to the upgrade page (HTML)
    }
  }

  async function load() {
    try {
      const res = await fetch('/themes');
      if (!res.ok) return;
      render(await res.json());
    } catch (e) { /* transient */ }
  }

  function render(data) {
    list.innerHTML = '';
    for (const t of data.items) {
      const row = document.createElement('div');
      row.className = 'theme-row';

      const swatch = document.createElement('span');
      swatch.className = 'theme-swatch';
      for (const c of t.swatch) {
        const dot = document.createElement('span');
        dot.className = 'theme-dot';
        dot.style.background = c;
        swatch.appendChild(dot);
      }

      const label = document.createElement('span');
      label.className = 'theme-label';
      label.textContent = t.label;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'theme-btn';
      if (t.equipped) {
        btn.textContent = 'Equipped ✓';
        btn.disabled = true;
        btn.classList.add('equipped');
      } else if (t.unlocked) {
        btn.textContent = 'Equip';
        btn.addEventListener('click', async () => {
          const d = await post('/themes/equip', { theme: t.name });
          if (d && d.ok) { applyTheme(t.name); load(); }
        });
      } else {
        btn.textContent = `Unlock · ${t.price.toLocaleString()} 🪙`;
        if (data.chips < t.price) btn.disabled = true;
        btn.addEventListener('click', async () => {
          const d = await post('/themes/unlock', { theme: t.name });
          if (d && d.ok) { syncChipDisplays(d.chips); load(); }
        });
      }

      row.append(swatch, label, btn);
      list.appendChild(row);
    }
  }

  load();
})();
