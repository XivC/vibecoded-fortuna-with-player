'use strict';

// ─────────────────────────────────────────────────────────────────────────────
// Constants
// ─────────────────────────────────────────────────────────────────────────────

const SECTOR_COLORS = [
  '#E63946', '#2196F3', '#4CAF50', '#FF9800', '#9C27B0',
  '#00BCD4', '#F44336', '#3F51B5', '#009688', '#FF5722',
  '#8E24AA', '#039BE5', '#43A047', '#FB8C00', '#E53935',
  '#1E88E5', '#00897B', '#7B1FA2',
];

const SPIN_DURATION_MS = 7_000;

function extractYtId(url) {
  if (!url) return null;
  const patterns = [
    /[?&]v=([^&#\n]+)/,
    /youtu\.be\/([^?&#\n]+)/,
    /embed\/([^?&#\n]+)/,
    /shorts\/([^?&#\n]+)/,
  ];
  for (const p of patterns) {
    const m = url.match(p);
    if (m) return m[1].trim();
  }
  return null;
}

function isYoutubeUrl(url) {
  return /youtube\.com|youtu\.be/i.test(url || '');
}

/** Участвует ли позиция в серверной предзагрузке «Скачать все». */
function songNeedsPreloadDownload(song) {
  if (!song.url) return false;
  const embed = song.playback === 'embed';
  if (embed && isYoutubeUrl(song.url)) return false;
  return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// State
// ─────────────────────────────────────────────────────────────────────────────

/** @type {{ id: number, name: string, url: string, weight: number, playback: string }[]} */
let songs    = [];
let nextId   = 1;
let spinCount = 1;
let isSpinning = false;

// ─────────────────────────────────────────────────────────────────────────────
// FortuneWheel
// ─────────────────────────────────────────────────────────────────────────────

class FortuneWheel {
  /**
   * @param {HTMLCanvasElement} canvas
   */
  constructor(canvas) {
    this.canvas  = canvas;
    this.ctx     = canvas.getContext('2d');
    /** @type {{ name: string, weight: number, color: string }[]} */
    this.entries  = [];
    /** Current wheel rotation in degrees CW from 12-o'clock. */
    this.rotation = 0;
    this.isSpinning = false;

    /** Callback invoked when spin animation completes. */
    this.onFinish = null;

    this._animFrom  = 0;
    this._animTotal = 0;
    this._animStart = null;
  }

  // ── public ────────────────────────────────────────────────────────────────

  /**
   * Load new song entries into the wheel.
   * @param {{ name: string, weight: number }[]} list
   * @param {boolean} [resetRotation=true]
   */
  setEntries(list, resetRotation = true) {
    this.entries = list.map((s, i) => ({
      name:   s.name,
      weight: s.weight,
      color:  SECTOR_COLORS[i % SECTOR_COLORS.length],
    }));
    if (resetRotation) this.rotation = 0;
    this.draw();
  }

  /**
   * Begin a spin that will stop with `winnerIdx` sector at the pointer.
   * @param {number} winnerIdx
   */
  startSpinToWinner(winnerIdx) {
    const total = this.entries.reduce((s, e) => s + e.weight, 0);

    // midpoint of winning sector in wheel-coords (degrees CW from top)
    let offset = 0;
    for (let i = 0; i < winnerIdx; i++) {
      offset += (this.entries[i].weight / total) * 360;
    }
    const span      = (this.entries[winnerIdx].weight / total) * 360;
    const winnerMid = offset + span / 2;

    // Target wheel rotation such that pointer (0° = top) aligns with winnerMid:
    //   (winnerMid + wheel_rotation) ≡ 0  (mod 360)
    //   wheel_rotation = (360 − winnerMid) % 360
    const targetRot    = (360 - winnerMid) % 360;
    const currentMod   = ((this.rotation % 360) + 360) % 360;
    let   delta        = ((targetRot - currentMod) % 360 + 360) % 360;
    if (delta < 45) delta += 360;

    this._animFrom  = this.rotation;
    this._animTotal = (Math.floor(Math.random() * 4) + 6) * 360 + delta;
    this._animStart = null;
    this.isSpinning = true;

    requestAnimationFrame(t => this._animate(t));
  }

  draw() {
    const { canvas, ctx } = this;
    const W = canvas.width, H = canvas.height;
    const cx = W / 2, cy = H / 2;
    const r  = Math.min(W, H) / 2 - 46;

    ctx.clearRect(0, 0, W, H);

    if (this.entries.length < 2) {
      this._drawEmpty(cx, cy, r);
      this._drawPointer(cx, cy, r);
      return;
    }

    this._drawSectors(cx, cy, r);
    this._drawCenter(cx, cy);
    this._drawPointer(cx, cy, r);
  }

  // ── private ───────────────────────────────────────────────────────────────

  _drawSectors(cx, cy, r) {
    const ctx   = this.ctx;
    const total = this.entries.reduce((s, e) => s + e.weight, 0);

    // In canvas coords: 0 = right, CW positive.
    // Sector-0 start at top = −π/2, offset by wheel rotation.
    let startRad = (this.rotation - 90) * (Math.PI / 180);

    for (const entry of this.entries) {
      const spanRad = (entry.weight / total) * 2 * Math.PI;
      const endRad  = startRad + spanRad;

      // ── sector fill ───────────────────────────────────────────────────────
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, r, startRad, endRad);
      ctx.closePath();
      ctx.fillStyle   = entry.color;
      ctx.fill();
      ctx.strokeStyle = 'rgba(0,0,0,.22)';
      ctx.lineWidth   = 1;
      ctx.stroke();

      // ── sector label ──────────────────────────────────────────────────────
      const midRad  = startRad + spanRad / 2;
      const textR   = r * 0.63;
      const tx      = cx + textR * Math.cos(midRad);
      const ty      = cy + textR * Math.sin(midRad);

      // Flip text in left half so it never appears upside-down
      const midDeg   = midRad * (180 / Math.PI);
      const angleMod = ((midDeg % 360) + 360) % 360;
      const flip     = angleMod > 90 && angleMod < 270;
      const textRot  = midRad + (flip ? Math.PI : 0);

      const fontSize = Math.max(9, Math.min(14, Math.floor(190 / Math.max(this.entries.length, 1))));
      const maxChars = Math.max(5, Math.floor(r * 0.42 / Math.max(fontSize * 0.58, 1)));
      const disp     = entry.name.length > maxChars
        ? entry.name.slice(0, maxChars - 1) + '\u2026'
        : entry.name;

      ctx.save();
      ctx.translate(tx, ty);
      ctx.rotate(textRot);
      ctx.fillStyle     = 'rgba(255,255,255,.95)';
      ctx.font          = `bold ${fontSize}px 'Segoe UI', sans-serif`;
      ctx.textAlign     = 'center';
      ctx.textBaseline  = 'middle';
      ctx.shadowColor   = 'rgba(0,0,0,.55)';
      ctx.shadowBlur    = 3;
      ctx.fillText(disp, 0, 0);
      ctx.shadowBlur    = 0;
      ctx.restore();

      startRad = endRad;
    }

    // Outer rim
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(255,255,255,.12)';
    ctx.lineWidth   = 3;
    ctx.stroke();
  }

  _drawCenter(cx, cy) {
    const ctx = this.ctx;
    ctx.shadowColor = 'rgba(0,0,0,.6)';
    ctx.shadowBlur  = 12;

    ctx.beginPath();
    ctx.arc(cx, cy, 28, 0, Math.PI * 2);
    ctx.fillStyle = '#1a1a2e';
    ctx.fill();

    ctx.shadowBlur  = 0;
    ctx.strokeStyle = 'rgba(255,255,255,.25)';
    ctx.lineWidth   = 2;
    ctx.stroke();

    ctx.fillStyle    = '#FFD700';
    ctx.font         = '22px serif';
    ctx.textAlign    = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('\u266a', cx, cy + 1);   // ♪
  }

  _drawPointer(cx, cy, r) {
    const ctx   = this.ctx;
    const tipY  = cy - r + 14;
    const baseY = cy - r - 26;
    const hw    = 16;

    ctx.beginPath();
    ctx.moveTo(cx, tipY);
    ctx.lineTo(cx - hw, baseY);
    ctx.lineTo(cx + hw, baseY);
    ctx.closePath();

    ctx.fillStyle   = '#FFD700';
    ctx.fill();
    ctx.strokeStyle = '#B8860B';
    ctx.lineWidth   = 2;
    ctx.stroke();
  }

  _drawEmpty(cx, cy, r) {
    const ctx = this.ctx;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fillStyle   = '#1a1a2e';
    ctx.fill();
    ctx.strokeStyle = '#2d2d5e';
    ctx.lineWidth   = 3;
    ctx.stroke();

    ctx.fillStyle    = '#555588';
    ctx.font         = '14px Segoe UI, sans-serif';
    ctx.textAlign    = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('\u0414\u043e\u0431\u0430\u0432\u044c\u0442\u0435 \u043c\u0438\u043d\u0438\u043c\u0443\u043c 2 \u043f\u0435\u0441\u043d\u0438', cx, cy);
    // "Добавьте минимум 2 песни"
  }

  _animate(timestamp) {
    if (!this._animStart) this._animStart = timestamp;
    const elapsed = timestamp - this._animStart;
    const t       = Math.min(elapsed / SPIN_DURATION_MS, 1);
    const ease    = 1 - Math.pow(1 - t, 3);    // cubic ease-out

    this.rotation = this._animFrom + ease * this._animTotal;
    this.draw();

    if (t < 1) {
      requestAnimationFrame(ts => this._animate(ts));
    } else {
      this.isSpinning = false;
      const cb = this.onFinish;
      this.onFinish = null;
      if (cb) cb();
    }
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Playback: скачивание (HTMLAudio + /api/audio) и встраиваемый YouTube (IFrame API)
// ─────────────────────────────────────────────────────────────────────────────

/** @type {HTMLAudioElement|null} */
let currentAudio = null;

let ytPlayer = null;
let ytReady = false;

/** URL текущего видео во встраиваемом плеере (для fallback при ошибке). */
let _lastEmbedUrl = '';

/** Какой URL сейчас загружен в `currentAudio` (логический, не прокси). */
let _htmlAudioSourceUrl = null;

window.onYouTubeIframeAPIReady = function () {
  ytPlayer = new YT.Player('yt-player-el', {
    width: '100%',
    height: '100%',
    playerVars: {
      autoplay: 1,
      rel: 0,
      playsinline: 1,
    },
    events: {
      onReady: () => { ytReady = true; },
      onError: (e) => {
        const code = e.data;
        setStatus(
          `\u041e\u0448\u0438\u0431\u043a\u0430 \u0432\u0441\u0442\u0440\u0430\u0438\u0432\u0430\u043d\u0438\u044f (${code}). ` +
          `\u0412\u043e\u0441\u043f\u0440\u043e\u0438\u0437\u0432\u0435\u0434\u0435\u043d\u0438\u0435 \u0447\u0435\u0440\u0435\u0437 \u0441\u0435\u0440\u0432\u0435\u0440\u2026`,
        );
        hideYtPanel();
        try {
          ytPlayer.stopVideo();
        } catch (_) { /* empty */ }
        const fallback = _lastEmbedUrl;
        _lastEmbedUrl = '';
        if (fallback) playAudioDownload(fallback);
      },
    },
  });
};

function hideYtPanel() {
  const panel = document.getElementById('yt-panel');
  panel.classList.add('is-hidden');
  panel.setAttribute('aria-hidden', 'true');
}

function showYtPanel() {
  const panel = document.getElementById('yt-panel');
  panel.classList.remove('is-hidden');
  panel.setAttribute('aria-hidden', 'false');
}

function _audioSrcProxy(url) {
  const isMediaHost = /youtube\.com|youtu\.be|soundcloud\.com|vimeo\.com/i.test(url);
  return isMediaHost
    ? `/api/audio?url=${encodeURIComponent(url)}`
    : url;
}

function stopHtmlAudio() {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.src = '';
    currentAudio.removeAttribute('src');
    currentAudio.load();
    currentAudio = null;
  }
  _htmlAudioSourceUrl = null;
}

function stopYtPlayback() {
  hideYtPanel();
  _lastEmbedUrl = '';
  if (ytPlayer && ytReady) {
    try {
      ytPlayer.stopVideo();
    } catch (_) { /* empty */ }
  }
}

function stopAllMedia() {
  stopHtmlAudio();
  stopYtPlayback();
}

function preloadAudioDownload(url) {
  if (!url) return;
  stopHtmlAudio();
  stopYtPlayback();
  _htmlAudioSourceUrl = url;
  currentAudio = new Audio(_audioSrcProxy(url));
  currentAudio.preload = 'auto';
  currentAudio.addEventListener('error', _handleAudioError);
}

function playAudioDownload(url) {
  if (!url) return;
  hideYtPanel();
  _lastEmbedUrl = '';
  if (!currentAudio || _htmlAudioSourceUrl !== url) {
    stopHtmlAudio();
    _htmlAudioSourceUrl = url;
    currentAudio = new Audio(_audioSrcProxy(url));
    currentAudio.addEventListener('error', _handleAudioError);
  }
  currentAudio.play().catch(err =>
    setStatus(`\u041e\u0448\u0438\u0431\u043a\u0430 \u0432\u043e\u0441\u043f\u0440\u043e\u0438\u0437\u0432\u0435\u0434\u0435\u043d\u0438\u044f: ${err.message}`),
  );
}

function playYoutubeEmbed(url) {
  const id = extractYtId(url);
  if (!id) {
    setStatus(
      '\u041d\u0435 YouTube-URL \u2014 \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u0443\u0435\u0442\u0441\u044f \u0440\u0435\u0436\u0438\u043c \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0438',
    );
    playAudioDownload(url);
    return;
  }
  stopHtmlAudio();
  _lastEmbedUrl = url;
  showYtPanel();

  const tryLoad = () => {
    if (!ytReady || !ytPlayer) return false;
    ytPlayer.loadVideoById(id);
    if (typeof ytPlayer.playVideo === 'function') {
      ytPlayer.playVideo();
    }
    return true;
  };

  if (tryLoad()) return;

  const t0 = Date.now();
  const iv = setInterval(() => {
    if (tryLoad()) {
      clearInterval(iv);
    } else if (Date.now() - t0 > 20_000) {
      clearInterval(iv);
      setStatus('\u0422\u0430\u0439\u043c-\u0430\u0443\u0442 YouTube API');
      hideYtPanel();
      playAudioDownload(url);
    }
  }, 150);
}

function preloadForSong(song) {
  if (!song || !song.url) return;
  if (song.playback === 'embed' && isYoutubeUrl(song.url)) return;
  preloadAudioDownload(song.url);
}

function playSong(song) {
  if (!song || !song.url) return;
  if (song.playback === 'embed' && isYoutubeUrl(song.url)) {
    playYoutubeEmbed(song.url);
  } else {
    stopYtPlayback();
    playAudioDownload(song.url);
  }
}

function _handleAudioError() {
  const code = currentAudio?.error?.code;
  const msgs = {
    1: '\u0417\u0430\u0433\u0440\u0443\u0437\u043a\u0430 \u043f\u0440\u0435\u0440\u0432\u0430\u043d\u0430',
    2: '\u041e\u0448\u0438\u0431\u043a\u0430 \u0441\u0435\u0442\u0438',
    3: '\u041e\u0448\u0438\u0431\u043a\u0430 \u0434\u0435\u043a\u043e\u0434\u0438\u0440\u043e\u0432\u0430\u043d\u0438\u044f',
    4: '\u0424\u043e\u0440\u043c\u0430\u0442 \u043d\u0435 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u0438\u0432\u0430\u0435\u0442\u0441\u044f',
  };
  setStatus(`\u26a0 ${msgs[code] || '\u041d\u0435\u0438\u0437\u0432\u0435\u0441\u0442\u043d\u0430\u044f \u043e\u0448\u0438\u0431\u043a\u0430 \u0430\u0443\u0434\u0438\u043e'}`);
}

// ─────────────────────────────────────────────────────────────────────────────
// Spin logic (async/await — reads like a screenplay)
// ─────────────────────────────────────────────────────────────────────────────

/** Weighted random pick.  Returns index into `pool`. */
function pickWinner(pool) {
  const total = pool.reduce((s, e) => s + e.weight, 0);
  const r     = Math.random() * total;
  let acc = 0;
  for (let i = 0; i < pool.length; i++) {
    acc += pool[i].weight;
    if (r <= acc) return i;
  }
  return pool.length - 1;
}

/** Returns a Promise resolved when the wheel animation finishes. */
function spinAndWait(winnerIdx) {
  return new Promise(resolve => {
    wheel.onFinish = resolve;
    wheel.startSpinToWinner(winnerIdx);
  });
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function runBatch() {
  if (isSpinning || songs.length < 2) return;

  isSpinning = true;
  updateControls();
  hideResult();
  stopAllMedia();

  const total   = Math.min(spinCount, songs.length);
  const pool    = songs.map(s => ({ ...s }));   // shallow copy
  const results = [];

  for (let i = 0; i < total; i++) {
    // Handle degenerate case: only one song left in pool
    if (pool.length === 1) {
      const winner = pool[0];
      results.push(winner);
      pool.splice(0, 1);
      if (winner.url) preloadForSong(winner);
      await sleep(600);
      showResult(winner.name, i + 1, total, winner.url);
      playSong(winner);
      if (i < total - 1) await sleep(2200);
      continue;
    }

    wheel.setEntries(pool, /* resetRotation= */ true);
    setStatus(`Вращение\u2026 (${i + 1} \u0438\u0437 ${total})`);  // "Вращение… (N из M)"

    const winnerIdx = pickWinner(pool);
    await spinAndWait(winnerIdx);    // 7 s spin

    const winner = pool[winnerIdx];

    // Start buffering audio immediately while the 1-second pause ticks down.
    // This gives the server time to run yt-dlp before we actually play.
    if (winner.url) preloadForSong(winner);

    await sleep(1000);               // 1 s dramatic pause

    showResult(winner.name, i + 1, total, winner.url);
    playSong(winner);

    results.push(winner);
    pool.splice(winnerIdx, 1);

    if (i < total - 1 && pool.length >= 1) {
      setStatus('\u0421\u043b\u0435\u0434\u0443\u044e\u0449\u0438\u0439 \u0437\u0430\u043f\u0443\u0441\u043a \u0447\u0435\u0440\u0435\u0437 2 \u0441\u0435\u043a\u2026');
      // "Следующий запуск через 2 сек…"
      await sleep(2200);
    }
  }

  // ── Final summary ────────────────────────────────────────────────────────
  if (total > 1) {
    showResultMulti(results);
  }

  const names = results.map(s => s.name).join(', ');
  setStatus(`\u0413\u043e\u0442\u043e\u0432\u043e! \u0412\u044b\u0431\u0440\u0430\u043d\u043e: ${names}`);
  // "Готово! Выбрано: …"

  // Restore full list on wheel
  wheel.setEntries(songs, true);

  isSpinning = false;
  updateControls();
}

// ─────────────────────────────────────────────────────────────────────────────
// Song management
// ─────────────────────────────────────────────────────────────────────────────

function addSong(name, url) {
  name = name.trim();
  url  = url.trim();
  if (!name) return false;

  const playbackEl = document.getElementById('def-playback-embed');
  const playback   = playbackEl && playbackEl.checked ? 'embed' : 'download';

  songs.push({ id: nextId++, name, url, weight: 1, playback });
  saveToStorage();
  refreshAll();
  return true;
}

function updateSongPlayback(id, playback) {
  const s = songs.find(x => x.id === id);
  if (!s) return;
  if (playback !== 'embed' && playback !== 'download') return;
  s.playback = playback;
  saveToStorage();
}

function deleteSong(id) {
  songs = songs.filter(s => s.id !== id);
  saveToStorage();
  refreshAll();
}

function updateSongWeight(id, weight) {
  const s = songs.find(s => s.id === id);
  if (s) {
    s.weight = Math.max(1, Math.min(100, Math.round(weight)));
    saveToStorage();
    if (!isSpinning) wheel.setEntries(songs, false);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Rendering
// ─────────────────────────────────────────────────────────────────────────────

function renderSongList() {
  const container = document.getElementById('song-list');
  document.getElementById('song-count').textContent = songs.length;

  if (!songs.length) {
    container.innerHTML = '<div class="empty-hint">\u0421\u043f\u0438\u0441\u043e\u043a \u043f\u0443\u0441\u0442</div>';
    return;
  }

  container.innerHTML = '';
  songs.forEach((song, i) => {
    const color = SECTOR_COLORS[i % SECTOR_COLORS.length];
    const pb    = song.playback === 'embed' ? 'embed' : 'download';
    const row   = document.createElement('div');
    row.className = 'song-row';
    row.innerHTML = `
      <span class="song-dot" style="color:${color}">&#9679;</span>
      <span class="song-name" title="${esc(song.name)}">${esc(song.name)}</span>
      <span class="song-url"  title="${esc(song.url)}">${esc(song.url || '\u2014')}</span>
      <select class="playback-select" data-id="${song.id}"
        title="\u0420\u0435\u0436\u0438\u043c: \u0441\u0435\u0440\u0432\u0435\u0440 (\u0441\u043a\u0430\u0447\u0438\u0432\u0430\u043d\u0438\u0435) \u0438\u043b\u0438 \u0432\u0441\u0442\u0440\u0430\u0438\u0432\u0430\u0435\u043c\u044b\u0439 YouTube">
        <option value="download" ${pb === 'download' ? 'selected' : ''}>
          \u0421\u043a\u0430\u0447\u0438\u0432\u0430\u043d\u0438\u0435
        </option>
        <option value="embed" ${pb === 'embed' ? 'selected' : ''}>
          YouTube
        </option>
      </select>
      <span class="weight-label">\u0412\u0435\u0441</span>
      <input class="weight-input" type="number" min="1" max="100"
             value="${song.weight}" data-id="${song.id}" />
      <button class="btn-delete" data-id="${song.id}" title="\u0423\u0434\u0430\u043b\u0438\u0442\u044c">&times;</button>
    `;
    container.appendChild(row);
  });

  container.querySelectorAll('.playback-select').forEach(sel =>
    sel.addEventListener('change', () => updateSongPlayback(+sel.dataset.id, sel.value)),
  );

  container.querySelectorAll('.btn-delete').forEach(btn =>
    btn.addEventListener('click', () => deleteSong(+btn.dataset.id))
  );
  container.querySelectorAll('.weight-input').forEach(inp =>
    inp.addEventListener('change', () => updateSongWeight(+inp.dataset.id, +inp.value))
  );
}

function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/** Экранирование для значения HTML-атрибута (например href). */
function escAttr(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function isHttpUrl(url) {
  return /^https?:\/\//i.test(String(url || '').trim());
}

function showResult(text, spinNum, total, url) {
  const el        = document.getElementById('result-label');
  const container = document.getElementById('result-container');

  const display = (total != null && total > 1 && spinNum != null)
    ? `${spinNum}.\u00a0${text}`
    : text;

  const u = url && String(url).trim();
  if (u && isHttpUrl(u)) {
    el.innerHTML =
      `<a class="result-link" href="${escAttr(u)}" target="_blank" rel="noopener noreferrer">` +
      `${esc(display)}</a>`;
  } else {
    el.textContent = display;
  }

  el.style.whiteSpace = '';
  el.style.fontSize   = '';

  container.classList.add('visible');
  el.classList.remove('pop');
  void el.offsetWidth;
  el.classList.add('pop');
}

function showResultMulti(songList) {
  const el        = document.getElementById('result-label');
  const container = document.getElementById('result-container');

  const parts = songList.map((s, i) => {
    const prefix = `${i + 1}.\u00a0`;
    const name   = esc(s.name);
    const u      = s.url && String(s.url).trim();
    if (u && isHttpUrl(u)) {
      return `${prefix}<a class="result-link" href="${escAttr(u)}" target="_blank" rel="noopener noreferrer">${name}</a>`;
    }
    return `${prefix}${name}`;
  });
  el.innerHTML      = parts.join('<br>');
  el.style.whiteSpace = '';
  el.style.fontSize   = songList.length > 3 ? '15px' : '';

  container.classList.add('visible');
  el.classList.remove('pop');
  void el.offsetWidth;
  el.classList.add('pop');
}

function hideResult() {
  document.getElementById('result-container').classList.remove('visible');
  const el = document.getElementById('result-label');
  el.innerHTML = '';
  el.textContent = '';
  el.style.whiteSpace = '';
  el.style.fontSize   = '';
}

function setStatus(text) {
  document.getElementById('status-label').textContent = text;
}

function updateControls() {
  const startBtn = document.getElementById('btn-start');
  const canSpin  = songs.length >= 2 && !isSpinning;
  startBtn.disabled = !canSpin;
  startBtn.textContent = isSpinning
    ? '\u23f3\u00a0\u0412\u0440\u0430\u0449\u0435\u043d\u0438\u0435\u2026'  // "⏳ Вращение…"
    : '\u25b6\u00a0\u0421\u0422\u0410\u0420\u0422';                          // "▶ СТАРТ"

  const outInp = document.getElementById('inp-out-count');
  outInp.max = Math.max(1, songs.length);
}

function updateOutHint() {
  const n    = spinCount;
  const word = n === 1 ? '\u0440\u0430\u0437' :
               n >= 2 && n <= 4 ? '\u0440\u0430\u0437\u0430' : '\u0440\u0430\u0437';
  document.getElementById('out-hint').textContent =
    `\u041a\u043e\u043b\u0435\u0441\u043e \u043f\u0440\u043e\u043a\u0440\u0443\u0442\u0438\u0442\u0441\u044f ${n} ${word}`;
  // "Колесо прокрутится N раз(а)"
}

function refreshAll() {
  renderSongList();
  updateControls();
  _refreshPreloadBtn();
  if (!isSpinning) wheel.setEntries(songs, true);
}

// ─────────────────────────────────────────────────────────────────────────────
// Preload / download-all
// ─────────────────────────────────────────────────────────────────────────────

/** URLs successfully cached server-side during this session. */
const _cachedUrls = new Set();

let _preloadJobId   = null;
let _preloadTimer   = null;
let _preloadRunning = false;

async function downloadAll() {
  if (_preloadRunning) return;

  const urlSongs = songs.filter(s => s.url && songNeedsPreloadDownload(s));
  if (!urlSongs.length) return;

  _preloadRunning = true;
  _setPreloadBtn('loading', '\u23f3\u00a0\u0417\u0430\u0433\u0440\u0443\u0437\u043a\u0430\u2026');
  _showProgressPanel(true);
  _renderProgressItems(urlSongs.map(s => ({ url: s.url, status: 'pending', error: '' })));

  try {
    const res  = await fetch('/api/cache/start', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ urls: urlSongs.map(s => s.url) }),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    _preloadJobId = data.job_id;
    _preloadTimer = setInterval(_pollPreload, 700);
  } catch (err) {
    _preloadRunning = false;
    _setPreloadBtn('error', `\u26a0\u00a0${err.message}`);
  }
}

async function _pollPreload() {
  if (!_preloadJobId) return;
  try {
    const res = await fetch(`/api/cache/status?job_id=${_preloadJobId}`);
    const job = await res.json();
    if (job.error) { _finishPreload(null); return; }

    _updateProgressBar(job);

    if (job.done >= job.total) {
      clearInterval(_preloadTimer);
      _preloadTimer = null;
      _finishPreload(job);
    }
  } catch (_) { /* keep polling on transient error */ }
}

function _finishPreload(job) {
  _preloadRunning = false;

  if (!job) {
    _setPreloadBtn('error', '\u26a0\u00a0\u041e\u0448\u0438\u0431\u043a\u0430 \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0438');
    return;
  }

  for (const it of job.items) {
    if (it.status === 'done') _cachedUrls.add(it.url);
  }

  const ok  = job.total - job.errors;
  const bad = job.errors;
  if (bad === 0) {
    _setPreloadBtn('done', `\u2713\u00a0\u0412\u0441\u0451 \u0437\u0430\u0433\u0440\u0443\u0436\u0435\u043d\u043e\u00a0(${ok})`);
  } else {
    _setPreloadBtn('done',
      `\u2713\u00a0${ok}\u00a0/\u00a0${job.total}\u00a0(\u043e\u0448\u0438\u0431\u043e\u043a:\u00a0${bad})`);
  }
}

// ── Progress UI helpers ──────────────────────────────────────────────────────

function _setPreloadBtn(state, label) {
  const btn   = document.getElementById('btn-preload');
  btn.textContent = label;
  btn.className   = `btn btn-preload${state ? ' ' + state : ''}`;
  btn.disabled    = (state === 'loading');
}

function _showProgressPanel(show) {
  document.getElementById('preload-progress').style.display = show ? 'flex' : 'none';
}

function _updateProgressBar(job) {
  const pct = job.total > 0 ? Math.round((job.done / job.total) * 100) : 0;
  document.getElementById('prog-fill').style.width = pct + '%';
  const errNote = job.errors > 0
    ? `, \u043e\u0448\u0438\u0431\u043e\u043a:\u00a0${job.errors}` : '';
  document.getElementById('prog-summary').textContent =
    `${job.done}\u00a0/\u00a0${job.total}${errNote}`;
  _renderProgressItems(job.items);
}

function _renderProgressItems(items) {
  const ICONS = { pending: '\u00b7', downloading: '\u2193', done: '\u2713', error: '\u2717' };
  const container = document.getElementById('prog-items');
  container.innerHTML = '';

  for (const it of items) {
    const song = songs.find(s => s.url === it.url);
    const name = song ? song.name : it.url;

    const row    = document.createElement('div');
    row.className = `prog-item prog-item--${it.status}`;

    const iconEl = document.createElement('span');
    iconEl.className   = 'prog-icon';
    iconEl.textContent = ICONS[it.status] || '?';

    const nameEl = document.createElement('span');
    nameEl.className   = 'prog-name';
    nameEl.title       = name;
    nameEl.textContent = name;

    row.appendChild(iconEl);
    row.appendChild(nameEl);

    if (it.error) {
      const errEl = document.createElement('span');
      errEl.className   = 'prog-err';
      errEl.title       = it.error;
      errEl.textContent = it.error;
      row.appendChild(errEl);
    }

    container.appendChild(row);
  }
}

function _refreshPreloadBtn() {
  const btn = document.getElementById('btn-preload');
  if (_preloadRunning) return;

  const hasUrls = songs.some(s => s.url && songNeedsPreloadDownload(s));
  btn.disabled = !hasUrls;

  if (!hasUrls) {
    btn.className   = 'btn btn-preload';
    btn.textContent = '\u2193\u00a0\u0421\u043a\u0430\u0447\u0430\u0442\u044c \u0432\u0441\u0435 \u043f\u0435\u0441\u043d\u0438';
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// LocalStorage persistence
// ─────────────────────────────────────────────────────────────────────────────

const LS_KEY_SONGS  = 'mf_songs';
const LS_KEY_ID     = 'mf_nextId';
const LS_KEY_COUNT  = 'mf_spinCount';

function saveToStorage() {
  try {
    localStorage.setItem(LS_KEY_SONGS, JSON.stringify(songs));
    localStorage.setItem(LS_KEY_ID,    String(nextId));
    localStorage.setItem(LS_KEY_COUNT, String(spinCount));
  } catch (_) {}
}

function loadFromStorage() {
  try {
    const raw = localStorage.getItem(LS_KEY_SONGS);
    if (raw) {
      songs = JSON.parse(raw);
      for (const s of songs) {
        if (s.playback !== 'embed' && s.playback !== 'download') {
          s.playback = 'download';
        }
        if (typeof s.weight !== 'number' || Number.isNaN(s.weight)) {
          s.weight = 1;
        }
      }
      nextId = parseInt(localStorage.getItem(LS_KEY_ID) || '1', 10);
      spinCount = parseInt(localStorage.getItem(LS_KEY_COUNT) || '1', 10);
    }
  } catch (_) { /* empty */ }
}

// ─────────────────────────────────────────────────────────────────────────────
// Canvas resize (responsive)
// ─────────────────────────────────────────────────────────────────────────────

/** @type {FortuneWheel} */
let wheel;

function initCanvas() {
  const canvas  = document.getElementById('wheel-canvas');
  const wrapper = canvas.parentElement;
  wheel = new FortuneWheel(canvas);

  function resize() {
    const size = Math.min(wrapper.clientWidth, wrapper.clientHeight, 520);
    if (size < 1) return;
    canvas.width  = size;
    canvas.height = size;
    wheel.draw();
  }

  const ro = new ResizeObserver(resize);
  ro.observe(wrapper);
  resize();
}

// ─────────────────────────────────────────────────────────────────────────────
// Initialisation
// ─────────────────────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  loadFromStorage();
  initCanvas();

  wheel.setEntries(songs, true);
  renderSongList();
  updateControls();
  updateOutHint();
  _refreshPreloadBtn();

  // ── Add song ──────────────────────────────────────────────────────────────
  const inpName = document.getElementById('inp-name');
  const inpUrl  = document.getElementById('inp-url');

  document.getElementById('btn-add').addEventListener('click', () => {
    if (addSong(inpName.value, inpUrl.value)) {
      inpName.value = '';
      inpUrl.value  = '';
      inpName.focus();
    } else {
      inpName.classList.add('error');
      setTimeout(() => inpName.classList.remove('error'), 650);
    }
  });

  [inpName, inpUrl].forEach(inp =>
    inp.addEventListener('keydown', e => {
      if (e.key === 'Enter') document.getElementById('btn-add').click();
    })
  );

  // ── Output count ──────────────────────────────────────────────────────────
  document.getElementById('inp-out-count').addEventListener('input', e => {
    const raw  = parseInt(e.target.value, 10);
    spinCount  = Math.max(1, Math.min(isNaN(raw) ? 1 : raw, Math.max(1, songs.length)));
    e.target.value = spinCount;
    saveToStorage();
    updateOutHint();
  });
  document.getElementById('inp-out-count').value = spinCount;

  // ── Preload ───────────────────────────────────────────────────────────────
  document.getElementById('btn-preload').addEventListener('click', downloadAll);

  // ── Start ─────────────────────────────────────────────────────────────────
  document.getElementById('btn-start').addEventListener('click', () => {
    runBatch();
  });

  setStatus('');
});
