// The narrator only sees the player's observations. One short phrase per event,
// with no queued speech left to play after a turn, a pause or a rematch.
(() => {
  'use strict';
  const compass = ['北', '东北', '东', '东南', '南', '西南', '西', '西北'];
  const bearing = (angle) => compass[(Math.round(angle / 45) + 8) % 8];
  const count = (n) =>
    ['零', '一', '两', '三', '四', '五', '六', '七', '八', '九', '十'][n] ?? String(n);

  const locales = {
    cantonese: 'zh-HK',
    stokie: 'en-GB',
    tobias: 'en-GB',
    american: 'en-US',
    indian: 'en-IN',
    english: 'en',
  };
  const preferredVoice = {
    'zh-HK': /sinji|善怡/i,
    'en-GB': /daniel/i,
    'en-US': /samantha/i,
    'en-IN': /rishi|tara|aman|veena/i,
    en: /samantha|daniel|rishi|karen/i,
  };

  // Some browsers populate their voices only after the first getVoices() call.
  // Only generic English accepts any regional accent. Never use network voices.
  function deviceVoice(language = 'zh') {
    try {
      const voices = window.speechSynthesis?.getVoices();
      if (!voices || !window.SpeechSynthesisUtterance) return null;
      const local = voices.filter((v) => v.localService);
      if (language !== 'zh') {
        const matches = local.filter((v) => {
          const lang = v.lang.replaceAll('_', '-').toLowerCase();
          if (language === 'zh-HK') return /^(yue(-|$)|zh-(hant-)?hk$)/.test(lang);
          if (language === 'en') return /^en(-|$)/.test(lang);
          return lang === language.toLowerCase();
        });
        return matches.find((v) => preferredVoice[language]?.test(v.name)) ?? matches[0] ?? null;
      }
      const mainland = local.filter((v) => /^(zh[-_](CN|Hans)|cmn)([-_]|$)/i.test(v.lang));
      return (
        mainland.find((v) => /tingting|婷婷/i.test(v.name)) ??
        mainland[0] ??
        local.find((v) => /^zh([-_](SG|TW|Hant[-_]TW))?$/i.test(v.lang)) ??
        null
      );
    } catch {
      return null;
    }
  }

  function report(prev, s, warning) {
    const has = (text) => s.messages.some((m) => m.includes(text));
    if (has('遭鱼雷命中')) return [125, '遭鱼雷命中，艇体受损'];
    if (s.done) {
      if (!s.result) return null;
      return [
        120,
        s.result.title === '胜利' ? '对战胜利' : s.result.title === '失利' ? '对战失利' : '平局',
      ];
    }
    if (s.hp < prev.hp) return [110, has('圈外受损') ? '圈外受损' : '艇体受损'];
    if (s.threats.length > prev.threats.length) {
      const [[x, y]] = s.threats[0];
      const angle = (Math.atan2(x - s.pos[0], s.pos[1] - y) * 180) / Math.PI;
      return [100, bearing(angle) + '来雷'];
    }
    const heard = (kind) => s.sounds.find((sound) => sound.kind === kind);
    const fire = heard('fire');
    if (fire) return [95, bearing(fire.angle) + '方发射声'];
    if (has('触雷')) return [92, warning ? '触雷，电量过低' : '触雷'];
    if (!prev.outside && s.outside) return [90, '已出圈'];
    if (warning) return [88, s.power ? '电量还剩' + count(s.power) + '格' : '电量耗尽'];
    if (s.surfaced.length > prev.surfaced.length) return [85, '敌艇上浮'];
    if (has('命中敌艇')) return [82, '命中敌艇'];
    if (s.refill > prev.refill) return [80, '上浮补给'];
    if (prev.refill && !s.refill) return [79, '补给完成'];
    if (s.reload > prev.reload)
      return [75, s.ammoCapacity && s.ammo === 0 ? '最后一枚已发射' : '鱼雷发射'];
    if (has('鱼雷引爆水雷')) return [74, '已清除水雷'];
    if (has('鱼雷受阻')) return [73, '鱼雷受阻'];
    if (has('鱼雷打空')) return [73, '未命中'];
    if (has('备弹耗尽')) return [72, '备弹用尽'];
    if (has('航道受阻') || has('航点不可达') || has('已取消航线')) return [70, '航路受阻'];
    if (has('已绕开新发现')) return [70, '绕开水雷'];
    if (s.tick === s.endgameTicks && s.mode === 'ring') return [68, '开始缩圈'];
    const scan = s.sweeps.at(-1);
    if (scan?.tick === s.tick) {
      const known = new Set(prev.mines.map(String));
      const mines = s.mines.filter((p) => !known.has(String(p))).length;
      const echoes = scan.echoes.length;
      const phrase = echoes ? count(echoes) + '条回波' : '无回波';
      return [65, phrase + (mines ? '，' + count(mines) + '枚水雷' : '')];
    }
    if (prev.reload && !s.reload && (!s.ammoCapacity || s.ammo)) return [60, '装填完毕'];
    if (has('辅助泵启动')) return [55, '辅助泵启动'];
    for (const [kind, word] of [
      ['ping', '声呐'],
      ['mine', '爆炸'],
      ['pump', '泵声'],
      ['listen', '动静'],
      ['restart', '起步声'],
      ['move', '螺旋桨'],
    ]) {
      const sound = heard(kind);
      if (sound) return [kind === 'move' ? 20 : 50, bearing(sound.angle) + '方' + word];
    }
    if (has('已到达目的地')) return [30, '到达航点'];
    if (has('已停船')) return [30, '已停船'];
    if (has('航线已设置')) return [10, '航线已设定'];
    return null;
  }

  window.BridgeVoice = class BridgeVoice {
    constructor(audio) {
      this.audio = audio;
      this.profile = 'local';
      this.enabled = true;
      this.rate = 1.55;
      this.threshold = 10;
      this.paused = this.muted = this.unlocked = false;
      this.reset();
      deviceVoice();
    }
    unlock() {
      this.unlocked = true;
    }
    available() {
      return !!deviceVoice() || Boolean(this.localVoice);
    }
    configure({
      profile = this.profile,
      enabled = this.enabled,
      rate = this.rate,
      threshold = this.threshold,
      muted = this.muted,
      paused = this.paused,
    } = {}) {
      if (profile !== this.profile) this.cancel();
      this.profile = profile;
      const level = Number(threshold);
      if (this.threshold !== level) this.low = false;
      this.threshold = level === 5 || level === 10 ? level : 0;
      if (Number.isFinite(+rate)) this.rate = Math.max(0.8, Math.min(3, +rate));
      this.enabled = enabled;
      this.muted = muted;
      this.paused = paused;
      if (!enabled || paused || muted) this.cancel();
    }
    cancel() {
      if (!this.current) return;
      const active = this.current;
      this.current = null;
      if (active.request) {
        active.request.abort();
        active.source?.stop();
        return;
      }
      try {
        window.speechSynthesis.cancel();
      } catch {
        /* System voice service closed. */
      }
    }
    reset() {
      this.cancel();
      this.lastTick = -1;
      this.low = false;
      this.nextTick = 0;
      this.lastPhrase = new Map();
    }
    sample() {
      // Explicit previews work even while settings have paused the match.
      this.unlock();
      return this.say('声呐就绪，向东扫描', 0, true);
    }
    feedback(active, state) {
      if (active === this.current) this.onStatus?.(state, active.sample);
    }
    async playBuffer(active, reply, source) {
      if (!reply.ok) throw new Error('语音不可用');
      const ctx = this.audio.ctx;
      const buffer = await ctx.decodeAudioData(await reply.arrayBuffer());
      if (active !== this.current) return;
      const src = ctx.createBufferSource();
      src.buffer = buffer;
      if (source === 'cloud' && active.rate > 2) src.playbackRate.value = active.rate / 2;
      src.connect(this.audio.master);
      src.onended = () => {
        if (this.current === active) this.current = null;
      };
      src.start();
      active.source = src;
      this.feedback(active, source);
    }
    async requestCue(active, url, params) {
      return fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
        signal: active.request.signal,
      });
    }
    async localCue(active, reason) {
      try {
        const params = { text: active.key, rate: active.rate };
        if (active.language !== 'zh') params.language = active.language;
        const reply = await this.requestCue(active, '/api/cue', params);
        await this.playBuffer(active, reply, reason);
      } catch {
        if (this.current === active) {
          this.feedback(active, 'silent');
          this.current = null;
        }
      }
    }
    local(active, phrase, reason) {
      if (this.current !== active) return false;
      const voice = phrase && deviceVoice(active.language);
      if (voice) {
        try {
          const speech = new window.SpeechSynthesisUtterance(phrase);
          speech.lang = voice.lang;
          speech.voice = voice;
          speech.rate = active.rate;
          active.speech = speech;
          active.request = null;
          speech.onend = () => {
            if (this.current === active) this.current = null;
          };
          speech.onerror = () => this.local(active, null, reason);
          window.speechSynthesis.speak(speech);
          this.feedback(active, reason);
          return true;
        } catch {
          active.speech = null;
        }
      }
      if ((this.localVoice || active.language !== 'zh') && this.audio.ctx) {
        active.request = new AbortController();
        this.localCue(active, reason);
        return true;
      }
      this.feedback(active, 'silent');
      this.current = null;
      return false;
    }
    async cloudCue(active) {
      const { key, rate, sample } = active;
      try {
        const reply = await this.requestCue(active, '/api/announce', {
          id: this.session,
          voice: this.profile,
          text: key,
          rate,
          sample,
        });
        if (active !== this.current) return;
        if (!reply.ok) throw new Error('播报暂不可用');
        if (reply.headers.get('Content-Type')?.startsWith('application/json')) {
          const fallback = await reply.json();
          const phrase = fallback.language === active.language ? fallback.text : null;
          this.local(active, phrase, fallback.reason);
        } else await this.playBuffer(active, reply, 'cloud');
      } catch {
        this.local(active, active.language === 'zh' ? key : null, 'unavailable');
      }
    }
    say(text, priority, sample = false) {
      if (this.muted || !this.unlocked) return false;
      this.cancel();
      this.audio.duck?.();
      const language = locales[this.profile] ?? 'zh';
      const active = { priority, tick: this.lastTick, key: text, rate: this.rate, sample, language };
      this.current = active;
      // Even offline, the game server translates the allowlisted cue for device speech.
      const cloud = this.cloudVoice && this.profile !== 'indian';
      if (this.profile !== 'local' && this.session && (cloud ? this.audio.ctx : language !== 'zh')) {
        active.request = new AbortController();
        this.feedback(active, 'loading');
        this.cloudCue(active);
        return true;
      }
      return this.local(active, language === 'zh' ? text : null, 'local');
    }
    battery(s) {
      const low = this.threshold > 0 && 100 * s.power <= s.capacity * this.threshold;
      const warning = low && !this.low;
      this.low = low;
      if (!low) return false;
      if (warning) {
        this.audio.play('low');
        this.nextTick = s.tick + s.hz;
      } else if (s.refill) {
        // Only the real recharge timer counts down. Idle cells do not drain each second.
        if (s.refill % s.hz === 0) this.audio.play('tick');
      } else if (s.tick >= this.nextTick) {
        this.audio.play('tick');
        this.nextTick = s.tick + s.hz;
      }
      return warning;
    }
    update(prev, s) {
      if (!prev) {
        this.reset();
        return;
      }
      if (s.tick <= this.lastTick) return;
      this.lastTick = s.tick;
      if (this.paused || this.muted) return;
      const warning = !s.done && this.battery(s);
      if (!this.enabled || !this.unlocked) return;
      const cue = report(prev, s, warning);
      if (!cue) return;
      const [priority, text] = cue;
      // High-priority information interrupts routine navigation. Drop stale lines
      // instead of allowing synthesis to queue many seconds of old observations.
      if (this.current && priority <= this.current.priority && s.tick - this.current.tick < 2 * s.hz)
        return;
      const delay = priority < 25 ? 5 : priority < 70 ? 2 : 0;
      if (s.tick - (this.lastPhrase.get(text) ?? -Infinity) < delay * s.hz) return;
      if (this.say(text, priority)) this.lastPhrase.set(text, s.tick);
    }
  };
})();
