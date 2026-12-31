/* Ruthwikved portal: mobile menu, row menus, live messages, profile photo preview */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  /* ---- mobile drawer ---- */
  const side = $('#p-side'), scrim = $('.p-scrim'), opener = $('[data-drawer-open]');
  const drawer = open => {
    if (!side) return;
    side.classList.toggle('open', open);
    scrim && scrim.classList.toggle('open', open);
    opener && opener.setAttribute('aria-expanded', String(open));
    if (open) { const first = $('.p-nav a', side); first && first.focus({ preventScroll: true }); } else if (opener && matchMedia('(max-width:900px)').matches) opener.focus({ preventScroll: true });
  };
  opener && opener.addEventListener('click', () => drawer(true));
  $$('[data-drawer-close]').forEach(el => el.addEventListener('click', () => drawer(false)));

  /* ---- row action menus (fixed position so the table never clips them) ---- */
  let openMenu = null, openedAt = 0;
  const closeMenu = (refocus) => {
    if (!openMenu) return;
    openMenu.menu.hidden = true;
    openMenu.btn.setAttribute('aria-expanded', 'false');
    refocus && openMenu.btn.focus();
    openMenu = null;
  };
  $$('[data-menu]').forEach(btn => {
    const menu = document.getElementById(btn.dataset.menu);
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const wasOpen = openMenu && openMenu.btn === btn;
      closeMenu();
      if (wasOpen) return;
      menu.hidden = false;
      const r = btn.getBoundingClientRect(), h = menu.offsetHeight, w = menu.offsetWidth;
      menu.style.top = (r.bottom + h + 12 > innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6) + 'px';
      menu.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.right - w)) + 'px';
      btn.setAttribute('aria-expanded', 'true');
      openMenu = { btn, menu };
      openedAt = Date.now();
      const first = $('a,button', menu); first && first.focus({ preventScroll: true });
    });
  });
  document.addEventListener('click', e => { if (openMenu && !openMenu.menu.contains(e.target)) closeMenu(); });
  addEventListener('scroll', () => { if (Date.now() - openedAt > 250) closeMenu(); }, true);
  addEventListener('resize', () => closeMenu());
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (openMenu) closeMenu(true); else if (side && side.classList.contains('open')) drawer(false);
  });

  /* ---- live messages ---- */
  const thread = $('#thread');
  if (thread) {
    const other = thread.dataset.other;
    let last = +thread.dataset.last || 0;
    const seen = new Set($$('[data-id]', thread).map(n => +n.dataset.id));
    const form = $('#compose'), input = form && form.elements.body;
    const toEnd = () => { thread.scrollTop = thread.scrollHeight; };
    const badge = n => $$('[data-unread]').forEach(b => { b.textContent = n; b.hidden = !n; });
    const add = m => {
      if (seen.has(m.id)) return;
      seen.add(m.id); last = Math.max(last, m.id);
      const empty = $('.p-day-empty', thread); empty && empty.remove();
      const el = document.createElement('div');
      el.className = 'p-bubble' + (m.mine ? ' mine' : ''); el.dataset.id = m.id;
      el.append(document.createTextNode(m.body));          // text only, never HTML
      const t = document.createElement('small'); t.textContent = m.time; el.append(t);
      thread.append(el); toEnd();
    };
    toEnd();
    const poll = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch(`/messages/poll?with=${other}&after=${last}`, { headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' });
        if (!r.ok) return;
        const d = await r.json();
        d.messages.forEach(add); badge(d.unread);
      } catch (_) { /* offline: try again on the next tick */ }
    };
    setInterval(poll, 4000);
    document.addEventListener('visibilitychange', poll);
    if (form) {
      const note = $('#send-note');
      form.addEventListener('submit', async e => {
        e.preventDefault();
        const body = input.value.trim(); if (!body) return;
        const btn = $('button', form); btn.disabled = true; note.textContent = '';
        try {
          const r = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' });
          if (!r.ok) throw 0;
          add((await r.json()).message); input.value = '';
        } catch (_) { note.textContent = 'Message not sent. Check your connection and try again.'; }
        btn.disabled = false; input.focus();
      });
    }
  }

  /* ---- profile photo preview ---- */
  const file = $('#photo-input');
  if (file) {
    file.addEventListener('change', () => {
      const f = file.files[0], box = $('#photo-preview'), err = $('#photo-client-error');
      err.textContent = '';
      if (!f) return;
      if (f.size > 6 * 1024 * 1024) { err.textContent = 'Photo must be smaller than 6 MB.'; file.value = ''; return; }
      const img = new Image(); img.alt = 'New profile photo preview'; img.src = URL.createObjectURL(f);
      box.replaceChildren(img);
      $('#photo-name').textContent = f.name;
    });
  }
})();

// Light / dark switch, remembered on this device.
(() => {
  const root = document.documentElement;
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'theme-btn';
  const label = () => { b.textContent = root.dataset.theme === 'dark' ? 'Light' : 'Dark'; b.setAttribute('aria-label', 'Switch to ' + b.textContent.toLowerCase() + ' mode'); };
  b.onclick = () => { root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark'; try { localStorage.setItem('theme', root.dataset.theme); } catch {} label(); };
  label();
  document.body.append(b);
})();

// Search the message list by name, "doctor" or "patient".
document.getElementById('chat-search')?.addEventListener('input', e => {
  const q = e.target.value.trim().toLowerCase();
  document.querySelectorAll('.p-chat-item').forEach(a => {
    const name = a.querySelector('strong').textContent;
    const kind = a.dataset.kind || '';
    a.style.display = (name + ' ' + kind).toLowerCase().includes(q) ? '' : 'none';
  });
});
