// The live chart never receives this information. Rebuild each sought frame from
// the recorded decisions and referee outcomes, with no AI or random numbers here.
(() => {
  'use strict';
  const { backdrop, center, offset, mix, sub, arc, tag, mine, missile, line, fan, glow, color, W, C } =
    SeaMap.paint;
  const film = document.getElementById('film');
  const $ = (selector) => film.querySelector(selector);
  const ink = [color.aqua, color.red];
  const actor = ['我方', '敌方'];
  const coord = ([x, y]) => String.fromCharCode(65 + x) + (y + 1);
  const bearing = ([x, y], [u, v]) => (Math.atan2(u - x, y - v) * 180) / Math.PI;
  const stamp = (s) =>
    [Math.floor(s / 60), Math.floor(s % 60)].map((n) => String(n).padStart(2, '0')).join(':');
  const time = (s) => stamp(s) + (s % 1 ? String(s % 1).slice(1) : '');
  const impacts = {
    mine: '触雷',
    mine_clear: '水雷拦截',
    hit: '命中',
    blocked: '受阻',
    storm: '圈外受损',
  };

  function frame(data, t) {
    const boats = data.starts.map((pos, i) => ({
      pos,
      heading: 90 + i * 180,
      track: [pos],
      hp: data.initialHp[i],
      ammo: data.ammoCapacity,
      activity: '待命',
      surface: null,
      move: null,
    }));
    const removed = new Set(),
      effects = [],
      shots = [];
    for (const e of data.events) {
      const b = boats[e.actor],
        k = e.kind;
      if (e.tick > t) {
        if (k === 'move' && !b.move) b.move = e;
        continue;
      }
      b.hp = e.hp;
      b.ammo = e.ammo;
      if (k !== 'decision') b.activity = e.text;
      if (k === 'move') {
        b.heading = bearing(b.pos, e.pos);
        b.pos = e.pos;
        b.track.push(b.pos);
      }
      if (k === 'steer' && e.angle != null) b.heading = e.angle;
      if (k === 'surface') b.surface = e.tick;
      if (k === 'refill') b.surface = null;
      if (k === 'hit') {
        boats[e.target].hp = e.targetHp;
        boats[e.target].activity = '遭鱼雷命中';
      }
      if (k === 'fire' && e.until > t) shots.push(e);
      if (k === 'mine' || k === 'mine_clear') removed.add(coord(e.end || e.pos));
      if ((k === 'ping' || impacts[k]) && t - e.tick < 3 * data.hz) effects.push(e);
    }
    for (const b of boats) {
      const to = b.move,
        p = center(b.pos);
      b.at = p;
      if (to && to.tick - t < data.moveTicks && b.surface === null) {
        const q = center(to.pos);
        b.at = mix(p, q, 1 - (to.tick - t) / data.moveTicks);
        b.heading = bearing(p, q);
      }
    }
    return { boats, removed, effects, shots };
  }

  function render(c, base, d, t, state) {
    c.drawImage(base, 0, 0, W, W);
    if (d.mode === 'ring' && t >= d.endgameTicks) {
      const edge = Math.min(9, 1 + Math.floor((t - d.endgameTicks) / (15 * d.hz))) * C;
      c.fillStyle = '#fe75512f';
      c.strokeStyle = '#fb9064';
      c.beginPath();
      c.rect(0, 0, W, W);
      c.rect(edge, edge, W - 2 * edge, W - 2 * edge);
      c.fill('evenodd');
      c.strokeRect(edge, edge, W - 2 * edge, W - 2 * edge);
    }
    if (d.mode === 'depot' && t >= d.endgameTicks) {
      c.strokeStyle = color.aqua;
      c.lineWidth = 2;
      c.strokeRect(8 * C, 8 * C, 5 * C, 5 * C);
    }
    for (const p of d.mines) if (!state.removed.has(coord(p))) mine(c, center(p));
    for (const e of state.effects) {
      if (e.kind !== 'ping') continue;
      const a = (t - e.tick) / d.hz;
      c.save();
      c.globalAlpha = Math.min(1, 3 - a);
      fan(c, center(e.pos), e.angle, e.cells, Math.min(1, a / 1.35), a < 1.35);
      for (const [k, q] of e.truth) {
        const p = center(q),
          tone = k === 'boat' ? ink[1 - e.actor] : color.gold;
        arc(c, p, 24, tone, 2);
        tag(c, [p[0], p[1] + 35], k === 'boat' ? '真艇' : '礁石回波', tone);
      }
      c.restore();
    }
    for (const [i, b] of state.boats.entries()) {
      c.setLineDash([6, 5]);
      line(c, [...b.track.slice(-12).map(center), b.at], ink[i] + 'bb', 2.7);
      c.setLineDash([]);
      if (b.surface !== null)
        arc(c, b.at, 31, ink[i], 4, 0, 360 * (1 - (t - b.surface) / d.refillTicks));
      if (b.hp) sub(c, b.at, b.heading, Boolean(i));
      else {
        line(c, [offset(b.at, 45, 19), offset(b.at, 225, 19)], ink[i], 5);
        line(c, [offset(b.at, 135, 19), offset(b.at, 315, 19)], ink[i], 5);
      }
      const label = b.hp ? (b.surface === null ? '' : ' · 上浮') : ' · 沉没';
      tag(c, [b.at[0], b.at[1] + (b.at[1] < 50 ? 36 : -36)], actor[i] + label, ink[i]);
    }
    for (const e of state.shots) {
      const f = SeaMap.paint.flight(
        e.pos,
        e.plannedPath || e.path,
        e.angle,
        (t - e.tick) / d.torpedoTicks,
        e.target_cell,
      );
      line(c, f.trail, ink[e.actor], 2.8);
      missile(c, f.at, f.angle, ink[e.actor], 50);
    }
    for (const e of state.effects) {
      if (!impacts[e.kind]) continue;
      const age = (t - e.tick) / d.hz,
        p = center(e.end || e.pos);
      c.save();
      c.globalAlpha = Math.min(1, 3 - age);
      SeaMap.paint.splash(c, p, age, '#ff9656');
      glow(c, p, 36, '#ff9b33b0');
      arc(c, p, 18 + age * 10, color.gold, 3);
      tag(c, [p[0], p[1] + 31], impacts[e.kind] + ' ' + coord(e.end || e.pos), color.gold);
      c.restore();
    }
  }

  function open(
    d,
    { inline = false, start = 0, effects = true, music = false, theme = 'voyage', save } = {},
  ) {
    if (film.open) return;
    const sound = new SubAudio();
    sound.effects = effects;
    sound.pause(true);
    sound.soundtrack(music ? theme : null);
    film.innerHTML = `
      <header class="filmHead"><svg><use href="#pulse"/></svg><h2>双艇回放</h2>
        <span id="filmMeta"></span>
        <div class="exports"><button id="saveHTML">↓ HTML</button><button id="saveMP4">↓ MP4</button></div><button aria-label="关闭回放" id="exitFilm">×</button></header>
      <div class="theater">
        <div class="filmMap">
          <div class="filmX"></div><div class="filmY"></div>
          <canvas width="1260" height="1260" aria-label="全图视角，青色我方，红色敌方"></canvas>
        </div>
        <div class="director">
          <div class="boatInfo"></div><div class="boatInfo enemy"></div>
          <article class="analysis"><small>战术讲解</small><h3></h3><p></p></article>
          <h3 class="indexHead">关键时刻 <small>点击回到事发前</small></h3>
          <div class="momentList"></div>
        </div>
      </div>
      <div class="timeline"><div id="marks"></div><input id="scrub" type="range" value="0" min="0" step="0.01" aria-label="回放进度"></div>
      <div class="transport">
        <button id="filmPlay" class="primary" title="空格键"></button>
        <button id="prevFilm" title="左方向键">−5 秒</button>
        <button id="nextFilm" title="右方向键">+5 秒</button>
        <output id="elapsed"></output>
        <button id="filmEffects">音效</button>
        <button id="filmMusic">配乐</button>
        <select aria-label="播放速度" id="speed"><option value=".5">0.5×</option><option value="1">1×</option><option value="2" selected>2×</option><option value="4">4×</option><option value="8">8×</option></select>
      </div>`;
    function switches() {
      $('#filmEffects').setAttribute('aria-pressed', String(effects));
      $('#filmMusic').setAttribute('aria-pressed', String(music));
    }
    switches();
    $('#filmEffects').onclick = () => {
      effects = !effects;
      sound.effects = effects;
      sound.sync();
      switches();
    };
    $('#filmMusic').onclick = () => {
      music = !music;
      sound.soundtrack(music ? theme : null);
      switches();
    };
    $('.exports').hidden = !save;
    for (const kind of ['HTML', 'MP4']) {
      const btn = $('#save' + kind);
      btn.onclick = async () => {
        btn.disabled = true;
        btn.textContent = '… ' + kind;
        const info = $('#filmMeta'),
          prior = info.textContent;
        info.textContent = kind === 'MP4' ? '正在合成竖屏视频…' : '正在保存…';
        try {
          await save(kind.toLowerCase(), { effects, music, theme });
          info.textContent = prior;
        } catch (e) {
          info.textContent = e.message;
        } finally {
          btn.textContent = '↓ ' + kind;
          btn.disabled = false;
        }
      };
    }
    $('#filmMeta').textContent =
      '海图 ' + d.seed + '  /  ' + d.title + '  /  ' + (d.legacy ? '战报重演' : '全图视角');
    $('#filmMeta').title = d.note;
    for (let i = 0; i < 21; i++) {
      for (const [axis, v] of [
        ['.filmX', String.fromCharCode(i + 65)],
        ['.filmY', i + 1],
      ]) {
        const el = document.createElement('span');
        el.textContent = v;
        $(axis).append(el);
      }
    }
    const cards = [...film.querySelectorAll('.boatInfo')];
    cards.forEach((card, i) => {
      card.innerHTML = '<b></b><span></span><p></p>';
      card.querySelector('b').textContent = actor[i] + ' · ' + d.styles[i];
    });
    const c = $('canvas').getContext('2d', { alpha: false });
    c.scale(c.canvas.width / W, c.canvas.width / W);
    c.lineJoin = c.lineCap = 'round';
    const base = backdrop(d, c.canvas.width);
    const bar = $('#scrub'),
      play = $('#filmPlay'),
      speed = $('#speed');
    bar.max = d.duration;
    let t = 0,
      playing = false,
      last = 0,
      handle,
      active = -2,
      picked = null;
    const buttons = d.moments.map((m, i) => {
      const button = document.createElement('button');
      button.className = 'moment';
      button.innerHTML = '<time></time><span></span><b>↗</b>';
      button.querySelector('time').textContent = time(m.tick / d.hz);
      button.querySelector('span').textContent = m.title;
      button.onclick = () => {
        picked = i;
        seek(m.start);
        pause();
      };
      $('.momentList').append(button);
      const mark = document.createElement('i');
      mark.style.left = (100 * m.tick) / Math.max(1, d.duration) + '%';
      $('#marks').append(mark);
      return button;
    });
    function explain() {
      if (picked !== null && t > d.moments[picked].tick + d.hz) picked = null;
      let idx = -1;
      for (const [i, m] of d.moments.entries()) if (m.tick <= t) idx = i;
      if (picked !== null) idx = picked;
      if (idx === active) return;
      active = idx;
      buttons.forEach((b, i) => b.classList.toggle('current', i === idx));
      const m = d.moments[idx];
      $('.analysis small').textContent = m ? '战术讲解　' + time(m.tick / d.hz) + '' : '战术讲解';
      $('.analysis h3').textContent = m ? m.title : '从双方视角看这场对局';
      $('.analysis p').textContent = m
        ? m.text
        : '青线是我方航迹，红线是敌方航迹。地图显示全部水雷，并在扫描时标出回波来源。' +
          (d.legacy ? d.note : '');
      if (m && picked === null) {
        const box = $('.momentList'),
          row = buttons[idx];
        if (
          row.offsetTop < box.scrollTop ||
          row.offsetTop + row.offsetHeight > box.scrollTop + box.clientHeight
        )
          box.scrollTop = row.offsetTop - box.clientHeight / 2;
      }
    }
    function seek(tick) {
      t = Math.max(0, Math.min(d.duration, tick));
      const state = frame(d, t);
      render(c, base, d, t, state);
      bar.value = t;
      bar.style.setProperty('--done', (100 * t) / Math.max(1, d.duration) + '%');
      $('#elapsed').textContent = time(Math.floor(t) / d.hz) + ' / ' + time(d.duration / d.hz);
      state.boats.forEach((b, i) => {
        cards[i].querySelector('span').textContent =
          coord(b.pos) + '　艇体 ' + b.hp + '　弹 ' + (d.ammoCapacity ? b.ammo : '∞');
        cards[i].querySelector('p').textContent = !b.hp
          ? '已沉没'
          : b.surface !== null
            ? '上浮补给 · 剩 ' + Math.ceil((b.surface + d.refillTicks - t) / d.hz) + ' 秒'
            : b.activity;
      });
      explain();
      if (t >= d.duration) pause();
    }
    function advance(now) {
      if (!playing) return;
      const step = Math.max(0, Math.min(250, now - last));
      last = now;
      const until = t + (step * d.hz * Number(speed.value)) / 1000;
      for (const e of d.events) {
        if (e.tick <= t || e.tick > until) continue;
        const kind = {
          ping: e.actor ? 'heard_ping' : 'ping',
          fire: e.actor ? 'heard_fire' : 'fire',
          mine: 'mine',
          mine_clear: 'mine',
          hit: e.actor ? 'damage' : 'hit',
          storm: 'damage',
          blocked: 'blocked',
          surface: 'surface',
          refill: 'ready',
          move: 'heard_move',
        }[e.kind];
        if (kind) sound.play(kind, ((e.end || e.pos)[0] - 10) * 8);
      }
      seek(until);
      if (playing) handle = requestAnimationFrame(advance);
    }
    function pause() {
      cancelAnimationFrame(handle);
      playing = false;
      if (t >= d.duration) {
        // Let the last impact decay, with no music restarting on a toggle.
        sound.score?.pause();
        sound.paused = true;
      } else sound.pause(true);
      play.textContent = t >= d.duration ? '↻ 重播' : '▶ 播放';
    }
    function toggle() {
      if (playing) return pause();
      if (t >= d.duration) {
        picked = null;
        seek(0);
      }
      sound.unlock();
      sound.pause(false);
      playing = true;
      play.textContent = 'Ⅱ 暂停';
      last = performance.now();
      handle = requestAnimationFrame(advance);
    }
    bar.oninput = () => {
      picked = null;
      seek(Number(bar.value));
      pause();
    };
    function skip(dir) {
      picked = null;
      seek(t + dir * 5 * d.hz);
      if (!playing) pause();
    }
    $('#prevFilm').onclick = () => skip(-1);
    $('#nextFilm').onclick = () => skip(1);
    play.onclick = toggle;
    $('#exitFilm').onclick = () => film.close();
    film.onkeydown = (e) => {
      if (e.key === 'Escape' && !inline) {
        e.preventDefault();
        e.stopPropagation();
        film.close();
        return;
      }
      if (e.target === speed) return;
      if (e.key === ' ' && e.target.matches('button:not(#filmPlay)')) return;
      if (e.key === ' ') {
        e.preventDefault();
        if (!e.repeat) toggle();
      }
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        skip(e.key === 'ArrowLeft' ? -1 : 1);
      }
    };
    const hide = () => {
      if (document.hidden && playing) pause();
    };
    document.addEventListener('visibilitychange', hide);
    film.onclose = () => {
      document.removeEventListener('visibilitychange', hide);
      pause();
      sound.close();
      if (!film.open) {
        film.replaceChildren();
        film.onkeydown = film.onclose = null;
      }
    };
    if (inline) {
      $('#exitFilm').hidden = true;
      film.show();
    } else film.showModal();
    seek(start);
    pause();
    if (!inline) play.focus({ preventScroll: true });
  }
  window.ReplayFilm = { open, frame, render };
})();
