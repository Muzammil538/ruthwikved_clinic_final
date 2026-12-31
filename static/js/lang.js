(() => {
  const NAMES = {en:'English', te:'తెలుగు', hi:'हिन्दी', mr:'मराठी', ta:'தமிழ்', kn:'ಕನ್ನಡ', ml:'മലയാളം', bn:'বাংলা', gu:'ગુજરાતી', pa:'ਪੰਜਾਬੀ', or:'ଓଡ଼ିଆ', as:'অসমীয়া', ur:'اردو'};
  const STATE = {'Telangana':'te','Andhra Pradesh':'te','Maharashtra':'mr','Tamil Nadu':'ta','Puducherry':'ta','Karnataka':'kn','Kerala':'ml','West Bengal':'bn','Gujarat':'gu','Punjab':'pa','Odisha':'or','Assam':'as','Delhi':'hi','National Capital Territory of Delhi':'hi','Uttar Pradesh':'hi','Madhya Pradesh':'hi','Bihar':'hi','Rajasthan':'hi','Haryana':'hi','Jharkhand':'hi','Chhattisgarh':'hi','Uttarakhand':'hi','Himachal Pradesh':'hi'};
  const get = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const put = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const current = (document.cookie.match(/googtrans=\/en\/(\w+)/) || [])[1] || 'en';

  function choose(code) {
    put('lang', code);
    const value = code === 'en' ? ';expires=Thu, 01 Jan 1970 00:00:00 GMT' : '';
    const cookie = `googtrans=${code === 'en' ? '' : '/en/' + code};path=/${value}`;
    document.cookie = cookie;
    document.cookie = `${cookie};domain=.${location.hostname}`;
    if (code !== current) location.reload();
  }

  const select = document.getElementById('lang');
  if (select) {
    Object.entries(NAMES).forEach(([c, n]) => select.add(new Option(n, c, false, c === current)));
    select.onchange = () => choose(select.value);
  }
  document.querySelectorAll('.brand, .doctor-name').forEach(el => el.classList.add('notranslate'));

  if (current !== 'en') {
    const holder = document.body.appendChild(document.createElement('div'));
    holder.id = 'gt'; holder.hidden = true;
    window.gtReady = () => new google.translate.TranslateElement({pageLanguage: 'en', autoDisplay: false}, 'gt');
    document.head.appendChild(document.createElement('script')).src = 'https://translate.google.com/translate_a/element.js?cb=gtReady';
    document.head.insertAdjacentHTML('beforeend', '<style>.skiptranslate iframe{display:none!important}body{top:0!important}</style>');
  }

  // first visit: suggest English + the state language; English stays unless they choose
  if (get('lang')) return;
  fetch('https://ipapi.co/json/').then(r => r.json()).catch(() => ({})).then(geo => {
    const local = geo.country_code === 'IN' && STATE[geo.region];
    if (!local) return;
    const box = document.createElement('div');
    box.className = 'notranslate';
    box.setAttribute('role', 'dialog');
    box.style.cssText = 'position:fixed;left:16px;right:16px;bottom:16px;max-width:380px;margin:auto;padding:16px;background:#fff;color:#292a35;border:1px solid #a64f5c;border-radius:12px;z-index:999;text-align:center';
    box.innerHTML = `<p style="margin:0 0 10px">You seem to be in ${geo.region}. Choose a language:</p>`;
    ['en', local].forEach(c => {
      const b = document.createElement('button');
      b.textContent = NAMES[c];
      b.style.cssText = 'margin:0 6px;padding:8px 18px;border:0;border-radius:6px;background:#a64f5c;color:#fff;cursor:pointer';
      b.onclick = () => { box.remove(); choose(c); };
      box.appendChild(b);
    });
    document.body.appendChild(box);
  });
})();
