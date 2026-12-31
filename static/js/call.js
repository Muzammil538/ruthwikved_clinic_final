const $ = id => document.getElementById(id);
const { url, role } = document.body.dataset;
const say = t => $('state').textContent = t;
const send = data => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
let stream, pc, sid, last, queue = [];

function connect(id) {
  pc?.close();
  sid = id;
  pc = new RTCPeerConnection({ iceServers: [{ urls: 'stun:stun.l.google.com:19302' }] });
  stream.getTracks().forEach(t => pc.addTrack(t, stream));
  pc.ontrack = e => {
    $('remote').srcObject = e.streams[0];
    $('remote').play().catch(err => { if (err.name === 'NotAllowedError') $('hear').hidden = false; });
  };
  pc.onicecandidate = e => e.candidate && send({ type: 'ice', sid: id, c: e.candidate });
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === 'connected') send({ type: 'mic', on: micOn() });
    if (pc.connectionState === 'connected' && role === 'patient') send({ type: 'consent', ok: agreed });
    say({ connected: 'Connected', failed: 'Could not connect. Try another network.', disconnected: 'Reconnecting…' }[pc.connectionState] || 'Connecting…');
  };
}
async function offer() {
  connect(String(Date.now()));
  await pc.setLocalDescription(await pc.createOffer());
  send({ type: 'offer', sid, d: pc.localDescription });
}
const drain = async () => { for (const m of queue.filter(m => m.sid === sid)) await pc.addIceCandidate(m.c); queue = queue.filter(m => m.sid !== sid); };

async function handle(m) {
  if (m.type === 'join') role === 'doctor' ? await offer() : send({ type: 'ready' });
  else if (m.type === 'ready' && role === 'doctor') await offer();
  else if (m.type === 'offer') {
    connect(m.sid);
    await pc.setRemoteDescription(m.d);
    await pc.setLocalDescription(await pc.createAnswer());
    send({ type: 'answer', sid, d: pc.localDescription });
    await drain();
  } else if (m.type === 'answer' && m.sid === sid) { await pc.setRemoteDescription(m.d); await drain(); }
  else if (m.type === 'ice') { queue.push(m); if (pc?.remoteDescription) await drain(); }
  else if (m.type === 'consent') m.ok ? record() : say('Patient declined recording.');
  else if (m.type === 'mic') $('peer').textContent = m.on ? '' : 'Other person is muted';
  else if (m.type === 'bye') { pc?.close(); $('remote').srcObject = null; say('The other person left.'); }
}
async function poll() {
  try {
    const r = await fetch(url + (last === undefined ? '' : '?after=' + last));
    if (!r.ok) return say('This call is closed.');
    const j = await r.json();
    const first = last === undefined;
    last = j.last;
    if (first) { await send({ type: 'join' }); say('Waiting for the other person…'); }
    for (const m of j.items) await handle(m);
  } catch (e) { console.error(e); say('Connection problem, retrying…'); }
  setTimeout(poll, 1000);
}
(async () => {
  try { stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true }); }
  catch { return say('Allow camera and microphone. The site must use https or localhost.'); }
  $('local').srcObject = stream;
  if (role === 'patient') agreed = confirm('The clinic records this video call, with sound, for your medical record. You and your doctor can watch it. Do you agree?');
  poll();
})();

function toggle(btn, kind, on, off) {
  $(btn).onclick = () => { const t = stream?.getTracks().find(t => t.kind === kind); if (!t) return; t.enabled = !t.enabled; $(btn).textContent = t.enabled ? on : off; };
}
const micOn = () => stream.getAudioTracks()[0]?.enabled ?? false;
$('mic').onclick = () => {
  const t = stream?.getAudioTracks()[0];
  if (!t) return;
  t.enabled = !t.enabled;
  $('mic').textContent = t.enabled ? 'Mute' : 'Unmute';
  $('mic').classList.toggle('off', !t.enabled);
  send({ type: 'mic', on: t.enabled });
};
$('hear').onclick = () => { $('remote').play(); $('hear').hidden = true; };
toggle('cam', 'video', 'Camera off', 'Camera on');
$('screen').onclick = async () => {
  const sender = pc?.getSenders().find(s => s.track?.kind === 'video');
  if (!sender) return say('Share your screen after the other person joins.');
  try {
    const [track] = (await navigator.mediaDevices.getDisplayMedia({ video: true })).getTracks();
    await sender.replaceTrack(track);
    track.onended = () => sender.replaceTrack(stream.getVideoTracks()[0]);
  } catch { say('Screen sharing was not started.'); }
};
addEventListener('pagehide', () => navigator.sendBeacon(url, new Blob([JSON.stringify({ type: 'bye' })], { type: 'application/json' })));

// Recording: the doctor's browser mixes both videos and voices and uploads every 5 seconds.
var agreed = false, rec, audio;
function record() {
  if (rec) return mix($('remote').srcObject);
  audio ||= new AudioContext();
  audio.resume();
  if (audio.state !== 'running') {
    const b = document.createElement('button');
    b.textContent = 'Start recording';
    b.onclick = () => { b.remove(); audio.resume().then(record); };
    return document.querySelector('footer').prepend(b);
  }
  const canvas = Object.assign(document.createElement('canvas'), { width: 960, height: 360 });
  const g = canvas.getContext('2d');
  setInterval(() => { g.fillRect(0, 0, 960, 360); [$('remote'), $('local')].forEach((v, i) => v.videoWidth && g.drawImage(v, i * 480, 0, 480, 360)); }, 66);
  const out = audio.createMediaStreamDestination();
  audio.out = out;
  audio.createMediaStreamSource(stream).connect(out);
  mix($('remote').srcObject);
  const type = MediaRecorder.isTypeSupported('video/webm') ? 'video/webm' : 'video/mp4';
  const save = url.replace('/signal', '/record') + '?rid=' + Date.now();
  let queued = Promise.resolve();
  rec = new MediaRecorder(new MediaStream([...canvas.captureStream(15).getTracks(), ...out.stream.getTracks()]), { mimeType: type, videoBitsPerSecond: 800000 });
  rec.ondataavailable = e => { queued = queued.then(() => fetch(save, { method: 'POST', headers: { 'Content-Type': type }, body: e.data })).then(r => { if (!r.ok) say('Recording could not be saved.'); }).catch(() => say('Recording could not be saved.')); };
  rec.start(5000);
  say('Recording');
  $('end').addEventListener('click', e => { e.preventDefault(); rec.onstop = () => setTimeout(() => queued.finally(() => location.href = $('end').href), 0); rec.stop(); });
}
const mixed = new Set();
function mix(s) { if (s && !mixed.has(s.id)) { mixed.add(s.id); audio.createMediaStreamSource(s).connect(audio.out); } }
