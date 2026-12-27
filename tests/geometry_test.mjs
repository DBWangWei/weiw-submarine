// Offline canvas geometry checks. Run with node --test tests/geometry_test.mjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const env = vm.createContext({ document: { getElementById: () => ({}) } });
env.window = env;
for (const file of ['reefs.js', 'map.js', 'replay.js', 'intents.js', 'fleet_movie.js']) {
  const script = readFileSync(new URL('../submarine/gui/' + file, import.meta.url), 'utf8');
  vm.runInContext(script, env, { filename: file });
}
const { SeaMap, ReplayFilm, Reefs } = env;
const { C, W, flight, center } = SeaMap.paint;

function near(actual, expected, epsilon = 1e-7) {
  assert.ok(Math.abs(actual - expected) <= epsilon, actual + ' differs from ' + expected);
}

function point(actual, expected) {
  near(actual[0], expected[0]);
  near(actual[1], expected[1]);
}

// Capture the stroke immediately preceding each translated, rotated sprite. This
// exercises the real map and film renderers without a browser or a canvas module.
function trace() {
  let path, trail, at;
  const c = {
    sprites: [],
    beginPath() {
      path = [];
    },
    moveTo(...p) {
      path.push(p);
    },
    lineTo(...p) {
      path.push(p);
    },
    stroke() {
      trail = path;
    },
    translate(...p) {
      at = p;
    },
    rotate(radians) {
      this.sprites.push({ at, trail, angle: (radians * 180) / Math.PI });
    },
    createLinearGradient() {
      return { addColorStop() {} };
    },
    createRadialGradient() {
      return { addColorStop() {} };
    },
    measureText() {
      return { width: 42 };
    },
  };
  for (const key of [
    'arc',
    'rect',
    'clip',
    'fill',
    'fillRect',
    'fillText',
    'drawImage',
    'strokeRect',
    'closePath',
    'bezierCurveTo',
    'setLineDash',
    'save',
    'restore',
    'scale',
  ]) {
    c[key] = () => {};
  }
  return c;
}

function checkRenderers({ origin, path, angle, target, impact }, steps, expected) {
  const fired = 13,
    torpedoTicks = 8;
  const time = fired + steps * torpedoTicks;
  const ctx = trace();
  const map = Object.create(SeaMap.prototype);
  map.reset();
  Object.assign(map, { ctx, canvas: { width: W }, base: {} });
  // A guided torpedo can report its current raster heading separately from
  // launchAngle. The current heading must not replace the original launch ray.
  const live = {
    tick: Math.floor(time),
    hz: 4,
    torpedoTicks,
    pos: [1, 1],
    route: [],
    explored: [],
    sweeps: [],
    mines: [],
    threats: [],
    surfaced: [],
    preview: { courses: {} },
    outgoing: [{ origin, path, launchAngle: angle, angle: 180, fired, target }],
  };
  map.render(live, { flags: new Map() }, 0, time % 1);

  const film = trace();
  const recording = {
    starts: [
      [1, 1],
      [20, 20],
    ],
    initialHp: [2, 2],
    ammoCapacity: 4,
    hz: 4,
    torpedoTicks,
    mines: [],
    events: [
      {
        kind: 'fire',
        actor: 0,
        tick: fired,
        until: fired + (impact ?? path.length) * torpedoTicks,
        pos: origin,
        path: impact ? path.slice(0, impact) : path,
        plannedPath: impact ? path : undefined,
        angle,
        target_cell: target,
        ammo: 3,
        hp: 2,
      },
    ],
  };
  ReplayFilm.render(film, {}, recording, time, ReplayFilm.frame(recording, time));
  assert.equal(ReplayFilm.frame(recording, fired - 1).shots.length, 0);
  assert.equal(ReplayFilm.frame(recording, recording.events[0].until).shots.length, 0);
  // With no other marks, live renders the outgoing weapon then our boat.
  // The replay renders both boats then the weapon.
  assert.equal(ctx.sprites.length, 2);
  assert.equal(film.sprites.length, 3);
  for (const sprite of [ctx.sprites[0], film.sprites[2]]) {
    point(sprite.at, expected.at);
    near(sprite.angle, expected.angle);
    assert.equal(sprite.trail.length, expected.trail.length);
    sprite.trail.forEach((p, i) => point(p, expected.trail[i]));
  }
}

// Minor-axis offsets from the referee's ordnance.course, including alternating
// diagonal and axial steps. The reference slope is independent of those offsets.
const up60 = [-1, -1, -2, -2, -3, -3, -4, -5, -5];
const up75 = [0, -1, -1, -1, -1, -2, -2, -2, -2];
for (const [angle, dx, dy, offsets] of [
  [0, 0, -1],
  [45, 1, -1],
  [60, 1, -1 / Math.sqrt(3), up60],
  [75, 1, Math.sqrt(3) - 2, up75],
  [90, 1, 0],
  [120, 1, 1 / Math.sqrt(3), up60.map((y) => -y)],
  [270, -1, 0],
]) {
  test('live and film keep a constant slope at ' + angle + ' degrees', () => {
    const origin = [10, 10];
    const path = Array.from({ length: 9 }, (_, i) => [
      10 + dx * (i + 1),
      10 + (offsets ? offsets[i] : dy * (i + 1)),
    ]);
    for (let i = 0; i <= 9 * 16; i++) {
      const steps = i / 16;
      const shot = flight(origin, path, angle, steps);
      point(shot.at, [10.5 * C + dx * C * steps, 10.5 * C + dy * C * steps]);
      near(shot.angle, angle);
      assert.equal(shot.trail.length, 2);
      point(shot.trail[0], center(origin));
      point(shot.trail[1], shot.at);
      if (i % 16 === 3) checkRenderers({ origin, path, angle }, steps, shot);
    }
    point(flight(origin, path, angle, -1).at, center(origin));
    point(flight(origin, [], angle, 4).at, center(origin));
    point(flight(origin, path, angle, 100).at, flight(origin, path, angle, 9).at);
  });
}

test('a guided bearing between presets follows its exact waypoint vector', () => {
  const origin = [10, 10],
    target = [19, 9];
  const path = Array.from({ length: 9 }, (_, i) => [11 + i, i < 4 ? 10 : 9]);
  for (const steps of [0.625, 3.5, 4.75, 7.125, 8.9375]) {
    const shot = flight(origin, path, 90, steps, target);
    point(shot.at, [(10.5 + steps) * C, (10.5 - steps / 9) * C]);
    near(shot.angle, (Math.atan2(9, 1) * 180) / Math.PI);
    checkRenderers({ origin, path, angle: 90, target }, steps, shot);
  }
});

test('a hit on step four retains the same non-axial launch ray until impact', () => {
  // The recorded prefix is horizontal. Only the full plan distinguishes this
  // from a due-east shot before it hits a mine or enters the seeker radius.
  const origin = [10, 10],
    target = [19, 9];
  const path = Array.from({ length: 9 }, (_, i) => [11 + i, i < 4 ? 10 : 9]);
  for (const steps of [0.5, 2.25, 3.5, 3.9375]) {
    const shot = flight(origin, path, 90, steps, target);
    near(shot.angle, (Math.atan2(9, 1) * 180) / Math.PI);
    checkRenderers({ origin, path, angle: 90, target, impact: 4 }, steps, shot);
  }
});

test('an actual guided detour keeps bends before and past its waypoint', () => {
  // ordnance.plan with a reef at [10,10] and destination [14,10].
  const origin = [7, 10],
    target = [14, 10];
  const path = [
    [8, 10],
    [9, 10],
    [10, 9],
    [11, 8],
    [12, 8],
    [13, 9],
    [14, 10],
    [15, 11],
    [16, 12],
  ];
  const headings = [90, 90, 45, 45, 90, 135, 135, 135, 135];
  const cells = [origin, ...path].map(center);
  for (let i = 0; i < path.length; i++) {
    const steps = i + 0.375;
    const shot = flight(origin, path, 90, steps, target);
    const midpoint = cells[i].map((n, j) => n + 0.375 * (cells[i + 1][j] - n));
    point(shot.at, midpoint);
    near(shot.angle, headings[i]);
    assert.equal(shot.trail.length, i + 2);
    for (let j = 0; j <= i; j++) point(shot.trail[j], cells[j]);
    point(shot.trail.at(-1), midpoint);
    checkRenderers({ origin, path, angle: 90, target }, steps, shot);
  }
  point(flight(origin, path, 90, 20, target).at, cells.at(-1));
});

// Sample both sides of a shared edge, including the parts near an exposed
// corner where a continuous coastline can naturally meet the water.
function checkEdge(field, x, y, dx, dy) {
  for (const t of [0.02, 0.12, 0.28, 0.5, 0.72, 0.88, 0.98]) {
    const u = x + dx + dy * t,
      v = y + dy + dx * t;
    const h = field.height(u, v);
    for (const epsilon of [-1e-8, 1e-8])
      near(field.height(u + epsilon * dx, v + epsilon * dy), h, 1e-5);
    if (t >= 0.28 && t <= 0.72) assert.ok(h > 0, 'unexpected water line at ' + [u, v]);
  }
}

test('horizontal and vertical reef pairs share land across their join', () => {
  for (const [dx, dy] of [
    [0, 1],
    [1, 0],
  ]) {
    const f = Reefs.field(
      [
        [4, 6],
        [4 + dx, 6 + dy],
      ],
      40,
    );
    assert.equal(f.coast.size, 2);
    assert.equal(f.coast.get('4,6').length, 7);
    assert.ok(!f.coast.get('4,6').some(([x, y]) => x === dx && y === dy));
    checkEdge(f, 4, 6, dx, dy);
  }
});

test('an inland hole retains water and both inner and outer shorelines', () => {
  const ring = [];
  for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) if (x !== 2 || y !== 2) ring.push([x, y]);
  const f = Reefs.field(ring, 17);
  assert.ok(!f.coast.has('2,2'));
  assert.equal(f.height(2.5, 2.5), -1);
  assert.deepEqual(Array.from(f.coast.get('1,2'), String), ['1,0']);
  assert.deepEqual(Array.from(f.coast.get('1,1'), String), ['1,1']);
  assert.ok(f.height(1.9999, 2.5) < 0);
  assert.ok(f.height(3.0001, 2.5) < 0);
  assert.ok(f.height(0.0001, 2.5) < 0);
  assert.ok(f.height(1.5, 2.5) > 0);
  const solid = Reefs.field([...ring, [2, 2]], 17);
  assert.equal(solid.coast.get('2,2').length, 0);
  assert.ok(solid.height(2.5, 2.5) > 0);
});

test('irregular reefs have deterministic heights and only water-facing coast edges', () => {
  let joins = 0;
  for (let seed = 0; seed < 32; seed++) {
    const rocks = [];
    let state = seed + 13;
    for (let y = 0; y < 8; y++)
      for (let x = 0; x < 9; x++) {
        state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
        if (state / 2 ** 32 < 0.58) rocks.push([x, y]);
      }
    const f = Reefs.field(rocks, seed);
    const reversed = Reefs.field([...rocks].reverse(), seed);
    const land = new Set(rocks.map(String));
    assert.equal(f.coast.size, land.size);
    for (const [x, y] of rocks) {
      const water = new Set(Array.from(f.coast.get(String([x, y])), String));
      for (let u = -1; u <= 1; u++)
        for (let v = -1; v <= 1; v++) {
          assert.equal(water.has(String([u, v])), !land.has(String([x + u, y + v])));
        }
      const h = f.height(x + 0.37, y + 0.53);
      assert.ok(Number.isFinite(h) && h > 0);
      assert.equal(reversed.height(x + 0.37, y + 0.53), h);
      for (const [dx, dy] of [
        [1, 0],
        [0, 1],
      ])
        if (land.has(String([x + dx, y + dy]))) {
          checkEdge(f, x, y, dx, dy);
          joins++;
        }
    }
  }
  assert.ok(joins > 1000);
  const seedHeight = (seed) => Reefs.field([[1, 1]], seed).height(1.5, 1.5);
  assert.notEqual(seedHeight(12), seedHeight(13));
});

test('fleet swaps pass to starboard in live play and film, yielding stays in place', () => {
  const { fleetPosition } = SeaMap.paint;
  const a = { id: 0, hp: 2, pos: [6, 8], route: [[7, 8]], progress: 2 };
  const b = { id: 1, hp: 2, pos: [7, 8], route: [[6, 8]], progress: 2 };
  const view = { moveTicks: 4, boats: [a, b] };
  const swapped = { boats: [{ pos: b.pos }, { pos: a.pos }] };
  const [x, y] = center(a.pos);
  for (const arrival of [undefined, swapped]) {
    point(fleetPosition(view, a, 0, arrival), [x + C / 2, y + C * 0.38]);
    point(fleetPosition(view, b, 0, arrival), [x + C / 2, y - C * 0.38]);
  }
  point(fleetPosition(view, a, 0, view), center(a.pos));
  b.yielding = 2;
  point(fleetPosition(view, b, 0.9), center(b.pos));
  b.route = [];
  point(fleetPosition(view, a, 0.9), center(a.pos));
});

test('fleet contact and proximity mines have distinct silhouettes, legends and blast footprints', () => {
  function render(draw) {
    const fills = [], strokes = [], boxes = [], arcs = [];
    const c = {
      save() {}, restore() {}, beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, translate() {}, scale() {},
      setLineDash() {}, fillRect() {}, createRadialGradient: () => ({ addColorStop() {} }),
      arc(...args) { arcs.push(args); },
      stroke() { strokes.push(this.strokeStyle); },
      fill() { fills.push(this.fillStyle); },
      strokeRect(...args) { boxes.push(args); },
    };
    draw(c);
    return { fills, strokes, boxes, arcs };
  }
  const { fleetMines, mineBurst } = SeaMap.paint;
  const contact = render((c) => SeaMap.legend({ getContext: () => c }, 'mine'));
  const sensor = render((c) => SeaMap.legend({ getContext: () => c }, 'proximity'));
  assert.ok(contact.strokes.includes('#ff8676') && !sensor.strokes.includes('#ff8676'));
  assert.ok(sensor.fills.includes('#030811') && sensor.strokes.includes('#ffdb62'));
  const board = render((c) => fleetMines(c, {
    mines: [[1, 1], [2, 2]],
    deployed: [{ actor: 0, pos: [2, 2] }],
    boats: [{ team: 0 }],
  }, ['#abcdef']));
  assert.equal(board.fills.filter((v) => v === '#923239').length, 1);
  assert.equal(board.fills.filter((v) => v === '#030811').length, 1);
  assert.deepEqual(board.boxes, [[C, C, 3*C, 3*C]]);
  for (const [kind, cleared, size] of [
    ['contact', false, 0], ['proximity', true, 0], ['proximity', false, 1],
  ]) {
    const burst = render((c) => mineBurst(c, [120, 160], 0.25, kind, cleared));
    assert.equal(burst.boxes.length, size);
    assert.ok(burst.arcs.length >= 2);
  }
});

test('depots use the legend case, move labels clear of known mines and show empty to full loading', () => {
  const { depot, color } = SeaMap.paint;
  const c = trace(), boxes = [], bars = [];
  c.strokeRect = (...p) => boxes.push(p);
  c.fillRect = (x, y, w, h) => { if (h === 5) bars.push(w); };
  SeaMap.legend({ getContext: () => c }, 'depot');
  const site = [6, 10], p = center(site);
  const view = { boats: [{ hp: 2, pos: null }], mines: [], drops: [null, null] };
  point(depot(c, site, color.aqua, 'Depot G11', null, view), [p[0], p[1] + 33]);
  assert.equal(boxes.length, 2);
  assert.deepEqual(boxes[1], boxes[0]);
  assert.deepEqual(bars, []);
  view.mines.push([6, 11]);
  point(depot(c, site, color.aqua, 'Depot G11', null, view), [p[0], p[1] - 33]);
  view.boats.push({ hp: 2, pos: site });
  for (const progress of [0, 0.5, 1]) {
    const [, y] = depot(c, site, color.aqua, '装雷', progress, view);
    near(y, p[1]); // Avoid both the hull's ID above and the known mine below.
    const [track, filled] = bars.splice(0);
    near(filled / track, progress);
  }
  assert.equal(boxes.length, 3); // Docking brackets replace the box while occupied.
});

test('the inner mine limit is opt-in and clipped to the visible sonar sector', () => {
  const c = trace(), gold = [];
  let clipped, path;
  c.arc = (...args) => { path = args; };
  c.clip = () => { clipped = true; };
  c.stroke = () => { if (c.strokeStyle === '#ffd478') gold.push({ path, clipped }); };
  const scan = (range) => {
    clipped = false;
    SeaMap.paint.fan(c, center([3, 4]), 45, [[4, 3]], 0.3, true, range);
  };
  scan();
  assert.equal(gold.length, 0);
  scan(4);
  assert.equal(gold.length, 1);
  assert.ok(gold[0].clipped);
  assert.deepEqual(gold[0].path, [...center([3, 4]), C * 4, -Math.PI / 2, 0]);
});

test('the phone film follows the selected captain, escort, and mine-loading boat', () => {
  const c = trace(), texts = [];
  const boats = Array.from({ length: 6 }, (_, id) => ({
    id, hp: 2, kills: 0, pos: [id, 2], route: [], team: id % 2, heading: 0,
  }));
  const depots = [[6, 10], [14, 10]];
  Object.assign(boats[2], { pos: depots[0], loading: 8 });
  const a = {
    teams: 2, human: true, humanSeat: 5, boats, depots, tick: 0, limit: 200,
    bases: [[1, 10], [19, 10]], loadTicks: 16, flags: [null, null], drops: [null, null],
    mines: [], deployed: [], pings: [], shots: [], scores: [0, 0], target: 3,
    events: [{ kind: 'command', tick: 0, actor: 5, recipient: 'all', order: 'split', escort: 3 }],
  };
  c.fillText = (text) => texts.push(text);
  const movie = env.FleetMovie.scene(
    { data: { mode: 'ctf', frames: [a], hz: 4 }, lang: 'en-GB', speed: 1 },
    { c, label: c.fillText, local: (cn, hk, en) => en, stamp: String },
  );
  movie.chart({}, a, 0);
  assert.ok(texts.includes('Load 2s') && texts.includes('Depot O11'));
  texts.length = 0;
  movie.panel(a, 0);
  assert.ok(texts.includes('Loading mines 2s'));
  assert.ok(texts.includes('Player · F3'));
  assert.ok(texts.includes('B04') && texts.some((s) => s.includes('B06 → B04')));
});
