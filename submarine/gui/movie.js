// A fixed-size portrait composition. Only the private offline worker loads this file.
// Both time and data come from the recording. No animations depend on wall time.
(() => {
  'use strict';
  const { W, backdrop, sub, color } = SeaMap.paint;
  const canvas = document.createElement('canvas');
  canvas.width = 720;
  canvas.height = 1280;
  const c = canvas.getContext('2d', { alpha: false, willReadFrequently: true });
  const ink = [color.aqua, color.red],
    dim = '#a1bdcd',
    white = '#e8f6fd';
  const x = 46,
    y = 246,
    cell = 31,
    size = cell * 21;
  let job, d, base, background, lang, fleet;
  const local = (cn, hk, en) => (lang.startsWith('en') ? en : lang === 'zh-HK' ? hk : cn);
  const stamp = (tick) =>
    [Math.floor(tick / d.hz / 60), Math.floor((tick / d.hz) % 60)]
      .map((n) => String(n).padStart(2, '0'))
      .join(':');

  function label(text, px, py, height, fill, width, weight = 500, align = 'left', mono = false) {
    c.font =
      weight +
      ' ' +
      height +
      'px ' +
      (mono ? 'Menlo,monospace' : 'system-ui,"PingFang SC","Noto Sans CJK SC",sans-serif');
    c.textAlign = align;
    c.textBaseline = 'middle';
    c.fillStyle = fill;
    // Names and translated captions can be longer than a line. Never stretch letters.
    text = String(text).slice(0, 128);
    let end = text.length;
    while (end > 0 && c.measureText(text).width > width) text = text.slice(0, --end) + '…';
    c.fillText(text, px, py);
  }

  function prepare(opts) {
    job = opts;
    d = opts.data;
    lang = opts.lang;
    base = backdrop(d, 1260);
    fleet = opts.fleet ? FleetMovie.scene(job, { c, local, stamp, label, dim, white }) : null;
    const gradient = c.createLinearGradient(0, 0, 0, 1280);
    gradient.addColorStop(0, '#112e40');
    gradient.addColorStop(0.24, '#071b2c');
    gradient.addColorStop(1, '#071322');
    c.fillStyle = gradient;
    c.fillRect(0, 0, 720, 1280);
    c.lineCap = c.lineJoin = 'round';
    c.lineWidth = 4;
    c.strokeStyle = ink[0];
    c.beginPath();
    for (const [i, dy] of [0, 0, 9, -17, 12, -6, 0, 0].entries()) c.lineTo(23 + i * 6, 49 + dy);
    c.stroke();
    label('SUBMARINE', 80, 47, 30, white, 220, 800);
    label('#' + d.seed, 279, 48, 20, dim, 100, 500, 'left', true);
    label('/ ' + stamp(d.duration), 697, 47, 23, dim, 112, 500, 'right', true);
    for (let i = 0; i < 21; i++) {
      const delta = cell * (i + 0.5);
      label(String.fromCharCode(65 + i), x + delta, y - 16, 18, dim, 28, 600, 'center', true);
      label(String(i + 1), x - 20, y + delta, 17, dim, 28, 600, 'center', true);
    }
    c.strokeStyle = '#507b95';
    c.lineWidth = 2;
    c.strokeRect(x - 1, y - 1, size + 2, size + 2);
    for (let i = 0; !fleet && i < 2; i++) {
      const left = 22 + 345 * i;
      c.fillStyle = i ? '#302b36' : '#103b45';
      c.fillRect(left, 85, 331, 122);
      c.fillStyle = ink[i];
      c.fillRect(left, 85, 4, 122);
      sub(c, [left + 37, 110], i ? 270 : 90, !!i);
      const side = local(['我方', '敌方'], ['我方', '敵方'], ['You', 'Rival'])[i];
      label(side + ' · ' + d.styles[i], left + 68, 109, 24, ink[i], 249, 650);
    }
    background = document.createElement('canvas');
    background.width = canvas.width;
    background.height = canvas.height;
    background.getContext('2d').drawImage(canvas, 0, 0);
  }

  function boat(b, i, t) {
    const left = 40 + 345 * i;
    const pos = String.fromCharCode(65 + b.pos[0]) + (b.pos[1] + 1);
    const ammo = d.ammoCapacity ? b.ammo : '∞';
    const hull = local('艇体', '艇體', 'Hull') + ' ' + b.hp;
    label(pos, left, 145, 23, white, 57, 650, 'left', true);
    label(hull, left + 74, 145, 22, white, 98, 600);
    label(local('备弹', '備彈', 'Ammo') + ' ' + ammo, left + 191, 145, 22, white, 110, 600);
    let activity = b.activity;
    if (activity === '待命') activity = local('待命', '待命', 'Standing by');
    if (activity === '遭鱼雷命中') activity = local('遭鱼雷命中', '遭魚雷命中', 'Hit by a torpedo');
    if (!b.hp) activity = local('已沉没', '已沉沒', 'Sunk');
    else if (b.surface != null) {
      const seconds = Math.ceil((d.refillTicks + b.surface - t) / d.hz);
      activity = local('上浮补给', '上浮補給', 'Resupplying') + ' · ' + seconds + 's';
    }
    label(activity, left, 181, activity.length > 26 ? 17 : 21, '#c4dbe9', 298);
  }

  // Keep words and coordinates intact in both Latin and Chinese commentary.
  function paragraph(text) {
    let lines, h;
    for (h = 28; h >= 21; h--) {
      c.font = '500 ' + h + 'px system-ui,"PingFang SC","Noto Sans CJK SC",sans-serif';
      lines = [''];
      for (const word of text.match(/(?:[a-zA-Z0-9.’°'-]+|.)[。，、！？；：,.!?]*/gu) || []) {
        const last = lines.length - 1;
        if (lines[last] && c.measureText(lines[last] + word).width > 651) {
          lines.push(word.trimStart());
        } else lines[last] += word;
      }
      if (lines.length * (h + 11) <= 196) break;
    }
    for (let i = 0; i < lines.length && i < 6; i++)
      label(lines[i], 31, 1051 + (h + 11) * i, h, '#d0e5ef', 657);
  }

  function draw(t) {
    c.drawImage(background, 0, 0);
    const state = fleet ? d.frames[Math.floor(t)] : ReplayFilm.frame(d, t);
    c.save();
    c.translate(x, y);
    c.scale(size / W, size / W);
    c.beginPath();
    c.rect(0, 0, W, W);
    c.clip();
    if (fleet) fleet.chart(base, state, t);
    else ReplayFilm.render(c, base, d, t, state);
    c.restore();
    if (fleet) fleet.panel(state, t);
    else state.boats.forEach((b, i) => boat(b, i, t));
    label(stamp(t), 582, 47, 35, white, 116, 700, 'right', true);

    const done = t >= d.duration;
    const result = done ? (fleet ? local('终局', '終局', 'Final') : d.title) : job.speed + '×';
    label(result, 453, 47, 19, done ? color.gold : ink[0], 77, 700, 'right');
    c.fillStyle = '#23425b';
    c.fillRect(24, 932, 672, 5);
    c.fillStyle = ink[0];
    c.fillRect(24, 932, (672 * t) / d.duration, 5);
    let moment;
    for (const m of fleet?.marks || d.moments) {
      c.fillStyle = color.gold;
      c.fillRect(22 + (672 * m.tick) / d.duration, 927, 4, 15);
      if (m.tick <= t) moment = m;
    }
    if (fleet) return;
    const heading = moment?.title || local('双艇回放', '雙艇回放', 'Duel replay');
    const text =
      moment?.text ||
      local(
        '青线是我方航迹，红线是敌方航迹。扫描时，海图会标出回波来自潜艇还是礁石。',
        '青線是我方航跡，紅線是敵方航跡。掃描時，海圖會標出回波來自潛艇還是礁石。',
        'Follow your cyan trail and the rival’s red trail. Sonar marks each echo as a submarine or a reef.',
      );
    label(heading, 30, 992, 37, white, 524, 700);
    label(moment ? stamp(moment.tick) : '21×21', 690, 993, 25, color.gold, 133, 600, 'right', true);
    paragraph(text);
  }

  function batch(start) {
    const images = [];
    for (let i = start; i < start + 8 && i <= job.frames; i++) {
      draw(Math.min(d.duration, (i * d.hz * job.speed) / job.fps));
      images.push(canvas.toDataURL('image/jpeg', 0.95).split(',')[1]);
    }
    return images;
  }

  function binary(bytes) {
    const blocks = [];
    for (let i = 0; i < bytes.length; i += 16384)
      blocks.push(String.fromCharCode(...bytes.subarray(i, i + 16384)));
    return blocks.join('');
  }

  // Encode next to the canvas where supported. Baseline has no reordered B-frames.
  // Return null if the browser lacks an H.264 encoder so FFmpeg can do this work.
  async function avc() {
    if (!window.VideoEncoder) return null;
    const cfg = {
      codec: 'avc1.42e01f',
      width: canvas.width,
      height: canvas.height,
      bitrate: 3000000,
      framerate: job.fps,
      avc: { format: 'annexb' },
    };
    if (!(await VideoEncoder.isConfigSupported(cfg)).supported) return null;
    const chunks = [];
    const encoder = new VideoEncoder({
      output(chunk) {
        const bytes = new Uint8Array(chunk.byteLength);
        chunk.copyTo(bytes);
        chunks.push(binary(bytes));
      },
      error() {
        /* flush rejects and selects the software fallback */
      },
    });
    const total = job.frames + job.hold * job.fps;
    try {
      encoder.configure(cfg);
      for (let i = 0; i < total; i++) {
        if (i <= job.frames) draw(Math.min(d.duration, (i * d.hz * job.speed) / job.fps));
        const frame = new VideoFrame(canvas, { timestamp: Math.round((i * 1e6) / job.fps) });
        try {
          encoder.encode(frame, { keyFrame: i % (2 * job.fps) === 0 });
        } finally {
          frame.close();
        }
        // Back pressure bounds the number of live full-size canvas copies.
        if (encoder.encodeQueueSize >= 12) await encoder.flush();
      }
      await encoder.flush();
      return chunks.length === total ? btoa(chunks.join('')) : null;
    } catch {
      return null;
    } finally {
      if (encoder.state !== 'closed') encoder.close();
    }
  }

  async function audio() {
    const rate = 48000;
    const seconds = job.frames / job.fps + job.hold;
    const ctx = new OfflineAudioContext(2, Math.round(rate * seconds), rate);
    const buffers = new Map();
    function play(kind, time, col, level) {
      if (!buffers.has(kind)) buffers.set(kind, SubAudio.synth(ctx, kind));
      const sound = ctx.createBufferSource();
      sound.buffer = buffers.get(kind);
      const gain = ctx.createGain();
      gain.gain.value = level;
      const stereo = ctx.createStereoPanner();
      stereo.pan.value = (col - 10) / 15;
      sound.connect(stereo).connect(gain).connect(ctx.destination);
      sound.start(time);
    }
    const cues = new Map(
      Object.entries({
        ping: 'ping',
        fire: 'fire',
        mine: 'mine',
        mine_clear: 'mine',
        hit: 'hit',
        storm: 'damage',
        blocked: 'blocked',
        surface: 'surface',
        refill: 'ready',
        lay: 'flag',
        grab: 'flag',
        steal: 'ready',
        recover: 'ready',
        score: 'win',
        drop: 'low',
        return: 'flag',
        sink: 'damage',
      }),
    );
    const last = new Map();
    for (const e of fleet?.events || d.events) {
      const kind = e.kind === 'mine' && e.mineType === 'proximity' ? 'proximity' : cues.get(e.kind);
      if (!kind) continue;
      const t = e.tick / d.hz / job.speed;
      // Several boats can fire together. Avoid stacking identical samples.
      if (fleet && t - last.get(kind) < 0.12) continue;
      last.set(kind, t);
      const x = (e.end || e.pos)?.[0] ?? 10;
      play(kind, t, x, (kind === 'ping' ? 0.58 : 0.82) * (fleet?.volume ?? 1));
      if (kind === 'ping' && e.truth?.length) play('echo', t + 0.24, e.truth[0][1][0], 0.48);
    }
    const final = fleet ? d.frames.at(-1) : d;
    if (final.winner != null)
      play(
        (
          fleet
            ? !final.human || final.winner === final.boats[final.humanSeat ?? 0].team
            : final.winner === 0
        )
          ? 'win'
          : 'loss',
        job.frames / job.fps + 0.55,
        10,
        0.8,
      );
    const result = await ctx.startRendering();
    const left = result.getChannelData(0),
      right = result.getChannelData(1);
    const samples = new Int16Array(result.length * 2);
    for (let i = 0; i < result.length; i++) {
      samples[2 * i] = Math.round(26500 * Math.tanh(left[i]));
      samples[2 * i + 1] = Math.round(26500 * Math.tanh(right[i]));
    }
    return btoa(binary(new Uint8Array(samples.buffer)));
  }

  window.Movie = { prepare, batch, audio, avc };
})();
