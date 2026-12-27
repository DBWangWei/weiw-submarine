(() => {
  'use strict';
  const $ = (s) => document.querySelector(s),
    all = (s) => Array.from(document.querySelectorAll(s));
  const sea = $('#sea'),
    speedControl = $('#gameSpeed'),
    map = new SeaMap(sea),
    audio = new SubAudio(),
    voice = new BridgeVoice(audio),
    modal = $('#dialog');
  const modes = { ring: '缩圈', listen: '增强监听', depot: '补给争夺', none: '经典' };
  const kinds = {
    move: '螺旋桨',
    restart: '起步声',
    ping: '声呐',
    fire: '发射声',
    mine: '水雷爆炸',
    pump: '辅助泵',
    listen: '远听',
  };
  const labels = {
    move: '移动',
    ping: '声呐',
    fire: '鱼雷',
    stop: '停船',
    flag: '标记',
    surface: '上浮',
  };
  const rules = {
    move: [
      '自动导航',
      '每格 2.5 秒 · 耗 1 电',
      '左键选目的地，Shift 追加航点。自动绕开礁石和已知水雷。',
    ],
    fire: [
      '发射鱼雷',
      '装填 45 秒 · 耗 4 电',
      '橙线为射线，浅色格为自导范围。点击海图发射，命中两次击沉。',
    ],
    ping: ['扇形扫描', '冷却 8 秒 · 耗 2 电', '绿扇覆盖 90°、最远 9 格。点击海图探测，对手可能听到。'],
    stop: ['紧急停船', '立即执行', '取消整条航线。短暂停船可以避开螺旋桨噪声。'],
    flag: ['手动标记', '仅自己可见', '点击插旗，再点移除。旗标不改变航线，右键也可操作。'],
    surface: ['上浮补给', '停留 10 秒', '补满电量和鱼雷，12 格内敌方可见。装填单独计时。'],
  };
  const symbols = {
    own: '我方潜艇',
    enemy: '上浮敌艇',
    reef: '礁石',
    mine: '接触雷',
    echo: '可疑回波',
    overlap: '复扫重合',
    ours: '我方鱼雷',
    threat: '来袭鱼雷',
    flag: '手动标记',
    fog: '未探测区',
  };
  const degrees = (a) => String(a).padStart(3, '0') + '°';
  const coord = (p) => String.fromCharCode(65 + p[0]) + (p[1] + 1);
  const clock = (n) =>
    String(Math.floor(n / 60)).padStart(2, '0') + ':' + String(Math.floor(n % 60)).padStart(2, '0');
  const heading = (a) =>
    ['北', '东北', '东', '东南', '南', '西南', '西', '西北'][Math.round(a / 45) % 8];
  const esc = (s) => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const ui = {
    mode: 'move',
    aim: 90,
    scan: 90,
    selected: -1,
    hover: null,
    flags: new Map(),
    heard: null,
  };
  const languages = {
    northeast: ['东北话 · 简体', 'zh-CN', 'vivi'],
    mandarin: ['普通话 · 简体', 'zh-CN', 'xiaohe'],
    cantonese: ['粵語 · 繁體', 'zh-HK', 'cantonese'],
    british: ['English · UK', 'en-GB', 'stokie'],
    american: ['English · US', 'en-US', 'american'],
    indian: ['English · India', 'en-IN', 'indian'],
    english: ['English', 'en', 'english'],
  };
  const locale = () => languages[settings.language][1];
  let settings = {
    language: 'northeast',
    followVoice: true,
    effects: true,
    music: false,
    theme: 'voyage',
    autoIntel: true,
    guided: true,
    history: true,
    fixes: 5,
    voice: 'vivi',
    speech: true,
    rate: 1.55,
    threshold: 10,
  };
  ui.showArea = false;
  let id = '',
    s,
    phase = 'loading',
    beforeModal = 'ready',
    dialogType = '',
    muted = false,
    mouse;
  let actions = [],
    nextTick = 0,
    gameSpeed = Number(speedControl.value),
    pausedFraction = 0,
    requesting = false,
    generation = 0,
    lastFrame = -100,
    animationTime = 0;
  let hoverCommand = '',
    noticeTimeout,
    pendingEcho,
    lastContact = '',
    lastSound = -100;
  for (const [id, name] of Object.entries(symbols)) {
    const div = document.createElement('div'),
      icon = document.createElement('canvas');
    SeaMap.legend(icon, id);
    div.append(icon, name);
    $('.symbols').append(div);
  }
  for (const el of all('.axis')) {
    for (let i = 0; i < 21; i++) {
      const a = document.createElement('span');
      a.textContent = el.classList.contains('horizontal') ? String.fromCharCode(65 + i) : i + 1;
      el.append(a);
    }
  }
  // Speed changes the time between referee steps, never the rules or the recording.
  const tickDuration = () => 1000 / (s.hz * gameSpeed);
  const tickFraction = (now) => Math.max(0, Math.min(1, 1 - (nextTick - now) / tickDuration()));
  let speedByPointer = false;
  speedControl.onpointerdown = () => {
    speedByPointer = true;
  };
  speedControl.onkeydown = () => {
    speedByPointer = false;
  };
  speedControl.onchange = () => {
    const now = performance.now();
    const progress = phase === 'running' ? tickFraction(now) : 0;
    gameSpeed = Number(speedControl.value);
    if (phase === 'running') nextTick = now + (1 - progress) * tickDuration();
    // Return the arrow and space keys to the chart after a pointer selection.
    if (speedByPointer) speedControl.blur();
  };
  function setPhase(value) {
    if (value === 'paused' && phase === 'running') pausedFraction = tickFraction(performance.now());
    if (value === 'loading') pausedFraction = 0;
    phase = value;
    document.body.dataset.phase = value;
    $('#start').disabled = phase === 'loading';
    $('#start b').textContent = {
      ready: '开始对战',
      running: '暂停',
      paused: '继续对战',
      done: '战报',
      loading: '连接中',
      failed: '重试',
    }[phase];
    $('#start').title = phase === 'running' ? '暂停 (Esc)' : '开始或继续 (Enter)';
    const paused = ['paused', 'loading', 'failed'].includes(value);
    audio.pause(paused);
    audio.soundtrack(value === 'running' && settings.music ? settings.theme : null);
    voice.configure({ paused });
  }
  let noAudio = false;
  function unlock() {
    voice.unlock();
    if (!audio.unlock() && !noAudio) {
      noAudio = true;
      $('#mute use').setAttribute('href', '#silent');
      $('#mute').title = '当前浏览器无法播放音效';
      if (s) log('音效不可用，请检查浏览器的音频支持。', 'bad');
    }
  }
  document.addEventListener('pointerdown', unlock, true);
  document.addEventListener('keydown', unlock, true);
  function toggleAudio() {
    if (noAudio) {
      notice('当前浏览器无法播放音效', 'bad');
      return;
    }
    muted = !muted;
    audio.mute(muted);
    voice.configure({ muted });
    $('#mute').setAttribute('aria-pressed', String(muted));
    $('#mute use').setAttribute('href', muted ? '#silent' : '#volume');
    if (!muted) audio.play('ping');
    notice(muted ? '音效已关闭' : '音效已开启');
  }
  const localizedLog = new WeakMap();
  function log(text, type = '', variants = null) {
    const feed = $('#feed'),
      div = document.createElement('div'),
      time = document.createElement('time');
    time.textContent = clock(s.tick / s.hz);
    div.className = type;
    div.append(time, document.createTextNode(text));
    if (variants) {
      localizedLog.set(div, variants);
      div.dataset.localized = '';
    }
    feed.prepend(div);
    if (feed.children.length > 80) feed.lastElementChild.remove();
  }
  function notice(text, type = '') {
    const box = $('#notice');
    box.textContent = text;
    box.dataset.type = type;
    box.hidden = false;
    clearTimeout(noticeTimeout);
    noticeTimeout = setTimeout(() => (box.hidden = true), 1900);
  }
  function blocked(text) {
    audio.play('blocked');
    notice(text, 'bad');
  }
  function advise() {
    const mode = hoverCommand || ui.mode;
    if (mode === 'fire' && ui.mode === 'fire') {
      const box = $('#advice');
      box.innerHTML =
        '<b>鱼雷 · 耗 4 电</b><span>橙色格为自导范围</span><button id="confirmShot"></button>';
      $('#confirmShot').onclick = () => issue('fire');
      aimLine();
      return;
    }
    const [title, cost, detail] = rules[mode];
    let help = detail;
    if (mode === 'surface' && s?.mode === 'depot')
      help = '12 格内敌艇可见。残局需在中央补满，外围最多补至 8 电。';
    $('#advice').innerHTML = '<b>' + title + '</b><span>' + cost + '</span><br>' + help;
  }
  function select(mode, pin = false) {
    ui.mode = mode;
    ui.pinned = pin;
    if (pin || mode !== 'fire') targetAt(null);
    if (!pin) {
      ui.selected = -1;
      for (const el of all('.echo')) el.classList.remove('selected');
    }
    $('#modeLabel').textContent = '左键 · ' + labels[mode];
    for (const button of all('[data-order]')) {
      const active = button.dataset.order === mode;
      button.classList.toggle('selected', active);
      button.setAttribute('aria-pressed', String(active));
    }
    advise();
    aimLine();
  }
  function aimLine() {
    if (!s) return;
    const path = ui.target ? ui.plan : s.preview.courses[ui.aim];
    const stop = path?.blocked;
    const risk = s.detonateMines && path?.path.find((p) => s.mines.some((q) => String(p) === String(q)));
    const end =
      ui.mode !== 'fire'
        ? ''
        : risk
          ? ' · 水雷拦截 ' + coord(risk)
          : stop
            ? ui.target
              ? ' · 航点后受阻'
              : ' · 受阻'
            : '';
    $('#aimLabel').textContent = '瞄准 ' + degrees(ui.aim) + '　扇扫 ' + degrees(ui.scan) + end;
    const shot = $('#confirmShot');
    if (shot) {
      const target = ui.target;
      const noRoute = target && ui.plan && !ui.plan.path.length;
      const label = target ? '巡航至 ' + coord(target) : '直航 ' + degrees(ui.aim);
      shot.textContent = noRoute ? '超出九步或不可达 · ' + coord(target) : label + ' 发射  [F]';
      if (risk) shot.textContent = '清雷 ' + coord(risk) + ' · 航程终止 [F]';
      shot.classList.toggle('risk', !!risk);
      shot.disabled = Boolean(noRoute || (s.ammoCapacity && !s.ammo));
    }
    let hint = '';
    if (ui.hover) {
      const isHere = (p) => p[0] === ui.hover[0] && p[1] === ui.hover[1];
      const terrain = s.mines.some(isHere)
        ? '水雷'
        : s.rocks.some(isHere)
          ? '礁石'
          : s.explored.some(isHere)
            ? '已探索'
            : '未探测';
      const fix =
        ui.keep &&
        s.intel.fixes
          .slice(-ui.keep)
          .reverse()
          .find((f) => isHere(f.pos));
      hint =
        coord(ui.hover) +
        ' ' +
        (fix ? '敌位 · ' + Math.floor((s.tick - fix.tick) / s.hz) + ' 秒前' : terrain) +
        ' · ';
    }
    let txt =
      ui.mode === 'move'
        ? '左键移动　右键标记'
        : '左键' + { ping: '扫描', fire: '发射', flag: '插旗' }[ui.mode] + '　Esc 取消';
    if (ui.pinned) txt = '方位已固定 · A 自由瞄准';
    if (s.route.length && ui.mode === 'move')
      txt = '航行至 ' + coord(s.waypoints.at(-1)) + ' · 还剩 ' + s.route.length + ' 格';
    if (s.refill) txt = '上浮补给 · ' + Math.ceil(s.refill / s.hz) + ' 秒';
    $('#navLabel').textContent = hint + txt;
  }
  function aim(a, idx = -1) {
    ui.aim = (Math.round(a / 15) * 15 + 360) % 360;
    ui.scan = (Math.round(ui.aim / 45) * 45) % 360;
    ui.selected = idx;
    for (const [i, b] of all('.echo').entries()) b.classList.toggle('selected', idx === i);
    aimLine();
  }
  // Preview the same reef-aware route that the Python referee will fly. A late
  // reply for an older mouse position can never replace the current preview.
  let previewKey = '';
  function targetAt(p) {
    const target = settings.guided && p && !ui.pinned && String(p) !== String(s.pos) ? [...p] : null;
    const key = target ? [id, s.pos, target].join('/') : '';
    if (key === previewKey) return;
    previewKey = key;
    ui.target = target;
    ui.plan = null;
    aimLine();
    if (!key) return;
    post('course', { id, to: target })
      .then((plan) => {
        if (key !== previewKey) return;
        if (String(plan.origin) !== String(s.pos)) {
          previewKey = '';
          return;
        }
        ui.plan = plan;
        aimLine();
      })
      .catch(() => {
        if (key === previewKey) {
          previewKey = '';
          blocked('航路预览不可用，请重新瞄准');
        }
      });
  }
  function align() {
    if (!mouse || !s || ui.pinned) {
      aimLine();
      return;
    }
    if (ui.mode === 'fire') targetAt(ui.hover);
    const x = mouse[0] - s.pos[0] - 0.5,
      y = mouse[1] - s.pos[1] - 0.5;
    if (Math.hypot(x, y) > 0.25) aim((Math.atan2(x, -y) * 180) / Math.PI);
    else aimLine();
  }
  function highlight() {
    for (const el of all('.axis')) {
      const i = (ui.hover || s.pos)[el.classList.contains('horizontal') ? 0 : 1];
      el.querySelector('.sel')?.classList.remove('sel');
      el.children[i].classList.add('sel');
    }
  }
  function point(event) {
    if (!s || modal.open) return;
    mouse = map.coordinates(event);
    ui.hover = mouse.map((n) => Math.max(0, Math.min(20, Math.floor(n))));
    align();
    highlight();
  }
  function addFlag(p) {
    const key = p.join(','),
      has = ui.flags.has(key);
    if (has) ui.flags.delete(key);
    else ui.flags.set(key, p);
    $('#flagCount').textContent = ui.flags.size;
    notice(coord(p) + (has ? '  已移除标记' : '  已标记 · 仅作笔记'), 'gold');
    map.pulse(p, '#ffd37c');
    audio.play('flag');
  }
  function meter(id, value, max, n) {
    const bar = $('#' + id);
    if (!bar.children.length) bar.innerHTML = '<i></i>'.repeat(n);
    Array.from(bar.children).forEach((el, i) => {
      const amount = (n * value) / max - i;
      el.classList.toggle('lit', amount >= 1);
      el.classList.toggle('half', amount > 0 && amount < 1);
    });
    bar.parentElement.classList.toggle('low', value <= max * 0.25);
  }
  function echoAim(index) {
    const e = s.sweeps.at(-1)?.echoes[index];
    if (!e) return blocked('没有对应的回波');
    mouse = null;
    ui.hover = null;
    aim(e.angle, index);
    select('fire', true);
    highlight();
    notice('已取历史方位 ' + degrees(e.angle) + ' · F 或右侧确认发射', 'gold');
    audio.play('click');
  }
  function contacts() {
    const last = s.sweeps.at(-1),
      readings = last?.echoes || [];
    const age = last ? Math.floor((s.tick - last.tick) / s.hz) : 0;
    $('#age').textContent = last ? (age > 0 ? age + ' 秒前' : '刚刚') : '尚未扫描';
    const signature = last ? String(last.tick) : 'empty';
    if (lastContact === signature) return;
    lastContact = signature;
    ui.selected = -1;
    const panel = $('#contacts');
    panel.replaceChildren();
    if (!readings.length) {
      panel.innerHTML =
        '<div class="empty"><svg viewBox="0 0 200 38" aria-hidden="true"><path d="M0 19h31l4-3 4 6 5-3h16l4-5 5 11 4-22 6 31 6-20 4 7 5-2h14l3-4 4 9 6-15 3 18 4-8h23l4-3 3 5 4-2h38"/></svg><span>' +
        (last ? '未收到可疑回波' : '暂无回波') +
        '</span><small>' +
        (last ? '换个位置或方向再扫描' : '按空格向瞄准方向扫描') +
        '</small></div>';
    } else
      readings.forEach((e, i) => {
        const b = document.createElement('button');
        b.className = 'echo';
        b.title = '取探测时的方位并预览鱼雷射线';
        const cross = e.cells.some((p) => s.overlap.some((q) => q[0] === p[0] && q[1] === p[1]));
        b.innerHTML =
          '<i>' +
          (i + 1) +
          '</i><b>' +
          degrees(e.angle) +
          '</b>' +
          e.low +
          '–' +
          e.high +
          ' 格<span>' +
          (cross ? '重合 · ' : '') +
          '瞄准 ↗</span>';
        b.onclick = () => echoAim(i);
        panel.append(b);
      });
  }
  function areaVisible(value, until = 0) {
    ui.showArea = value;
    ui.autoUntil = until;
    $('#estimate').setAttribute('aria-pressed', String(value));
  }
  function hud() {
    if (ui.autoUntil && s.tick >= ui.autoUntil) areaVisible(false);
    const running = s.route.length > 0,
      seconds = Math.ceil((s.limit - s.tick) / s.hz);
    $('#clock').textContent = clock(seconds);
    $('.time').classList.toggle('late', seconds <= 30);
    $('#status').textContent = s.done
      ? '已结束'
      : s.refill
        ? '上浮 ' + Math.ceil(s.refill / s.hz) + 's'
        : running
          ? '航行中'
          : s.tick
            ? '已停船'
            : '待命';
    $('#status').classList.toggle('alert', !!s.refill || s.hp < 2);
    $('#pos').textContent = coord(s.pos);
    $('#heading').textContent =
      running && s.heading != null ? heading(s.heading) + ' ' + degrees(s.heading) : '静止';
    meter('hp', s.hp, 2, 2);
    meter('energy', s.power, s.capacity, 16);
    $('#hpText').innerHTML = s.hp + '<span>/2</span>';
    $('#powerText').innerHTML = s.power + '<span>/' + s.capacity + '</span>';
    $('#travel div').style.width =
      (s.refill ? 1 - s.refill / s.refillTicks : running ? s.progress / s.moveTicks : 0) * 100 + '%';
    for (const [kind, ticks, total] of [
      ['fire', s.reload, s.reloadTicks],
      ['ping', s.sonar, s.sonarTicks],
      ['surface', s.refill, s.refillTicks],
    ]) {
      const b = $('[data-order=' + kind + ']');
      b.style.setProperty('--cool', (ticks * 100) / total + '%');
      b.querySelector('em').textContent = ticks ? Math.ceil(ticks / s.hz) + 's' : '';
    }
    const line = $('#soundLine'),
      sound = ui.heard;
    line.disabled = !sound;
    line.textContent = sound
      ? kinds[sound.kind] +
        ' · 约 ' +
        degrees(sound.angle) +
        '　' +
        Math.floor((s.tick - sound.tick) / s.hz) +
        's 前 ↗'
      : '被动监听中';
    const alerts = [];
    const low = settings.threshold > 0 && 100 * s.power <= settings.threshold * s.capacity;
    $('#powerText').parentElement.classList.toggle('low', low);
    $('#powerText').title = Math.round((100 * s.power) / s.capacity) + '%';
    meter('ammo', s.ammo, s.ammoCapacity || 4, 4);
    $('#ammoText').innerHTML = s.ammoCapacity ? s.ammo + '<span>/' + s.ammoCapacity + '</span>' : '∞';
    if (s.ammoCapacity && !s.ammo && !s.refill) alerts.push('备弹耗尽 · U 上浮');
    const area = $('#intelLabel');
    area.hidden = !ui.showArea;
    const intel = s.intel;
    if (ui.showArea)
      area.textContent =
        intel.at === null
          ? '等待声呐或听音线索'
          : (ui.autoUntil ? '声呐 ' + degrees(ui.pingBearing) + ' ±45°' : intel.label) +
            ' · ' +
            Math.floor((s.tick - intel.at) / s.hz) +
            ' 秒前 · 可能在 ' +
            intel.cells.length +
            ' 格内';
    if (s.threats.length) alerts.push('来袭鱼雷！立即横移');
    if (s.outside) alerts.push('圈外 · ' + (10 - (Math.floor(s.outside / s.hz) % 10)) + ' 秒后受损');
    if (s.refill) alerts.push('上浮暴露 ' + Math.ceil(s.refill / s.hz) + ' 秒');
    else if (low) {
      let countdown = '';
      if (s.route.length >= s.power && s.power)
        countdown = ' · 约 ' + Math.ceil((s.power * s.moveTicks - s.progress) / s.hz) + ' 秒耗尽';
      alerts.push('低电 ' + s.power + '/' + s.capacity + countdown + ' · U 上浮');
    } else if (s.idle >= 60)
      alerts.push(
        '辅助泵 ' +
          Math.ceil((s.idle < 80 ? 80 - s.idle : 40 - ((s.idle - 80) % 40)) / s.hz) +
          ' 秒后发声',
      );
    if (s.surfaced.length) alerts.push('敌艇上浮 ' + coord(s.surfaced[0]) + ' · B 瞄准');
    $('#warning').hidden = !alerts.length;
    $('#warning').textContent = alerts.join('　');
    contacts();
    aimLine();
    highlight();
  }
  function observations(prev) {
    if (s.pos[0] !== prev.pos[0] || s.pos[1] !== prev.pos[1]) align();
    if (s.sonar === s.sonarTicks) {
      const scan = s.sweeps.at(-1);
      audio.play('ping', scan.angle);
      pendingEcho = scan.echoes.length
        ? { tick: s.tick + 0.6 * s.hz, angle: scan.echoes[0].angle }
        : null;
    }
    if (s.reload === s.reloadTicks) audio.play('fire', s.outgoing.at(-1)?.angle ?? ui.aim);
    if (s.threats.length > prev.threats.length) {
      audio.play('threat', s.threats[0][1]);
      log('发现来雷，尽快横移！', 'bad');
    }
    voice.update(prev, s);
    if (ui.target && ui.mode === 'fire' && String(prev.pos) !== String(s.pos)) targetAt(ui.target);
    if (s.intel.fixes.length && settings.history) {
      const fix = s.intel.fixes.at(-1);
      if (fix.tick === s.tick && String(prev.intel.fixes.at(-1)?.pos) !== String(fix.pos)) {
        log('记录敌位 ' + coord(fix.pos) + ' · ' + fix.source, 'gold');
      }
    }
    if (s.refill > prev.refill) audio.play('surface');
    if (s.hp < prev.hp) {
      audio.play('damage');
      map.impact(
        s.pos,
        s.messages.some((m) => m.includes('遭鱼雷')) ? '遭鱼雷命中 · −1' : '圈外受损 · −1',
      );
    }
    if ((prev.refill && !s.refill) || (prev.reload && !s.reload && (!s.ammoCapacity || s.ammo)))
      audio.play('ready');
    if (prev.reload && !s.reload && (!s.ammoCapacity || s.ammo)) log('鱼雷装填完毕', 'good');
    if (s.surfaced.length && !prev.surfaced.length)
      log('敌艇上浮，位置 ' + coord(s.surfaced[0]), 'gold');
    if (s.tick === s.endgameTicks && s.mode !== 'none') {
      notice('残局开始 · ' + modes[s.mode], 'gold');
      log('进入残局 · ' + modes[s.mode], 'gold');
    }
    for (const sound of s.sounds) {
      ui.heard = { ...sound, pos: s.pos, tick: s.tick };
      if (settings.autoIntel && sound.kind === 'ping' && (!ui.showArea || ui.autoUntil)) {
        ui.pingBearing = sound.angle;
        areaVisible(true, s.tick + 8 * s.hz);
      }
      const text = '听到' + kinds[sound.kind] + '，约 ' + degrees(sound.angle);
      const urgent = sound.kind === 'fire';
      log(text, urgent ? 'bad' : 'gold');
      if (urgent || s.tick - lastSound > 3) {
        audio.play(
          {
            move: 'heard_move',
            restart: 'heard_move',
            ping: 'heard_ping',
            fire: 'heard_fire',
            mine: 'mine',
            pump: 'heard_pump',
            listen: 'echo',
          }[sound.kind],
          sound.angle,
        );
        lastSound = s.tick;
      }
    }
    for (const [idx, msg] of s.messages.entries()) {
      const type =
        /受阻|不足|损失|受损|遭鱼雷|取消|阻断|冷却中|装填中|这里是|另选|无法|找不到|已满/.test(msg)
          ? 'bad'
          : /回波|发射|辅助泵|上浮/.test(msg)
            ? 'gold'
            : 'good';
      if (msg.includes('鱼雷引爆水雷')) {
        audio.play('mine');
        const point = msg.match(/\((\d+),\s*(\d+)\)/);
        if (point) map.impact([+point[1], +point[2]], '水雷拦截 · 已清除', false);
      }
      if (msg.includes('触雷')) {
        audio.play('mine');
        map.impact(s.pos, '触雷 · 电量 −' + Math.min(8, Math.max(0, prev.power - 1)));
      }
      if (msg.includes('命中敌艇')) {
        audio.play('hit');
        const shot = prev.outgoing[0];
        if (shot)
          map.impact(
            shot.path[Math.floor((s.tick - shot.fired) / s.torpedoTicks) - 1] || shot.pos,
            '命中敌艇',
            false,
          );
      }
      if (msg.includes('已停船')) audio.play('stop');
      if (msg.includes('航线已设置')) audio.play('move');
      const readable = msg.replace(
        /鱼雷引爆水雷，已清除 \((\d+),(\d+)\)/,
        (_, x, y) => '鱼雷在 ' + coord([+x, +y]) + ' 引爆水雷，航程结束',
      );
      const shown = s.displayMessages?.[idx] || readable;
      log(shown, type, s.logVariants?.[idx] ? { ...s.logVariants[idx], 'zh-CN': readable } : null);
      notice(shown, type);
    }
    audio.engine(!!s.route.length && !s.done, s.heading ?? 0);
  }

  async function post(path, data) {
    if (['new', 'step', 'view', 'replay'].includes(path)) data = { ...data, _lang: locale() };
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 5000);
    let response, payload;
    try {
      response = await fetch('/api/' + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
        signal: controller.signal,
      });
      payload = await response.json();
    } finally {
      clearTimeout(deadline);
    }
    if (!response.ok) throw new Error(payload.error || '对局连接中断');
    return payload;
  }
  async function newGame(random = false) {
    const version = ++generation;
    modal.close();
    pendingEcho = null;
    audio.engine(false);
    setPhase('loading');
    requesting = false;
    actions = [];
    try {
      if (!id) settings = await post('settings', {}).catch(() => settings);
      applySettings();
      const match = await post(
        'new',
        id ? { previous: id, ...(random ? { random: true } : { seed: s.seed }) } : {},
      );
      if (version !== generation) return;
      id = match.id;
      voice.session = id;
      voice.cloudVoice = Boolean(match.cloudVoice);
      voice.localVoice = match.localVoice;
      s = match.state;
      map.reset();
      voice.update(null, s);
      previewKey = '';
      ui.target = null;
      ui.plan = null;
      areaVisible(false);
      map.bearing = s.aim;
      lastContact = '';
      mouse = null;
      ui.hover = null;
      ui.heard = null;
      lastSound = -100;
      ui.flags.clear();
      $('#flagCount').textContent = '0';
      $('#notice').hidden = true;
      $('#chartID').textContent = '#' + String(s.seed).padStart(3, '0');
      $('#seaName').textContent = s.seed === 40 ? '训练海域' : '对战海域';
      $('#rulesLabel').textContent = '1v1 · ' + modes[s.mode];
      $('#feed').replaceChildren();
      log('抵达 ' + coord(s.pos) + '，等待指令。', 'good');
      log('先按空格扫描。黄色回波可能来自潜艇，也可能来自礁石。');
      log('命中敌艇两次获胜。移动、扫描或发射即可开局。');
      aim(s.aim);
      select('move');
      hud();
      setPhase('ready');
    } catch (error) {
      failure(error);
    }
  }
  function failure(e) {
    setPhase('failed');
    modal.close();
    modalTitle('连接中断', 'failed');
    $('#content').textContent = e.message + '。请确认游戏启动窗口仍在运行，再重新连接。';
    $('#actions').innerHTML = '<button class="primary" id="retry">重新开局</button>';
    $('#retry').onclick = () => newGame();
    modal.showModal();
  }
  async function advance(now) {
    if (phase !== 'running' || requesting || now < nextTick) return;
    const version = generation,
      req = { id, tick: s.tick, action: actions.shift() || null };
    requesting = true;
    try {
      let result;
      try {
        result = await post('step', req);
      } catch (error) {
        if (!(error instanceof TypeError) && error.name !== 'AbortError') throw error;
        result = await post('step', req);
      }
      if (version !== generation) return;
      const prev = s;
      s = result;
      nextTick = Math.max(nextTick + tickDuration(), performance.now() + 30);
      pausedFraction = 0;
      observations(prev);
      hud();
      if (s.done) finish();
    } catch (e) {
      if (version === generation) failure(e);
    } finally {
      if (version === generation) requesting = false;
    }
  }
  function begin() {
    if (phase !== 'ready' && phase !== 'paused') return;
    setPhase('running');
    nextTick = performance.now() + (1 - pausedFraction) * tickDuration();
    audio.play('click');
  }
  function issue(kind, point = null, queue = false) {
    if (!s || !['ready', 'running'].includes(phase)) return;
    if (kind === 'flag') {
      if (point) addFlag(point);
      return;
    }
    if (s.refill) return blocked('上浮期间不能操作');
    if (kind === 'fire' || kind === 'ping') {
      if (kind === 'fire' && s.ammoCapacity && !s.ammo) return blocked('备弹耗尽，请按 U 上浮');
      const remain = kind === 'fire' ? s.reload : s.sonar;
      if (remain > 1) return blocked(labels[kind] + '还需 ' + Math.ceil(remain / s.hz) + ' 秒');
      if (s.power < (kind === 'fire' ? 4 : 2)) return blocked('电量不足，请按 U 上浮补给');
    }
    if (kind === 'move') {
      if (s.rocks.some((p) => String(p) === String(point))) return blocked('这里是礁石，请点击水域');
      if (s.mines.some((p) => String(p) === String(point))) return blocked('这里有已知水雷，请另选航点');
      map.pulse(point, '#68fff0');
      if (!queue) actions = actions.filter((cmd) => cmd.kind !== 'move');
    }
    if (kind === 'stop' || kind === 'surface') actions = [];
    if (actions.length >= 10) return blocked('指令过多，请稍等');
    const cmd = { kind };
    if (kind === 'move') Object.assign(cmd, { to: point, queue });
    if (kind === 'ping' || kind === 'fire') cmd.angle = kind === 'fire' ? ui.aim : ui.scan;
    if (kind === 'fire' && ui.mode === 'fire' && settings.guided && !ui.pinned) {
      const to = point || ui.target || ui.hover;
      if (to && String(to) !== String(s.pos)) {
        if (s.rocks.some((q) => String(q) === String(to))) return blocked('巡航目标需要选在水域');
        if (ui.plan && String(ui.plan.target) === String(to) && !ui.plan.path.length)
          return blocked('航点不可达，请选九步内水域');
        cmd.to = [...to];
      }
    }
    actions.push(cmd);
    audio.play('click');
    if (phase === 'ready') begin();
    select('move');
  }
  function command(mode) {
    if (!s || modal.open) return;
    if (mode === 'stop' || mode === 'surface') {
      issue(mode);
      return;
    }
    select(mode);
    if (mouse) align();
    audio.play('click');
  }
  function modalTitle(text, type) {
    dialogType = type;
    modal.dataset.view = type;
    modal.scrollTop = 0;
    $('.modalHeader h2').textContent = text;
    $('#dismiss').hidden = ['failed', 'done'].includes(type);
    $('#actions').replaceChildren();
    $('#content').replaceChildren();
  }
  function close() {
    if (dialogType === 'settings') {
      voice.cancel();
      applySettings();
    }
    if (['done', 'failed'].includes(dialogType)) return;
    modal.close();
    if (dialogType === 'about') $('#aboutButton').focus({ preventScroll: true });
    if (beforeModal === 'running') begin();
    else setPhase(beforeModal);
  }
  function popup(type) {
    if (!s || phase === 'loading' || modal.open) return;
    beforeModal = phase;
    setPhase('paused');
    modalTitle(
      { pause: '对战暂停', help: '指挥手册', notes: '听音笔记', about: '关于 Submarine' }[type],
      type,
    );
    if (type === 'about') {
      $('#content').innerHTML = SubGuide.about(locale());
      modal.showModal();
      return;
    }
    let content = '';
    if (type === 'pause')
      content =
        '<p>海图 ' +
        s.seed +
        '　·　剩余 ' +
        $('#clock').textContent +
        '　·　' +
        modes[s.mode] +
        '</p><p>重开会放弃当前对局。同图重开保留对手和出生点。</p>';
    if (type === 'help') content = SubGuide.html(locale());
    if (type === 'notes') {
      const n = s.notebook;
      content =
        '<p>我方扫描后的 4 秒内，共有 ' +
        n.scans +
        ' 次可用观察。听到发射 ' +
        n.fire +
        ' 次，声呐 ' +
        n.ping +
        ' 次。</p>' +
        '<p>发射后 8 秒内，我方原地听到不同来向 ' +
        n.shifts +
        ' / ' +
        n.pairs +
        ' 次（相差至少 90°）。</p>' +
        '<p><strong>' +
        (n.shotTick != null && n.shotTick + s.reloadTicks > s.tick
          ? '推测对手还需 ' + Math.ceil((n.shotTick + s.reloadTicks - s.tick) / s.hz) + ' 秒装填。'
          : '对手装填状态未知。') +
        '</strong></p>' +
        '<p>坐标 (0,0) 对应 A1。每条记录按当时艇位判断。</p><pre>' +
        esc(n.log.join('\n') || '暂无听音或扫描记录。') +
        '</pre>';
    }
    $('#content').innerHTML = content;
    $('#actions').innerHTML =
      '<button class="primary" id="resume">' +
      (phase === 'paused' && beforeModal === 'running' ? '继续对战' : '返回海图') +
      '</button>';
    $('#resume').onclick = close;
    if (type === 'pause') replayButtons();
    modal.showModal();
  }
  function replayButtons() {
    for (const [id, label] of [
      ['rematch', '同图重开'],
      ['newmap', '换张海图'],
    ]) {
      const b = document.createElement('button');
      b.textContent = label;
      b.id = id;
      b.onclick = () => newGame(id === 'newmap');
      $('#actions').append(b);
    }
  }
  function finish() {
    setPhase('done');
    modal.close();
    const result = s.displayResult || s.result;
    modalTitle(result.title + ' · ' + SubLang.t('对手') + ' ' + result.bot, 'done');
    audio.engine(false);
    audio.play(s.result.title === '胜利' ? 'win' : 'loss');
    $('#content').innerHTML =
      result.lines.map((l) => '<p>' + esc(l) + '</p>').join('') +
      '<details><summary>查看逐拍复盘</summary><pre>' +
      esc(result.report) +
      '</pre></details>' +
      '<p>' +
      (s.result.filename ? '已保存至 replays/' : '未能写入复盘目录，请下载保留。') +
      '</p>';
    const link = document.createElement('a');
    link.download = s.result.filename || 'Submarine.md';
    link.textContent = '下载复盘';
    link.href = 'data:text/markdown;charset=utf-8,' + encodeURIComponent(s.result.report);
    $('#content').append(link);
    if (s.result.playback) {
      const play = document.createElement('button');
      play.id = 'playRound';
      play.textContent = '双艇回放';
      play.className = 'primary';
      play.onclick = () => showReplay(s.result.playback);
      $('#actions').append(play);
    }
    replayButtons();

    modal.showModal();
  }
  function pause() {
    if (phase === 'running') popup('pause');
    else if (phase === 'ready') begin();
  }
  $('#start').onclick = pause;
  function showReplay(data, name = '') {
    ReplayFilm.open(data, {
      music: settings.music && !muted,
      effects: settings.effects && !muted,
      theme: settings.theme,
      save: async (kind, options) => {
        const response = await fetch('/api/export/' + kind, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id, name, lang: locale(), ...options }),
        });
        if (!response.ok) throw new Error((await response.json()).error);
        const href = URL.createObjectURL(await response.blob()),
          a = document.createElement('a');
        a.download =
          (name || s.result?.filename || 'Submarine-' + data.seed).replace(/\.md$/, '') + '.' + kind;
        a.href = href;
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(href), 60000);
      },
    });
  }
  function applySettings() {
    SubLang.set(locale());
    audio.effects = settings.effects;
    audio.sync();
    if (!settings.autoIntel && ui.autoUntil) areaVisible(false);
    if (settings.followVoice) settings.voice = languages[settings.language][2];
    voice.configure({
      profile: settings.voice,
      enabled: settings.speech,
      rate: settings.rate,
      threshold: settings.threshold,
    });
    ui.keep = settings.history ? settings.fixes : 0;
    if (s) {
      targetAt(settings.guided ? ui.hover : null);
      hud();
    }
    rules.fire[2] = settings.guided
      ? '点水格巡航绕礁，最多 9 步。选中回波或用方向键则直航。'
      : '直航 9 步，遇礁停止。橙色浅格表示自导范围。';
    if (s) advise();
  }
  function toggleArea() {
    areaVisible(!ui.showArea);
    audio.play('click');
    hud();
  }
  $('#estimate').onclick = toggleArea;
  function panel(type, title) {
    if (!s || modal.open || phase === 'loading') return false;
    beforeModal = phase;
    setPhase('paused');
    modalTitle(title, type);
    modal.showModal();
    return true;
  }
  const voiceLabels = {
    vivi: 'Vivi 2.0 · 东北话',
    xiaohe: '小何 2.0 · 普通话',
    stokie: 'Stokie 3.0 · 英音女声',
    tobias: 'Tobias 3.0 · 英音男声',
    cantonese: '小洁 3.0 · 粵語',
    american: 'Jamie 3.0 · US',
    indian: 'English · India (en-IN)',
    english: 'Sarah 3.0 · English',
    local: '本机普通话 · 离线',
  };
  const speechFeedback = {
    loading: '正在合成…',
    cloud: '豆包语音 · 试听成功',
    local: '本机语音 · 试听成功',
    unconfigured: '未配置豆包密钥 · 使用本机语音',
    slow: '云端较慢 · 本次使用本机语音',
    unavailable: '豆包暂不可用 · 使用本机语音',
    busy: '多条消息同时到达 · 使用本机语音',
    silent: '没有可用的本机音色 · 保留提示音',
  };
  let lastFallback = '';
  voice.onStatus = (state, sample) => {
    if (sample) {
      if ($('#voiceStatus')) $('#voiceStatus').textContent = speechFeedback[state];
      return;
    }
    if (state === 'cloud' || state === 'local') lastFallback = '';
    if (['unavailable', 'silent', 'unconfigured'].includes(state) && lastFallback !== state) {
      lastFallback = state;
      log(speechFeedback[state], 'gold');
    }
  };
  function voiceStatus() {
    const dest = $('#voiceStatus');
    if (!dest) return;
    const local = $('#voice').value === 'local';
    dest.textContent = muted
      ? '请先解除静音'
      : $('#voice').value === 'indian'
        ? '本机印度英语 · 需要 en-IN 音色'
        : local
          ? voice.available()
            ? '使用本机语音'
            : '未检测到本机普通话音色'
          : voice.cloudVoice
            ? '仅发送游戏短句 · 可能计费'
            : '未配置豆包密钥 · 优先使用本机语音';
  }
  window.speechSynthesis?.addEventListener?.('voiceschanged', voiceStatus);
  $('#settings').onclick = () => {
    if (!panel('settings', '对战设置')) return;
    $('#content').innerHTML = `
      <div class="preferences">
      <section><h3>航行与情报</h3>
        <label>鱼雷巡航绕礁<input type="checkbox" id="guided"></label>
        <small>指定水格后按海图绕行。通过航点后沿末段继续，合计最多 9 步。任何鱼雷遇水雷均会引爆并终止。</small>
        <label>保留敌方历史位置<input id="keepHistory" type="checkbox"></label>
        <label>最近位置数<select id="fixes">${Array.from({ length: 10 }, (_, i) => '<option>' + (i + 1) + '</option>').join('')}</select></label>
        <small>只记录目视或能推断出唯一位置的线索。按 X 切换可能区域。</small>
        <label>听到声呐自动标出范围<input type="checkbox" id="autoIntel"></label>
        <small>紫色候选格保留 8 秒。X 可随时切换。</small>
        <h3>战术音频</h3>
        <label>战术音效<input type="checkbox" id="effects"></label>
        <label>背景音乐<input type="checkbox" id="music"></label>
        <label>舰队主题<select id="theme"><option value="voyage">北大西洋 · 远航</option><option value="pearl">珠江 · 夜潮</option><option value="monsoon">印度洋 · 季风</option></select></label>
        </section>
        <section><h3>语言与播报</h3>
        <label>界面语言<select id="language">${Object.entries(languages)
          .map(([k, v]) => '<option value="' + k + '">' + v[0] + '</option>')
          .join('')}</select></label>
        <label>语音跟随语言<input type="checkbox" id="followVoice"></label>
        <label>事件语音<input type="checkbox" id="speech"></label>
        <label>播报音色<select id="voice">${Object.entries(voiceLabels)
          .map(([id, label]) => '<option value="' + id + '">' + label + '</option>')
          .join('')}</select></label>
        <label>播报速度 <input type="range" id="rate" min="1" max="2.2" step="0.05"><output id="speedValue"></output></label>
        <div class="tryVoice"><small id="voiceStatus"></small><button id="sample">试听</button></div>
        <h3>电量与补给</h3>
        <label>低电量预警<select id="threshold"><option value="0">关闭</option><option value="5">5% · 剩 1 电</option><option value="10">10% · 剩 3 电</option></select></label>
        <small>低电时每秒滴答。航线足以耗尽电量时显示预计时间，补给时按实际剩余时间倒数。</small>
      </section></div>`;
    $('#actions').innerHTML =
      '<button id="apply" class="primary">保存设置</button><button id="discard">取消</button>';
    for (const key of ['fixes', 'threshold', 'rate', 'voice', 'theme', 'language'])
      $('#' + key).value = settings[key];
    for (const key of ['effects', 'music', 'followVoice', 'autoIntel', 'speech'])
      $('#' + key).checked = settings[key];
    $('#language').onchange = $('#followVoice').onchange = () => {
      voice.cancel();
      if ($('#followVoice').checked) $('#voice').value = languages[$('#language').value][2];
      voiceStatus();
    };
    $('#guided').checked = settings.guided;
    $('#keepHistory').checked = settings.history;
    $('#keepHistory').onchange = () => ($('#fixes').disabled = !$('#keepHistory').checked);
    $('#keepHistory').onchange();
    $('#voice').onchange = () => {
      $('#followVoice').checked = false;
      voice.cancel();
      voiceStatus();
    };
    $('#rate').oninput = () => {
      voice.cancel();
      $('#speedValue').textContent = Number($('#rate').value).toFixed(2) + '×';
      voiceStatus();
    };
    $('#rate').oninput();
    voiceStatus();
    $('#sample').onclick = () => {
      voice.configure({ profile: $('#voice').value, rate: Number($('#rate').value) });
      voiceStatus();
      voice.sample();
    };
    $('#discard').onclick = close;
    $('#apply').onclick = async () => {
      const values = {
        language: $('#language').value,
        theme: $('#theme').value,
        followVoice: $('#followVoice').checked,
        autoIntel: $('#autoIntel').checked,
        effects: $('#effects').checked,
        music: $('#music').checked,
        voice: $('#voice').value,
        speech: $('#speech').checked,
        guided: $('#guided').checked,
        history: $('#keepHistory').checked,
        rate: Number($('#rate').value),
        threshold: Number($('#threshold').value),
        fixes: Number($('#fixes').value),
      };
      try {
        const saved = await post('settings', { settings: values });
        const prior = locale();
        settings = saved;
        if (prior !== locale()) {
          const local = await post('view', { id }).catch(() => null);
          if (local && local.tick === s.tick) s = local;
          for (const row of $('#feed').children) {
            const variants = localizedLog.get(row);
            if (variants)
              row.lastChild.textContent = variants[locale().startsWith('en') ? 'en' : locale()];
          }
          lastContact = '';
        }
        if (modal.open && dialogType === 'settings') close();
        else applySettings();
        notice('对战设置已保存', 'good');
      } catch {
        if ($('#voiceStatus')) $('#voiceStatus').textContent = '保存失败，请检查启动窗口。';
      }
    };
  };
  async function historyPanel() {
    if (!panel('history', '对局回放')) return;
    const content = $('#content');
    content.textContent = '正在读取本机战报…';
    try {
      const data = await post('history', {});
      if (dialogType !== 'history' || !modal.open) return;
      content.innerHTML = '<p>选择已结束的对局，查看双方航迹与关键时刻。</p><div class="rounds"></div>';
      const rows = $('.rounds');
      if (!data.entries.length) rows.textContent = '还没有已完成的图形版对局。';
      for (const item of data.entries) {
        const row = document.createElement('button');
        row.className = 'stored';
        row.innerHTML =
          '<b>海图 ' +
          esc(item.seed) +
          '</b><time>' +
          esc(item.date) +
          '</time><span>' +
          (item.legacy ? '旧版' : '回放') +
          ' ▶</span>';
        row.onclick = async () => {
          row.disabled = true;
          try {
            const data = await post('replay', { name: item.name });
            if (row.isConnected && modal.open) {
              row.disabled = false;
              row.focus();
              showReplay(data, item.name);
            }
          } catch {
            row.textContent = '战报不完整或版本不兼容，无法还原。';
          } finally {
            row.disabled = false;
          }
        };
        rows.append(row);
      }
    } catch {
      if (dialogType === 'history') content.textContent = '暂时无法读取战报。';
    }
  }
  $('#fleet').onclick = () => {
    if (!s || modal.open || phase === 'loading') return;
    const former = phase;
    setPhase('paused');
    Fleet.open({
      post,
      id,
      settings,
      muted,
      lang: locale(),
      cloudVoice: voice.cloudVoice,
      localVoice: voice.localVoice,
      leave: () => {
        if (former === 'running') begin();
        else setPhase(former);
      },
    });
  };
  $('#history').onclick = historyPanel;
  $('#help').onclick = () => popup('help');
  $('#aboutButton').onclick = () => popup('about');
  $('#notes').onclick = () => popup('notes');
  $('#mute').onclick = toggleAudio;
  $('#dismiss').onclick = close;
  modal.oncancel = (e) => {
    e.preventDefault();
    close();
  };
  function takeSound() {
    if (!ui.heard) return blocked('尚未听到信号');
    mouse = null;
    aim(ui.heard.angle);
    select('fire', true);
    notice('粗略听音方位 · 未测距', 'gold');
  }
  $('#soundLine').onclick = takeSound;
  for (const b of all('[data-order]')) {
    const name = b.dataset.order;
    b.onclick = () => command(name);
    b.title = rules[name].join('　');
    b.onpointerenter = () => {
      hoverCommand = name;
      advise();
    };
    b.onpointerleave = () => {
      hoverCommand = '';
      advise();
    };
  }
  sea.onpointermove = point;
  sea.onpointerleave = () => {
    mouse = null;
    ui.hover = null;
    if (s) {
      highlight();
      aimLine();
    }
  };
  sea.onclick = (e) => {
    point(e);
    if (ui.hover) issue(ui.mode, ui.hover, e.shiftKey);
  };
  sea.oncontextmenu = (e) => {
    e.preventDefault();
    point(e);
    if (ui.hover) addFlag(ui.hover);
  };
  document.addEventListener('keydown', (e) => {
    if (e.target === speedControl) return;
    if (e.target.id === 'aboutButton' && (e.key === 'Enter' || e.key === ' ')) return;
    if ($('#arena').open || $('#film').open || e.ctrlKey || e.metaKey || e.altKey || e.isComposing || !s)
      return;
    const k = e.key.toLowerCase();
    if (modal.open) {
      if (e.target.matches('input,select') && k !== 'escape') return;
      if (
        k === 'escape' ||
        k === 'enter' ||
        (k === 'h' && dialogType === 'help') ||
        (k === 'n' && dialogType === 'notes')
      ) {
        if (k === 'enter' && document.activeElement?.matches('button,summary,a,select,input')) return;
        e.preventDefault();
        if (!e.repeat) close();
      }
      return;
    }
    if (k === ' ' || k === 'enter' || k.startsWith('arrow')) e.preventDefault();
    if (e.repeat && !k.startsWith('arrow')) return;
    if (k === 'escape') {
      e.preventDefault();
      if (ui.mode !== 'move') select('move');
      else popup('pause');
      return;
    }
    if (k === 'enter') return pause();
    if (k === 'h' || k === '?') return popup('help');
    if (k === 'n') return popup('notes');
    if (k === 'v') return toggleAudio();
    if (k === 'r') return historyPanel();
    if (k === 'x') return toggleArea();
    if (k === ' ') return issue('ping');
    if (k === 'f') return issue('fire');
    if (k === 't') return takeSound();
    if (k === 'b') {
      if (!s.surfaced.length) return blocked('没有可见的上浮艇');
      const p = s.surfaced[0];
      mouse = null;
      aim((Math.atan2(p[0] - s.pos[0], s.pos[1] - p[1]) * 180) / Math.PI);
      return select('fire', true);
    }
    if (k === 'arrowleft' || k === 'arrowright') {
      mouse = null;
      aim(ui.aim + (k === 'arrowleft' ? -15 : 15));
      return select('fire', true);
    }
    if (/^[1-9]$/.test(k)) return echoAim(Number(k) - 1);
    const mode = { m: 'move', s: 'stop', p: 'ping', a: 'fire', g: 'flag', u: 'surface' }[k];
    if (mode) command(mode);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && phase === 'running') popup('pause');
  });
  window.addEventListener('pagehide', (e) => {
    voice.cancel();
    if (!e.persisted && id)
      navigator.sendBeacon(
        '/api/close',
        new Blob([JSON.stringify({ id })], { type: 'application/json' }),
      );
  });
  function frame(now) {
    requestAnimationFrame(frame);
    if (!s || phase === 'loading' || document.hidden) return;
    advance(now);
    if (now - lastFrame < (modal.open ? 250 : 1000 / 45)) return;
    lastFrame = now;
    if ($('#film').open || $('#arena').open) return;
    if (phase !== 'paused' && phase !== 'done') animationTime = now;
    const frac = phase === 'running' ? tickFraction(now) : pausedFraction;
    if (phase === 'running' && pendingEcho && s.tick + frac >= pendingEcho.tick) {
      audio.play('echo', pendingEcho.angle);
      pendingEcho = null;
    }
    map.render(s, ui, animationTime, frac);
  }
  newGame();
  requestAnimationFrame(frame);
})();
