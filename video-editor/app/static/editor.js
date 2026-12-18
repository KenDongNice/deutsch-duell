/* Xưởng Editor: xem trước + timeline + bảng chỉnh. Dữ liệu chung với bộ xuất là E (bản dựng). */
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const r2 = v => Math.round(v * 100) / 100;
const db2g = db => Math.pow(10, db / 20);
const nid = () => Math.random().toString(16).slice(2, 10);
const fmt = t => { t = Math.max(0, t); const m = Math.floor(t / 60), s = t - m * 60; return String(m).padStart(2,'0') + ':' + s.toFixed(2).padStart(5,'0'); };
function toast(t){ const el=$('#toast'); el.textContent=t; el.classList.add('show'); clearTimeout(el._t); el._t=setTimeout(()=>el.classList.remove('show'),2600); }

const PID = new URLSearchParams(location.search).get('id');
const RATIO = {'9:16':[1080,1920],'1:1':[1080,1080],'16:9':[1920,1080],'4:5':[1080,1350]};
const OUTRO_LEN = 1.6;
const TL = {video:64, ov:30, title:30, label:30, sub:30};
let P, E, META, AN = {};
let LAY = [], SUBS = [];
let T = 0, playing = false, curK = -1, wall = 0;
let sel = null;           // {type:'scene'|'title'|'label'|'ov'|'line', id}
let tab = 'media';
let pps = 40;
let undoStack = [], redoStack = [], lastCommit = {k:null, t:0};
let saveTimer = null, dirty = false;

// ---------------------------------------------------------------- thời gian (giống app/timeline.py)
function sp(sc){ return Math.max(0.1, (sc.speed || 1) * (E.speed || 1)); }
function computeLayout(){ let t = 0; LAY = E.scenes.map(sc => { const d = (sc.out - sc.in) / sp(sc); const o = {t0:t, t1:t+d, sc}; t += d; return o; }); }
function mainDur(){ return LAY.length ? LAY[LAY.length-1].t1 : 0; }
function totalDur(){ return mainDur() + (E.outro?.enabled ? OUTRO_LEN : 0); }
function mapRange(src, a, b){
  const res = [];
  for(const L of LAY){ if(L.sc.src !== src) continue;
    const lo = Math.max(a, L.sc.in), hi = Math.min(b, L.sc.out);
    if(hi - lo > 0.02){ const s = sp(L.sc); res.push([L.t0 + (lo - L.sc.in)/s, L.t0 + (hi - L.sc.in)/s]); } }
  return res;
}
function mapTime(src, t){ for(const L of LAY) if(L.sc.src===src && t>=L.sc.in-0.01 && t<=L.sc.out+0.01) return L.t0 + (t-L.sc.in)/sp(L.sc); return null; }
function computeSubs(){
  const ev = [];
  for(const ln of (E.subtitles.lines || [])){
    if(!ln.text || !ln.text.trim()) continue;
    const parts = mapRange(ln.src, ln.start, ln.end).sort((a,b)=>a[0]-b[0]);
    if(!parts.length) continue;
    const g = [[parts[0][0], parts[0][1]]];
    for(const [s,e] of parts.slice(1)){ if(s - g[g.length-1][1] < 0.08) g[g.length-1][1] = e; else g.push([s,e]); }
    const best = g.reduce((a,b)=> (b[1]-b[0] > a[1]-a[0] ? b : a));
    if(best[1]-best[0] >= 0.15) ev.push({s:best[0], e:best[1], text:ln.text.trim(), id:ln.id});
  }
  ev.sort((a,b)=>a.s-b.s);
  for(let i=0;i<ev.length-1;i++) if(ev[i].e > ev[i+1].s) ev[i].e = ev[i+1].s;
  SUBS = ev.filter(e => e.e - e.s > 0.05);
}
function srcOf(id){ return P.sources.find(s => s.id === id); }
function srcUrl(id){ const s = srcOf(id); return `/media/${PID}/src/${encodeURIComponent(s.file || s.path.split(/[\\/]/).pop())}`; }

// ---------------------------------------------------------------- lưu, hoàn tác
function commit(key){
  const now = Date.now();
  if(key && lastCommit.k === key && now - lastCommit.t < 1500){ lastCommit.t = now; return; }
  lastCommit = {k:key, t:now};
  undoStack.push(JSON.stringify(E)); if(undoStack.length > 120) undoStack.shift();
  redoStack = [];
}
function undo(){ if(!undoStack.length) return; redoStack.push(JSON.stringify(E)); E = JSON.parse(undoStack.pop()); lastCommit={k:null,t:0}; changed(); }
function redo(){ if(!redoStack.length) return; undoStack.push(JSON.stringify(E)); E = JSON.parse(redoStack.pop()); changed(); }
function changed(opts = {}){
  computeLayout(); computeSubs();
  if(T > totalDur()) T = totalDur();
  buildLayer(); renderTL();
  if(!opts.keepPane) renderPane();
  renderInsp();
  seek(T, true);
  scheduleSave();
}
function scheduleSave(){ dirty = true; $('#saved').textContent = 'Chưa lưu'; clearTimeout(saveTimer); saveTimer = setTimeout(saveNow, 1200); }
async function saveNow(){
  clearTimeout(saveTimer);
  const r = await fetch(`/api/projects/${PID}/edit`, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(E)});
  if(r.ok){ dirty = false; $('#saved').textContent = '✓ Đã lưu'; } else $('#saved').textContent = 'Lỗi lưu!';
}
window.addEventListener('beforeunload', e => { if(dirty){ saveNow(); e.preventDefault(); e.returnValue=''; } });

// ---------------------------------------------------------------- trình phát
const vid = $('#vid'), mus = $('#mus');
let curSrc = null, actx = null, vgain = null;
function setSrc(id, st){
  const u = srcUrl(id);
  if(curSrc !== u){
    curSrc = u; vid.src = u;
    vid.addEventListener('loadedmetadata', () => { vid.currentTime = st; if(playing && curK >= 0) vid.play().catch(()=>{}); }, {once:true});
  } else if(Math.abs(vid.currentTime - st) > 0.04) vid.currentTime = st;
}
function sceneAt(t){ for(let i=0;i<LAY.length;i++) if(t < LAY[i].t1 - 1e-6) return i; return -1; }
function applyScene(L){ vid.playbackRate = clamp(sp(L.sc), 0.0625, 16); vid.muted = !!L.sc.muted; applyVideoLook(L.sc); }
function seek(t, soft){
  T = clamp(t, 0, totalDur());
  const k = sceneAt(T); curK = k;
  if(k >= 0){ const L = LAY[k]; setSrc(L.sc.src, L.sc.in + (T - L.t0) * sp(L.sc)); applyScene(L); if(playing) vid.play().catch(()=>{}); }
  else { vid.pause(); wall = performance.now(); }
  syncMusic(); drawOverlay(); updatePH();
}
function play(){
  if(T >= totalDur() - 0.05) seek(0);
  playing = true; $('#playBtn').textContent = '❚❚';
  ensureAudio();
  if(curK >= 0) vid.play().catch(()=>{}); else wall = performance.now();
  syncMusic(true);
}
function pause(){ playing = false; $('#playBtn').textContent = '▶'; vid.pause(); mus.pause(); }
function togglePlay(){ playing ? pause() : play(); }
function ensureAudio(){
  if(actx) { actx.resume(); return; }
  try { actx = new AudioContext(); const s = actx.createMediaElementSource(vid); vgain = actx.createGain(); s.connect(vgain).connect(actx.destination); } catch(e) {}
  applyAudio();
}
function applyAudio(){ if(vgain) vgain.gain.value = db2g(E.voice.db || 0); }
function musicUrl(){
  const m = E.music; if(!m.enabled) return null;
  const it = m.file ? META.music.find(x => x.file === m.file) : META.music.find(x => x.id === m.mood);
  return it && it.file ? '/music/' + encodeURIComponent(it.file) : null;
}
function syncMusic(force){
  const u = musicUrl();
  if(!u){ mus.pause(); return; }
  if(!mus.src.endsWith(u)) mus.src = u;
  mus.volume = clamp(db2g(E.music.db ?? -20) * 1.6, 0, 1);
  const set = () => { if(mus.duration) mus.currentTime = T % mus.duration; };
  if(mus.readyState >= 1) set(); else mus.addEventListener('loadedmetadata', set, {once:true});
  if(playing) mus.play().catch(()=>{}); else mus.pause();
}
function tick(){
  if(playing){
    if(curK >= 0 && curK < LAY.length){
      const L = LAY[curK];
      if(!vid.seeking && vid.readyState >= 2 && curSrc === srcUrl(L.sc.src)){
        const vt = vid.currentTime;
        T = L.t0 + (vt - L.sc.in) / sp(L.sc);
        if(vt >= L.sc.out - 0.03 || T >= L.t1){
          if(curK + 1 < LAY.length){ curK++; const N = LAY[curK]; T = N.t0; setSrc(N.sc.src, N.sc.in); applyScene(N); if(vid.paused) vid.play().catch(()=>{}); }
          else { curK = -1; T = L.t1; vid.pause(); wall = performance.now(); }
        }
      }
    } else {
      const now = performance.now(); T += (now - wall) / 1000; wall = now;
      if(T >= totalDur()){ T = totalDur(); pause(); }
    }
    drawOverlay(); updatePH(); followPH();
  }
  drawBG();
  requestAnimationFrame(tick);
}
const bgc = $('#bgc'), bgx = bgc.getContext('2d');
function drawBG(){ if(vid.readyState >= 2 && curK >= 0){ try { bgx.drawImage(vid, 0, 0, bgc.width, bgc.height); } catch(e){} } }
function filterCss(){
  const f = META.filters[E.filter]?.css || '';
  const b = E.beauty || {};
  let x = f;
  if(b.bright) x += ` brightness(${1 + b.bright*0.1})`;
  if(b.sharp) x += ` contrast(${1 + b.sharp*0.08})`;
  if(b.smooth) x += ` blur(${b.smooth*0.6}px)`;
  return x.trim() || 'none';
}
function applyVideoLook(sc){
  const f = filterCss(); vid.style.filter = f; bgc.style.filter = `blur(16px) brightness(.85) ${f==='none'?'':f}`;
  let tf = '';
  if(sc?.effect === 'zoom_punch') tf = 'scale(1.14)';
  else if(sc?.effect === 'zoom_slow') tf = 'scale(1.06)';
  else if(sc?.effect === 'shake') tf = 'scale(1.06) translate(0.4%,-0.3%)';
  vid.style.transform = tf;
}

// ---------------------------------------------------------------- lớp chữ trên màn xem trước
let SK = 1, SW = 0, SH = 0;
function resizeStage(){
  const wrap = $('#stagewrap'); const [W,H] = RATIO[E.ratio] || RATIO['9:16'];
  const aw = wrap.clientWidth - 24, ah = wrap.clientHeight - 24;
  SW = Math.min(aw, ah * W / H); SH = SW * H / W;
  const st = $('#stage'); st.style.width = SW + 'px'; st.style.height = SH + 'px';
  SK = SW / 1080;
  $('#ratioInfo').textContent = `${E.ratio} · ${W}x${H}`;
  buildLayer();
}
window.addEventListener('resize', resizeStage);
function fontOf(fid, wk){
  const f = META.fonts.find(x => x.id === fid) || META.fonts[0];
  const w = typeof wk === 'number' ? wk : (META.weights[wk] || 700);
  const av = Object.keys(f.files).map(Number);
  const ww = av.reduce((a,b)=> Math.abs(b-w) < Math.abs(a-w) ? b : a, av[0]);
  return `font-family:'${f.family}';font-weight:${ww};`;
}
function kOf(fid){ return (META.fonts.find(x => x.id === fid) || META.fonts[0]).k || 0.66; }
function subPreset(){ return META.sub_presets[E.subtitles.preset] || META.sub_presets.trang_vien_den; }
let LY = {};
function buildLayer(){
  const lay = $('#layer'); lay.innerHTML = ''; LY = {title:null, labels:[], ovs:[], sub:null, outro:null};
  if(!E) return;
  const [W,H] = RATIO[E.ratio] || RATIO['9:16'];
  // tiêu đề
  const t = E.title;
  if(t.enabled && t.lines?.length){
    const d = document.createElement('div'); d.className = 'tx';
    d.innerHTML = t.lines.filter(l=>l.text?.trim()).map(l => `<div style="${fontOf(l.font||t.font, l.weight||'sieu_dam')}line-height:${1/kOf(l.font||t.font)};font-size:${(l.size||80)*SK}px;color:${l.color||'#fff'};-webkit-text-stroke:${18*SK}px #2B1B26">${esc(l.text)}</div>`).join('');
    d.style.left = '50%'; d.style.top = (t.y ?? 260) * SH / 1920 + 'px'; d.style.transform = 'translateX(-50%)'; d.style.width = 'max-content'; d.style.maxWidth = '96%';
    drag(d, 'title'); lay.appendChild(d); LY.title = d;
  }
  // nhãn
  if(E.labels.enabled) for(const it of E.labels.items){
    const d = document.createElement('div'); d.className = 'tx';
    const base = fontOf(E.labels.font, E.labels.weight || 'rat_dam') + `font-size:${(E.labels.size||42)*SK}px;line-height:${1/kOf(E.labels.font)};width:max-content;`;
    d.style.cssText = base + (E.labels.minimal ? `color:#fff;-webkit-text-stroke:${5*SK}px #000;` : `color:#2B1B26;background:${it.color};padding:${10*SK}px ${14*SK}px;`);
    d.textContent = it.text; d.style.left = it.x*100 + '%'; d.style.top = it.y*100 + '%'; d.style.transform = 'translate(-50%,-50%)';
    d.dataset.id = it.id; drag(d, 'label', it); lay.appendChild(d); LY.labels.push([it, d]);
  }
  // sticker, ảnh, video
  for(const ov of E.overlays){
    const d = document.createElement('div'); d.className = 'stk';
    const u = `/media/${PID}/assets/${encodeURIComponent(ov.file)}`;
    d.innerHTML = ov.kind === 'video' ? `<video src="${u}" muted playsinline preload="auto"></video>` : `<img src="${u}">`;
    d.style.width = ov.w*SW + 'px'; d.style.left = ov.x*100 + '%'; d.style.top = ov.y*100 + '%';
    d.style.transform = `translate(-50%,-50%) rotate(${ov.rot||0}deg)`;
    const rs = document.createElement('div'); rs.className = 'rs'; d.appendChild(rs);
    drag(d, 'ov', ov, rs); lay.appendChild(d); LY.ovs.push([ov, d]);
  }
  // phụ đề
  const s = E.subtitles, pr = subPreset();
  const d = document.createElement('div'); d.className = 'tx';
  const col = s.color || pr.color, oc = s.outline_color || pr.outline_color;
  const ol = pr.outline * (s.outline_scale || 1);
  let css = fontOf(s.font, s.weight || 'rat_dam') + `font-size:${(s.size||52)*SK}px;line-height:${1/kOf(s.font)};color:${col};width:max-content;max-width:${(W-120)*SW/W}px;`;
  if(pr.box){ const a = pr.box_opacity ?? .75; const rgb = oc.match(/\w\w/g).map(h=>parseInt(h,16)); css += `background:rgba(${rgb.join(',')},${a});padding:${ol*SK*0.6}px ${ol*SK}px;`; }
  else css += `-webkit-text-stroke:${2*ol*SK}px ${oc};text-shadow:0 ${2*SK}px ${3*SK}px #0008;`;
  d.style.cssText = css; d.style.left = '50%'; d.style.top = (s.y ?? .7)*100 + '%'; d.style.transform = 'translate(-50%,-50%)';
  drag(d, 'subs'); lay.appendChild(d); LY.sub = d;
  // màn kết
  if(E.outro?.enabled){
    const o = document.createElement('div'); o.className = 'outro'; o.style.background = E.outro.color || '#F7B6CF';
    o.innerHTML = `<div style="${fontOf(E.title.font,'sieu_dam')}font-size:${84*SK}px;color:#fff;-webkit-text-stroke:${16*SK}px #2B1B26;paint-order:stroke fill">${esc(E.outro.text||'bye bye!')}</div>`;
    lay.appendChild(o); LY.outro = o;
  }
  markSel(); drawOverlay();
}
function drawOverlay(){
  if(!E || !LY.sub) return;
  const t = E.title;
  if(LY.title) LY.title.style.display = (T >= t.start && T < t.end) ? '' : 'none';
  for(const [it, d] of LY.labels) d.style.display = (T >= it.start && T < it.end) ? '' : 'none';
  for(const [ov, d] of LY.ovs){
    const on = T >= ov.start && T < ov.end; d.style.display = on ? '' : 'none';
    const v = d.querySelector('video');
    if(v){ if(on){ const want = T - ov.start; if(Math.abs(v.currentTime - want) > 0.3) v.currentTime = want; if(playing && v.paused) v.play().catch(()=>{}); if(!playing) v.pause(); } else v.pause(); }
  }
  const cur = E.subtitles.enabled ? SUBS.find(s => T >= s.s && T < s.e) : null;
  LY.sub.style.display = cur ? '' : 'none';
  if(cur){ const tx = E.subtitles.uppercase ? cur.text.toUpperCase() : cur.text; if(LY.sub.textContent !== tx) LY.sub.textContent = tx; LY.sub.dataset.id = cur.id; }
  if(LY.outro) LY.outro.style.display = T >= mainDur() ? 'flex' : 'none';
  $('#tm').textContent = fmt(T) + ' / ' + fmt(totalDur());
  if(tab === 'subs'){ document.querySelectorAll('.subl').forEach(x => x.classList.toggle('cur', cur && x.dataset.id === cur.id)); }
}
function markSel(){
  document.querySelectorAll('#layer .sel').forEach(x => x.classList.remove('sel'));
  if(!sel) return;
  if(sel.type === 'title' && LY.title) LY.title.classList.add('sel');
  if(sel.type === 'label') LY.labels.forEach(([it,d]) => it.id === sel.id && d.classList.add('sel'));
  if(sel.type === 'ov') LY.ovs.forEach(([it,d]) => it.id === sel.id && d.classList.add('sel'));
  if(sel.type === 'line' && LY.sub) LY.sub.classList.add('sel');
}
function drag(el, kind, item, resizer){
  el.addEventListener('pointerdown', ev => {
    ev.preventDefault(); ev.stopPropagation();
    if(kind === 'title') select('title'); else if(kind === 'label') select('label', item.id); else if(kind === 'ov') select('ov', item.id);
    else if(kind === 'subs'){ tab = 'subs'; renderPane(); select('line', el.dataset.id); }
    const r = $('#stage').getBoundingClientRect();
    const sx = ev.clientX, sy = ev.clientY;
    const isResize = resizer && ev.target === resizer;
    const o = item ? {...item} : null;
    const ty0 = E.title.y ?? 260, sy0 = E.subtitles.y ?? .7;
    let moved = false;
    const mv = e => {
      const dx = (e.clientX - sx) / r.width, dy = (e.clientY - sy) / r.height;
      if(!moved && Math.abs(dx) + Math.abs(dy) < 0.004) return;
      if(!moved){ commit(); moved = true; }
      if(kind === 'title'){ E.title.y = Math.round(clamp(ty0 + dy * 1920, 0, 1800)); el.style.top = E.title.y * SH / 1920 + 'px'; }
      else if(kind === 'subs'){ E.subtitles.y = r2(clamp(sy0 + dy, .05, .95)); el.style.top = E.subtitles.y*100 + '%'; }
      else if(isResize){ item.w = r2(clamp(o.w + dx * 1.6, .04, 1.2)); el.style.width = item.w*SW + 'px'; }
      else { item.x = Math.round(clamp(o.x + dx, 0, 1)*1000)/1000; item.y = Math.round(clamp(o.y + dy, 0, 1)*1000)/1000; el.style.left = item.x*100+'%'; el.style.top = item.y*100+'%'; }
    };
    const up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); if(moved){ scheduleSave(); renderInsp(); } };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  });
}

// ---------------------------------------------------------------- timeline
const STRIP = {}, WAVE = {};
function loadSrcAssets(){
  for(const s of P.sources){
    const img = new Image(); img.src = `/media/${PID}/cache/${s.id}.strip.jpg`; img.onload = () => { STRIP[s.id] = img; renderTL(); };
    fetch(`/media/${PID}/cache/${s.id}.wave.json`).then(r => r.ok ? r.json() : null).then(j => { if(j){ WAVE[s.id] = j; renderTL(); } });
  }
}
function drawScene(cv, sc, w, h){
  const dpr = devicePixelRatio || 1; const cw = Math.min(4000, Math.round(w*dpr)), ch = Math.round(h*dpr);
  cv.width = cw; cv.height = ch; const g = cv.getContext('2d'); const sx = cw / w;
  const img = STRIP[sc.src], src = srcOf(sc.src);
  const th = ch * 0.68;
  if(img && src){
    const n = Math.max(1, Math.ceil(src.duration)); const fw = img.naturalWidth / n, fh = img.naturalHeight;
    const dw = th * fw / fh;
    for(let x = 0; x < cw; x += dw){ const t = sc.in + (x / cw) * (sc.out - sc.in); const i = clamp(Math.floor(t), 0, n-1); g.drawImage(img, i*fw, 0, fw, fh, x, 0, dw, th); }
  }
  const wv = WAVE[sc.src];
  g.fillStyle = '#1d3a33'; g.fillRect(0, th, cw, ch - th);
  if(wv){
    g.fillStyle = sc.muted ? '#6a6070' : '#7fe0bd'; const hh = ch - th;
    for(let x = 0; x < cw; x += 2){ const t = sc.in + (x / cw) * (sc.out - sc.in); const v = wv.peaks[Math.floor(t * wv.rate)] || 0; const bh = Math.max(1, v / 100 * hh * 0.95); g.fillRect(x, ch - bh, 1.5, bh); }
  }
  void sx;
}
function tracks(){
  return [['video','🎞 Video'],['ov','🖼 Lớp phủ'],['title','T Tiêu đề'],['label','💬 Chữ'],['sub','📝 Phụ đề']];
}
function renderTL(){
  if(!E) return;
  const tin = $('#tlin');
  const dur = totalDur(); const width = Math.max(dur * pps + 240, $('#tls').clientWidth);
  $('#tlheads').innerHTML = tracks().map(([k,n]) => `<div style="--h:${TL[k]}px">${n}</div>`).join('');
  let h = `<div class="ruler" id="ruler" style="width:${width}px">`;
  const steps = [0.25,0.5,1,2,5,10,15,30,60,120]; const step = steps.find(s => s * pps >= 64) || 120;
  for(let t = 0; t <= dur + step; t += step) h += `<span style="left:${t*pps}px">${t >= 60 ? fmt(t).slice(0,5) : (Math.round(t*100)/100)+'s'}</span>`;
  h += '</div>';
  // video
  h += `<div class="track" data-tr="video" style="--h:${TL.video}px;width:${width}px">`;
  LAY.forEach((L, i) => {
    const w = (L.t1 - L.t0) * pps; const s = srcOf(L.sc.src);
    const isSel = sel?.type === 'scene' && sel.id === L.sc.id;
    const spd = (L.sc.speed||1) !== 1 ? ` ×${L.sc.speed}` : '';
    h += `<div class="blk scene ${isSel?'sel':''} ${L.sc.muted?'muted':''}" data-k="${i}" style="left:${L.t0*pps}px;width:${Math.max(4,w-2)}px">
      <canvas></canvas><span class="lb">${i+1}${w > 70 ? ' · ' + esc(s?.name||'') : ''} ${w > 40 ? (L.t1-L.t0).toFixed(1)+'s' : ''}${spd}</span>
      <div class="eg l"></div><div class="eg r"></div></div>`;
  });
  if(E.outro?.enabled) h += `<div class="blk" style="left:${mainDur()*pps}px;width:${OUTRO_LEN*pps-2}px;background:${E.outro.color||'#F7B6CF'}"><span class="tt">bye bye</span></div>`;
  h += '</div>';
  const blk = (cls, it, txt, type) => `<div class="blk ${cls} ${sel?.type===type && sel.id===it.id ? 'sel':''}" data-type="${type}" data-id="${it.id}" style="left:${it.start*pps}px;width:${Math.max(6,(it.end-it.start)*pps-2)}px"><span class="tt">${esc(txt)}</span><div class="eg l"></div><div class="eg r"></div></div>`;
  h += `<div class="track" data-tr="ov" style="--h:${TL.ov}px;width:${width}px">${E.overlays.map(o => blk('ov', o, o.kind === 'video' ? '🎬 video' : '🖼 ' + (o.label||'ảnh'), 'ov')).join('')}</div>`;
  h += `<div class="track" data-tr="title" style="--h:${TL.title}px;width:${width}px">${E.title.enabled && E.title.lines?.length ? blk('title', {id:'title', start:E.title.start, end:E.title.end}, E.title.lines.map(l=>l.text).join(' · '), 'title') : ''}</div>`;
  h += `<div class="track" data-tr="label" style="--h:${TL.label}px;width:${width}px">${E.labels.enabled ? E.labels.items.map(it => blk('label', it, it.text, 'label')).join('') : ''}</div>`;
  h += `<div class="track" data-tr="sub" style="--h:${TL.sub}px;width:${width}px">${E.subtitles.enabled ? SUBS.map(s => `<div class="blk sub ${sel?.type==='line'&&sel.id===s.id?'sel':''}" data-line="${s.id}" style="left:${s.s*pps}px;width:${Math.max(4,(s.e-s.s)*pps-2)}px"><span class="tt">${esc(s.text)}</span></div>`).join('') : ''}</div>`;
  h += `<div class="ph" id="ph"></div>`;
  tin.style.width = width + 'px';
  tin.innerHTML = h;
  tin.querySelectorAll('.blk.scene').forEach(el => { const L = LAY[+el.dataset.k]; drawScene(el.querySelector('canvas'), L.sc, el.clientWidth, el.clientHeight); });
  updatePH();
}
function updatePH(){ const ph = $('#ph'); if(ph) ph.style.left = T * pps + 'px'; }
function followPH(){ const s = $('#tls'); const x = T * pps; if(x > s.scrollLeft + s.clientWidth - 60 || x < s.scrollLeft) s.scrollLeft = x - 80; }
function fitZoom(){ pps = clamp(($('#tls').clientWidth - 60) / Math.max(1, totalDur()), 8, 240); $('#zoom').value = pps; renderTL(); }
$('#zoom').oninput = e => { pps = +e.target.value; renderTL(); };

// tương tác timeline
$('#tlin').addEventListener('pointerdown', ev => {
  const tin = $('#tlin'); const rect = tin.getBoundingClientRect();
  const xAt = e => e.clientX - rect.left;
  const blkEl = ev.target.closest('.blk');
  const edge = ev.target.classList.contains('eg') ? (ev.target.classList.contains('l') ? 'l' : 'r') : null;
  if(!blkEl){ // bấm chỗ trống / thước -> tua
    const go = e => seek(clamp(xAt(e) / pps, 0, totalDur()));
    go(ev);
    const mv = e => go(e), up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
    return;
  }
  ev.preventDefault();
  const x0 = ev.clientX; let moved = false;
  if(blkEl.classList.contains('scene')){
    const k = +blkEl.dataset.k; const sc = E.scenes[k]; const o = {...sc}; const s = srcOf(sc.src);
    let ind = null, target = k;
    const mv = e => {
      const dx = e.clientX - x0;
      if(!moved && Math.abs(dx) < 4) return;
      if(!moved){ commit(); moved = true; }
      if(edge){
        const d = dx / pps * sp(sc);
        if(edge === 'l') sc.in = r2(clamp(o.in + d, 0, sc.out - 0.1)); else sc.out = r2(clamp(o.out + d, sc.in + 0.1, s.duration));
        computeLayout(); computeSubs(); renderTL();
      } else {
        const x = xAt(e) / pps; target = LAY.length;
        for(let i = 0; i < LAY.length; i++) if(x < (LAY[i].t0 + LAY[i].t1) / 2){ target = i; break; }
        if(!ind){ ind = document.createElement('div'); ind.className = 'drop-ind'; tin.appendChild(ind); }
        ind.style.left = ((target < LAY.length ? LAY[target].t0 : mainDur()) * pps) + 'px';
      }
    };
    const up = e => {
      window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
      if(ind) ind.remove();
      if(!moved){ sel = {type:'scene', id:sc.id}; seek(clamp(xAt(e)/pps, LAY[k].t0, LAY[k].t1 - 0.01)); renderTL(); renderInsp(); markSel(); return; }
      if(!edge && target !== k && target !== k + 1){ const [it] = E.scenes.splice(k, 1); E.scenes.splice(target > k ? target - 1 : target, 0, it); }
      sel = {type:'scene', id:sc.id}; changed({keepPane:true});
    };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
    return;
  }
  if(blkEl.dataset.line){ tab = 'subs'; renderPane(); select('line', blkEl.dataset.line); const s = SUBS.find(x => x.id === blkEl.dataset.line); if(s) seek(s.s); return; }
  const type = blkEl.dataset.type, id = blkEl.dataset.id;
  const item = type === 'title' ? E.title : type === 'label' ? E.labels.items.find(x => x.id === id) : E.overlays.find(x => x.id === id);
  const o = {start:item.start, end:item.end};
  const mv = e => {
    const dx = (e.clientX - x0) / pps;
    if(!moved && Math.abs(e.clientX - x0) < 4) return;
    if(!moved){ commit(); moved = true; }
    if(edge === 'l') item.start = r2(clamp(o.start + dx, 0, item.end - 0.2));
    else if(edge === 'r') item.end = r2(clamp(o.end + dx, item.start + 0.2, totalDur()));
    else { const d = o.end - o.start; item.start = r2(clamp(o.start + dx, 0, Math.max(0, totalDur() - d))); item.end = r2(item.start + d); }
    blkEl.style.left = item.start * pps + 'px'; blkEl.style.width = (item.end - item.start) * pps - 2 + 'px';
  };
  const up = () => {
    window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
    if(type === 'title') select('title'); else select(type, id);
    if(!moved) seek(item.start + 0.01);
    else changed({keepPane:true});
  };
  window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
});

// ---------------------------------------------------------------- thao tác cảnh
function curScene(){ if(sel?.type === 'scene'){ const i = E.scenes.findIndex(s => s.id === sel.id); if(i >= 0) return i; } return sceneAt(T); }
function splitAt(){
  const k = sceneAt(T); if(k < 0) return;
  const L = LAY[k]; const st = r2(L.sc.in + (T - L.t0) * sp(L.sc));
  if(st - L.sc.in < 0.1 || L.sc.out - st < 0.1) return toast('Kim phát quá sát mép cảnh');
  commit(); const b = {...L.sc, id:nid(), in:st}; L.sc.out = st; E.scenes.splice(k + 1, 0, b); sel = {type:'scene', id:b.id}; changed({keepPane:true});
}
function trimSide(side){
  const k = sceneAt(T); if(k < 0) return;
  const L = LAY[k]; const st = r2(L.sc.in + (T - L.t0) * sp(L.sc));
  commit();
  if(side === 'left'){ if(L.sc.out - st < 0.1) return; L.sc.in = st; T = L.t0; }
  else { if(st - L.sc.in < 0.1) return; L.sc.out = st; }
  changed({keepPane:true});
}
function dupScene(){ const k = curScene(); if(k < 0) return; commit(); const c = {...E.scenes[k], id:nid()}; E.scenes.splice(k+1, 0, c); sel = {type:'scene', id:c.id}; changed({keepPane:true}); }
function delScene(k){ if(E.scenes.length <= 1) return toast('Phải còn ít nhất 1 cảnh'); commit(); E.scenes.splice(k, 1); sel = null; changed({keepPane:true}); }
function toggleMute(){ const k = curScene(); if(k < 0) return; commit(); E.scenes[k].muted = !E.scenes[k].muted; changed({keepPane:true}); }
function delSelected(){
  if(!sel){ const k = sceneAt(T); if(k >= 0) delScene(k); return; }
  if(sel.type === 'scene'){ const k = E.scenes.findIndex(s => s.id === sel.id); if(k >= 0) delScene(k); }
  else if(sel.type === 'label'){ commit(); E.labels.items = E.labels.items.filter(x => x.id !== sel.id); sel = null; changed(); }
  else if(sel.type === 'ov'){ commit(); E.overlays = E.overlays.filter(x => x.id !== sel.id); sel = null; changed(); }
  else if(sel.type === 'title'){ commit(); E.title.enabled = false; sel = null; changed(); }
  else if(sel.type === 'line'){ commit(); const l = E.subtitles.lines.find(x => x.id === sel.id); if(l) l.text = ''; sel = null; changed(); }
}
function srcOrder(id){ return P.sources.findIndex(s => s.id === id); }
function mergeScenes(){
  const out = [];
  for(const s of E.scenes){
    const p = out[out.length-1];
    if(p && p.src === s.src && Math.abs(p.out - s.in) < 0.02 && (p.speed||1) === (s.speed||1) && !!p.muted === !!s.muted && (p.effect||'none') === 'none' && (s.effect||'none') === 'none') p.out = s.out;
    else out.push(s);
  }
  E.scenes = out;
}
function restore(id){
  const it = E.removed.find(r => r.id === id); if(!it) return;
  commit();
  const key = s => srcOrder(s.src) * 1e6 + s.in;
  const k0 = srcOrder(it.src) * 1e6 + it.start;
  let pos = E.scenes.findIndex(s => key(s) > k0); if(pos < 0) pos = E.scenes.length;
  const sc = {id:nid(), src:it.src, in:it.start, out:it.end, speed:1, muted:false, effect:'none'};
  E.scenes.splice(pos, 0, sc);
  E.removed = E.removed.filter(r => r.id !== id);
  mergeScenes(); changed();
  toast('Đã lấy lại đoạn này');
}
let previewing = null;
function previewRange(src, a, b){
  pause(); previewing = {src, a, b};
  setSrc(src, a); vid.muted = false; vid.playbackRate = 1; applyVideoLook(null);
  const go = () => { vid.currentTime = a; vid.play().catch(()=>{}); };
  if(vid.readyState >= 1) go(); else vid.addEventListener('loadedmetadata', go, {once:true});
  const stop = () => { if(vid.currentTime >= b || !previewing){ vid.pause(); vid.removeEventListener('timeupdate', stop); previewing = null; seek(T); } };
  vid.addEventListener('timeupdate', stop);
}
function addLabel(text){
  commit(); const it = {id:nid(), text:text||'chữ mới', start:r2(T), end:r2(Math.min(T + 2.2, totalDur())), x:.5, y:.42, color:META.pastels[E.labels.items.length % META.pastels.length]};
  E.labels.enabled = true; E.labels.items.push(it); sel = {type:'label', id:it.id}; changed();
}

// ---------------------------------------------------------------- bảng bên trái
const TABS = [['media','🎞','Phương tiện'],['text','💬','Chữ'],['subs','📝','Phụ đề'],['title','T','Tiêu đề'],['sticker','⭐','Sticker'],['fx','✨','Hiệu ứng'],
              ['filter','🎨','Bộ lọc'],['beauty','💄','Làm đẹp'],['audio','🎵','Âm thanh'],['ratio','📐','Khung hình'],['overlay','🖼','Lớp phủ'],['result','✅','Kết quả']];
function renderTabs(){ $('#tabs').innerHTML = TABS.map(([k,i,n]) => `<div class="tab ${tab===k?'on':''}" onclick="tab='${k}';renderTabs();renderPane()"><i>${i}</i>${n}</div>`).join(''); }
function set(path, val, key){
  commit(key || path);
  const ks = path.split('.'); let o = E; for(const k of ks.slice(0,-1)) o = o[k]; o[ks[ks.length-1]] = val;
  if(path.startsWith('voice')) applyAudio();
  changed({keepPane:true});
}
function swatches(cur, path, colors){
  colors = colors || ['#FFFFFF', ...META.pastels, '#FFE14D', '#F49AC1', '#2B1B26'];
  return `<div class="sw">${colors.map(c => `<i style="background:${c}" class="${(cur||'').toUpperCase()===c.toUpperCase()?'on':''}" onclick="set('${path}','${c}')"></i>`).join('')}<input type="color" value="${cur||'#ffffff'}" onchange="set('${path}',this.value)" style="width:34px;height:28px;padding:0;border:0;background:none"></div>`;
}
function fontSelect(cur, path){ return `<select onchange="set('${path}',this.value)">${META.fonts.map(f => `<option value="${f.id}" ${f.id===cur?'selected':''}>${esc(f.name)}</option>`).join('')}</select>`; }
function weightSelect(cur, path){ const n = {thuong:'Thường', dam:'Đậm', rat_dam:'Rất đậm', sieu_dam:'Siêu đậm'}; return `<select onchange="set('${path}',this.value)">${Object.keys(n).map(k => `<option value="${k}" ${k===cur?'selected':''}>${n[k]}</option>`).join('')}</select>`; }
function slider(label, path, val, min, max, step, unit, resetTo){
  return `<div class="slider"><label>${label}</label><input type="range" min="${min}" max="${max}" step="${step}" value="${val}" oninput="this.nextElementSibling.textContent=(+this.value).toFixed(${step<1?(step<0.1?2:1):0})+'${unit}';set('${path}',+this.value)" ondblclick="set('${path}',${resetTo ?? min});renderPane()"><span>${(+val).toFixed(step<1?(step<0.1?2:1):0)}${unit}</span></div>`;
}

const PANES = {};
PANES.media = () => {
  const rem = E.removed || [];
  return `<h4>Video gốc</h4>${P.sources.map(s => `<div class="rm"><div class="t"><div>🎬 ${esc(s.name)}</div><small>${s.duration.toFixed(1)}s · ${s.width}x${s.height}${s.has_audio?'':' · không tiếng'}</small></div></div>`).join('')}
  <h4>Đoạn đã bỏ (${rem.length})</h4>
  <p class="hint">App tự bỏ khoảng lặng, tiếng đệm, câu nói lại. Thấy tiếc câu nào thì bấm "Lấy lại".</p>
  ${rem.map(r => `<div class="rm"><button class="ghost sm" onclick="previewRange('${r.src}',${r.start},${r.end})">▶</button>
    <div class="t"><small>${fmt(r.start)} · ${(r.end-r.start).toFixed(1)}s · ${esc(r.reason)}</small><div>${esc(r.text) || '<span class="muted">(không lời)</span>'}</div></div>
    <button class="ghost sm" onclick="restore('${r.id}')">Lấy lại</button></div>`).join('') || '<p class="hint">Không có đoạn nào bị bỏ.</p>'}`;
};
PANES.text = () => {
  const c = (on, txt, fn) => `<span class="chip ${on?'on':''}" onclick="${fn}">${on?'👁':'🚫'} ${txt}</span>`;
  return `<h4>Chữ trên video</h4><p class="hint">Bật / tắt từng loại chữ (tắt không mất, bật lại là về như cũ):</p>
  <div class="row">${c(E.title.enabled, `Tiêu đề mở đầu (${E.title.lines?.length||0})`, "set('title.enabled',!E.title.enabled);renderPane()")}
  ${c(E.labels.enabled, `Nhãn / chữ minh hoạ (${E.labels.items.length})`, "set('labels.enabled',!E.labels.enabled);renderPane()")}
  ${c(E.subtitles.enabled, `Phụ đề (${SUBS.length})`, "set('subtitles.enabled',!E.subtitles.enabled);renderPane()")}</div>
  <div class="card" style="margin-top:12px"><div class="row"><b class="grow">Màn kết "bye bye"</b>
    ${E.outro.enabled ? `<button class="danger sm" onclick="set('outro.enabled',false);renderPane()">🗑 Bỏ màn kết</button>` : `<button class="mint sm" onclick="set('outro.enabled',true);renderPane()">+ Thêm màn kết</button>`}</div>
    ${E.outro.enabled ? `<div class="fld" style="margin-top:8px"><input value="${esc(E.outro.text)}" onchange="set('outro.text',this.value)"></div>${swatches(E.outro.color,'outro.color')}` : ''}</div>
  <div class="card"><b>Phụ đề</b>
    ${E.subtitles.lines?.length ? `<p class="hint" style="margin-top:6px">${E.subtitles.enabled ? 'Phụ đề đang chạy theo lời nói. Sửa chữ, kiểu chữ ở mục Phụ đề.' : 'Đang tắt.'}</p>
      <button class="${E.subtitles.enabled?'ghost':'mint'} sm" onclick="set('subtitles.enabled',!E.subtitles.enabled);renderPane()">${E.subtitles.enabled?'Tắt phụ đề':'💬 Bật phụ đề tự động'}</button>`
    : `<p class="hint" style="margin-top:6px">Video này chưa có phụ đề. App tạo phụ đề chạy theo lời nói khi đã cài bộ nghe lời nói (Whisper), xem README.</p>`}</div>
  <h4>Thay chữ hàng loạt</h4>
  <div class="row"><input id="repA" placeholder="chữ sai" class="grow"> → <input id="repB" placeholder="chữ đúng" class="grow"></div>
  <div class="row" style="margin-top:8px"><label class="row grow" style="color:var(--text)"><input type="checkbox" id="repMem" checked> Nhớ cho video sau</label><button class="ghost sm" onclick="bulkReplace()">Thay</button></div>
  <h4>Chữ minh hoạ</h4><button class="pink sm" onclick="addLabel()">+ Thêm chữ tại kim phát</button>
  <div class="fld" style="margin-top:10px"><label>Font nhãn</label>${fontSelect(E.labels.font,'labels.font')}</div>
  ${slider('Cỡ chữ','labels.size',E.labels.size||42,22,90,1,'',42)}
  <label class="row" style="color:var(--text)"><input type="checkbox" ${E.labels.minimal?'checked':''} onchange="set('labels.minimal',this.checked)"> Kiểu tối giản (chữ trắng mảnh, không nền)</label>`;
};
function bulkReplace(){
  const a = $('#repA').value, b = $('#repB').value; if(!a) return;
  commit(); let n = 0;
  const rep = s => { if(!s) return s; const parts = s.split(a); n += parts.length - 1; return parts.join(b); };
  E.subtitles.lines.forEach(l => l.text = rep(l.text));
  E.labels.items.forEach(l => l.text = rep(l.text));
  (E.title.lines||[]).forEach(l => l.text = rep(l.text));
  if($('#repMem').checked) fetch('/api/settings/replacement', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({from:a, to:b})});
  changed(); toast(`Đã thay ${n} chỗ`);
}
PANES.subs = () => {
  const s = E.subtitles;
  const lines = (s.lines||[]).filter(l => l.text !== undefined);
  const visible = lines.map(l => ({l, t: mapRange(l.src, l.start, l.end)[0]})).filter(x => x.t);
  return `<h4>Kiểu phụ đề (đổi cả ${SUBS.length} dòng cùng lúc)</h4>
  <div class="row">${Object.entries(META.sub_presets).map(([k,v]) => `<span class="chip ${s.preset===k?'on':''}" onclick="commit();E.subtitles.preset='${k}';delete E.subtitles.color;delete E.subtitles.outline_color;changed()">${v.name}</span>`).join('')}</div>
  <div class="fld" style="margin-top:10px"><label>Font chữ</label>${fontSelect(s.font,'subtitles.font')}</div>
  <div class="fld"><label>Độ đậm</label>${weightSelect(s.weight,'subtitles.weight')}</div>
  ${slider('Cỡ chữ','subtitles.size',s.size||52,26,100,1,'',52)}
  ${slider('Vị trí dọc','subtitles.y',s.y??.7,.1,.92,.01,'',.7)}
  <div class="fld"><label>Màu chữ</label>${swatches(s.color || subPreset().color,'subtitles.color')}</div>
  <label class="row" style="color:var(--text);margin-bottom:6px"><input type="checkbox" ${s.uppercase?'checked':''} onchange="set('subtitles.uppercase',this.checked)"> VIẾT HOA</label>
  <label class="row" style="color:var(--text)"><input type="checkbox" ${s.enabled?'checked':''} onchange="set('subtitles.enabled',this.checked)"> Hiện phụ đề</label>
  <h4>Phụ đề (${visible.length} dòng)</h4><p class="hint">Sửa chữ ngay trong ô. Kéo phụ đề trên màn hình xem trước để dời chỗ.</p>
  ${visible.map(({l,t}) => `<div class="subl" data-id="${l.id}"><button class="ghost tbtn" onclick="seek(${t[0]+0.01})">▶ ${t[0].toFixed(1)}s</button>
    <textarea onfocus="select('line','${l.id}',true)" oninput="editLine('${l.id}',this.value)">${esc(l.text)}</textarea>
    <button class="ghost tbtn" onclick="editLine('${l.id}','');renderPane()">✕</button></div>`).join('') || '<p class="hint">Chưa có phụ đề.</p>'}`;
};
function editLine(id, v){ const l = E.subtitles.lines.find(x => x.id === id); if(!l) return; commit('line'+id); l.text = v; computeSubs(); renderTL(); drawOverlay(); scheduleSave(); }
function titleEditor(){
  const t = E.title;
  return `<div class="row" style="margin-bottom:10px"><b class="grow" style="color:var(--pink)">Tiêu đề mở đầu</b><button class="ghost sm" onclick="seek(${t.start||0})">▶ Tới</button>
    ${t.enabled ? `<button class="danger sm" onclick="set('title.enabled',false);renderPane()">Xoá tiêu đề</button>` : `<button class="mint sm" onclick="enableTitle()">Bật tiêu đề</button>`}</div>
  <div class="fld2"><div class="col"><label>Bắt đầu</label><input type="number" step="0.05" value="${t.start}" onchange="set('title.start',+this.value)"></div>
    <div class="col"><label>Kết thúc</label><input type="number" step="0.05" value="${t.end}" onchange="set('title.end',+this.value)"></div></div>
  <div class="fld"><label>Font chữ</label>${fontSelect(t.font,'title.font')}</div>
  <p class="hint">Kéo tiêu đề trên màn hình xem trước để dời chỗ.</p>
  <div class="fld"><label>Cách mép trên</label><input type="number" step="10" value="${t.y}" onchange="set('title.y',+this.value)"></div>
  <h4>Các dòng tiêu đề</h4>
  ${(t.lines||[]).map((l,i) => `<div class="card">
    <div class="row"><textarea class="grow" rows="1" oninput="commit('tl${i}');E.title.lines[${i}].text=this.value;buildLayer();renderTL();scheduleSave()">${esc(l.text)}</textarea><button class="ghost sm" onclick="commit();E.title.lines.splice(${i},1);changed()">✕</button></div>
    <div class="row" style="margin-top:8px">${weightSelect(l.weight,`title.lines.${i}.weight`)}<input type="range" min="28" max="150" value="${l.size||80}" class="grow" oninput="set('title.lines.${i}.size',+this.value)"></div>
    <div style="margin-top:8px">${swatches(l.color, `title.lines.${i}.color`)}</div></div>`).join('')}
  <button class="ghost sm" onclick="commit();E.title.lines.push({text:'dòng mới',color:'#FFFFFF',weight:'rat_dam',size:48});changed()">+ Thêm dòng</button>`;
}
function enableTitle(){ commit(); E.title.enabled = true; if(!E.title.lines?.length) E.title.lines = [{text:P.product||P.name, color:'#F7B6CF', weight:'sieu_dam', size:80}]; if(!(E.title.end > E.title.start)) { E.title.start = 0; E.title.end = 3.5; } changed(); }
PANES.title = titleEditor;

const STICKERS = {
  'Sao, tim, hoa':['⭐','💖','🌸','✨','🌟','💕','🌷','💐'], 'Emoji cảm xúc':['😍','🥰','😂','😮','🤩','😭','😎','🥺'],
  'Dễ thương':['🐰','🐻','🎀','🍓','🧸','🐥','🌈','☁️'], 'Cảm xúc':['💯','🔥','👍','👏','🙌'],
  'Chữ nhấn':['T:HOT','T:SALE','T:MUA NGAY','T:WOW','T:XỊN XÒ','T:RẺ QUÁ','T:NEW','T:TOP 1','T:FREESHIP','T:CHỐT ĐƠN'],
  'Mũi tên & khung':['👉','👇','👈','👆','⬇️'], 'Làm đẹp':['💄','💅','🪞','🧴','💋'], 'Phụ kiện edit':['📌','🏷️','🎯','💬','🛒','📦','🎁','🔖'],
  'Bé ăn uống':['🍼','🥣','🍌','🍪'], 'Ăn dặm':['🥕','🥦','🍠','🥑','🍎','🍐','🥚','🧀'], 'Thay bỉm':['🧷','👶','🧻','🛁'],
  'Tắm gội':['🛁','🧼','🫧','🚿','🧴','🐤','🧽','🪥'], 'Bé đi ngủ':['🌙','⭐','😴','🛏️'], 'Bé đi chơi':['🎈','🛝','🎠','🚗'],
  'Quần áo bé':['👕','👗','🧦','👟','🧢','🩳','👚','🎀'], 'Đồ chơi':['🧸','🪀','🧩','🚂','🪁','🎨','🎲','🪅'],
  'Đi học':['🎒','✏️','📚','🖍️','📏','🏫','📝','🍎'], 'Sinh nhật':['🎂','🎉','🎈','🎁','🕯️','🥳','🎊','🧁'],
  'Cột mốc của bé':['👣','🦷','🎂','🏆'], 'Gia đình':['👨‍👩‍👧','🏠','❤️','👪','🤱','👨‍👧','💞','🫶'],
};
let stCat = 'Sao, tim, hoa';
PANES.sticker = () => `<p class="hint">Bấm một sticker để thêm vào video tại kim phát. Kéo trên màn hình để dời chỗ, kéo chấm xanh để phóng to.</p>
  <label class="chip mint" style="width:100%;justify-content:center;background:var(--mint);color:var(--ink);padding:9px">⬆ Tải lên sticker của bạn<input type="file" accept="image/*" hidden onchange="uploadOverlay(this.files[0],'sticker')"></label>
  <div class="row" style="margin-top:10px">${Object.keys(STICKERS).map(k => `<span class="chip ${k===stCat?'on':''}" onclick="stCat='${k}';renderPane()">📁 ${k} <span class="n">${STICKERS[k].length}</span></span>`).join('')}</div>
  <div class="emo">${STICKERS[stCat].map((e,i) => e.startsWith('T:') ? `<div class="txt" style="background:${META.pastels[i%META.pastels.length]}" onclick="addSticker('${e}')">${e.slice(2)}</div>` : `<div onclick="addSticker('${e}')">${e}</div>`).join('')}</div>`;
async function stickerBlob(e){
  const c = document.createElement('canvas'), g = c.getContext('2d');
  if(e.startsWith('T:')){
    const txt = e.slice(2); const fs = 120; g.font = `900 ${fs}px "Be Vietnam Pro"`;
    const w = g.measureText(txt).width + 110; c.width = w; c.height = 230;
    g.font = `900 ${fs}px "Be Vietnam Pro"`;
    const col = META.pastels[Object.values(STICKERS['Chữ nhấn']).indexOf(e) % META.pastels.length] || '#F7B6CF';
    g.fillStyle = '#2B1B26'; g.beginPath(); g.roundRect(8, 16, w-16, 200, 90); g.fill();
    g.fillStyle = col; g.beginPath(); g.roundRect(8, 6, w-16, 196, 90); g.fill();
    g.fillStyle = '#2B1B26'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(txt, w/2, 110);
  } else {
    c.width = c.height = 280; g.font = '220px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(e, 140, 156);
  }
  return new Promise(r => c.toBlob(r, 'image/png'));
}
async function addSticker(e){ const b = await stickerBlob(e); await uploadOverlay(new File([b], 'sticker.png', {type:'image/png'}), 'sticker', e); }
async function uploadOverlay(file, kind, label){
  if(!file) return;
  const fd = new FormData(); fd.append('file', file, file.name);
  const r = await (await fetch(`/api/projects/${PID}/assets`, {method:'POST', body:fd})).json();
  let dur = kind === 'sticker' ? 2.5 : 3;
  if(r.kind === 'video'){ dur = await new Promise(res => { const v = document.createElement('video'); v.preload = 'metadata'; v.onloadedmetadata = () => res(v.duration || 3); v.onerror = () => res(3); v.src = `/media/${PID}/assets/${r.file}`; }); }
  commit();
  const ov = {id:nid(), kind:r.kind, file:r.file, label:label || file.name, start:r2(T), end:r2(Math.min(T + dur, totalDur())), x:.5, y:kind === 'sticker' ? .3 : .45, w:kind === 'sticker' ? .22 : .6, rot:0};
  E.overlays.push(ov); sel = {type:'ov', id:ov.id}; changed({keepPane:true});
}
const FX = [['none','—','Không hiệu ứng','Cảnh giữ nguyên'],['zoom_punch','🔍','Zoom nhấn','Phóng to 14% để nhấn mạnh câu nói'],['zoom_slow','🎥','Zoom chậm','Từ từ tiến vào như máy quay'],['shake','💥','Rung','Rung nhẹ cho cảnh bất ngờ']];
PANES.fx = () => {
  const k = curScene(); const sc = E.scenes[k];
  return `<h4>Hiệu ứng cảnh</h4><p class="hint">Áp cho cảnh đang chọn (cảnh ${k+1}). Bấm cảnh trên timeline để chọn cảnh khác.</p>
  <div class="fx">${FX.map(([id,ic,n,d]) => `<div class="${(sc?.effect||'none')===id?'on':''}" onclick="setFx('${id}')"><span style="font-size:20px">${ic}</span><b>${n}</b><small>${d}</small></div>`).join('')}</div>
  <button class="ghost sm" style="margin-top:8px" onclick="fxAll()">Áp hiệu ứng này cho mọi cảnh</button>
  <h4>Chuyển cảnh</h4>
  <div class="seg"><b class="${E.transition!=='dip'?'on':''}" onclick="set('transition','none');renderPane()">Cắt thẳng</b><b class="${E.transition==='dip'?'on':''}" onclick="set('transition','dip');renderPane()">Mờ chồng</b></div>
  <p class="hint" style="margin-top:6px">Mờ chồng chỉ thấy rõ khi xuất video.</p>`;
};
function setFx(id){ const k = curScene(); if(k < 0) return; commit(); E.scenes[k].effect = id; changed(); }
function fxAll(){ const k = curScene(); if(k < 0) return; commit(); const f = E.scenes[k].effect; E.scenes.forEach(s => s.effect = f); changed(); }
PANES.filter = () => `<h4>Bộ lọc màu</h4><p class="hint">Chỉ đổi màu cảnh quay, chữ và sticker giữ nguyên màu.</p>
  <div class="fgrid">${Object.entries(META.filters).map(([k,f]) => `<div class="${E.filter===k?'on':''}" onclick="set('filter','${k}');renderPane()"><img src="/media/${PID}/root/thumb.jpg" style="filter:${f.css||'none'}">${f.name}</div>`).join('')}</div>`;
PANES.beauty = () => `<h4>Làm đẹp</h4><p class="hint">Kéo thanh để chỉnh mức độ, bấm đúp để về 0. Xem gần đúng trên màn hình, chuẩn khi xuất.</p>
  <div class="card"><b style="font-size:13px">Da (cả khung hình)</b><div style="margin-top:10px">
  ${slider('Mịn da','beauty.smooth',E.beauty.smooth||0,0,1,.05,'',0)}${slider('Sáng da','beauty.bright',E.beauty.bright||0,0,1,.05,'',0)}${slider('Làm nét','beauty.sharp',E.beauty.sharp||0,0,1,.05,'',0)}</div></div>`;
PANES.audio = () => {
  const noise = Object.values(AN).map(a => a.noise_db).filter(x => x != null);
  const nf = noise.length ? Math.max(...noise) : null;
  return `<h4>Âm thanh</h4><p class="hint">Kéo thanh âm lượng là nghe ngay khi phát. Bấm đúp vào thanh để về mặc định.</p>
  <div class="card"><b style="font-size:13px">🎙 Giọng nói</b><div style="margin-top:10px">
    ${slider('Âm lượng','voice.db',E.voice.db||0,-20,12,.5,' dB',0)}
    ${slider('Tốc độ','speed',E.speed||1,.5,2,.05,'',1)}
    <p class="hint">Cả video nhanh / chậm theo, phát là nghe ngay.</p>
    <label class="row" style="color:var(--text)"><input type="checkbox" ${E.voice.denoise?'checked':''} onchange="set('voice.denoise',this.checked)"> Lọc tạp âm (ồn quạt, ù phòng)</label>
    <p class="hint" style="margin-top:6px">${nf == null ? '' : nf < -48 ? 'Đã đo tiếng ồn: nền đủ sạch. Bỏ tick nếu muốn giữ tiếng gốc.' : `Đã đo tiếng ồn: nền hơi ồn (${nf.toFixed(0)} dB), nên bật lọc.`}</p></div></div>
  <div class="card"><div class="row"><b class="grow" style="font-size:13px">♪ Nhạc nền</b><label class="row" style="color:var(--text)"><input type="checkbox" ${E.music.enabled?'checked':''} onchange="set('music.enabled',this.checked);renderPane()"> Bật</label></div>
    <p class="hint">Chọn chủ đề nhạc hợp sản phẩm. Bấm ▶ để nghe thử trước.</p>
    <div class="col">${META.music.map(m => { const on = E.music.file ? E.music.file === m.file : (m.builtin && E.music.mood === m.id); return `<div class="row"><button class="${on?'mint':'ghost'} sm grow" style="text-align:left" onclick="pickMusic('${m.id}')">${esc(m.name)}</button><button class="ghost sm" onclick="tryMusic('${esc(m.file)}')">▶</button></div>`; }).join('')}</div>
    <div style="margin-top:10px">${slider('Âm lượng','music.db',E.music.db??-20,-40,-4,1,' dB',-20)}</div>
    <label class="row" style="color:var(--text)"><input type="checkbox" ${E.music.duck!==false?'checked':''} onchange="set('music.duck',this.checked)"> Tự hạ nhạc khi đang nói</label>
    <p class="hint" style="margin-top:6px">Nhạc riêng: bỏ file mp3 vào thư mục <b>music</b> của app rồi mở lại Editor.</p></div>`;
};
function pickMusic(id){ commit(); const m = META.music.find(x => x.id === id); if(m.builtin){ E.music.mood = id; delete E.music.file; } else E.music.file = m.file; E.music.enabled = true; changed(); }
let tryAudio = null;
function tryMusic(f){ if(!f) return; if(tryAudio){ tryAudio.pause(); if(tryAudio._f === f){ tryAudio = null; return; } } tryAudio = new Audio('/music/' + encodeURIComponent(f)); tryAudio._f = f; tryAudio.volume = .5; tryAudio.play(); setTimeout(() => { if(tryAudio && tryAudio._f === f){ tryAudio.pause(); tryAudio = null; } }, 10000); }
PANES.ratio = () => `<h4>Khung hình</h4><p class="hint">Chọn tỉ lệ khung cho video xuất ra. Video gốc (cả chữ) nằm trong, phần thừa được lấp bằng nền mờ.</p>
  <div class="ratios">${Object.keys(RATIO).map(k => { const [w,h] = RATIO[k]; return `<div class="${E.ratio===k?'on':''}" onclick="set('ratio','${k}');resizeStage();renderPane()"><i style="width:${w/h*30}px;height:30px"></i>${{'9:16':'Dọc','1:1':'Vuông','16:9':'Ngang','4:5':'Dọc 4:5'}[k]} ${k}</div>`; }).join('')}</div>`;
PANES.overlay = () => `<h4>Lớp phủ</h4><p class="hint">Chèn video, ảnh minh hoạ lên trên video chính. Chữ và phụ đề vẫn nằm trên cùng.</p>
  <label class="chip" style="width:100%;justify-content:center;background:var(--pink);color:var(--ink);padding:10px">⬆ Tải ảnh / video lên<input type="file" accept="image/*,video/*" hidden onchange="uploadOverlay(this.files[0],'overlay')"></label>
  <div style="margin-top:12px">${E.overlays.map(o => `<div class="rm"><div class="t"><div>${o.kind==='video'?'🎬':'🖼'} ${esc(o.label||o.file)}</div><small>${o.start.toFixed(1)}s → ${o.end.toFixed(1)}s</small></div><button class="ghost sm" onclick="select('ov','${o.id}');seek(${o.start})">Chọn</button></div>`).join('')}</div>`;
PANES.result = () => {
  const vs = P.versions || []; const v = vs[vs.length - 1];
  const r = v?.report;
  return `<h4>Kết quả</h4>
  <button class="pink" style="width:100%" onclick="exportVideo()">Xuất v${vs.length + 1}</button>
  ${vs.slice().reverse().map(x => `<div class="rm"><div class="t"><div>v${x.v} · ${x.duration.toFixed(1)}s</div><small>${esc(x.file)}</small></div><button class="ghost sm" onclick="playVersion('${esc(x.file)}')">▶</button><button class="ghost sm" onclick="location.href='/download/${PID}/${encodeURIComponent(x.file)}'">⬇</button></div>`).join('')}
  <div id="verPlayer"></div>
  ${r ? `<h4>Tự kiểm tra (v${v.v})</h4><div class="card"><div class="kv" style="grid-template-columns:80px 1fr"><span class="muted">Tên file</span><b>${esc(r.file)}</b><span class="muted">Thời lượng</span><b>${r.duration}s (gốc ${r.orig}s)</b><span class="muted">Âm lượng</span><b>${r.lufs!=null?r.lufs.toFixed(1)+' LUFS':'?'}</b></div>
    <div class="checks">${r.checks.map(([k,t]) => `<div class="${k}" style="font-size:13px">${k==='ok'?'✓':'?'} ${esc(t)}</div>`).join('')}</div>
    <div class="shots">${(r.shots||[]).map(s => `<img src="/media/${PID}/out/${encodeURIComponent(s)}" style="height:120px">`).join('')}</div></div>` : ''}`;
};
function playVersion(f){ pause(); $('#verPlayer').innerHTML = `<video src="/media/${PID}/out/${encodeURIComponent(f)}?t=${Date.now()}" controls autoplay style="width:100%;border-radius:12px;margin:8px 0;max-height:420px;background:#000"></video>`; }
function renderPane(){ renderTabs(); const st = $('#pane').scrollTop; $('#pane').innerHTML = PANES[tab](); $('#pane').scrollTop = st; drawOverlay(); }

// ---------------------------------------------------------------- bảng bên phải
function select(type, id, keepPane){ sel = {type, id}; markSel(); renderInsp(); document.querySelectorAll('#tlin .blk.sel').forEach(x => x.classList.remove('sel'));
  const q = type === 'scene' ? null : type === 'line' ? `.blk[data-line="${id}"]` : type === 'title' ? '.blk[data-type="title"]' : `.blk[data-id="${id}"]`;
  if(q){ const el = document.querySelector('#tlin ' + q); if(el) el.classList.add('sel'); } else renderTL(); }
function renderInsp(){
  const el = $('#insp');
  if(sel?.type === 'scene'){
    const k = E.scenes.findIndex(s => s.id === sel.id); if(k < 0){ sel = null; return renderInsp(); }
    const sc = E.scenes[k], L = LAY[k], s = srcOf(sc.src);
    const speeds = [0.5,0.75,1,1.25,1.5,2,3];
    el.innerHTML = `<div class="row" style="margin-bottom:10px"><h3 class="grow" style="margin:0">Cảnh ${k+1}</h3><button class="ghost sm" onclick="seek(${L.t0});play()">▶ Xem</button><button class="ghost sm" onclick="dupScene()">⧉ Nhân đôi</button><button class="danger sm" onclick="delScene(${k})">Bỏ cảnh</button></div>
      <p class="hint">Từ: <b style="color:var(--text)">${esc(s.name)}</b></p>
      <div class="fld2"><div class="col"><label>Từ (giây gốc)</label><input type="number" step="0.05" value="${sc.in}" onchange="sceneSet(${k},'in',+this.value)"></div>
        <div class="col"><label>Đến</label><input type="number" step="0.05" value="${sc.out}" onchange="sceneSet(${k},'out',+this.value)"></div></div>
      <div class="fld"><label>Tốc độ cảnh</label><div class="seg">${speeds.map(v => `<b class="${(sc.speed||1)===v?'on':''}" onclick="sceneSet(${k},'speed',${v})">x${v}</b>`).join('')}</div></div>
      <p class="hint">Dài ${(L.t1-L.t0).toFixed(2)}s trong video. Phím ↑ ↓ trong ô để nhích 0.05 giây.</p>
      <label class="row" style="color:var(--text);margin-bottom:10px"><input type="checkbox" ${sc.muted?'checked':''} onchange="sceneSet(${k},'muted',this.checked)"> Tắt tiếng cảnh này</label>
      <div class="fld"><label>Hiệu ứng cảnh</label><select onchange="sceneSet(${k},'effect',this.value)">${FX.map(([id,,n]) => `<option value="${id}" ${(sc.effect||'none')===id?'selected':''}>${n}</option>`).join('')}</select></div>`;
  } else if(sel?.type === 'title'){
    el.innerHTML = titleEditor();
  } else if(sel?.type === 'label'){
    const it = E.labels.items.find(x => x.id === sel.id); if(!it){ sel = null; return renderInsp(); }
    const i = E.labels.items.indexOf(it);
    el.innerHTML = `<div class="row" style="margin-bottom:10px"><h3 class="grow" style="margin:0">Chữ minh hoạ</h3><button class="danger sm" onclick="delSelected()">Xoá</button></div>
      <div class="fld"><input value="${esc(it.text)}" oninput="commit('lt${it.id}');E.labels.items[${i}].text=this.value;buildLayer();renderTL();scheduleSave()"></div>
      <div class="fld2"><div class="col"><label>Hiện lúc</label><input type="number" step="0.05" value="${it.start}" onchange="set('labels.items.${i}.start',+this.value)"></div>
        <div class="col"><label>Tắt lúc</label><input type="number" step="0.05" value="${it.end}" onchange="set('labels.items.${i}.end',+this.value)"></div></div>
      <div class="fld"><label>Màu nền</label>${swatches(it.color, `labels.items.${i}.color`, META.pastels.concat(['#FFFFFF']))}</div>
      <p class="hint">Kéo chữ trên màn hình xem trước để dời chỗ.</p>`;
  } else if(sel?.type === 'ov'){
    const it = E.overlays.find(x => x.id === sel.id); if(!it){ sel = null; return renderInsp(); }
    const i = E.overlays.indexOf(it);
    el.innerHTML = `<div class="row" style="margin-bottom:10px"><h3 class="grow" style="margin:0">${it.kind==='video'?'Video phủ':'Sticker / ảnh'}</h3><button class="danger sm" onclick="delSelected()">Xoá</button></div>
      <div class="fld2"><div class="col"><label>Hiện lúc</label><input type="number" step="0.05" value="${it.start}" onchange="set('overlays.${i}.start',+this.value)"></div>
        <div class="col"><label>Tắt lúc</label><input type="number" step="0.05" value="${it.end}" onchange="set('overlays.${i}.end',+this.value)"></div></div>
      ${slider('Cỡ','overlays.'+i+'.w',it.w,.04,1.2,.01,'',.3)}${slider('Xoay','overlays.'+i+'.rot',it.rot||0,-180,180,1,'°',0)}`;
  } else if(sel?.type === 'line'){
    const l = E.subtitles.lines.find(x => x.id === sel.id);
    el.innerHTML = l ? `<h3>Dòng phụ đề</h3><div class="fld"><textarea rows="3" oninput="editLine('${l.id}',this.value)">${esc(l.text)}</textarea></div>
      <p class="hint">Đổi cỡ, màu, font cho cả phụ đề ở mục Phụ đề bên trái.</p><button class="danger sm" onclick="delSelected()">Xoá dòng</button>` : '';
  } else {
    el.innerHTML = `<h3>Mẹo</h3><p class="hint">Bấm một cảnh trên timeline, hoặc bấm chữ / sticker trên màn hình xem trước để chỉnh chi tiết ở đây.</p>
      <div class="card"><div class="kv" style="grid-template-columns:70px 1fr;margin:0"><span class="muted">Cảnh</span><b>${E.scenes.length}</b><span class="muted">Dài</span><b>${totalDur().toFixed(1)}s</b><span class="muted">Gốc</span><b>${P.sources.reduce((a,s)=>a+s.duration,0).toFixed(1)}s</b><span class="muted">Đã bỏ</span><b>${(E.removed||[]).length} đoạn</b><span class="muted">AI</span><b>${E.ai_used?'Có đọc hiểu':'Không dùng'}</b></div></div>`;
  }
}
function sceneSet(k, key, v){
  const sc = E.scenes[k], s = srcOf(sc.src); commit('sc' + k + key);
  if(key === 'in') v = clamp(v, 0, sc.out - 0.1); if(key === 'out') v = clamp(v, sc.in + 0.1, s.duration);
  sc[key] = typeof v === 'number' ? r2(v) : v; changed({keepPane:true});
}

// ---------------------------------------------------------------- thanh trên cùng
async function renameProject(v){ await fetch(`/api/projects/${PID}`, {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name:v})}); }
async function saveStyle(){
  const name = prompt('Đặt tên cho phong cách edit của bạn (lần sau chọn kiểu này, app sẽ dựng y như vậy):', 'Phong cách của tôi');
  if(!name) return; await saveNow();
  const r = await fetch('/api/styles', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({project:PID, name})});
  toast(r.ok ? 'Đã lưu phong cách "' + name + '"' : 'Lỗi lưu phong cách');
}
async function openRestyle(){
  const opts = META.styles.map((s,i) => `${i+1}. ${s.name}`).join('\n');
  const a = prompt('Dựng lại theo kiểu nào? (gõ số)\nBản sửa tay hiện tại sẽ bị thay.\n\n' + opts); if(!a) return;
  const st = META.styles[+a - 1]; if(!st) return;
  await fetch(`/api/projects/${PID}/restyle`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({style:st.id})});
  dirty = false; location.href = '/';
}
async function exportVideo(){
  pause(); await saveNow();
  await fetch(`/api/projects/${PID}/render`, {method:'POST'});
  $('#busy').classList.add('show');
  const poll = async () => {
    const p = await (await fetch(`/api/projects/${PID}`)).json();
    $('#busyBar').style.width = Math.round((p.progress || 0) * 100) + '%';
    $('#busyTxt').textContent = (p.message || 'Đang xuất') + '… ' + Math.round((p.progress||0)*100) + '%';
    if(p.status === 'xong' || p.status === 'loi'){
      $('#busy').classList.remove('show');
      P.versions = p.versions; updateTop();
      if(p.status === 'loi') alert('Lỗi khi xuất:\n' + p.message); else { tab = 'result'; renderPane(); toast('Đã xuất xong v' + p.versions.length); }
      return;
    }
    setTimeout(poll, 1000);
  };
  setTimeout(poll, 800);
}
function updateTop(){
  const vs = P.versions || [];
  $('#expBtn').textContent = 'Xuất v' + (vs.length + 1);
  const v = vs[vs.length - 1];
  $('#dlBtn').disabled = !v; $('#dlBtn').textContent = v ? '⬇ Tải về v' + v.v : '⬇ Tải về';
  $('#dlBtn').onclick = () => v && (location.href = `/download/${PID}/${encodeURIComponent(v.file)}`);
}
function showHelp(){ $('#mhelp').classList.add('show'); }

// ---------------------------------------------------------------- phím tắt
document.addEventListener('keydown', e => {
  const inField = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
  if((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's'){ e.preventDefault(); saveNow(); return; }
  if(inField) return;
  if(e.key === ' '){ e.preventDefault(); togglePlay(); }
  else if((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z'){ e.preventDefault(); e.shiftKey ? redo() : undo(); }
  else if((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y'){ e.preventDefault(); redo(); }
  else if((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b'){ e.preventDefault(); splitAt(); }
  else if(e.key === 'Delete' || e.key === 'Backspace'){ e.preventDefault(); delSelected(); }
  else if(e.key === 'ArrowLeft'){ seek(T - 0.1); } else if(e.key === 'ArrowRight'){ seek(T + 0.1); }
});

// ---------------------------------------------------------------- khởi động
async function init(){
  if(!PID){ location.href = '/'; return; }
  [META, P] = await Promise.all([fetch('/api/meta').then(r => r.json()), fetch('/api/projects/' + PID).then(r => r.json())]);
  if(!P.edit){ document.body.innerHTML = '<p style="padding:40px">Video chưa dựng xong lần đầu. <a href="/">Về trang chính</a></p>'; return; }
  AN = await fetch(`/api/projects/${PID}/analysis`).then(r => r.json()).catch(() => ({}));
  E = P.edit;
  E.overlays ||= []; E.removed ||= []; E.labels.items ||= []; E.subtitles.lines ||= []; E.title.lines ||= []; E.outro ||= {enabled:false, text:'bye bye!'};
  $('#pname').value = P.name; $('#pstyle').textContent = P.style_name; document.title = P.name + ' · Xưởng Editor';
  updateTop();
  computeLayout(); computeSubs();
  await document.fonts.ready;
  renderTabs(); renderPane(); resizeStage(); renderInsp();
  loadSrcAssets();
  requestAnimationFrame(() => { fitZoom(); seek(0); });
  $('#saved').textContent = '✓ Đã lưu';
  requestAnimationFrame(tick);
}
init();
