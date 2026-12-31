// 3D tilt that follows the mouse
if (matchMedia('(hover: hover) and (prefers-reduced-motion: no-preference)').matches) {
  document.querySelectorAll('.tilt').forEach(el => {
    const max = el.classList.contains('form-card') ? 3 : 9;
    el.addEventListener('pointermove', e => {
      const r = el.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
      el.style.transform = `perspective(900px) rotateX(${-y * max}deg) rotateY(${x * max}deg)`;
    });
    el.addEventListener('pointerleave', () => el.style.transform = '');
  });
}

// Scroll drives the Ayurvedic process
(() => {
  const box = document.querySelector('.ayur');
  if (!box) return;
  const hero = box.closest('.ayur-hero'), scenes = box.querySelectorAll('.scene'), steps = box.querySelectorAll('li');
  const update = () => {
    const vh = innerHeight, pinned = hero.offsetHeight > vh * 2.5;
    const r = (pinned ? hero : box).getBoundingClientRect();
    let p = pinned ? -r.top / (r.height - vh) : (vh * .7 - r.top) / (vh * .7);
    p = Math.max(0, Math.min(.999, p));
    const i = Math.floor(p * 4), local = p * 4 - i;
    scenes.forEach((s, n) => s.classList.toggle('on', n === i));
    steps.forEach((s, n) => s.classList.toggle('on', n === i));
    box.style.setProperty('--local', i ? 1 : Math.min(1, local * 1.3));
    box.style.setProperty('--turn', `${(local - .5) * 30}deg`);
  };
  addEventListener('scroll', update, { passive: true });
  addEventListener('resize', update);
  update();
})();

// Booking times come from the doctor's availability
(() => {
  const doctor = document.querySelector('[name=doctor_id]'), day = document.querySelector('[name=appointment_date]'), slot = document.querySelector('select[name=time_slot]');
  if (!doctor || !day || !slot) return;
  const note = document.createElement('p');
  note.className = 'unavailable'; note.setAttribute('role', 'status'); note.hidden = true;
  slot.after(note);
  const load = async () => {
    slot.length = 0; note.hidden = true;
    if (!doctor.value) return slot.add(new Option('Choose a doctor and date', ''));
    const { times, message } = await (await fetch(`/slots?doctor=${doctor.value}&date=${day.value}`)).json();
    slot.add(new Option(times.length ? 'Choose a time' : message ? 'Not available' : 'Choose a date', ''));
    times.forEach(t => slot.add(new Option(t, t)));
    note.textContent = message; note.hidden = !message;
  };
  fetch('/unavailable-doctors').then(r => r.json()).then(list => list.forEach(d => doctor.add(new Option(`${d.name} (not available)`, d.id))));
  doctor.addEventListener('change', load);
  day.addEventListener('change', load);
  load();
})();
