// Short, locally synthesized cues. Only the propeller uses a looping source.
(() => {
  'use strict';
  const rate = 24000,
    tau = 2 * Math.PI;
  const durations = new Map(
    Object.entries({
      click: 0.06,
      move: 0.32,
      stop: 0.27,
      ping: 1.32,
      echo: 0.5,
      fire: 0.93,
      threat: 0.51,
      hit: 0.8,
      damage: 0.93,
      mine: 0.84,
      proximity: 0.94,
      low: 0.65,
      tick: 0.09,
      surface: 1.1,
      ready: 0.33,
      flag: 0.16,
      blocked: 0.22,
      win: 1.04,
      loss: 1.25,
      heard_ping: 0.84,
      heard_move: 0.41,
      heard_fire: 0.67,
      heard_pump: 0.6,
      propeller: 2,
    }),
  );

  function synth(ctx, kind) {
    const buffer = ctx.createBuffer(1, Math.round(durations.get(kind) * rate), rate);
    const data = buffer.getChannelData(0);
    // Reproducible water noise, independent of the game's random seed.
    let seed = 29;
    const noise = () => (seed = (Math.imul(seed, 1664525) + 1013904223) | 0) / 2147483648;
    if (kind === 'propeller') {
      // Whole cycles in two seconds. Crossfade the filtered water at the seam.
      const overlap = rate / 16;
      let water = 0;
      for (let i = 0; i < data.length + overlap; i++) {
        const t = i / rate;
        water += 0.057 * (noise() - water);
        const blade = 0.68 + 0.32 * Math.sin(tau * 5 * t);
        const value =
          blade * (0.026 * Math.sin(tau * 79 * t) + 0.018 * Math.sin(tau * 158 * t) + 0.15 * water);
        const j = i % data.length;
        if (i < data.length) data[j] = value;
        else data[j] = value + ((data[j] - value) * j) / overlap;
      }
      return buffer;
    }

    function mix(at, seconds, strength, sample, attack = 0.004, decay = 2) {
      const start = Math.round(at * rate);
      const n = Math.min(data.length - start, Math.round(seconds * rate));
      for (let j = 0; j < n; j++) {
        const t = j / rate,
          x = j / (n - 1);
        const amp = Math.min(1, t / attack) * (1 - x) ** decay;
        data[start + j] += strength * amp * sample(t, x);
      }
    }

    // Frequency sweeps for cavitation, metallic impacts and transducer ringing.
    function tone(at, seconds, from, to, level, attack, decay) {
      mix(
        at,
        seconds,
        level,
        (t, x) => Math.sin(tau * t * (from + ((to - from) * x) / 2)),
        attack,
        decay,
      );
    }

    function wash(at, seconds, cutoff, level, attack) {
      const k = 1 - Math.exp((-tau * cutoff) / rate);
      let low = 0,
        floor = 0;
      mix(
        at,
        seconds,
        level / Math.sqrt(k),
        () => {
          low += k * (noise() - low);
          floor += 0.18 * k * (low - floor);
          return low - floor;
        },
        attack,
      );
    }

    switch (kind) {
      case 'click':
        wash(0, 0.04, 3900, 0.15);
        tone(0, 0.05, 720, 450, 0.13);
        break;
      case 'flag':
        wash(0, 0.07, 1800, 0.16);
        tone(0.02, 0.14, 1390, 1180, 0.15);
        break;
      case 'move':
        wash(0, 0.28, 920, 0.2);
        tone(0, 0.32, 135, 320, 0.23, 0.018);
        break;
      case 'stop':
        tone(0, 0.26, 225, 82, 0.24);
        wash(0.07, 0.12, 490, 0.2);
        break;
      case 'ping':
        // A single outgoing impulse, with weak, delayed returns of that same pulse.
        tone(0, 0.83, 946, 932, 0.38, 0.009, 3);
        tone(0, 0.21, 1893, 1860, 0.073);
        tone(0.27, 0.64, 942, 931, 0.105, 0.025);
        tone(0.55, 0.77, 938, 929, 0.045, 0.054);
        wash(0, 0.86, 1150, 0.065);
        break;
      case 'echo':
        tone(0, 0.48, 704, 691, 0.2, 0.03, 3);
        tone(0.03, 0.34, 712, 699, 0.08, 0.035);
        break;
      case 'heard_ping':
        tone(0, 0.78, 585, 557, 0.24, 0.025);
        tone(0.24, 0.6, 579, 554, 0.065, 0.06);
        wash(0, 0.5, 620, 0.05);
        break;
      case 'fire':
        wash(0, 0.18, 1900, 0.29);
        tone(0, 0.4, 167, 37, 0.31);
        wash(0.075, 0.85, 630, 0.29, 0.09);
        tone(0.08, 0.66, 315, 127, 0.09, 0.05);
        break;
      case 'heard_fire':
        wash(0, 0.65, 330, 0.23, 0.018);
        tone(0, 0.49, 181, 64, 0.24, 0.015);
        break;
      case 'heard_move':
        wash(0, 0.41, 480, 0.17, 0.045);
        tone(0.02, 0.36, 136, 151, 0.11, 0.045);
        break;
      case 'heard_pump':
        for (const at of [0, 0.25]) {
          wash(at, 0.34, 380, 0.18, 0.015);
          tone(at, 0.27, 198, 116, 0.15);
        }
        break;
      case 'threat':
        for (const at of [0, 0.17, 0.34]) {
          tone(at, 0.15, 785, 525, 0.27, 0.008);
          tone(at, 0.1, 1550, 1050, 0.07);
        }
        break;
      case 'proximity':
        // Two short transducer clicks before the pressure wave.
        for (const at of [0, 0.072]) {
          tone(at, 0.075, 1690, 1240, 0.18, 0.002);
          tone(at, 0.06, 2600, 2150, 0.07, 0.001);
        }
        wash(0.106, 0.23, 1800, 0.31);
        tone(0.108, 0.55, 158, 33, 0.38, 0.006);
        wash(0.146, 0.76, 330, 0.38, 0.022);
        tone(0.18, 0.7, 90, 44, 0.19, 0.01);
        break;
      case 'mine':
        wash(0, 0.28, 2350, 0.36);
        tone(0.095, 0.66, 92, 40, 0.18, 0.025);
        for (let i = 1; i <= 6; i++) tone(0.055 * i, 0.135, 390 + i * 44, 480 + i * 50, 0.036, 0.009);
        tone(0, 0.48, 134, 32, 0.35);
        wash(0.065, 0.77, 265, 0.29, 0.03);
        break;
      case 'damage':
        tone(0, 0.46, 157, 45, 0.39);
        tone(0.062, 0.8, 323, 310, 0.105, 0.002, 3);
        tone(0.084, 0.67, 498, 479, 0.064, 0.003, 2);
        wash(0, 0.44, 820, 0.31);
        wash(0.19, 0.73, 490, 0.31);
        tone(0.19, 0.51, 347, 169, 0.16);
        break;
      case 'hit':
        wash(0, 0.67, 295, 0.24, 0.017);
        tone(0, 0.54, 119, 48, 0.28, 0.012);
        wash(0.11, 0.69, 765, 0.13, 0.043);
        break;
      case 'low':
        for (const at of [0, 0.34]) {
          tone(at, 0.28, 228, 216, 0.19, 0.018);
          tone(at, 0.27, 456, 432, 0.095, 0.017);
        }
        break;
      case 'tick':
        wash(0, 0.024, 3400, 0.11, 0.001);
        tone(0, 0.08, 1140, 810, 0.12, 0.002, 3);
        break;
      case 'blocked':
        tone(0, 0.22, 149, 124, 0.24);
        tone(0, 0.18, 164, 130, 0.15);
        wash(0, 0.15, 720, 0.11);
        break;
      case 'surface':
        wash(0, 1.1, 1100, 0.27, 0.21);
        wash(0.29, 0.8, 2360, 0.12, 0.11);
        for (let i = 0; i < 9; i++) {
          const hz = 418 + 230 * noise();
          tone(0.17 + i * 0.08, 0.12, hz, 1.46 * hz, 0.1, 0.009);
        }
        break;
      case 'ready':
        tone(0, 0.33, 1150, 1138, 0.17);
        wash(0, 0.07, 2000, 0.14);
        break;
      case 'win':
        wash(0, 0.97, 1850, 0.23, 0.18);
        tone(0.098, 0.87, 827, 834, 0.21, 0.045);
        tone(0.11, 0.93, 1655, 1667, 0.064, 0.06);
        break;
      case 'loss':
        wash(0, 1.22, 318, 0.28, 0.08);
        tone(0, 1.25, 148, 35, 0.36, 0.075);
        tone(0.07, 0.92, 310, 80, 0.14, 0.09);
        break;
    }
    // A short, filtered reflection off the hull and a more distant seabed
    // reflection. Keep the original attack clear and each tail finite.
    if (
      ['fire', 'hit', 'damage', 'mine', 'proximity', 'heard_fire', 'ping', 'heard_ping'].includes(kind)
    ) {
      const dry = data.slice();
      for (const [delay, amount] of [
        [0.058, 0.2],
        [0.145, 0.13],
        [0.26, 0.08],
      ]) {
        let low = 0;
        const dt = Math.round(rate * delay);
        for (let i = dt; i < data.length; i++) {
          low += 0.17 * (dry[i - dt] - low);
          data[i] += amount * low * Math.min(1, (data.length - i) / 480);
        }
      }
    }
    return buffer;
  }

  const bearing = (angle) => 0.82 * Math.sin((tau * (Number.isFinite(angle) ? angle : 0)) / 360);

  window.SubAudio = class SubAudio {
    static synth(ctx, kind) {
      return synth(ctx, kind);
    }
    constructor() {
      this.level = 0.75;
      this.effects = true;
      this.score = null;
      this.theme = null;
      this.buffers = new Map();
      this.voices = new Set();
      this.last = new Map();
      this.moving = this.muted = this.paused = this.closed = false;
    }

    unlock() {
      if (this.closed) return false;
      try {
        if (!this.ctx) {
          const Context = window.AudioContext || window.webkitAudioContext;
          if (!Context) return false;
          const ctx = new Context();
          this.master = ctx.createGain();
          this.master.gain.value = this.level;
          this.master.connect(ctx.destination);
          this.ctx = ctx;
        }
        if (this.ctx.state !== 'running') this.ctx.resume()?.catch(() => {});
        this.sync();
        return true;
      } catch {
        return false;
      }
    }

    get enabled() {
      return this.ctx && !this.closed && !this.muted && !this.paused && this.level > 0;
    }

    volume(level) {
      if (!Number.isFinite(level)) return;
      this.level = Math.max(0, Math.min(1, level));
      this.sync();
    }
    mute(value) {
      this.muted = Boolean(value);
      this.sync();
    }
    pause(value) {
      this.paused = Boolean(value);
      this.sync();
    }
    soundtrack(theme) {
      if (theme !== this.theme) {
        this.score?.pause();
        this.scoreNode?.disconnect();
        this.score = null;
        this.theme = theme;
      }
      this.sync();
    }
    duck() {
      if (!this.score) return;
      const g = this.musicBus.gain,
        now = this.ctx.currentTime;
      g.cancelScheduledValues(now);
      g.setTargetAtTime(0.064, now, 0.034);
      g.setTargetAtTime(0.23, now + 1.25, 0.32);
    }
    sync() {
      if (this.enabled && this.theme && window.Audio) {
        if (!this.score) {
          this.score = new Audio(window.SubMusic || this.theme + '.mp3');
          this.score.loop = true;
          if (!this.musicBus) {
            this.musicBus = this.ctx.createGain();
            this.musicBus.gain.value = 0.23;
            this.musicBus.connect(this.master);
          }
          this.scoreNode = this.ctx.createMediaElementSource(this.score);
          this.scoreNode.connect(this.musicBus);
        }
        if (this.score.paused) this.score.play()?.catch(() => {});
      } else this.score?.pause();
      if (this.enabled) this.master.gain.setTargetAtTime(this.level, this.ctx.currentTime, 0.012);
      if (this.enabled && this.effects) {
        this.engine(this.moving, this.heading);
      } else {
        for (const voice of this.voices) this.stop(voice);
        this.last.clear();
        this.motor = null;
      }
    }

    start(kind, angle, loop = false) {
      const ctx = this.ctx;
      if (!this.buffers.has(kind)) this.buffers.set(kind, synth(ctx, kind));
      const src = ctx.createBufferSource(),
        gain = ctx.createGain();
      const stereo = ctx.createStereoPanner?.();
      src.buffer = this.buffers.get(kind);
      src.loop = loop;
      if (stereo) {
        stereo.pan.value = bearing(angle);
        src.connect(stereo);
        stereo.connect(gain);
      } else src.connect(gain);
      if (loop) {
        gain.gain.value = 0;
        gain.gain.setTargetAtTime(1, ctx.currentTime, 0.04);
      }
      gain.connect(this.master);
      const voice = { src, gain, stereo };
      this.voices.add(voice);
      src.onended = () => {
        this.voices.delete(voice);
        src.disconnect();
        stereo?.disconnect();
        gain.disconnect();
      };
      src.start();
      return voice;
    }

    stop(voice) {
      const now = this.ctx.currentTime;
      voice.gain.gain.setTargetAtTime(0, now, 0.012);
      voice.src.stop(now + 0.06);
      this.voices.delete(voice);
    }

    play(kind, angle = 0) {
      if (!this.enabled || !this.effects || !durations.has(kind) || kind === 'propeller') return;
      const now = this.ctx.currentTime;
      const interval = kind === 'low' || kind === 'threat' ? 2 : kind === 'heard_move' ? 0.8 : 0.06;
      if (now - this.last.get(kind) < interval) return;
      this.last.set(kind, now);
      if (['ping', 'heard_ping', 'threat', 'mine', 'proximity', 'fire', 'damage', 'hit'].includes(kind))
        this.duck();
      this.start(kind, angle);
    }

    engine(moving, angle = 0) {
      const turning = this.heading !== angle;
      this.moving = Boolean(moving);
      this.heading = angle;
      if (!this.enabled || !this.effects) return;
      if (!moving && this.motor) {
        this.stop(this.motor);
        this.motor = null;
      } else if (moving && !this.motor) {
        this.motor = this.start('propeller', angle, true);
      } else if (moving && turning && this.motor.stereo) {
        this.motor.stereo.pan.setTargetAtTime(bearing(angle), this.ctx.currentTime, 0.06);
      }
    }

    close() {
      if (this.closed) return;
      this.closed = true;
      this.sync();
      this.buffers.clear();
      this.ctx?.close()?.catch(() => {});
    }
  };
})();
