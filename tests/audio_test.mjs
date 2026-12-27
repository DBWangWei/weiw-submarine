// Offline audio regression checks. Run with node --test tests/audio_test.mjs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const script = readFileSync(new URL("../submarine/gui/audio.js", import.meta.url), "utf8");
const kinds = [
  "click", "move", "stop", "ping", "echo", "fire", "threat", "hit", "damage",
  "mine", "proximity", "low", "surface", "ready", "flag", "blocked", "win", "loss",
  "heard_ping", "heard_move", "heard_fire", "heard_pump",
];

function param() {
  return {
    value: 0,
    setValueAtTime(v) { this.value = v; },
    setTargetAtTime(v) { this.value = v; },
    linearRampToValueAtTime(v) { this.value = v; },
    cancelScheduledValues() {},
  };
}

function fixture(options = {}) {
  const sources = [];
  const node = () => ({ connect(next) { this.next = next; return next; }, disconnect() {} });
  class Context {
    currentTime = 0;
    state = "suspended";
    destination = node();
    constructor() {
      if (options.throws) throw Error("Unavailable");
      if (options.mono) this.createStereoPanner = undefined;
      env.context = this;
    }
    resume() { this.state = "running"; return Promise.resolve(); }
    close() { this.state = "closed"; return Promise.resolve(); }
    createGain() { return { ...node(), gain: param() }; }
    createStereoPanner() { return { ...node(), pan: param() }; }
    createBuffer(channels, length, rate) {
      assert.equal(channels, 1);
      const pcm = new Float32Array(length);
      return { duration: length / rate, getChannelData() { return pcm; } };
    }
    createBufferSource() {
      return {
        ...node(),
        start() { sources.push(this); },
        stop(time) { this.stopped = time; this.onended?.(); },
      };
    }
  }
  const env = { sources };
  const window = {};
  if (!options.missing) window[options.webkit ? "webkitAudioContext" : "AudioContext"] = Context;
  vm.runInNewContext(script, { window });
  env.audio = new window.SubAudio();
  return env;
}

function pan(source) {
  for (let n = source; n; n = n.next) if (n.pan) return n.pan.value;
}

test("unlock requires an explicit gesture, resumes interruptions, and supports older WebKit", () => {
  for (const options of [{}, { webkit:true, mono:true }]) {
    const env = fixture(options);
    const { audio, sources } = env;
    audio.play("ping");
    assert.equal(env.context, undefined);
    audio.unlock();
    const ctx = env.context;
    assert.equal(ctx.state, "running");
    ctx.state = "interrupted";
    audio.unlock();
    assert.equal(env.context, ctx);
    assert.equal(ctx.state, "running");
    audio.play("ready");
    assert.equal(sources.length, 1);
    audio.close();
    assert.equal(ctx.state, "closed");
  }
});

test("all cues are distinct finite PCM with clean edges, audible signal and peak headroom", () => {
  const env = fixture();
  const { audio, sources } = env;
  audio.unlock();
  const buffers = new Set();
  for (const kind of kinds) {
    env.context.currentTime += 3;
    audio.play(kind);
    const source = sources.at(-1);
    assert.ok(!source.loop);
    assert.ok(source.buffer.duration > .02 && source.buffer.duration < 2.5, kind);
    const pcm = source.buffer.getChannelData(0);
    let sum = 0, peak = 0;
    for (const v of pcm) {
      sum += v * v;
      peak = Math.max(peak, Math.abs(v));
    }
    assert.ok(Math.abs(pcm[0]) < .001 && Math.abs(pcm.at(-1)) < .001, kind);
    const rms = Math.sqrt(sum / pcm.length);
    assert.ok(rms > .005 && rms < .24 && peak < .95, kind + " " + rms + " " + peak);
    buffers.add(pcm.subarray(0, 1000).join(","));
    source.onended?.();
  }
  assert.equal(buffers.size, kinds.length);
  assert.equal(sources.length, kinds.length);
  audio.play("no-such-effect");
  assert.equal(sources.length, kinds.length);
});

test("compass pans east/right and west/left, repeated warnings are throttled", () => {
  const { audio, sources } = fixture();
  audio.unlock();
  audio.play("heard_ping", 90);
  audio.play("heard_ping", 90);
  assert.equal(sources.length, 1);
  assert.ok(pan(sources[0]) > .4);
  audio.play("heard_fire", 270);
  assert.ok(pan(sources[1]) < -.4);
  audio.play("mine", 180);
  assert.ok(Math.abs(pan(sources[2])) < .01);
});

test("movement uses one quiet loop, turns in place and fades on pause or stop", () => {
  const { audio, sources } = fixture();
  audio.unlock();
  audio.engine(true, 90);
  const motor = sources[0];
  assert.equal(motor.loop, true);
  assert.ok(pan(motor) > 0);
  audio.engine(true, 270);
  assert.equal(sources.length, 1);
  assert.ok(pan(motor) < 0);
  const pcm = motor.buffer.getChannelData(0);
  const rms = Math.sqrt(pcm.reduce((s, v) => s + v*v, 0) / pcm.length);
  assert.ok(rms > .002 && rms < .06);
  assert.ok(Math.abs(pcm.at(-1) - pcm[0]) < .01);
  audio.play("ping");
  audio.pause(true);
  assert.ok(sources.every(s => s.stopped < .15));
  audio.mute(true);
  audio.pause(false);
  audio.play("fire");
  assert.equal(sources.length, 2);
  audio.mute(false);
  assert.equal(sources.length, 3);
  assert.equal(sources[2].loop, true);
  audio.engine(false);
  assert.ok(sources[2].stopped < .15);
  audio.volume(0);
  audio.volume(1);
  audio.close();
});

test("no audio device or refused context does not interrupt gameplay", () => {
  for (const options of [{missing:true}, {throws:true}]) {
    const { audio } = fixture(options);
    audio.unlock();
    audio.engine(true);
    audio.play("fire");
    audio.mute(true);
    audio.volume(.5);
    audio.pause(true);
    audio.close();
  }
});
