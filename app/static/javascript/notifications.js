/* Notification bell — badge + dropdown. Messages contain user-typed names,
   so everything renders via textContent (never innerHTML). */

(function () {
  const wrap = document.getElementById('notif-wrap');
  if (!wrap) return;
  const bell     = document.getElementById('notif-bell');
  const badge    = document.getElementById('notif-badge');
  const dropdown = document.getElementById('notif-dropdown');
  const list     = document.getElementById('notif-list');
  const csrf     = wrap.dataset.csrf;
  let unread = 0;

  function timeAgo(iso) {
    const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 60)    return 'just now';
    if (s < 3600)  return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    return `${Math.floor(s / 86400)}d ago`;
  }

  function render(items) {
    list.innerHTML = '';
    if (!items.length) {
      const li = document.createElement('li');
      li.className = 'notif-empty';
      li.textContent = 'nothing yet';
      list.appendChild(li);
      return;
    }
    for (const n of items) {
      const li = document.createElement('li');
      li.className = 'notif-item' + (n.read ? '' : ' unread');
      const msg = document.createElement(n.url ? 'a' : 'span');
      if (n.url) msg.href = n.url;
      msg.className = 'notif-msg';
      msg.textContent = n.message;
      const t = document.createElement('span');
      t.className = 'notif-time';
      t.textContent = n.created_at ? timeAgo(n.created_at) : '';
      li.appendChild(msg);
      li.appendChild(t);
      list.appendChild(li);
    }
  }

  async function load() {
    try {
      const res = await fetch('/notifications');
      if (!res.ok) return;
      const data = await res.json();
      unread = data.unread || 0;
      badge.textContent = unread > 9 ? '9+' : String(unread);
      badge.classList.toggle('hidden', unread === 0);
      render(data.items || []);
    } catch (e) { /* transient — bell just stays quiet */ }
  }

  bell.addEventListener('click', e => {
    e.stopPropagation();
    const nowOpen = !dropdown.classList.toggle('hidden');
    if (nowOpen && unread > 0) {
      // opening the dropdown counts as reading
      fetch('/notifications/read', { method: 'POST', headers: { 'X-CSRFToken': csrf } });
      unread = 0;
      badge.classList.add('hidden');
      list.querySelectorAll('.unread').forEach(el => el.classList.remove('unread'));
    }
  });

  document.addEventListener('click', () => dropdown.classList.add('hidden'));
  dropdown.addEventListener('click', e => e.stopPropagation());

  load();
})();
