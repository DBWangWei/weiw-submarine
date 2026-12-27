// Node has no speech device. Use a controllable voice list and explicitly finish utterances.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const voiceFile = new URL('../submarine/gui/voice.js', import.meta.url);
const audioFile = new URL('../submarine/gui/audio.js', import.meta.url);
const system = { name: 'Tingting', lang: 'zh-CN', localService: true };
const remote = { name: 'Online', lang: 'zh-CN', localService: false };
const english = { name: 'Sam', lang: 'en-US', localService: true };
const first = {
  hz: 4,
  tick: 0,
  power: 32,
  capacity: 32,
  hp: 2,
  ammo: 4,
  ammoCapacity: 4,
  refill: 0,
  reload: 0,
  outside: 0,
  pos: [4, 4],
  threats: [],
  surfaced: [],
  sweeps: [],
  mines: [],
};

function game(voices = [remote, english, system], opts = {}) {
  const spoken = [],
    sounds = [],
    stopped = [];
  const engine = {
    getVoices() {
      return voices;
    },
    speak(u) {
      if (opts.fails) throw Error('synthesis-unavailable');
      spoken.push(u);
    },
    cancel() {
      stopped.push(spoken.at(-1));
    },
  };
  const window = opts.missing
    ? {}
    : {
        speechSynthesis: engine,
        SpeechSynthesisUtterance: class {
          constructor(text) {
            this.text = text;
          }
        },
      };
  if (existsSync(voiceFile))
    vm.runInNewContext(readFileSync(voiceFile, 'utf8'), { window, fetch: opts.fetch, AbortController });
  assert.equal(
    typeof window.BridgeVoice,
    'function',
    'voice controller must load as a plain browser script',
  );
  const bridge = new window.BridgeVoice({ play: (name) => sounds.push(name) });
  let current = first;
  bridge.update(null, current);
  if (!opts.locked) bridge.unlock();
  function step(changes = {}) {
    const next = { ...current, tick: current.tick + 1, sounds: [], messages: [], ...changes };
    bridge.update(current, next);
    current = next;
    return next;
  }
  function finish() {
    spoken.at(-1)?.onend?.();
  }
  return { bridge, spoken, sounds, stopped, step, finish };
}

test('only chooses a local Mandarin voice and refreshes a delayed voice list', () => {
  const voices = [remote, english, { name: 'Sinji', lang: 'zh-HK', localService: true }];
  const { bridge, spoken } = game(voices);
  assert.equal(bridge.available(), false);
  assert.equal(bridge.sample(), false);
  assert.equal(spoken.length, 0);
  voices.push({ name: 'Meijia', lang: 'zh-TW', localService: true }, system);
  assert.equal(bridge.available(), true);
  assert.equal(bridge.sample(), true);
  assert.equal(spoken[0].voice, system);
  assert.equal(spoken[0].lang, 'zh-CN');
  assert.equal(spoken[0].rate, 1.55);
  bridge.configure({ rate: 1.8 });
  bridge.sample();
  assert.equal(spoken[1].rate, 1.8);
});

test('gestures unlock narration, no-device and refused speech leave alarm effects usable', () => {
  const { step, spoken, bridge } = game([system], { locked: true });
  step({ sounds: [{ kind: 'ping', angle: 45 }] });
  assert.equal(spoken.length, 0);
  bridge.unlock();
  step({ sounds: [{ kind: 'fire', angle: 270 }] });
  assert.match(spoken[0].text, /西.*发射/);
  for (const opts of [{ missing: true }, { fails: true }]) {
    const g = game([system], opts);
    g.step({ power: 3 });
    g.step({ tick: 5 });
    assert.equal(g.spoken.length, 0);
    assert.deepEqual(g.sounds, ['low', 'tick']);
  }
});

test('active sonar summarizes new contacts and mines once, without reading hidden truth', () => {
  const { step, spoken, finish } = game();
  step({ mines: [[1, 2]] });
  step({
    sweeps: [{ tick: 2, echoes: [{}, {}] }],
    mines: [
      [1, 2],
      [3, 4],
    ],
  });
  assert.match(spoken[0].text, /两.*回波.*一.*水雷/);
  finish();
  step();
  assert.equal(spoken.length, 1);
  step({ tick: 34, sweeps: [{ tick: 34, echoes: [] }] });
  assert.match(spoken[1].text, /无回波/);
});

test('a close threat interrupts ordinary speech, stale callbacks cannot unlock an unsafe backlog', () => {
  const { step, spoken, stopped } = game();
  step({ messages: ['航线已设置，共 5 格'] });
  const stale = spoken[0];
  step({
    sounds: [
      { kind: 'ping', angle: 90 },
      { kind: 'fire', angle: 135 },
    ],
    threats: [[[6, 2], 225]],
  });
  assert.equal(stopped.length, 1);
  assert.match(spoken[1].text, /东北.*来雷/);
  stale.onend?.();
  step({ sounds: [{ kind: 'move', angle: 45 }] });
  assert.equal(spoken.length, 2);
  step({ hp: 1, messages: ['遭鱼雷命中，艇体 −1'] });
  assert.match(spoken[2].text, /受损/);
});

test('idle low battery ticks on the simulation clock, warns once, then counts only real refill seconds', () => {
  const { bridge, step, sounds, spoken, finish } = game();
  step({ power: 4 });
  const low = step({ power: 3 });
  assert.deepEqual(sounds, ['low']);
  assert.match(spoken[0].text, /电量.*三格/);
  bridge.update(low, low);
  finish();
  for (let i = 0; i < 8; i++) step();
  assert.deepEqual(sounds, ['low', 'tick', 'tick']);
  assert.equal(spoken.length, 1);
  step({ refill: 12 });
  for (let i = 11; i >= 0; i--) step({ refill: i, power: i ? 3 : 32 });
  assert.deepEqual(sounds, ['low', 'tick', 'tick', 'tick', 'tick', 'tick']);
  for (let i = 0; i < 8; i++) step();
  assert.equal(sounds.length, 6);
});

test('10%, 5%, and disabled thresholds honor actual capacity and global mute and pause', () => {
  const { bridge, step, sounds, spoken, stopped } = game();
  bridge.configure({ threshold: 5 });
  step({ power: 2 });
  assert.equal(sounds.length, 0);
  step({ power: 1 });
  assert.deepEqual(sounds, ['low']);
  bridge.configure({ paused: true });
  assert.equal(stopped.length, 1);
  step({ tick: 6 });
  bridge.configure({ paused: false, muted: true });
  assert.equal(bridge.sample(), false);
  step({ tick: 10 });
  bridge.configure({ threshold: 0, muted: false });
  step({ tick: 14 });
  assert.deepEqual(sounds, ['low']);
  bridge.configure({ threshold: 10, enabled: false });
  step({ tick: 15, capacity: 50, power: 5 });
  step({ tick: 19 });
  assert.deepEqual(sounds, ['low', 'low', 'tick']);
  assert.equal(spoken.length, 1);
  step({ tick: 23, done: true });
  assert.equal(sounds.length, 3);
});

test('actual firing, empty reserves, surfacing and recharge are distinct alerts', () => {
  const { step, spoken, finish } = game();
  step({ reload: 180, ammo: 0 });
  assert.match(spoken.at(-1).text, /最后|用尽/);
  finish();
  step({ reload: 0, ammo: 0 });
  assert.equal(spoken.length, 1);
  step({ refill: 40 });
  assert.match(spoken.at(-1).text, /上浮/);
  finish();
  step({ tick: 43, refill: 0, ammo: 4 });
  assert.match(spoken.at(-1).text, /补给完成/);
});

test('tick effect has finite click-sized PCM and no looping source', () => {
  const starts = [];
  const node = () => ({ connect() {}, disconnect() {} });
  const window = {
    AudioContext: class {
      state = 'running';
      currentTime = 0;
      createGain() {
        return { ...node(), gain: {} };
      }
      createBuffer(_, n) {
        const data = new Float32Array(n);
        return { getChannelData: () => data };
      }
      createBufferSource() {
        return {
          ...node(),
          start() {
            starts.push(this);
          },
        };
      }
    },
  };
  vm.runInNewContext(readFileSync(audioFile, 'utf8'), { window });
  const audio = new window.SubAudio();
  audio.unlock();
  audio.play('tick');
  assert.equal(starts.length, 1);
  assert.equal(starts[0].loop, false);
  const pcm = starts[0].buffer.getChannelData(0);
  assert.ok(pcm.length < 24000 * 0.2);
  assert.ok(pcm.some((v) => Math.abs(v) > 0.04));
  assert.ok(pcm.every((v) => Math.abs(v) < 0.6));
  assert.ok(Math.abs(pcm.at(-1)) < 0.001);
});

test('distinguish mine clearing from boat damage and shots outside the ring from storm damage', () => {
  const { step, spoken, finish } = game();
  step({ messages: ['鱼雷引爆水雷，已清除 (11,9)'] });
  assert.equal(spoken.at(-1).text, '已清除水雷');
  finish();
  step({ outside: 6, hp: 1, messages: ['遭鱼雷命中，艇体 −1'] });
  assert.equal(spoken.at(-1).text, '遭鱼雷命中，艇体受损');
  finish();
  step({ outside: 40, hp: 0, messages: ['圈外受损，艇体 −1'] });
  assert.equal(spoken.at(-1).text, '圈外受损');
});

test('a fresh round drops old speech, resets debounce, and re-arms the battery alert', () => {
  const { bridge, step, spoken, sounds, stopped } = game();
  step({ power: 3 });
  bridge.update(null, first);
  assert.equal(stopped.length, 1);
  step({ tick: 1, power: 3 });
  assert.equal(spoken.length, 2);
  assert.deepEqual(sounds, ['low', 'low']);
});

test('a burst of repeated propeller signals does not drown out enemy sonar', () => {
  const { step, spoken, finish } = game();
  for (let tick = 1; tick < 10; tick++) {
    step({ sounds: [{ kind: 'move', angle: 180 }] });
    finish();
  }
  step({
    sounds: [
      { kind: 'move', angle: 180 },
      { kind: 'ping', angle: 315 },
    ],
  });
  assert.deepEqual(
    spoken.map((u) => u.text),
    ['南方螺旋桨', '西北方声呐'],
  );
});

test('local WAV fallback cancels late results on pause and interrupts existing speech', async () => {
  const window = {},
    requests = [],
    sources = [];
  const fetch = async (url, opts) => {
    requests.push([url, JSON.parse(opts.body), opts.signal]);
    return { ok: true, arrayBuffer: async () => new ArrayBuffer(1) };
  };
  vm.runInNewContext(readFileSync(voiceFile, 'utf8'), { window, fetch, AbortController });
  const ctx = {
    decodeAudioData: async () => ({ duration: 1 }),
    createBufferSource() {
      const source = {
        connect() {},
        start() {
          this.started = true;
        },
        stop() {
          this.stopped = true;
        },
      };
      sources.push(source);
      return source;
    },
  };
  const narrator = new window.BridgeVoice({ ctx, master: {} });
  narrator.localVoice = true;
  narrator.unlock();
  assert.equal(narrator.sample(), true);
  narrator.configure({ paused: true });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(sources.length, 0);
  assert.equal(requests[0][2].aborted, true);
  narrator.configure({ paused: false });
  narrator.say('西北方声呐', 50);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(requests[1].slice(0, 2), ['/api/cue', { text: '西北方声呐', rate: 1.55 }]);
  assert.equal(sources[0].started, true);
  narrator.configure({ muted: true });
  assert.equal(sources[0].stopped, true);
});

test('a late cloud reply cannot speak after a higher priority report or a mute', async () => {
  const calls = [],
    heard = [];
  const window = {};
  const fetch = (url, opts) =>
    new Promise((resolve) =>
      calls.push({ url, body: JSON.parse(opts.body), signal: opts.signal, resolve }),
    );
  vm.runInNewContext(readFileSync(voiceFile, 'utf8'), { window, fetch, AbortController });
  const ctx = {
    decodeAudioData: async (data) => data,
    createBufferSource: () => ({
      connect() {},
      start() {
        heard.push(this.buffer);
      },
      stop() {
        heard.push('stopped');
      },
    }),
  };
  const voice = new window.BridgeVoice({ ctx, master: {} });
  voice.session = 'match';
  voice.cloudVoice = true;
  voice.configure({ profile: 'tobias' });
  voice.unlock();
  voice.say('已停船', 30);
  voice.say('东来雷', 100);
  assert.equal(calls[0].signal.aborted, true);
  assert.equal(calls[1].url, '/api/announce');
  assert.deepEqual(calls[1].body, {
    id: 'match',
    voice: 'tobias',
    text: '东来雷',
    rate: 1.55,
    sample: false,
  });
  for (const call of calls)
    call.resolve({
      ok: true,
      headers: { get: () => 'audio/wav' },
      arrayBuffer: async () => call.body.text,
    });
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(heard, ['东来雷']);
  voice.configure({ muted: true });
  assert.deepEqual(heard, ['东来雷', 'stopped']);
  voice.sample();
  assert.equal(calls.length, 2);
});

test('an unavailable English voice keeps the report in British English', async () => {
  const heard = [];
  const uk = { localService: true, name: 'Daniel', lang: 'en-GB' };
  const window = {
    speechSynthesis: { getVoices: () => [system, uk], speak: (s) => heard.push([s.lang, s.text]) },
    SpeechSynthesisUtterance: class {
      constructor(text) {
        this.text = text;
      }
    },
  };
  const fetch = async () => ({
    ok: true,
    headers: { get: () => 'application/json; charset=utf-8' },
    json: async () => ({ reason: 'slow', language: 'en-GB', text: 'Two echoes.' }),
  });
  vm.runInNewContext(readFileSync(voiceFile, 'utf8'), { window, fetch, AbortController });
  const voice = new window.BridgeVoice({ ctx: {} });
  voice.session = 'match';
  voice.cloudVoice = true;
  voice.configure({ profile: 'stokie' });
  voice.unlock();
  voice.say('两条回波', 65);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(heard, [['en-GB', 'Two echoes.']]);
});

const nextEvent = () => new Promise((resolve) => setImmediate(resolve));

function regionalGame(voices, language, text, options = {}) {
  const calls = [];
  const status = [];
  const fetch = async (url, opts) => {
    calls.push([url, JSON.parse(opts.body)]);
    if (url === '/api/announce') {
      if (options.failed) throw Error('network');
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => ({ reason: language === 'en-IN' ? 'local' : 'unconfigured', language, text }),
      };
    }
    return { ok: true, arrayBuffer: async () => new ArrayBuffer(1) };
  };
  const g = game(voices, { fetch });
  const { bridge } = g;
  bridge.session = 'match';
  bridge.cloudVoice = Boolean(options.cloudVoice);
  bridge.audio.ctx = {
    decodeAudioData: async (data) => data,
    createBufferSource: () => ({ connect() {}, start() {}, stop() {} }),
  };
  bridge.onStatus = (state) => status.push(state);
  return { ...g, calls, status };
}

test('regional speech matches local voices and uses translated reports without a cloud key', async () => {
  for (const [profile, language, name, lang] of [
    ['cantonese', 'zh-HK', 'Sinji', 'yue-Hant-HK'],
    ['cantonese', 'zh-HK', '善怡', 'zh_HK'],
    ['cantonese', 'zh-HK', 'Sinji', 'zh-Hant-HK'],
    ['american', 'en-US', 'Samantha', 'en_US'],
    ['indian', 'en-IN', 'Rishi', 'en-IN'],
    ['english', 'en', 'Karen', 'en-AU'],
  ]) {
    const voice = { name, lang, localService: true };
    const voices = [system, { ...voice, localService: false }, english, voice];
    const text = language === 'zh-HK' ? '兩個回波。' : 'Two echoes.';
    const g = regionalGame(voices, language, text);
    g.bridge.configure({ profile });
    g.bridge.say('两条回波', 65);
    await nextEvent();
    assert.deepEqual(g.calls, [
      ['/api/announce', { id: 'match', voice: profile, text: '两条回波', rate: 1.55, sample: false }],
    ]);
    assert.equal(g.spoken.length, 1);
    assert.equal(g.spoken[0].voice, voice);
    assert.equal(g.spoken[0].lang, lang);
    assert.equal(g.spoken[0].text, text);
    assert.equal(g.status.at(-1), profile === 'indian' ? 'local' : 'unconfigured');
  }
});

test('absent regional voices and failed announcements request the original key in the right locale', async () => {
  for (const [profile, language, failed] of [
    ['indian', 'en-IN', false],
    ['cantonese', 'zh-HK', false],
    ['american', 'en-US', true],
    ['english', 'en', true],
  ]) {
    const g = regionalGame([system, english], language, 'Sample', { cloudVoice: true, failed });
    g.bridge.configure({ profile });
    g.bridge.sample();
    await nextEvent();
    assert.equal(g.spoken.length, 0);
    assert.deepEqual(g.calls[1], [
      '/api/cue',
      { text: '声呐就绪，向东扫描', rate: 1.55, language },
    ]);
    assert.equal(g.status.at(-1), failed ? 'unavailable' : profile === 'indian' ? 'local' : 'unconfigured');
  }
});

test('a rejected device utterance uses local WAV, a cancelled one stays cancelled', async () => {
  const voice = { name: 'Rishi', lang: 'en-IN', localService: true };
  const g = regionalGame([voice, english], 'en-IN', 'Two echoes.', { cloudVoice: true });
  g.bridge.configure({ profile: 'indian' });
  g.bridge.say('两条回波', 65);
  await nextEvent();
  g.spoken[0].onerror();
  await nextEvent();
  assert.deepEqual(g.calls[1], ['/api/cue', { text: '两条回波', rate: 1.55, language: 'en-IN' }]);
  g.bridge.say('两条回波', 65);
  await nextEvent();
  g.bridge.configure({ profile: 'local' });
  g.spoken[1].onerror();
  await nextEvent();
  assert.equal(g.calls.length, 3);
});
