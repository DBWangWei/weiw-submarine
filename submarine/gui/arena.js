// Fleet matches are isolated from the paused training duel. The server alone
// chooses which positions, weapons and events the human seat is allowed to see.
(() => {
  'use strict';
  const colors = [
    '#5bf0db',
    '#ff866c',
    '#fbd267',
    '#af9bff',
    '#74c7ff',
    '#ff8fc6',
    '#c1ed7a',
    '#f5ae64',
    '#c7bcae',
    '#9daafa',
  ];
  const code = (n) => String.fromCharCode(65 + n),
    num = (n) => String(n + 1).padStart(2, '0');
  const coord = (p) => (p ? code(p[0]) + String(p[1] + 1) : '—');
  const clock = (t) => [Math.floor(t / 60), t % 60].map((n) => String(n).padStart(2, '0')).join(':');
  const same = (x, y) => String(x) === String(y);
  const option = (k, v, on = false) =>
    '<option value="' + k + '" ' + (on ? 'selected' : '') + '>' + v + '</option>';
  const range = (lo, hi, active) =>
    Array.from({ length: hi - lo + 1 }, (_, i) => option(lo + i, lo + i, active === lo + i)).join('');
  const captain = (a) => a.boats[a.humanSeat ?? 0];
  const sign = (b) => code(b.team) + num(b.id);
  const mates = (a) =>
    a.human ? a.boats.filter((b) => b.team === captain(a).team && b.id !== a.humanSeat) : [];
  const speed = (a) => (a.human ? setup.playerSpeed : setup.speed);
  const brush = SeaMap.paint;
  const { center, mix, sub, arc, line, tag, fan, missile, flight, splash, C, W } = brush;
  let setup = {
    mode: 'duel',
    teamSize: 3,
    freeCount: 10,
    teams: 2,
    human: false,
    humanSeat: 0,
    sharedMap: true,
    allyDelayTicks: 4,
    playerSpeed: 1,
    styles: ['aggressive', 'scout'],
    speed: 2,
    seed: 40,
    mirror: false,
    randomBattle: true,
    battleSeed: 1,
  };
  function open({ post, id, settings, muted, lang, cloudVoice, localVoice, leave }) {
    const host = document.querySelector('#arena'),
      $ = (s) => host.querySelector(s);
    if (host.open) return;
    const t = (cn, hk, en) => (lang.startsWith('en') ? en : lang === 'zh-HK' ? hk : cn);
    const styles = {
      aggressive: t('强攻', '強攻', 'Hunter'),
      scout: t('侦察', '偵察', 'Scout'),
      defender: t('守卫', '守衛', 'Defender'),
      escort: t('护航', '護航', 'Escort'),
      intercept: t('拦截', '攔截', 'Interceptor'),
      runner: t('夺旗手', '奪旗手', 'Runner'),
      minelayer: t('布雷艇', '佈雷艇', 'Minelayer'),
    };
    const modes = {
      duel: t('双艇对决', '雙艇對決', 'Duel'),
      ffa: t('自由生存', '自由生存', 'Free for all'),
      tdm: t('团队生存', '團隊生存', 'Team deathmatch'),
      ctf: t('夺旗战', '奪旗戰', 'Capture the flag'),
    };
    const actions = {
      move: t('移动', '移動', 'Move'),
      ping: t('扫描', '掃描', 'Scan'),
      fire: t('发射', '發射', 'Fire'),
      stop: t('停船', '停船', 'Stop'),
      surface: t('上浮', '上浮', 'Surface'),
      grab: t('夺旗', '奪旗', 'Grab'),
      lay: t('原地布雷', '原地佈雷', 'Lay here'),
      depot: t('前往雷库', '前往雷庫', 'Get mines'),
      deploy: t('定点布雷', '定點佈雷', 'Mine target'),
    };
    const roles = {
      auto: t('自主', '自主', 'Auto'),
      attack: t('进攻', '進攻', 'Attack'),
      defend: t('防守', '防守', 'Defend'),
      escort: t('保护我', '保護我', 'Guard me'),
      recover: t('追回己旗', '追回己旗', 'Recover flag'),
      split: t('护我追旗', '護我追旗', 'Guard + chase'),
    };
    const shortcuts = { 1: 'attack', 2: 'defend', 3: 'split', 0: 'auto' };
    const labels = {
      loading: t('装雷中', '裝雷中', 'Loading mines'),
      load_cancel: t('装雷中断', '裝雷中斷', 'Loading cancelled'),
      ping: t('声呐扫描', '聲納掃描', 'Sonar'),
      fire: t('鱼雷发射', '魚雷發射', 'Torpedo away'),
      hit: t('鱼雷命中', '魚雷命中', 'Torpedo hit'),
      sink: t('沉没', '沉沒', 'Sunk'),
      blocked: t('撞礁或越界', '撞礁或越界', 'Shot blocked'),
      mine: t('撞上接触雷', '撞上接觸雷', 'Contact mine hit'),
      proximity: t('感应雷引爆', '感應雷引爆', 'Proximity blast'),
      mine_clear: t('鱼雷排雷', '魚雷排雷', 'Mine cleared'),
      mine_lost: t('水雷已引爆 · 空出一格', '水雷已引爆 · 空出一格', 'Mine lost · slot free'),
      storm: t('圈外受损', '圈外受損', 'Zone damage'),
      surface: actions.surface,
      refill: t('补给完成', '補給完成', 'Supplied'),
      respawn: t('重新下潜', '重新下潛', 'Respawned'),
      load: t('装满水雷', '裝滿水雷', 'Mines loaded'),
      laying: t('开始布雷', '開始佈雷', 'Laying mine'),
      drop: t('旗帜落水', '旗幟落水', 'Flag dropped'),
      recover: t('接旗续航', '接旗續航', 'Flag picked up'),
      yield: t('暂时让行', '暫時讓路', 'Giving way'),
      lay: t('布雷完成', '佈雷完成', 'Mine laid'),
      grab: t('正在夺旗', '正在奪旗', 'Taking flag'),
      steal: t(
        '夺旗 · 艇体与物资已恢复',
        '奪旗 · 艇身與物資已恢復',
        'Flag taken · repaired & resupplied',
      ),
      return: t('旗帜归位', '旗幟歸位', 'Flag returned'),
      score: t('交旗得分', '交旗得分', 'Flag scored'),
      stop: t('受阻停船', '受阻停船', 'Path blocked'),
      invalid: t('当前无法执行', '目前無法執行', 'Order unavailable'),
    };
    const keyMap = {
      m: 'move',
      p: 'ping',
      a: 'fire',
      s: 'stop',
      u: 'surface',
      c: 'grab',
      g: 'depot',
      b: 'deploy',
      l: 'lay',
    };
    const themeNames = {
      voyage: t('北大西洋', '北大西洋', 'N. Atlantic'),
      pearl: t('珠江', '珠江', 'Pearl River'),
      monsoon: t('印度洋', '印度洋', 'Indian Ocean'),
    };
    const themeKeys = Object.keys(themeNames);
    const fleets = Array.from(
      { length: 10 },
      (_, i) => themeKeys[(themeKeys.indexOf(settings.theme) + i) % themeKeys.length],
    );
    let focus = 0;
    const teamMode = () => ['ctf', 'tdm'].includes(setup.mode);
    const limit = 10;
    const mirrored = () => setup.mirror && !setup.human;
    const pool = () => Object.keys(styles).slice(0, setup.mode === 'ctf' ? 7 : 5);
    const random = () => pool()[Math.floor(Math.random() * pool().length)];
    const sound = new SubAudio(),
      voice = new BridgeVoice(sound);
    sound.effects = settings.effects;
    voice.session = id;
    voice.localVoice = localVoice;
    voice.cloudVoice = cloudVoice;
    voice.configure({ enabled: settings.speech, profile: settings.voice, rate: settings.rate, muted });
    let music = settings.music,
      theme = settings.theme,
      game,
      base,
      c,
      hover,
      frame,
      requesting = false,
      paused = true,
      pausedAt = null,
      next = 0,
      arrival = 0,
      mode = 'move',
      queue = [],
      directives = [],
      log = [],
      impacts = [],
      version = 0;
    function silence() {
      sound.pause(true);
      voice.cancel();
    }
    function back() {
      ++version;
      cancelAnimationFrame(frame);
      silence();
      game = null;
      paused = true;
      requesting = false;
    }
    function close() {
      host.close();
    }
    host.onclose = () => {
      back();
      sound.close();
      host.replaceChildren();
      document.removeEventListener('visibilitychange', hide);
      leave();
    };
    host.oncancel = (e) => {
      e.preventDefault();
      if (game && !game.done && !paused) {
        pause();
        update();
      } else if (game) lobby();
      else close();
    };
    function hide() {
      if (document.hidden && game && !game.done && !paused) {
        pause();
        update();
      }
    }
    document.addEventListener('visibilitychange', hide);
    function head(title) {
      return (
        '<div class="fleetHead"><div><small>SUBMARINE &nbsp; / &nbsp; FLEET</small><h2>' +
        title +
        '</h2></div><div id="fleetTop"></div><button id="fleetClose" aria-label="' +
        t('关闭', '關閉', 'Close') +
        '">×</button></div>'
      );
    }
    function lobby() {
      back();
      host.dataset.stage = 'lobby';
      host.innerHTML =
        head(t('舰队战', '艦隊戰', 'Fleet action')) +
        '<div class="modeTabs">' +
        Object.entries(modes)
          .map(([k, v]) => '<button data-mode="' + k + '">' + v + '</button>')
          .join('') +
        '</div>' +
        '<div id="fleetSetup"><div class="fleetFields">' +
        '<label>' +
        t('视角', '視角', 'Seat') +
        '<select id="fleetHuman">' +
        option(0, t('观战 · 全图', '觀戰 · 全圖', 'Spectate · full map'), !setup.human) +
        option(1, t('参战 · 自选艇位', '參戰 · 自選艇位', 'Play · pick seat'), setup.human) +
        '</select></label>' +
        '<label><span id="fleetCountLabel"></span><select id="fleetCount"></select></label>' +
        '<label>' +
        t('队伍数', '隊伍數', 'Teams') +
        '<select id="fleetTeams"></select></label><div id="fleetTotal" aria-live="polite"></div>' +
        '<label>' +
        t('海图编号', '海圖編號', 'Map seed') +
        '<input id="fleetSeed" type="number" step="1" value="' +
        setup.seed +
        '" required></label>' +
        '<div id="captainSetup"><label>' +
        t('我的艇位', '我的艇位', 'My boat') +
        '<select id="fleetSeat"></select></label><div id="visionSetup"><label class="checkLine"><input type="checkbox" id="sharedMap">' +
        t('全队共享地图', '全隊共享地圖', 'Share team map') +
        '</label><div id="delaySetup"><label>' +
        t('位置延迟', '位置延遲', 'Report lag') +
        '<select id="allyDelay">' +
        Array.from({ length: 9 }, (_, i) => option(i, i / 4 + ' s', i === setup.allyDelayTicks)).join(
          '',
        ) +
        '</select></label></div><p id="visionHint"></p></div></div>' +
        '<div id="battleVars"><label class="checkLine"><input type="checkbox" id="randomBattle">' +
        t('每局随机变化', '每局隨機變化', 'Vary each match') +
        '</label>' +
        '<label>' +
        t('对局编号', '對局編號', 'Match ID') +
        '<input id="battleSeed" type="number" min="0" max="99999999" step="1" value="' +
        setup.battleSeed +
        '" required></label></div>' +
        '<p id="fleetRules"></p><details id="teamMusic"><summary>' +
        t('分队配乐', '分隊配樂', 'Music by team') +
        '</summary><div></div></details></div><div><div class="rosterHead"><strong>' +
        t('分配战术', '分配戰術', 'Assign strategies') +
        '</strong><div><button id="swapTeams">⇄ ' +
        t('交换 A/B', '交換 A/B', 'Swap A/B') +
        '</button> <button id="reroll">↻ ' +
        t('随机策略', '隨機策略', 'Randomise') +
        '</button></div></div><label class="checkLine"><input type="checkbox" id="mirror">' +
        t('各队使用相同战术组合', '各隊使用相同戰術組合', 'Match all team lineups') +
        '</label><small id="mirrorHint"></small><div id="pilots"></div></div></div>' +
        '<div class="fleetBottom"><small id="setupHint"></small><button id="launchFleet" class="primary"></button></div>';
      $('#fleetClose').onclick = close;
      const paint = () => {
        const duel = setup.mode === 'duel',
          ctf = setup.mode === 'ctf',
          tdm = setup.mode === 'tdm';
        const groups = teamMode(),
          lock = mirrored(),
          n = tdm ? setup.teams : setup.mode === 'ffa' ? setup.freeCount : 2,
          maxSize = Math.floor(limit / n),
          size = groups ? Math.min(setup.teamSize, maxSize) : 1,
          count = n * size;
        if (setup.humanSeat >= count) setup.humanSeat = 0;
        $('#captainSetup').hidden = !setup.human;
        $('#fleetSeat').innerHTML = Array.from({ length: count }, (_, i) =>
          option(i, code(i % n) + num(i), i === setup.humanSeat),
        ).join('');
        $('#visionSetup').hidden = !groups;
        $('#sharedMap').checked = setup.sharedMap;
        $('#delaySetup').hidden = setup.sharedMap;
        $('#visionHint').textContent = setup.sharedMap
          ? t(
              '双方各自共享探测、雷区和艇况。',
              '雙方各自共享探測、雷區和艇況。',
              'Each side shares contacts, mines and status.',
            )
          : t(
              '各艇独立探测。队友只报告位置，延迟按游戏时间计算。',
              '各艇獨立探測。隊友只回報位置，延遲按遊戲時間計算。',
              'Individual sonar. Allies report only positions, delayed in game time.',
            );
        $('#swapTeams').hidden = setup.human || lock || n !== 2 || count % 2 !== 0;
        $('#mirror').disabled = setup.human;
        $('#mirror').checked = lock;
        $('#mirrorHint').textContent = setup.human
          ? t(
              '自选一艘艇参战。开局后可给队友分派任务。',
              '自選一艘艇參戰。開局後可給隊友分派任務。',
              'Pick your boat. Give allies orders during play.',
            )
          : lock
            ? t(
                '修改任何一队的战术，其他队的对应艇位也会更新。',
                '修改任何一隊的戰術，其他隊的對應艇位也會更新。',
                'Changing a strategy updates the matching seat on every team.',
              )
            : t(
                '可独立分配战术。勾选后以 A 队的战术为准。',
                '可獨立分配戰術。勾選後以 A 隊的戰術為準。',
                'Assign strategies separately or check to copy team A.',
              );
        $('#battleVars').hidden = setup.human;
        $('#randomBattle').checked = setup.randomBattle;
        $('#battleSeed').disabled = setup.randomBattle;
        $('#battleSeed').value = setup.randomBattle ? '' : setup.battleSeed;
        $('#battleSeed').placeholder = t('开局生成', '開局生成', 'Generated at start');
        $('#fleetCountLabel').textContent = groups
          ? t('每队潜艇数', '每隊潛艇數', 'Boats / team')
          : t('潜艇数', '潛艇數', 'Boats');
        $('#fleetCount').innerHTML = groups ? range(1, maxSize, size) : range(2, limit, count);
        $('#fleetCount').disabled = duel;
        $('#fleetTeams').innerHTML = range(2, tdm ? 5 : n, n);
        $('#fleetTotal').hidden = !groups;
        $('#fleetTotal').textContent = t(
          n + ' 队 × ' + size + ' 艘，共 ' + count + ' 艘（上限 ' + limit + ' 艘）',
          n + ' 隊 × ' + size + ' 艘，共 ' + count + ' 艘（上限 ' + limit + ' 艘）',
          n + ' teams × ' + size + ' boats · ' + count + ' total (max ' + limit + ')',
        );
        $('#fleetTeams').disabled = !tdm;
        for (const btn of host.querySelectorAll('[data-mode]'))
          btn.setAttribute('aria-pressed', String(btn.dataset.mode === setup.mode));
        $('#fleetRules').textContent = ctf
          ? t(
              '夺旗需 3 秒，持旗艇在 7 格内暴露。落旗 10 秒内可接力。己旗在家才能交旗，先得 3 分获胜。G 到雷库停留 4 秒。B 定点、L 原地布雷，0.5 秒后覆盖九格。敌方感应雷须在 4 格内扫描。',
              '奪旗需 3 秒，持旗艇在 7 格內暴露。落旗 10 秒內可接力。己旗在家才能交旗，先得 3 分獲勝。G 到雷庫停留 4 秒。B 定點、L 原地佈雷，0.5 秒後覆蓋九格。敵方感應雷須在 4 格內掃描。',
              'Grab in 3s, visible within 7 cells. Relay a dropped flag within 10s. Score 3 with your flag home. G docks for 4s. B targets, L lays here. Mines arm in 0.5s and cover 3×3. Scan within 4 cells to detect them.',
            )
          : t(
              '击沉得分。90 秒后缩圈，最后存活的' + (tdm ? '队伍' : '潜艇') + '获胜。没有复活。',
              '擊沉得分。90 秒後縮圈，最後存活的' + (tdm ? '隊伍' : '潛艇') + '獲勝。沒有復活。',
              'Kills score points. Zone shrinks after 90s. Last ' +
                (tdm ? 'team' : 'boat') +
                ' afloat wins. No respawns.',
            );
        $('#teamMusic div').replaceChildren();
        for (let i = 0; i < n; i++) {
          const row = document.createElement('label');
          row.innerHTML =
            '<b style="color:' +
            colors[i] +
            '">' +
            code(i) +
            '</b><select aria-label="' +
            code(i) +
            '">' +
            themeKeys.map((k) => option(k, themeNames[k], fleets[i] === k)).join('') +
            '</select>';
          row.querySelector('select').onchange = (e) => (fleets[i] = e.target.value);
          $('#teamMusic div').append(row);
        }
        $('#pilots').replaceChildren();
        setup.styles = Array.from({ length: count }, (_, i) =>
          pool().includes(setup.styles[i]) ? setup.styles[i] : random(),
        );
        const pilots = $('#pilots');
        function assign(i, value) {
          const first = lock ? i - (i % n) : i;
          for (let j = first; j < first + (lock ? n : 1); j++) {
            setup.styles[j] = value;
            const input = pilots.querySelector('[data-seat="' + j + '"]');
            if (input) input.value = value;
          }
        }
        if (lock) for (let i = 0; i < count; i += n) assign(i, setup.styles[i]);
        for (let team = 0; team < n; team++) {
          const group = document.createElement('div');
          group.className = 'fleetGroup';
          group.style.setProperty('--team', colors[team]);
          const title = document.createElement('div');
          title.className = 'groupTitle';
          title.textContent = t(code(team) + ' 队', code(team) + ' 隊', 'Team ' + code(team));
          group.append(title);
          if (groups && !lock && (team !== setup.humanSeat % n || !setup.human || team + n < count)) {
            const roll = document.createElement('button');
            roll.textContent = '↻ ' + t('随机', '隨機', 'Shuffle');
            roll.onclick = () => {
              for (let i = team; i < count; i += n)
                if (i !== setup.humanSeat || !setup.human) assign(i, random());
            };
            title.append(roll);
          }
          for (let i = team; i < count; i += n) {
            const row = document.createElement('label');
            row.innerHTML =
              '<b>' +
              num(i) +
              '</b>' +
              (i === setup.humanSeat && setup.human
                ? '<strong>' + t('由你指挥', '由你指揮', 'You') + '</strong>'
                : '<select data-seat="' +
                  i +
                  '" aria-label="' +
                  code(team) +
                  num(i) +
                  '">' +
                  pool()
                    .map((k) => option(k, styles[k], setup.styles[i] === k))
                    .join('') +
                  '</select>');
            const input = row.querySelector('select');
            if (input) input.onchange = () => assign(i, input.value);
            group.append(row);
          }
          pilots.append(group);
        }
        $('#launchFleet').textContent = setup.human
          ? t('进入战场', '進入戰場', 'Join battle')
          : t('开始观战', '開始觀戰', 'Spectate');
        $('#setupHint').textContent = setup.human
          ? code(setup.humanSeat % n) +
            num(setup.humanSeat) +
            ' · ' +
            t('可随时调速', '可隨時調速', 'Adjust speed in battle') +
            ' 0.25–4×'
          : t(
              '观战可暂停，支持 1× 至 4×',
              '觀戰可暫停，支援 1× 至 4×',
              'Watch, pause or speed up to 4×',
            );
      };
      for (const btn of host.querySelectorAll('[data-mode]'))
        btn.onclick = () => {
          setup.mode = btn.dataset.mode;
          setup.styles =
            setup.mode === 'ctf'
              ? ['runner', 'runner', 'escort', 'intercept', 'minelayer', 'defender']
              : [];
          paint();
        };
      $('#mirror').onchange = (e) => {
        setup.mirror = e.target.checked;
        paint();
      };
      $('#battleSeed').onchange = (e) => {
        if (e.target.validity.valid) setup.battleSeed = e.target.valueAsNumber;
      };
      $('#randomBattle').onchange = (e) => {
        setup.randomBattle = e.target.checked;
        paint();
      };
      $('#fleetHuman').onchange = (e) => {
        setup.human = !!Number(e.target.value);
        paint();
      };
      $('#fleetSeat').onchange = (e) => {
        setup.humanSeat = Number(e.target.value);
        paint();
      };
      $('#sharedMap').onchange = (e) => {
        setup.sharedMap = e.target.checked;
        paint();
      };
      $('#allyDelay').onchange = (e) => {
        setup.allyDelayTicks = Number(e.target.value);
      };
      $('#fleetCount').onchange = (e) => {
        setup[teamMode() ? 'teamSize' : 'freeCount'] = Number(e.target.value);
        paint();
      };
      $('#fleetTeams').onchange = (e) => {
        // Seats are stored by rank, then team. Keep the same pilots on each side.
        const before = setup.teams,
          after = Number(e.target.value);
        const resizeSeat = (i) => Math.floor(i / before) * after + (i % before);
        const pilots = [];
        setup.styles.forEach((style, i) => {
          if (i % before < after) pilots[resizeSeat(i)] = style;
        });
        setup.styles = pilots;
        setup.humanSeat = setup.humanSeat % before < after ? resizeSeat(setup.humanSeat) : 0;
        setup.teams = after;
        paint();
      };
      $('#swapTeams').onclick = () => {
        setup.styles = setup.styles.map((_, i) => setup.styles[i ^ 1]);
        paint();
      };
      $('#reroll').onclick = () => {
        setup.styles = [];
        paint();
      };
      $('#launchFleet').onclick = async () => {
        if (!Number.isSafeInteger($('#fleetSeed').valueAsNumber))
          return $('#fleetSeed').reportValidity();
        setup.seed = $('#fleetSeed').valueAsNumber;
        if (!setup.human && !setup.randomBattle && !$('#battleSeed').reportValidity()) return;
        const v = ++version;
        for (const input of host.querySelectorAll('input,select,button:not(#fleetClose)'))
          input.disabled = true;
        sound.unlock();
        voice.unlock();
        sound.mute(muted);
        try {
          const { seed, mode, styles, human } = setup;
          const battleSeed = human || setup.randomBattle ? null : setup.battleSeed;
          const state = await post('arena/new', {
            id,
            seed,
            mode,
            styles,
            teams: mode === 'tdm' ? setup.teams : 2,
            human,
            humanSeat: human ? setup.humanSeat : 0,
            sharedMap: !human || setup.sharedMap,
            allyDelayTicks: setup.allyDelayTicks,
            mirror: mirrored(),
            battleSeed,
          });
          if (v !== version || !host.open) return;
          if (state.loadTicks == null || state.sharedMap == null || !window.FleetIntent) {
            throw new Error(
              t(
                '当前窗口仍连接旧版裁判。请重新双击 Submarine GUI.command 打开新版。',
                '目前視窗仍連接舊版裁判。請重新雙擊 Submarine GUI.command 開啟新版。',
                'This window is connected to an older game. Reopen Submarine GUI.command to play the update.',
              ),
            );
          }
          if (!human) setup.battleSeed = state.battleSeed;
          game = state;
          battle();
        } catch (e) {
          if (v === version) {
            lobby();
            $('#setupHint').textContent = SubLang.t(e.message);
          }
        }
      };
      paint();
    }
    function pause() {
      if (!game || game.done) return;
      paused = !paused;
      const now = performance.now();
      if (paused) {
        pausedAt = now;
        silence();
      } else {
        sound.pause(false);
        sound.soundtrack(music ? theme : null);
        if (pausedAt === null) next = now;
        else {
          // Preserve both the partially drawn step and time to the next order.
          next += now - pausedAt;
          arrival += now - pausedAt;
          pausedAt = null;
        }
      }
      $('#fleetPause').textContent = paused ? t('继续', '繼續', 'Resume') : t('暂停', '暫停', 'Pause');
    }
    function order(kind) {
      if (
        !game?.human ||
        game.done ||
        paused ||
        !captain(game).hp ||
        host.querySelector('[data-cmd=' + kind + ']')?.disabled ||
        (!game.target && ['grab', 'lay', 'depot', 'deploy'].includes(kind))
      )
        return;
      if (['move', 'ping', 'fire', 'deploy'].includes(kind)) mode = kind;
      else {
        mode = 'move';
        if (kind === 'stop') queue = [];
        if (kind === 'depot') {
          const me = captain(game),
            to = game.depots[me.team];
          queue.push(same(me.pos, to) ? { kind: 'load' } : { kind: 'move', to });
        } else queue.push({ kind });
      }
      update();
    }
    function canSplit(a) {
      return (
        a.target &&
        mates(a).length > 1 &&
        mates(a).some((b) => b.pos && b.hp !== 0 && !a.flags.includes(b.id))
      );
    }
    function command(target, order) {
      if (
        !game?.human ||
        paused ||
        game.done ||
        !captain(game).hp ||
        !mates(game).length ||
        (order === 'split' && !canSplit(game))
      )
        return;
      if (target === 'all') directives = [];
      directives.push({ target, order });
      update();
    }
    function commandPanel(a) {
      const team = mates(a);
      if (!team.length) return;
      const panel = $('#fleetCommand');
      panel.style.setProperty('--team', colors[captain(a).team]);
      const global = {
        attack: t('全队进攻', '全隊進攻', 'All attack'),
        defend: t('全队防守', '全隊防守', 'All defend'),
        split: roles.split,
        auto: roles.auto,
      };
      const tips = {
        attack: t('所有队友主动出击', '所有隊友主動出擊', 'Send all allies forward'),
        defend: t('守卫基地或出生水域', '守衛基地或出生水域', 'Guard the base or starting waters'),
        split: t(
          '最近一艇护航，其余追旗。己旗安全后转进攻。',
          '最近一艇護航，其餘追旗。己旗安全後轉進攻。',
          'Closest escort guards you. Others recover your flag, then attack.',
        ),
        auto: t('恢复各自开局战术', '恢復各自開局戰術', 'Resume the original strategies'),
      };
      panel.innerHTML =
        '<div class="tacticsHead"><strong>' +
        t('舰队指挥', '艦隊指揮', 'Fleet orders') +
        '</strong><span>' +
        (a.sharedMap
          ? t('共享地图', '共享地圖', 'Shared map')
          : t('仅位置', '僅位置', 'Positions only') + ' · ' + a.allyDelayTicks / a.hz + 's') +
        '</span></div>' +
        '<div class="allOrders">' +
        Object.keys(global)
          .filter((k) => k !== 'split' || (a.target && team.length > 1))
          .map(
            (k) =>
              '<button data-team-order="' +
              k +
              '" title="' +
              tips[k] +
              '"><kbd>' +
              Object.keys(shortcuts).find((key) => shortcuts[key] === k) +
              '</kbd>' +
              global[k] +
              '</button>',
          )
          .join('') +
        '</div>' +
        '<div class="allyOrders">' +
        team
          .map(
            (b) =>
              '<label>' +
              sign(b) +
              '<select data-ally="' +
              b.id +
              '">' +
              Object.keys(roles)
                .filter((k) => k !== 'split' && (k !== 'recover' || a.target))
                .map((k) => option(k, roles[k]))
                .join('') +
              '</select></label>',
          )
          .join('') +
        '</div>';
      for (const btn of panel.querySelectorAll('[data-team-order]'))
        btn.onclick = () => command('all', btn.dataset.teamOrder);
      for (const select of panel.querySelectorAll('[data-ally]'))
        select.onchange = () => {
          command(Number(select.dataset.ally), select.value);
          select.blur();
        };
    }
    function refreshOrders(a) {
      const disabled = paused || a.done || !captain(a).hp;
      const assigned = { ...a.assignments };
      for (const { target, order } of directives) {
        if (order === 'split') continue;
        for (const b of mates(a)) if (target === 'all' || target === b.id) assigned[b.id] = order;
      }
      for (const select of host.querySelectorAll('[data-ally]')) {
        select.disabled = disabled;
        const role = assigned[select.dataset.ally] ?? a.boats[select.dataset.ally].order;
        if (role && select.value !== role && document.activeElement !== select) select.value = role;
      }
      for (const btn of host.querySelectorAll('[data-team-order]')) {
        const k = btn.dataset.teamOrder;
        btn.disabled = disabled || (k === 'split' && !canSplit(a));
        const list = Object.values(assigned);
        btn.setAttribute(
          'aria-pressed',
          String(
            list.length > 0 &&
              (k === 'split'
                ? list.filter((v) => v === 'escort').length === 1 &&
                  list.filter((v) => v === 'recover').length === list.length - 1
                : list.every((v) => v === k)),
          ),
        );
      }
    }
    async function saveFilm() {
      const button = $('#fleetExport'),
        status = $('#filmNote');
      const name = ['Submarine', game.mode, game.seed, game.battleSeed ?? 'player'].join('-');
      button.disabled = true;
      status.hidden = false;
      status.textContent = t(
        '正在制作整局竖屏视频，可继续观战…',
        '正在製作整局直向影片，可繼續觀戰…',
        'Rendering the full portrait video. You can keep watching…',
      );
      try {
        const reply = await fetch('/api/export/fleet', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            id,
            lang,
            theme,
            music: music && !muted,
            effects: settings.effects && !muted,
          }),
        });
        if (!reply.ok) throw new Error((await reply.json()).error);
        const href = URL.createObjectURL(await reply.blob());
        const a = document.createElement('a');
        a.download = name + '.mp4';
        a.href = href;
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(href), 60000);
        status.textContent = t('视频已生成', '影片已產生', 'Video ready') + ' · ' + a.download;
      } catch (e) {
        status.textContent =
          t('视频未导出', '影片未匯出', 'Export failed') + ' · ' + SubLang.t(e.message);
      } finally {
        button.disabled = false;
      }
    }
    function battle() {
      host.dataset.stage = 'battle';
      focus = game.human ? captain(game).team : 0;
      theme = fleets[focus];
      host.innerHTML =
        head(modes[game.mode]) +
        '<div class="fleetBattle"><div class="fleetSea"><canvas width="1260" height="1260"></canvas><div id="fleetResult" hidden></div></div>' +
        '<aside><div id="fleetScore"></div><div id="fleetFlags"></div><div id="fleetStatus"></div><div id="fleetOrders"></div><div id="fleetCommand"></div>' +
        '<div id="fleetTactics"><div class="tacticsHead"><strong>' +
        t('战术意图', '戰術意圖', 'Current orders') +
        '</strong><span id="fleetLive"></span></div><div id="fleetRoster"></div></div>' +
        '<div id="fleetEvents"></div></aside></div>' +
        '<div class="fleetBottom"><button id="backFleet">‹ ' +
        t('重新编队', '重新編隊', 'New lineup') +
        '</button><button id="fleetSound">' +
        t('声音', '聲音', 'Sound') +
        '</button><button id="fleetMusic">' +
        t('配乐', '配樂', 'Music') +
        '</button><select aria-label="Fleet" id="fleetTheme">' +
        fleets
          .slice(0, game.teams)
          .map((k, i) => option(i, code(i) + ' · ' + themeNames[k], i === focus))
          .join('') +
        '</select><div id="mineKey"></div><span id="fleetHint"></span></div><div id="filmNote" role="status" hidden></div>';
      if (game.target) {
        for (const [icon, title, detail] of [
          ['mine', t('接触雷', '接觸雷', 'Contact'), t('踩中扣电', '踩中扣電', 'Cell · power')],
          [
            'proximity',
            t('感应雷', '感應雷', 'Proximity'),
            t('4 格探测 · 九格伤敌', '4 格探測 · 九格傷敵', '4 scan · 3×3 blast'),
          ],
          ['depot', t('雷库', '雷庫', 'Depot'), t('停留 4 秒', '停留 4 秒', 'Dock 4s')],
        ]) {
          const item = document.createElement('span'),
            glyph = document.createElement('img');
          const canvas = document.createElement('canvas');
          SeaMap.legend(canvas, icon);
          glyph.src = canvas.toDataURL();
          glyph.alt = '';
          item.append(glyph);
          const text = document.createElement('span');
          text.innerHTML = '<b>' + title + '</b><small>' + detail + '</small>';
          item.append(text);
          $('#mineKey').append(item);
        }
      }
      host.scrollTop = 0;
      $('#fleetTop').innerHTML =
        '<button id="fleetExport" title="720 × 1280 · 9:16">' +
        t('导出整局 MP4', '匯出整局 MP4', 'Export full MP4') +
        '</button><strong id="fleetTime"></strong>' +
        '<select id="fleetSpeed" aria-label="' +
        t('游戏速度', '遊戲速度', 'Game speed') +
        '">' +
        (game.human ? [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4] : [1, 2, 3, 4])
          .map((n) => option(n, n + '×', speed(game) === n))
          .join('') +
        '</select>' +
        '<button id="fleetPause"></button>';
      $('#fleetExport').hidden = game.human;
      $('#fleetExport').onclick = saveFilm;
      $('#fleetSpeed').onchange = (e) => {
        const now = pausedAt ?? performance.now(),
          value = Number(e.target.value),
          ratio = speed(game) / value;
        next = now + (next - now) * ratio;
        arrival = now - (now - arrival) * ratio;
        setup[game.human ? 'playerSpeed' : 'speed'] = value;
        e.target.blur();
      };
      $('#fleetClose').onclick = close;
      $('#backFleet').onclick = lobby;
      $('#fleetPause').onclick = () => {
        pause();
        update();
      };
      $('#fleetSound').onclick = () => {
        muted = !muted;
        voice.configure({ muted });
        sound.mute(muted);
        update();
      };
      $('#fleetMusic').onclick = () => {
        music = !music;
        sound.soundtrack(music ? theme : null);
        update();
      };
      $('#fleetTheme').onchange = (e) => {
        focus = Number(e.target.value);
        theme = fleets[focus];
        music = true;
        sound.soundtrack(theme);
        update();
      };
      if (game.human) {
        for (const [key, k] of Object.entries(keyMap)) {
          if (!game.target && ['grab', 'lay', 'depot', 'deploy'].includes(k)) continue;
          const b = document.createElement('button');
          b.dataset.cmd = k;
          b.innerHTML = '<kbd>' + key.toUpperCase() + '</kbd>' + actions[k] + '<small></small>';
          b.onclick = () => order(k);
          $('#fleetOrders').append(b);
        }
      }
      commandPanel(game);
      directives = [];
      c = $('canvas').getContext('2d');
      c.scale(1.5, 1.5);
      c.lineJoin = c.lineCap = 'round';
      base = brush.backdrop(game, 1260);
      hover = null;
      mode = 'move';
      queue = [];
      log = [];
      impacts = [];
      if (game.human) {
        function point(e) {
          const r = c.canvas.getBoundingClientRect();
          return [
            Math.floor(((e.clientX - r.x) * 21) / r.width),
            Math.floor(((e.clientY - r.y) * 21) / r.height),
          ];
        }
        c.canvas.onpointermove = (e) => {
          hover = point(e);
        };
        c.canvas.onpointerleave = () => (hover = null);
        c.canvas.onclick = (e) => {
          if (paused || game.done || !captain(game).hp) return;
          const to = point(e),
            p = captain(game).pos;
          const raw = ((Math.atan2(to[0] - p[0], p[1] - to[1]) * 180) / Math.PI + 360) % 360;
          const command =
            mode === 'ping'
              ? { kind: mode, angle: (Math.round(raw / 45) * 45) % 360 }
              : mode === 'fire' && !settings.guided
                ? { kind: mode, angle: (Math.round(raw / 15) * 15) % 360 }
                : { kind: mode === 'deploy' ? 'lay' : mode, to };
          queue.push(command);
          mode = 'move';
          update();
        };
      }
      pausedAt = null;
      arrival = performance.now();
      pause();
      update();
      render(arrival);
      $('#fleetPause').focus({ preventScroll: true });
    }
    function activity(a, b, player) {
      if (b.hp === null && b.team !== captain(a).team) return t('意图未知', '意圖未知', 'Unknown');
      if (b.hp === null)
        return b.pos
          ? coord(b.pos) + ' · ' + a.allyDelayTicks / a.hz + 's'
          : t('等待位置', '等候位置', 'No report');
      if (!b.hp)
        return b.respawn ? labels.respawn + ' ' + Math.ceil(b.respawn / a.hz) + 's' : labels.sink;
      if (!player && !b.intent) return t('意图未知', '意圖未知', 'Unknown');
      if (b.loading) return labels.loading + ' ' + Math.ceil(b.loading / a.hz) + 's';
      if (b.lay) return labels.laying;
      if (b.grab) return labels.grab;
      if (b.refill) return actions.surface;
      if (b.yielding) return labels.yield;
      if (!player) return FleetIntent.label(b, lang);
      if (b.deploy) return actions.deploy + ' ' + coord(b.deploy);
      return b.route.length ? actions.move + ' ' + coord(b.route.at(-1)) : actions.stop;
    }
    function ordersHint(a, me) {
      if (!me.hp) return activity(a, me, true);
      if (me.loading)
        return labels.loading + ' ' + me.loading / a.hz + 's · S ' + t('取消', '取消', 'Cancel');
      if (mode === 'ping' && a.target)
        return t(
          '金色 4 格探感应雷 · 绿色 9 格',
          '金色 4 格探感應雷 · 綠色 9 格',
          'Gold 4 · proximity mines / Green 9',
        );
      if (me.lay) return labels.laying + ' ' + me.lay / a.hz + 's';
      if (me.refill)
        return t('补给中', '補給中', 'Resupplying') + ' ' + Math.ceil(me.refill / a.hz) + 's';
      if (me.grab) return labels.grab + ' ' + Math.ceil(me.grab / a.hz) + 's';
      if (mode === 'deploy') return t('点击要布雷的格子', '點擊要佈雷的格子', 'Select mine location');
      if (me.yielding || me.deploy) return activity(a, me, true);
      if (!a.target) return actions[mode];
      if (me.carry != null) {
        return a.flags[me.team] !== null || a.drops[me.team]
          ? t('先夺回己旗', '先奪回己旗', 'Recover home flag')
          : t('返回基地 ', '返回基地 ', 'Return to ') + coord(a.bases[me.team]);
      }
      if (a.drops[1 - me.team]) return t('接旗 ', '接旗 ', 'Relay ') + coord(a.drops[1 - me.team].pos);
      if (a.drops[me.team]) return t('收回己旗 ', '收回己旗 ', 'Recover ') + coord(a.drops[me.team].pos);
      if (me.stock && me.active < 3)
        return t('按 B 选择布雷位置', '按 B 選擇佈雷位置', 'B to select mine site');
      return (
        coord(a.bases[1 - me.team]) +
        t(' 夺旗 · ', ' 奪旗 · ', ' flag · ') +
        coord(a.depots[me.team]) +
        t(' 取雷', ' 取雷', ' mines')
      );
    }
    function update() {
      const a = game,
        me = captain(a);
      $('#fleetTime').textContent = clock(Math.ceil((a.limit - a.tick) / a.hz));
      $('#fleetSound').setAttribute('aria-pressed', String(!muted));
      $('#fleetMusic').setAttribute('aria-pressed', String(music));
      const alive = t('存活', '存活', 'Afloat');
      const tally = a.target ? t('夺旗', '奪旗', 'Flags') : t('击沉', '擊沉', 'Kills');
      const count = a.alive.reduce((sum, n) => sum + n, 0) + '/' + a.boats.length;
      const score = $('#fleetScore');
      score.className = a.teams <= 2 ? 'paired' : a.mode === 'ffa' ? 'solo' : 'multi';
      const members = Array.from({ length: a.teams }, (_, i) => a.boats.filter((b) => b.team === i));
      if (a.mode === 'ffa') {
        const top = Math.max(...a.scores);
        score.innerHTML =
          '<div class="fleetTeam" style="--team:#5bf0db"><span>' +
          alive +
          '</span><strong>' +
          count +
          '</strong></div><div class="fleetTeam" style="--team:#fbd267"><span>' +
          t('最高击沉', '最高擊沉', 'Most kills') +
          '</span><strong>' +
          top +
          '</strong></div>';
      } else {
        score.innerHTML = members
          .map(
            (boats, i) =>
              '<div class="fleetTeam" style="--team:' +
              colors[i] +
              '"><b>' +
              code(i) +
              '</b><span>' +
              tally +
              '<strong>' +
              a.scores[i] +
              '</strong></span><span>' +
              alive +
              '<strong class="afloat">' +
              a.alive[i] +
              '/' +
              boats.length +
              '</strong></span></div>',
          )
          .join('');
      }
      $('#fleetLive').textContent = alive + ' ' + count;
      $('#fleetFlags').innerHTML = a.flags
        .map((carrier, i) => {
          const drop = a.drops[i];
          const status = drop
            ? coord(drop.pos) + ' · ' + Math.ceil(drop.ticks / a.hz) + 's'
            : carrier != null
              ? t('由 ', '由 ', 'On ') +
                code(a.boats[carrier].team) +
                num(carrier) +
                t(' 携带', ' 攜帶', '')
              : t('在基地', '在基地', 'Home');
          return (
            '<div class="' +
            (drop ? 'dropped' : '') +
            '" style="--team:' +
            colors[i] +
            '">⚑ ' +
            code(i) +
            '　' +
            status +
            '</div>'
          );
        })
        .join('');
      $('#fleetRoster').innerHTML = members
        .flat()
        .map((b) => {
          const player = a.human && b.id === a.humanSeat;
          const role = player
            ? t('你', '你', 'You')
            : b.hp === null && b.team === me.team
              ? t('位置报告', '位置報告', 'Position')
              : styles[b.style];
          const action = activity(a, b, player);
          const suffix = a.mode === 'ffa' ? ' · ' + tally + ' ' + b.kills : '';
          return (
            '<div class="fleetBoat' +
            (b.hp === 0 ? ' lost' : '') +
            '" style="--team:' +
            colors[b.team] +
            '">' +
            '<b>' +
            code(b.team) +
            num(b.id) +
            '</b><span>' +
            role +
            suffix +
            '</span><em>' +
            (b.carry != null ? '⚑ ' : '') +
            action +
            '</em><small>' +
            (b.hp === null ? '' : '●'.repeat(b.hp) + '○'.repeat(2 - b.hp)) +
            '</small></div>'
          );
        })
        .join('');
      $('#fleetHint').textContent = a.human
        ? a.target
          ? t(
              'G 取雷 · B 定点 · L 原地布雷',
              'G 取雷 · B 定點 · L 原地佈雷',
              'G load · B target · L lay here',
            )
          : t('击沉计分 · 存活取胜', '擊沉計分 · 存活取勝', 'Kills score · Last afloat wins')
        : t('海图 ', '海圖 ', 'Map ') + a.seed + t('　对局 ', '　對局 ', ' · Match ') + a.battleSeed;
      if (a.human) {
        refreshOrders(a);
        const desc = ordersHint(a, me);
        $('#fleetStatus').innerHTML =
          '<b>' +
          sign(me) +
          ' · ' +
          coord(me.pos) +
          ' · ' +
          desc +
          '</b><br>' +
          t('电量', '電量', 'Power') +
          ' ' +
          me.energy +
          '/48　' +
          t('鱼雷', '魚雷', 'Ammo') +
          ' ' +
          me.ammo +
          '/4' +
          (a.target
            ? '　' +
              t('携雷', '攜雷', 'Stock') +
              ' ' +
              me.stock +
              '/3　' +
              t('已布', '已佈', 'Active') +
              ' ' +
              me.active +
              '/3'
            : '');
        for (const b of host.querySelectorAll('[data-cmd]')) {
          const k = b.dataset.cmd,
            cool = k === 'fire' ? me.cooldown : k === 'ping' ? me.sonar : 0;
          b.setAttribute('aria-pressed', String(mode === k));
          b.disabled =
            paused ||
            a.done ||
            !me.hp ||
            !!cool ||
            !!me.refill ||
            (k === 'grab' &&
              (!same(me.pos, a.bases[1 - me.team]) ||
                a.flags[1 - me.team] !== null ||
                !!a.drops[1 - me.team] ||
                !!me.grab)) ||
            (k === 'depot' && (me.stock >= 3 || me.loading)) ||
            (k === 'deploy' && (me.lay || !me.stock || me.active >= 3)) ||
            (k === 'lay' &&
              (!!me.lay ||
                !me.stock ||
                me.active >= 3 ||
                [...a.bases, ...a.depots, ...a.mines].some((p) => same(p, me.pos))));
          b.querySelector('small').textContent = cool
            ? ' ' + Math.ceil(cool / a.hz) + 's'
            : k === 'lay'
              ? ' 0.5s'
              : '';
        }
      } else {
        $('#fleetStatus').textContent = a.target
          ? t(
              '先交旗 3 次获胜 · 落旗后 10 秒内可接力',
              '先交旗 3 次獲勝 · 落旗後 10 秒內可接力',
              'First to 3 · 10s to relay a dropped flag',
            )
          : t(
              '击沉计分 · 最后存活方获胜',
              '擊沉計分 · 最後存活方獲勝',
              'Kills score · Last side afloat wins',
            );
      }
      if (a.spectating && a.human && !a.done)
        $('#fleetStatus').textContent = t(
          '全队已沉没 · 全图观战',
          '全隊已沉沒 · 全圖觀戰',
          'Team eliminated · Spectating',
        );
      if (a.done) {
        const winner = a.winner;
        $('#fleetResult').hidden = false;
        $('#fleetResult').textContent =
          winner === null ? t('平局', '平局', 'Draw') : code(winner) + t(' 队获胜', ' 隊獲勝', ' wins');
        $('#fleetPause').disabled = true;
        $('#fleetExport').hidden = false;
      }
    }
    function process(previous) {
      let alert = null;
      const now = performance.now();
      for (const e of game.events) {
        if (e.tick <= previous) continue;
        const own =
          game.human && (e.kind === 'hit' ? e.target === game.humanSeat : e.actor === game.humanSeat);
        const hex = colors[game.boats[e.actor].team];
        if (
          e.kind === 'mine_lost' &&
          !game.events.some((other) => other.tick === e.tick && other.mineType && same(other.pos, e.pos))
        ) {
          impacts.push({ now, pos: e.pos, label: labels.mine_lost });
        }
        const proximity = e.mineType === 'proximity';
        const label =
          e.kind === 'command'
            ? (e.recipient === 'all' ? t('全队', '全隊', 'Team') : sign(game.boats[e.recipient])) +
              ' · ' +
              roles[e.order] +
              (e.escort == null ? '' : ' · ' + sign(game.boats[e.escort]) + ' ' + roles.escort)
            : e.kind === 'mine' && proximity
              ? labels.proximity
              : e.kind === 'hit' && own
                ? t('我艇中雷', '我艇中雷', 'You were hit')
                : labels[e.kind];
        const box = document.createElement('div');
        box.innerHTML =
          '<time>' +
          clock(Math.floor(e.tick / game.hz)) +
          '</time> <b style="color:' +
          hex +
          '">' +
          num(e.actor) +
          '</b> ';
        box.append(
          label + (e.kind === 'hit' ? ' → ' + num(e.target) : '') + (e.pos ? ' · ' + coord(e.pos) : ''),
        );
        log.unshift(box);
        const cue = {
          hit: own ? 'damage' : 'hit',
          mine: proximity ? 'proximity' : 'mine',
          mine_clear: 'mine',
          storm: 'damage',
          ping: 'ping',
          fire: 'fire',
          lay: 'flag',
          drop: 'flag',
          recover: 'ready',
          return: 'flag',
          command: 'ready',
          load: 'ready',
          steal: 'ready',
          score: 'win',
          surface: 'surface',
          blocked: 'blocked',
          invalid: 'blocked',
        }[e.kind];
        if (cue) sound.play(cue, e.pos ? (e.pos[0] - 10) * 8 : 0);
        if (
          ['hit', 'mine', 'mine_clear', 'storm', 'score', 'steal', 'recover', 'invalid'].includes(
            e.kind,
          ) &&
          e.pos
        ) {
          const violent = ['hit', 'mine', 'mine_clear', 'storm'].includes(e.kind);
          // A single sensor detonation can damage several hulls on one tick.
          if (
            !proximity ||
            !impacts.some((f) => f.now === now && f.mineType === e.mineType && same(f.pos, e.pos))
          )
            impacts.push({
              now,
              pos: e.pos,
              violent,
              own,
              label,
              mineType: e.mineType,
              cleared: e.kind === 'mine_clear',
            });
          if (
            own &&
            violent &&
            e.kind !== 'mine_clear' &&
            !matchMedia('(prefers-reduced-motion: reduce)').matches
          ) {
            c.canvas.style.transformOrigin =
              ((e.pos[0] + 0.5) / 21) * 100 + '% ' + ((e.pos[1] + 0.5) / 21) * 100 + '%';
            c.canvas.animate(
              {
                transform: [
                  'none',
                  'translate(4px,-3px) scale(1.05)',
                  'translate(-3px,3px) scale(1.025)',
                  'none',
                ],
              },
              360,
            );
          }
        }
        const phrase = {
          hit: own
            ? '遭鱼雷命中，艇体受损'
            : game.human && e.actor === game.humanSeat
              ? '命中敌艇'
              : '鱼雷命中',
          mine: own ? '触雷' : '水雷引爆',
          mine_clear: '已清除水雷',
          storm: '圈外受损',
          score: '成功交旗',
          steal: '夺旗成功',
        }[e.kind];
        if (phrase && (!alert || own)) alert = { phrase, own };
      }
      if (
        alert &&
        voice.enabled &&
        !muted &&
        (alert.own || !voice.current || now - (voice.at || 0) > 1100)
      ) {
        voice.at = now;
        voice.say(alert.phrase, alert.own ? 115 : 85);
      }
      log = log.slice(0, 32);
      $('#fleetEvents').replaceChildren(...log);
      if (game.done) {
        sound.engine(false);
        sound.soundtrack(null);
        sound.play(game.human && game.winner !== captain(game).team ? 'loss' : 'win');
      }
      update();
    }
    async function step(now) {
      if (requesting || game.done || paused || now < next) return;
      const v = version,
        previous = game.tick;
      requesting = true;
      try {
        if (game.human && !captain(game).hp) {
          directives = [];
          queue = [];
        }
        const pending = directives[0];
        const teamOrder = pending?.order === 'split' && !canSplit(game) ? null : pending;
        const a = await post('arena/step', {
          id,
          tick: previous,
          action: queue.shift() || null,
          teamOrder,
        });
        if (pending && directives[0] === pending) directives.shift();
        if (v !== version) return;
        game = a;
        arrival = pausedAt ?? performance.now();
        next = Math.max(next + 1000 / (a.hz * speed(a)), arrival + 5);
        process(previous);
      } catch (e) {
        if (v === version) {
          paused = true;
          silence();
          $('#fleetHint').textContent = SubLang.t(e.message);
          $('#fleetPause').disabled = true;
        }
      } finally {
        if (v === version) requesting = false;
      }
    }
    function render(now) {
      if (!game) return;
      frame = requestAnimationFrame(render);
      if (document.hidden) return;
      step(now);
      const a = game,
        scale = speed(a);
      const frac = a.done
        ? 0
        : Math.max(0, Math.min(1, (((pausedAt ?? now) - arrival) * a.hz * scale) / 1000));
      c.drawImage(base, 0, 0, W, W);
      if (a.inset) {
        const e = C * a.inset;
        c.beginPath();
        c.rect(0, 0, W, W);
        c.rect(e, e, W - 2 * e, W - 2 * e);
        c.fillStyle = '#cd334648';
        c.fill('evenodd');
        c.strokeStyle = '#f99976';
        c.lineWidth = 2;
        c.strokeRect(e, e, W - 2 * e, W - 2 * e);
      }
      brush.fleetMines(c, a, colors);
      a.bases.forEach((p, i) => {
        const [x, y] = center(p),
          ink = colors[i],
          site = a.depots[i];
        arc(c, [x, y], 28, ink, 2, 0, 360, ink + '46');
        line(
          c,
          [
            [x - 6, y + 14],
            [x - 6, y - 14],
          ],
          ink,
          3,
        );
        line(
          c,
          [
            [x - 6, y - 14],
            [x + 13, y - 7],
            [x - 6, y + 1],
          ],
          ink,
          1.5,
          a.flags[i] === null && !a.drops[i] ? ink : '#072339',
        );
        tag(c, [x, y + 39], code(i) + ' ⚑', ink);
        const loader = a.boats.find((b) => b.loading && same(b.pos, site));
        const text = loader
          ? t('装雷 ', '裝雷 ', 'Load ') + Math.ceil(loader.loading / a.hz) + 's'
          : t('雷库 ', '雷庫 ', 'Depot ') + coord(site);
        brush.depot(c, site, ink, text, loader ? 1 - (loader.loading - frac) / a.loadTicks : null, a);
      });
      a.drops.forEach((drop, i) => {
        if (!drop) return;
        const p = center(drop.pos),
          ink = colors[i];
        arc(c, p, 24, '#052335', 4, 0, 360, '#052335dc');
        arc(c, p, 24, ink, 4, 0, (360 * drop.ticks) / a.dropTicks);
        tag(c, p, '⚑ ' + code(i), ink);
        tag(c, [p[0], p[1] + (p[1] > W - 60 ? -39 : 39)], Math.ceil(drop.ticks / a.hz) + 's', '#ffdc86');
      });
      for (const e of a.pings) {
        const f = (a.tick - e.tick + frac) / a.hz;
        if (f < 1.5) {
          c.save();
          c.globalAlpha = 0.78;
          fan(c, center(e.pos), e.angle, e.cells, f / 1.5, true, a.target ? a.mineScanRange : null);
          c.restore();
        }
        for (const p of e.echoes) arc(c, center(p), 22, '#ffbd67', 1.7);
      }
      const me = captain(a);
      if (a.human && me.hp) {
        if (me.route.length) {
          c.setLineDash([6, 5]);
          line(c, [center(me.pos), ...me.route.map(center)], colors[me.team], 2);
          c.setLineDash([]);
        }
        const site = mode === 'deploy' && hover ? hover : me.deploy || (me.lay ? me.pos : null);
        if (site) {
          const denied = [...a.bases, ...a.depots, ...a.rocks, ...a.mines].some((p) => same(p, site));
          brush.mineZone(c, site, denied ? '#ff826a' : colors[me.team]);
          if (denied) arc(c, center(site), 16, '#ff826a', 2);
          else brush.proximityMine(c, center(site), colors[me.team]);
        }
        if (hover) {
          const p = center(me.pos),
            q = center(hover);
          brush.cells(c, [hover], '#96f4fd42', '#c4ffff', 1);
          if (mode === 'ping') {
            const angle = Math.round((Math.atan2(q[0] - p[0], p[1] - q[1]) * 4) / Math.PI) * 45;
            c.beginPath();
            c.moveTo(...p);
            c.arc(...p, 9 * C, ((angle - 135) * Math.PI) / 180, ((angle - 45) * Math.PI) / 180);
            c.closePath();
            c.fillStyle = '#3cf8be2b';
            c.fill();
            c.strokeStyle = '#72efcf';
            c.stroke();
            if (a.target) {
              c.beginPath();
              c.moveTo(...p);
              c.arc(
                ...p,
                a.mineScanRange * C,
                ((angle - 135) * Math.PI) / 180,
                ((angle - 45) * Math.PI) / 180,
              );
              c.closePath();
              c.fillStyle = '#ffd47828';
              c.fill();
              c.lineWidth = 2.5;
              c.strokeStyle = '#ffd478';
              c.stroke();
            }
          } else if (mode === 'fire') line(c, [p, q], '#ffb87c', 2);
          tag(c, [q[0], q[1] - 30], coord(hover) + ' ' + actions[mode], colors[me.team]);
        }
      }
      for (const b of a.boats) {
        if (!b.pos || b.hp === 0) continue;
        if (b.hp === null) {
          const p = center(b.pos),
            ink = colors[b.team];
          c.setLineDash([5, 4]);
          arc(c, p, 17, ink, 2, 0, 360, ink + '23');
          c.setLineDash([]);
          arc(c, p, 4, ink, 1, 0, 360, ink);
          tag(
            c,
            [p[0], p[1] + (p[1] < 40 ? 31 : -31)],
            sign(b) + ' · ' + a.allyDelayTicks / a.hz + 's',
            ink,
          );
          continue;
        }
        const ink = colors[b.team],
          p = brush.fleetPosition(a, b, frac);
        if (a.human && b.id === a.humanSeat) arc(c, p, 24, '#fff', 2);
        if (b.carry != null) {
          arc(c, p, 28, colors[b.carry], 3);
          if (!a.human || b.team === me.team) {
            c.setLineDash([5, 7]);
            arc(c, p, C * 7, ink + '9c', 1.8);
            c.setLineDash([]);
          }
        }
        if (b.grab || b.refill || b.lay)
          arc(
            c,
            p,
            29,
            ink,
            4,
            0,
            360 *
              (1 -
                (b.lay
                  ? (b.lay - frac) / a.layTicks
                  : b.grab
                    ? b.grab / a.grabTicks
                    : b.refill / a.refillTicks)),
          );
        sub(c, p, b.heading, ink);
        tag(
          c,
          [p[0], p[1] + (p[1] < 40 ? 32 : -32)],
          code(b.team) + num(b.id) + (b.carry != null ? ' ⚑' : ''),
          ink,
        );
      }
      for (const sh of a.shots) {
        const f = sh.origin
          ? flight(
              sh.origin,
              sh.path,
              sh.launchAngle,
              (a.tick - sh.fired + frac) / a.torpedoTicks,
              sh.target,
            )
          : {
              at: mix(center(sh.pos), center(sh.next), (sh.progress + frac) / a.torpedoTicks),
              angle: sh.angle,
            };
        missile(c, f.at, f.angle, colors[a.boats[sh.actor].team], 55);
      }
      impacts = impacts.filter((f) => now - f.now < 1450);
      for (const f of impacts) {
        const p = center(f.pos),
          ink = f.own && f.violent ? '#ff8058' : '#ffdb83';
        if (f.mineType) brush.mineBurst(c, p, (now - f.now) / 1000, f.mineType, f.cleared);
        else if (f.violent) splash(c, p, (now - f.now) / 1000, ink);
        tag(c, [p[0], p[1] + (p[1] > W - 60 ? -50 : 48)], f.label, ink, '#291f26');
      }
      c.fillStyle = '#acceea';
      c.font = 'bold 13px Menlo,monospace';
      c.textAlign = 'center';
      for (let i = 0; i < 21; i++) {
        c.fillText(code(i), (i + 0.5) * C, 14);
        c.fillText(i + 1, 11, (i + 0.5) * C + 4);
      }
    }
    host.onkeydown = (e) => {
      if (!game || e.target.matches('select,input') || e.altKey || e.metaKey || e.ctrlKey) return;
      const key = e.key.toLowerCase();
      if (key === ' ' || keyMap[key] || shortcuts[key]) e.preventDefault();
      if (e.repeat) return;
      if (key === ' ') {
        pause();
        update();
      } else if (keyMap[key]) order(keyMap[key]);
      else if (shortcuts[key]) command('all', shortcuts[key]);
      else if (key === 'v') $('#fleetSound').click();
    };
    lobby();
    host.showModal();
  }
  window.Fleet = { open };
})();
