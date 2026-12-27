// World coordinates use 40 drawing units per cell. The referee supplies all visibility,
// reachable sonar cells and weapon trajectories. The renderer has no enemy world state.
(() => {
  'use strict';
  const C = 40,
    W = 21 * C,
    TAU = 2 * Math.PI,
    RAD = Math.PI / 180;
  const center = (p) => [(p[0] + 0.5) * C, (p[1] + 0.5) * C];
  const key = (p) => p[1] * 21 + p[0];
  const offset = (p, a, d) => [p[0] + Math.sin(a * RAD) * d, p[1] - Math.cos(a * RAD) * d];
  const mix = (p, q, t) => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
  const color = { aqua: '#5ffff0', ice: '#e4f8ff', gold: '#ffc55a', red: '#ff765e' };
  // The live chart sees current orders only. A film can verify the arrival
  // against its recorded frame before animating a crossing.
  function fleetPosition(a, b, frac, arrival) {
    const home = center(b.pos),
      target = b.route[0];
    if (!target || b.yielding) return home;
    const same = (p, q) => p && q && key(p) === key(q);
    if (arrival && !same(arrival.boats[b.id].pos, target)) return home;
    const other = a.boats.find((o) => o.hp && same(o.pos, target));
    const end = center(target);
    const ratio = Math.min(1, (b.progress + frac) / a.moveTicks);
    if (other && same(arrival ? arrival.boats[other.id].pos : other.route[0], b.pos)) {
      // Both captains pass to starboard. This offset never changes hit cells.
      const at = mix(home, end, ratio),
        dx = end[0] - home[0],
        dy = end[1] - home[1];
      const bend = (0.38 * C * Math.sin(Math.PI * ratio)) / Math.hypot(dx, dy);
      return [at[0] - dy * bend, at[1] + dx * bend];
    }
    if (!arrival) {
      if (other && (!other.route.length || other.yielding)) return home;
      const contested = a.boats.some((o) => o.id !== b.id && o.hp && same(o.route[0], target));
      if (contested) return mix(home, end, 0.35 * ratio);
    }
    return mix(home, end, ratio);
  }
  function mineZone(c, pos, ink) {
    const [x, y] = center(pos);
    c.save();
    c.fillStyle = ink + '15';
    c.strokeStyle = ink + 'ab';
    c.setLineDash([6, 4]);
    c.lineWidth = 1.7;
    c.fillRect(x - C * 1.5, y - C * 1.5, 3 * C, 3 * C);
    c.strokeRect(x - C * 1.5, y - C * 1.5, 3 * C, 3 * C);
    c.restore();
  }
  function random(seed) {
    let n = seed | 0;
    return () => ((n = (Math.imul(n, 1664525) + 1013904223) | 0) >>> 0) / 4294967296;
  }
  function line(c, points, stroke, width = 1.5, fill = null) {
    c.beginPath();
    c.moveTo(...points[0]);
    for (let i = 1; i < points.length; i++) c.lineTo(...points[i]);
    if (fill) {
      c.closePath();
      c.fillStyle = fill;
      c.fill();
    }
    if (stroke) {
      c.strokeStyle = stroke;
      c.lineWidth = width;
      c.stroke();
    }
  }
  function arc(c, p, r, stroke, width = 1.5, a = 0, b = 360, fill = null) {
    c.beginPath();
    c.arc(...p, r, (a - 90) * RAD, (b - 90) * RAD);
    if (fill) {
      c.fillStyle = fill;
      c.fill();
    }
    if (stroke) {
      c.strokeStyle = stroke;
      c.lineWidth = width;
      c.stroke();
    }
  }
  function glow(c, p, r, fill) {
    const gradient = c.createRadialGradient(...p, 0, ...p, r);
    gradient.addColorStop(0, fill);
    gradient.addColorStop(1, fill.slice(0, 7) + '00');
    c.fillStyle = gradient;
    c.fillRect(p[0] - r, p[1] - r, r * 2, r * 2);
  }
  function light(c, stroke, blur) {
    c.shadowColor = stroke;
    c.shadowBlur = blur;
  }
  function cells(c, points, fill, stroke, inset = 1) {
    c.fillStyle = fill;
    c.lineWidth = 1.3;
    if (stroke) c.strokeStyle = stroke;
    for (const [x, y] of points) {
      c.fillRect(x * C + inset, y * C + inset, C - 2 * inset, C - 2 * inset);
      if (stroke) c.strokeRect(x * C + inset, y * C + inset, C - 2 * inset, C - 2 * inset);
    }
  }
  function tag(c, p, text, ink, background = '#071e2c') {
    c.save();
    text = window.SubLang?.t(text) ?? text;
    c.font = 'bold 14px Menlo,monospace';
    c.textBaseline = 'middle';
    c.textAlign = 'center';
    const w = c.measureText(text).width / 2 + 6;
    const x = Math.min(W - w - 2, Math.max(w + 2, p[0])),
      y = Math.min(W - 14, Math.max(14, p[1]));
    c.fillStyle = background;
    c.fillRect(x - w, y - 11, w * 2, 22);
    c.fillStyle = ink;
    c.fillText(text, x, y + 0.5);
    c.restore();
  }

  // A static bathymetric chart, generated once per map/resize, independent of mines.
  function water(c, seed) {
    const rng = random(seed + 11),
      phase = rng() * 6;
    c.fillStyle = '#0b304a';
    c.fillRect(0, 0, W, W);
    for (let i = 0; i < 24; i++)
      glow(c, [rng() * W, rng() * W], 110 + rng() * 280, i % 2 ? '#021123b5' : '#00699056');
    const n = 211,
      h = new Float32Array(n * n);
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const u = x / 22,
          v = y / 22;
        h[y * n + x] =
          Math.cos(u + phase + 0.38 * Math.sin(v * 3)) * 0.61 +
          Math.sin(v * 1.38 - u * 0.44) +
          0.28 * Math.cos(2.3 * u + v * 2) +
          0.09 * Math.cos(u * 5 - v * 4 + 0.5 * Math.sin(u * 8)) +
          0.04 * Math.sin(8 * v + u);
      }
    c.lineWidth = 0.85;
    for (let k = -12; k <= 12; k++) {
      const level = k * 0.16;
      c.beginPath();
      for (let j = 0; j < n - 1; j++)
        for (let i = 0; i < n - 1; i++) {
          const a = j * n + i,
            z = h[a],
            r = h[a + 1],
            b = h[a + n],
            d = h[a + n + 1];
          if (z > level === r > level && z > level === b > level && z > level === d > level) continue;
          let started = false;
          function point(x, y) {
            if (started) c.lineTo((i + x) * 4, (j + y) * 4);
            else c.moveTo((i + x) * 4, (j + y) * 4);
            started = !started;
          }
          if (z > level !== r > level) point((level - z) / (r - z), 0);
          if (r > level !== d > level) point(1, (level - r) / (d - r));
          if (b > level !== d > level) point((level - b) / (d - b), 1);
          if (z > level !== b > level) point(0, (level - z) / (b - z));
        }
      c.strokeStyle = k % 4 ? '#5bb8cf23' : '#64adc93d';
      c.stroke();
    }
    for (let i = 0; i < 9500; i++) {
      const x = rng() * W,
        y = rng() * W;
      c.fillStyle = i % 5 ? '#63c1d517' : '#a3f1fc44';
      c.fillRect(x, y, rng() * 1.6, 0.5 + rng() * 0.8);
    }
  }
  function sub(c, p, angle, enemy = false) {
    const ink = typeof enemy === 'string' ? enemy : enemy ? color.red : color.aqua;
    c.save();
    c.translate(...p);
    c.rotate(RAD * angle);
    light(c, '#031a2b', 5);
    line(
      c,
      [
        [-4, 11],
        [-9, 19],
        [0, 17],
        [9, 19],
        [4, 11],
        [12, 1],
        [5, -2],
        [-5, -2],
        [-12, 1],
      ],
      ink,
      1.8,
      '#184762',
    );
    const gradient = c.createLinearGradient(-7, 0, 7, 0);
    gradient.addColorStop(0, '#194766');
    gradient.addColorStop(0.35, '#efffff');
    gradient.addColorStop(0.6, ink);
    gradient.addColorStop(1, typeof enemy === 'string' ? '#19364a' : enemy ? '#b03038' : '#1c92ad');
    c.beginPath();
    c.moveTo(0, -19);
    c.bezierCurveTo(-11, -16, -6, 9, -2, 17);
    c.lineTo(2, 17);
    c.bezierCurveTo(6, 9, 11, -16, 0, -19);
    c.fillStyle = gradient;
    c.fill();
    c.strokeStyle = '#d7ffff';
    c.lineWidth = 1.3;
    c.stroke();
    c.shadowBlur = 0;
    c.fillStyle = '#12394b';
    c.fillRect(-2.3, -6, 4.6, 10);
    c.fillStyle = '#4d7580';
    c.fillRect(-3, 8, 6, 2);
    c.restore();
  }
  function mine(c, p) {
    c.save();
    c.translate(...p);
    for (let i = 0; i < 8; i++) line(c, [[0, 0], offset([0, 0], 45 * i, 14)], '#ff8676', 2.6);
    arc(c, [0, 0], 9.5, '#ffae90', 1.5, 0, 360, '#923239');
    arc(c, [0, 0], 5.8, null, 0, 0, 360, '#552531');
    line(
      c,
      [
        [-3, 0],
        [-0.5, 3],
        [4, -3],
      ],
      '#ffe9db',
      2,
    );
    c.restore();
  }
  // Distinct silhouettes stay readable at phone size and without colour.
  // The outline of the square marks the owning fleet. The mine itself is always gold on black.
  function proximityMine(c, p, teamInk) {
    const gold = '#ffdb62';
    c.save();
    c.translate(...p);
    const diamond = [
      [0, -16],
      [16, 0],
      [0, 16],
      [-16, 0],
      [0, -16],
    ];
    line(c, diamond, '#020912', 5, '#030811');
    line(c, diamond, gold, 2.4);
    arc(c, [0, 0], 3.3, null, 0, 0, 360, gold);
    for (const a of [90, 270]) {
      arc(c, [0, 0], 7.1, '#fff1ae', 1.9, a - 37, a + 37);
      arc(c, [0, 0], 18.6, teamInk || gold, 2.4, a - 31, a + 31);
    }
    c.restore();
  }

  // Team-coloured ammunition case. Use the same silhouette in the key and chart.
  function depotIcon(c, p, ink) {
    c.save();
    c.translate(...p);
    line(
      c,
      [
        [-7, -10],
        [-7, -16],
        [7, -16],
        [7, -10],
      ],
      ink,
      3,
    );
    c.fillStyle = '#041523';
    c.fillRect(-17, -10, 34, 25);
    c.strokeStyle = ink;
    c.lineWidth = 2.5;
    c.strokeRect(-17, -10, 34, 25);
    for (const x of [-9, 0, 9]) {
      line(
        c,
        [
          [x - 2.6, 7],
          [x - 2.6, -2],
          [x, -6],
          [x + 2.6, -2],
          [x + 2.6, 7],
        ],
        null,
        0,
        '#ffd478',
      );
      c.fillRect(x - 3, 9, 6, 2.5);
    }
    c.restore();
  }

  // Keep captions clear of known hazards and hulls. Only use the caller's view,
  // since a label moving aside for a hidden mine would give away its position.
  function depotCaption([x, y], w, view) {
    const avoid = [];
    if (view) {
      for (const p of view.mines) avoid.push(center(p));
      for (const d of view.drops ?? []) if (d) avoid.push(center(d.pos));
      for (const b of view.boats) {
        if (b.hp === 0 || !b.pos) continue;
        const at = center(b.pos);
        avoid.push(at, [at[0], at[1] - 32]);
      }
    }
    const side = 22 + w / 2;
    const sites = [
      [x, y + 33],
      [x, y - 33],
      [x + side, y],
      [x - side, y],
    ];
    const free = ([cx, cy]) =>
      cx > w / 2 &&
      cx < W - w / 2 &&
      cy > 12 &&
      cy < W - 20 &&
      !avoid.some(([ax, ay]) => Math.abs(cx - ax) < w / 2 + 18 && Math.abs(cy - ay) < 32);
    return sites.find(free) || [Math.max(w / 2, Math.min(W - w / 2, x)), y > W - 54 ? y - 33 : y + 33];
  }

  function depot(c, pos, ink, label, progress = null, view = null) {
    const p = center(pos),
      [x, y] = p;
    c.save();
    if (progress === null) depotIcon(c, p, ink);
    else {
      // Leave the middle of the berth clear for the loading submarine.
      for (const dx of [-19, 19])
        for (const dy of [-19, 19])
          line(
            c,
            [
              [x + dx / 2, y + dy],
              [x + dx, y + dy],
              [x + dx, y + dy / 2],
            ],
            ink,
            3,
          );
    }
    c.font = 'bold 17px system-ui,sans-serif';
    c.textAlign = 'center';
    c.textBaseline = 'middle';
    const w = Math.min(102, Math.ceil(c.measureText(label).width) + 14),
      [cx, cy] = depotCaption(p, w, view),
      left = cx - w / 2;
    c.fillStyle = '#041523';
    c.fillRect(left, cy - 12, w, progress === null ? 24 : 32);
    c.fillStyle = ink;
    c.fillText(label, cx, cy, w - 10);
    if (progress !== null) {
      c.fillStyle = '#395063';
      c.fillRect(left + 4, cy + 12, w - 8, 5);
      c.fillStyle = ink;
      c.fillRect(left + 4, cy + 12, (w - 8) * Math.min(1, Math.max(0, progress)), 5);
    }
    c.restore();
    return [cx, cy];
  }

  function fleetMines(c, view, colors) {
    const deployed = new Map();
    for (const m of view.deployed) {
      const ink = colors[view.boats[m.actor].team];
      deployed.set(key(m.pos), ink);
      mineZone(c, m.pos, ink);
    }
    for (const p of view.mines) {
      const ink = deployed.get(key(p));
      if (ink) proximityMine(c, center(p), ink);
      else mine(c, center(p));
    }
  }

  function mineBurst(c, p, age, type, cleared = false) {
    if (age < 0 || age >= 1.05) return;
    const sensor = type === 'proximity',
      gold = '#ffdb62',
      ink = sensor ? gold : '#ff6556';
    // A torpedo clearing a mine never applies area damage.
    if (sensor && !cleared) {
      const u = Math.sqrt(Math.min(1, age / 0.52));
      c.save();
      c.globalAlpha = 1 - age / 1.05;
      c.translate(...p);
      c.fillStyle = '#ffcc482a';
      c.strokeStyle = gold;
      c.lineWidth = 2.5;
      const half = C * 1.5;
      c.fillRect(-half, -half, 2 * half, 2 * half);
      c.strokeRect(-half, -half, 2 * half, 2 * half);
      arc(c, [0, 0], u * half, '#ffe78a', 3.5);
      for (let i = 0; i < 8; i++) {
        const end = offset([0, 0], 45 * i, C * (i % 2 ? Math.SQRT2 : 1));
        line(c, [mix([0, 0], end, u * 0.55), mix([0, 0], end, u)], gold, 2.3);
      }
      c.restore();
    }
    c.save();
    c.translate(...p);
    const scale = sensor && !cleared ? 0.82 : 0.43;
    c.scale(scale, scale);
    splash(c, [0, 0], age, ink);
    c.restore();
  }

  function flag(c, p) {
    c.save();
    c.translate(...p);
    line(
      c,
      [
        [-8, 14],
        [-8, -14],
        [13, -8],
        [-8, 0],
      ],
      '#382826',
      3.5,
      color.gold,
    );
    line(
      c,
      [
        [-8, 14],
        [-8, -14],
        [13, -8],
        [-8, 0],
      ],
      '#ffe188',
      1.9,
      color.gold,
    );
    line(
      c,
      [
        [-13, 14],
        [-3, 14],
      ],
      '#fff1be',
      2.3,
    );
    c.restore();
  }
  function echo(c, p, label = '?', active = false) {
    c.save();
    c.translate(...p);
    line(
      c,
      [
        [0, -14],
        [14, 0],
        [0, 14],
        [-14, 0],
      ],
      active ? '#fff3be' : '#ffbf50',
      2.2,
      '#46361a',
    );
    c.fillStyle = '#ffe09d';
    c.textAlign = 'center';
    c.textBaseline = 'middle';
    c.font = 'bold 16px Menlo,monospace';
    c.fillText(label, 0, 1);
    c.restore();
  }
  // The referee rasterizes a straight ray to test collisions. Draw that ray,
  // not the alternating axial/diagonal steps. Genuine detours keep their bends.
  function flight(origin, path, angle, steps, target = null) {
    const start = center(origin);
    const elapsed = Math.max(0, Math.min(steps, path.length));
    const fits = (x, y) =>
      path.every(
        ([u, v], i) =>
          Math.abs(u - origin[0] - x * (i + 1)) <= 0.500001 &&
          Math.abs(v - origin[1] - y * (i + 1)) <= 0.500001,
      );
    let dx = Math.sin(angle * RAD),
      dy = -Math.cos(angle * RAD);
    let scale = Math.max(Math.abs(dx), Math.abs(dy));
    dx /= scale;
    dy /= scale;
    if (!fits(dx, dy) && target) {
      const x = target[0] - origin[0],
        y = target[1] - origin[1],
        length = Math.max(Math.abs(x), Math.abs(y));
      if (length && fits(x / length, y / length)) {
        dx = x / length;
        dy = y / length;
        angle = (Math.atan2(dx, -dy) / RAD + 360) % 360;
      }
    }
    if (fits(dx, dy)) {
      const at = [start[0] + C * dx * elapsed, start[1] + C * dy * elapsed];
      return { at, angle, trail: [start, at] };
    }
    const cells = [start, ...path.map(center)],
      n = Math.min(Math.floor(elapsed), path.length - 1);
    const p = cells[n],
      q = cells[n + 1],
      at = mix(p, q, elapsed - n);
    return {
      at,
      angle: (Math.atan2(q[0] - p[0], p[1] - q[1]) / RAD + 360) % 360,
      trail: [...cells.slice(0, n + 1), at],
    };
  }
  function splash(c, p, age, ink) {
    if (age < 0 || age >= 1.05) return;
    const u = age / 1.05;
    c.save();
    c.globalAlpha = 1 - u;
    glow(c, p, 80 * (1 + u), ink + 'b0');
    arc(c, p, 10 + 54 * Math.sqrt(u), '#eefeff', 3 * (1 - u) + 0.6);
    arc(c, p, 7 + 39 * Math.sqrt(u), ink, 4);
    for (let i = 0; i < 30; i++) {
      const a = i * 137.51,
        d = (32 + ((i * 19) % 54)) * Math.sqrt(u);
      const q = offset(p, a, d);
      q[1] += u * u * 24;
      const tip = offset(q, a, 3 + (i % 7) * (1 - u));
      line(c, [q, tip], i % 3 ? '#c3f9ff' : ink, 1 + (i % 3));
    }
    c.restore();
  }
  function missile(c, p, angle, ink, length = 32) {
    c.save();
    c.translate(...p);
    c.rotate(RAD * angle);
    const g = c.createLinearGradient(0, 0, 0, length);
    g.addColorStop(0, ink);
    g.addColorStop(1, ink + '00');
    c.fillStyle = g;
    c.fillRect(-1.6, 2, 3.2, length);
    line(
      c,
      [
        [-4, 9],
        [0, 6],
        [4, 9],
      ],
      ink,
      3,
    );
    light(c, ink, 7);
    line(
      c,
      [
        [0, 6],
        [0, -8],
      ],
      ink,
      5,
    );
    line(
      c,
      [
        [0, -1],
        [0, -8],
      ],
      color.ice,
      2,
    );
    c.restore();
  }
  function legend(canvas, id) {
    canvas.width = canvas.height = 80;
    const c = canvas.getContext('2d');
    c.scale(2, 2);
    c.lineJoin = c.lineCap = 'round';
    const p = [20, 20];
    if (id === 'own') sub(c, p, 60);
    if (id === 'enemy') sub(c, p, 240, true);
    if (id === 'reef') {
      Reefs.draw(c, [[0, 0]], 14, C);
    }
    if (id === 'mine') mine(c, p);
    if (id === 'proximity') proximityMine(c, p);
    if (id === 'depot') depotIcon(c, p, color.aqua);
    if (id === 'flag') flag(c, p);
    if (id === 'echo') echo(c, p);
    if (id === 'ours' || id === 'threat') missile(c, p, 45, id === 'ours' ? color.aqua : color.red, 19);
    if (id === 'overlap') {
      cells(c, [[0, 0]], '#ffd35233', '#ffcf69', 6);
      line(
        c,
        [
          [8, 20],
          [32, 20],
        ],
        color.gold,
        2,
      );
      line(
        c,
        [
          [20, 8],
          [20, 32],
        ],
        color.gold,
        2,
      );
    }
    if (id === 'fog') {
      cells(c, [[0, 0]], '#09273c', '#42647a', 5);
      for (let x = -1; x < 2; x++)
        line(
          c,
          [
            [x * 8 + 13, 28],
            [x * 8 + 27, 12],
          ],
          '#506d83',
          2,
        );
    }
  }
  function backdrop(s, size) {
    const tile = document.createElement('canvas');
    tile.width = tile.height = size;
    const c = tile.getContext('2d');
    c.scale(size / W, size / W);
    c.lineJoin = c.lineCap = 'round';
    water(c, s.seed);

    c.beginPath();
    for (let i = 1; i < 21; i++) {
      c.moveTo(i * C, 0);
      c.lineTo(i * C, W);
      c.moveTo(0, i * C);
      c.lineTo(W, i * C);
    }
    c.strokeStyle = '#88c8e07d';
    c.lineWidth = 1.15;
    c.stroke();
    for (let x = 1; x < 21; x++)
      for (let y = 1; y < 21; y++) {
        c.fillStyle = '#9dd4e270';
        c.fillRect(C * x - 1, C * y - 1, 2, 2);
      }
    Reefs.draw(c, s.rocks, s.seed, C);
    return tile;
  }
  function fan(c, p, a, allowed, phase, sweeping = false, mineRange = null) {
    c.save();
    // The fine dashed rim shows the nominal range even across a reef shadow.
    c.setLineDash([3, 6]);
    arc(c, p, 9 * C, '#86e3bb99', 1.6, a - 45, a + 45);
    c.setLineDash([]);
    c.beginPath();
    for (const [x, y] of allowed) c.rect(x * C, y * C, C, C);
    // Retain the origin for the apex even though one cannot echo oneself.
    c.rect(p[0] - 20, p[1] - 20, C, C);
    c.clip();
    c.beginPath();
    c.moveTo(...p);
    c.arc(...p, 9 * C, (a - 135) * RAD, (a - 45) * RAD);
    c.closePath();
    const fill = c.createRadialGradient(...p, 0, ...p, 9 * C);
    fill.addColorStop(0, '#20f6c201');
    fill.addColorStop(0.8, '#16e7bd2d');
    fill.addColorStop(1, '#17ffbd42');
    c.fillStyle = fill;
    c.fill();
    c.strokeStyle = '#4ef2c8aa';
    c.lineWidth = 1.7;
    c.stroke();
    c.setLineDash([4, 6]);
    for (const r of [3, 6]) arc(c, p, r * C, '#59edd690', 1.25, a - 45, a + 45);
    c.setLineDash([]);
    if (mineRange > 0 && mineRange < 9) arc(c, p, mineRange * C, '#ffd478', 2.4, a - 45, a + 45);
    const d = phase * 9 * C;
    light(c, '#21efae', sweeping ? 13 : 4);
    if (sweeping) {
      for (let i = 0; i < 14; i++)
        if (d > i * 3) {
          c.globalAlpha = (1 - i / 14) * 0.45;
          arc(c, p, d - i * 3, '#41ffba', 3, a - 45, a + 45);
        }
      c.globalAlpha = 1;
      arc(c, p, d, '#adffdf', 3, a - 45, a + 45);
    } else {
      c.globalAlpha = 0.4 * Math.sin(phase * Math.PI);
      arc(c, p, d, '#5ef5b9', 1.7, a - 45, a + 45);
    }
    c.restore();
  }
  class SeaMap {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d', { alpha: false });
      this.resize = new ResizeObserver(() => this.measure());
      this.resize.observe(canvas);
      this.measure();
      this.reset();
    }
    measure() {
      const size = Math.max(
        1,
        Math.round(this.canvas.getBoundingClientRect().width * Math.min(2, devicePixelRatio || 1)),
      );
      if (this.canvas.width !== size) {
        this.canvas.width = this.canvas.height = size;
        this.base = null;
      }
    }
    reset() {
      this.base = null;
      this.pulses = [];
      this.impacts = [];
      this.sound = null;
      this.bearing = 90;
    }
    impact(cell, text, own = true) {
      const now = performance.now();
      this.impacts.push({ cell, text, own, now });
      if (own && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        this.canvas.style.transformOrigin =
          ((cell[0] + 0.5) / 21) * 100 + '% ' + ((cell[1] + 0.5) / 21) * 100 + '%';
        this.canvas.animate(
          {
            transform: [
              'none',
              'translate(3px,-3px) scale(1.045)',
              'translate(-3px,2px) scale(1.03)',
              'translate(2px,1px) scale(1.02)',
              'none',
            ],
          },
          { duration: 390, easing: 'ease-out' },
        );
      }
    }
    pulse(cell, ink) {
      this.pulses.push({ cell, ink, time: performance.now() });
    }
    coordinates(event) {
      const r = this.canvas.getBoundingClientRect();
      return [((event.clientX - r.left) * 21) / r.width, ((event.clientY - r.top) * 21) / r.height];
    }
    render(s, ui, now, frac) {
      if (!s) return;
      const c = this.ctx,
        size = this.canvas.width;
      if (!this.base) this.base = backdrop(s, size);
      c.drawImage(this.base, 0, 0);
      c.save();
      c.scale(size / W, size / W);
      c.lineJoin = c.lineCap = 'round';
      const home = center(s.pos),
        tick = s.tick + frac,
        t = tick / s.hz;
      const moving = s.route.length && s.heading != null;
      const me = moving
        ? mix(home, center(s.route[0]), Math.min(1, (s.progress + frac) / s.moveTicks))
        : home;
      this.bearing = moving ? s.heading : this.bearing;
      // Unsurveyed water is dim; charted outcrops still have a recognizable outline.
      c.beginPath();
      c.rect(0, 0, W, W);
      for (const [x, y] of s.explored) c.rect(x * C, y * C, C, C);
      c.save();
      c.fillStyle = '#0111295c';
      c.fill('evenodd');
      c.clip('evenodd');
      c.beginPath();
      for (let x = 0; x < 2 * W; x += 11) {
        c.moveTo(x, 0);
        c.lineTo(x - W, W);
      }
      c.strokeStyle = '#70b5d30d';
      c.lineWidth = 1;
      c.stroke();
      c.restore();
      if (s.inset) {
        c.beginPath();
        c.rect(0, 0, W, W);
        const i = s.inset * C;
        c.rect(i, i, W - 2 * i, W - 2 * i);
        c.fillStyle = '#bc344944';
        c.fill('evenodd');
        c.strokeStyle = '#fc6d71';
        c.lineWidth = 2;
        c.strokeRect(i, i, W - 2 * i, W - 2 * i);
      }
      if (s.mode === 'depot' && s.tick >= s.endgameTicks) {
        c.fillStyle = '#69de8133';
        c.fillRect(8 * C, 8 * C, 5 * C, 5 * C);
        c.strokeStyle = '#83ffc0';
        c.strokeRect(8 * C, 8 * C, 5 * C, 5 * C);
      }
      const newest = s.sweeps.at(-1),
        age = newest ? (tick - newest.tick) / s.hz : 1e3;
      const fire = ui.mode === 'fire';
      let shot = fire && ui.target ? ui.plan || { path: [], seeker: [] } : s.preview.courses[ui.aim];
      const intercept =
        fire && s.detonateMines
          ? shot.path.findIndex((p) => s.mines.some((q) => key(p) === key(q)))
          : -1;
      if (intercept >= 0) {
        const path = shot.path.slice(0, intercept + 1);
        const seeker = shot.seeker.filter((p) =>
          path.slice(0, -1).some((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) <= 1),
        );
        shot = { ...shot, path, seeker, blocked: null };
      }
      const preview = ui.mode === 'ping' || ((!s.tick || (ui.hover && !moving)) && ui.mode === 'move');
      if (!s.refill && !s.done) {
        if (preview && age > 1.25) fan(c, home, ui.scan, s.preview.fans[ui.scan], (now % 3500) / 3500);
        if (fire) {
          cells(c, shot.seeker, '#ff654116', '#ff865044', 1);
          cells(c, shot.path, '#ff7a442b', null, 1);
          if (shot.blocked) {
            const [x, y] = center(shot.blocked);
            line(
              c,
              [
                [x - 9, y - 9],
                [x + 9, y + 9],
              ],
              color.red,
              3,
            );
            line(
              c,
              [
                [x + 9, y - 9],
                [x - 9, y + 9],
              ],
              color.red,
              3,
            );
          }
        }
        if ((preview || fire) && shot.path.length) {
          const end = center(shot.path.at(-1));
          const ink = fire ? '#ff9460' : '#bbfff0';
          c.setLineDash([7, 6]);
          line(c, [home, ...shot.path.map(center)], ink, fire ? 2.4 : 1.65);
          c.setLineDash([]);
          if (fire && ui.target) {
            const split = shot.path.findIndex((p) => key(p) === key(ui.target));
            if (split >= 0) {
              const target = center(ui.target);
              line(c, [home, ...shot.path.slice(0, split + 1).map(center)], '#ffc47e', 3);
              line(
                c,
                [45, 135, 225, 315, 45].map((a) => offset(target, a, 15)),
                color.gold,
                3,
                '#f8a9503d',
              );
            }
          }
          arc(c, end, 6, ink, 2);
          arc(c, end, 1.7, ink, 2);
          if (fire && intercept < 0) arc(c, end, C, '#ff9f66aa', 1.4);
          if (intercept >= 0) {
            arc(c, end, 20, color.red, 3);
            tag(c, [end[0], end[1] + (end[1] > W - 65 ? -34 : 34)], '水雷拦截', color.red);
          }
        }
      }
      if (age <= 1.25) fan(c, center(newest.origin), newest.angle, newest.cells, age / 1.25, true);
      if (moving) {
        c.setLineDash([6, 6]);
        c.lineDashOffset = -t * 14;
        line(c, [me, ...s.route.map(center)], '#67f7ff', 2.7);
        c.setLineDash([]);
        for (const p of s.route) arc(c, center(p), 2, '#bdfffa', 2);
        for (const p of s.waypoints) arc(c, center(p), 10, color.aqua, 2, 0, 360, '#32efd633');
        if (ui.mode === 'move' && s.waypoints.length) {
          const goal = s.waypoints.at(-1),
            target = center(goal);
          const eta = Math.ceil((s.route.length * s.moveTicks - s.progress) / s.hz);
          const where = String.fromCharCode(65 + goal[0]) + (goal[1] + 1);
          tag(
            c,
            [target[0], target[1] + (goal[1] >= s.pos[1] ? 1 : -1) * 28],
            where + ' · ' + eta + 's',
            color.aqua,
          );
        }
        for (let i = 0; i < 12; i++) {
          const d = (t * 19 + i * 6) % 65;
          c.globalAlpha = 0.68 * (1 - d / 65);
          arc(
            c,
            offset(me, this.bearing + 180 + (i % 2 === 0 ? -13 : 13), d + 16),
            1 + (i % 3),
            color.ice,
            0.9,
          );
        }
        c.globalAlpha = 1;
      }
      for (const sweep of s.sweeps) {
        const elapsed = (tick - sweep.tick) / s.hz;
        if (elapsed > 24) continue;
        c.globalAlpha = Math.max(0.12, 1 - elapsed / 24) * (sweep === newest ? 1 : 0.52);
        sweep.echoes.forEach((e, i) => {
          const focused = sweep === newest && ui.selected === i;
          const p = e.cells[Math.floor(e.cells.length / 2)];
          cells(c, e.cells, focused ? '#ffc25366' : '#ffbc3f30', focused ? '#fff3b2' : '#ffb955bc', 2);
          if (p && sweep === newest) echo(c, center(p), String(i + 1), focused);
        });
        c.globalAlpha = 1;
      }
      if (age < 24)
        for (const p of s.overlap) {
          const [x, y] = center(p);
          c.globalAlpha = 1 - age / 24;
          line(
            c,
            [
              [x + 6, y - 12],
              [x + 18, y - 12],
            ],
            '#fff5bb',
            3,
          );
          line(
            c,
            [
              [x + 12, y - 18],
              [x + 12, y - 6],
            ],
            '#fff5bb',
            3,
          );
          c.globalAlpha = 1;
        }
      if (ui.showArea && s.intel.at !== null) {
        cells(c, s.intel.cells, '#b38aff42', '#dbbaffbb', 1);
        // Keep the candidate boundary readable even on top of amber echo cells.
        const area = new Set(s.intel.cells.map(key));
        const open = (x, y) => x < 0 || x >= 21 || !area.has(key([x, y]));
        c.beginPath();
        for (const [x, y] of s.intel.cells) {
          const l = x * C,
            r = l + C,
            t = y * C,
            b = t + C;
          if (open(x - 1, y)) {
            c.moveTo(l, t);
            c.lineTo(l, b);
          }
          if (open(x + 1, y)) {
            c.moveTo(r, t);
            c.lineTo(r, b);
          }
          if (open(x, y - 1)) {
            c.moveTo(l, t);
            c.lineTo(r, t);
          }
          if (open(x, y + 1)) {
            c.moveTo(l, b);
            c.lineTo(r, b);
          }
        }
        c.strokeStyle = '#e5bdff';
        c.lineWidth = 3;
        c.stroke();
      }
      if (ui.keep) {
        const fixes = s.intel.fixes.slice(-ui.keep);
        fixes.forEach(({ pos }, i) => {
          if (key(pos) === key(s.pos) || s.surfaced.some((q) => key(q) === key(pos))) return;
          const p = center(pos);
          c.save();
          c.globalAlpha = 0.52 + (0.48 * (i + 1)) / fixes.length;
          c.setLineDash([5, 4]);
          arc(c, p, 16, '#e5beff', 2.6, 0, 360, '#4b26775e');
          c.setLineDash([]);
          tag(c, [p[0] + 13, p[1] - 14], '#' + (fixes.length - i), '#e7ceff', '#322547');
          c.restore();
        });
      }
      for (const p of s.mines) mine(c, center(p));
      for (const p of ui.flags.values()) {
        const q = center(p);
        if (s.mines.some((m) => key(m) === key(p)) || key(p) === key(s.pos)) {
          c.save();
          c.translate(q[0] + 12, q[1] - 11);
          c.scale(0.7, 0.7);
          flag(c, [0, 0]);
          c.restore();
        } else flag(c, q);
      }
      for (const p of s.surfaced) {
        arc(c, center(p), 22, color.red, 2);
        sub(c, center(p), 0, true);
      }
      for (const torp of s.outgoing) {
        const progress = (tick - torp.fired) / s.torpedoTicks;
        const f = flight(torp.origin, torp.path, torp.launchAngle ?? torp.angle, progress, torp.target);
        line(c, f.trail, '#5df9e5a0', 2);
        missile(c, f.at, f.angle, color.aqua, 65);
      }
      for (const [p, a] of s.threats) {
        const q = center(p);
        glow(c, q, 32, '#ff3e2888');
        arc(c, q, 17 + Math.sin(t * 12) * 2, '#ff624b', 1.6);
        missile(c, q, a, color.red, 40);
      }
      if (ui.heard && s.tick - ui.heard.tick < 24) {
        const a = ui.heard.angle,
          b = center(ui.heard.pos);
        c.globalAlpha = Math.max(0.12, 1 - (s.tick - ui.heard.tick) / 24);
        for (let i = 0; i < 2; i++) arc(c, b, 53 + i * 7, '#ffad69', 2.4, a - 38, a + 38);
        c.globalAlpha = 1;
      }
      glow(c, me, 56, '#32f5d762');
      arc(c, me, 24, color.aqua, 1.8, 0, 360, '#062836b3');
      for (let i = 0; i < 4; i++) arc(c, me, 29, '#98fff1', 2, i * 90 - 8, i * 90 + 8);
      if (s.refill) arc(c, me, 35, '#9ed6ff', 3, 0, 360 * (1 - s.refill / s.refillTicks));
      sub(c, me, this.bearing);
      if (!s.tick && !ui.hover) {
        tag(c, [home[0], home[1] + 46], '我方', color.aqua);
        tag(
          c,
          offset(home, ui.scan, 4.5 * C).map((x, i) => x - (i ? 18 : 0)),
          '声呐 ' + String(ui.scan).padStart(3, '0') + '°',
          '#9cffe9',
        );
      }
      if (ui.hover && !ui.pinned) {
        const p = ui.hover,
          ink = fire ? color.red : ui.mode === 'flag' ? color.gold : color.aqua;
        cells(c, [p], ink + '22', ink, 1.7);
      }
      this.impacts = this.impacts.filter((f) => now - f.now < 1850);
      for (const f of this.impacts) {
        const age = (now - f.now) / 1000,
          p = center(f.cell);
        const ink = f.own ? '#ff865f' : '#ffd187';
        splash(c, p, age, ink);
        tag(c, [p[0], p[1] + (p[1] < 74 ? 55 : -55)], f.text, ink, '#341e26');
      }
      this.pulses = this.pulses.filter((f) => now - f.time < 750);
      for (const f of this.pulses) {
        const m = Math.max(0, (now - f.time) / 750);
        c.globalAlpha = 1 - m;
        arc(c, center(f.cell), 6 + 36 * Math.sqrt(m), f.ink, 2.8);
      }
      c.restore();
    }
  }
  window.SeaMap = SeaMap;
  SeaMap.legend = legend;
  SeaMap.paint = {
    fleetPosition,
    mineZone,
    proximityMine,
    depot,
    fleetMines,
    mineBurst,
    splash,
    flight,
    backdrop,
    center,
    offset,
    mix,
    sub,
    arc,
    tag,
    mine,
    missile,
    line,
    fan,
    glow,
    cells,
    color,
    W,
    C,
  };
})();
