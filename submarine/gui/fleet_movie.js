// The phone layout shares Movie's frame clock, chart scale, codecs and audio.
// All movement and events come from full spectator frames, never a new bot run.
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
  const { center, fleetPosition, sub, arc, line, fan, missile, flight, splash, depot, C, W } =
    SeaMap.paint;
  const code = (n) => String.fromCharCode(65 + n);
  const name = (b) => code(b.team) + String(b.id + 1).padStart(2, '0');
  const coord = ([x, y]) => code(x) + (y + 1);
  const alive = (b) => b.hp > 0;
  const isCaptain = (a, b) => a.human && b.id === (a.humanSeat ?? 0);
  const gold = '#ffd478';

  function scene(job, { c, local, stamp, label, dim, white }) {
    const { data: d, lang, speed } = job;
    const events = d.frames.flatMap((frame) => frame.events);
    const flags = d.mode === 'ctf';
    const solo = d.mode === 'duel' || d.mode === 'ffa';
    const count = d.frames[0].boats.length;
    const volume = Math.min(1, Math.sqrt(3 / count));
    const mode = {
      duel: local('双艇对决', '雙艇對決', 'Duel'),
      ffa: local('自由生存', '自由生存', 'Free for all'),
      tdm: local('团队生存', '團隊生存', 'Team deathmatch'),
      ctf: local('夺旗战', '奪旗戰', 'Capture the flag'),
    }[d.mode];
    // Hold major changes through noisy volleys. Use the event's own timestamp.
    const words = {
      score: local('交旗得分', '交旗得分', 'Flag scored'),
      drop: local('旗帜落水', '旗幟落水', 'Flag dropped'),
      recover: local('接力携旗', '接力攜旗', 'Flag picked up'),
      steal: local('夺得敌旗', '奪得敵旗', 'Flag taken'),
      return: local('旗帜归位', '旗幟歸位', 'Flag returned'),
      grab: local('正在夺旗', '正在奪旗', 'Taking flag'),
      sink: local('沉没', '沉沒', 'Sunk'),
      hit: local('命中', '命中', 'Hit'),
      mine: local('撞上接触雷', '撞上接觸雷', 'Contact mine hit'),
      proximity: local('感应雷引爆', '感應雷引爆', 'Proximity blast'),
      mine_clear: local('鱼雷排雷', '魚雷排雷', 'Mine cleared'),
      loading: local('装雷中', '裝雷中', 'Loading mines'),
      load_cancel: local('装雷中断', '裝雷中斷', 'Loading interrupted'),
      load: local('感应雷装载完毕', '感應雷裝載完畢', 'Mines loaded'),
      lay: local('水雷就位', '水雷就位', 'Mine deployed'),
      storm: local('圈外受损', '圈外受損', 'Zone damage'),
      respawn: local('重新下潜', '重新下潛', 'Respawned'),
      fire: local('发射鱼雷', '發射魚雷', 'Torpedo away'),
      ping: local('声呐扫描', '聲納掃描', 'Sonar scan'),
    };
    const priority = {
      score: 6,
      drop: 5,
      steal: 5,
      recover: 5,
      return: 4,
      sink: 4,
      grab: 3,
      hit: 3,
      mine: 3,
      mine_clear: 3,
      lay: 3,
      storm: 3,
      command: 3,
      loading: 2,
      load_cancel: 2,
      load: 2,
      respawn: 2,
      fire: 2,
      ping: 1,
    };
    const marks = events.filter((e) => (flags ? e.kind === 'score' : e.kind === 'sink'));
    const explosive = new Set(['hit', 'mine', 'mine_clear', 'storm']);
    const age = (event, t) => (t - event.tick) / d.hz / speed;
    const orders = {
      auto: local('自主行动', '自主行動', 'Autonomous'),
      attack: local('进攻', '進攻', 'Attack'),
      defend: local('防守', '防守', 'Defend'),
      escort: local('护航', '護航', 'Escort me'),
      recover: local('夺回己旗', '奪回己旗', 'Recover flag'),
    };

    function command(a, e) {
      const captain = name(a.boats[e.actor]);
      if (e.order === 'split')
        return (
          captain +
          ' → ' +
          name(a.boats[e.escort]) +
          local(' 护航，其余夺回己旗', ' 護航，其餘奪回己旗', ' escort · Others recover flag')
        );
      const who = e.recipient === 'all' ? local('全队', '全隊', 'All') : name(a.boats[e.recipient]);
      return captain + ' → ' + who + '  ·  ' + orders[e.order];
    }

    function drawFlag([x, y], ink, filled) {
      line(
        c,
        [
          [x - 7, y + 15],
          [x - 7, y - 15],
        ],
        ink,
        3,
      );
      line(
        c,
        [
          [x - 7, y - 15],
          [x + 15, y - 7],
          [x - 7, y + 2],
        ],
        ink,
        2,
        filled ? ink : '#062435',
      );
    }

    function objectives(a, frac) {
      SeaMap.paint.fleetMines(c, a, colors);
      const captions = [];
      a.bases.forEach((p, i) => {
        const base = center(p),
          site = a.depots[i],
          ink = colors[i],
          drop = a.drops?.[i];
        arc(c, base, 26, ink, 2, 0, 360, ink + '45');
        drawFlag(base, ink, a.flags[i] == null && !drop);
        const loader = a.boats.find((b) => b.team === i && b.hp && b.loading);
        const caption = loader
          ? local('装雷 ', '裝雷 ', 'Load ') + Math.ceil(loader.loading / d.hz) + 's'
          : local('雷库 ', '雷庫 ', 'Depot ') + coord(site);
        const progress = loader ? 1 - (loader.loading - frac) / a.loadTicks : null;
        captions.push(depot(c, site, ink, caption, progress, a));
        if (drop) {
          const at = center(drop.pos);
          arc(c, at, 25, gold, 4, 0, (360 * drop.ticks) / a.dropTicks, '#182334');
          drawFlag(at, ink, true);
        }
      });
      return captions;
    }

    function vessels(a, frac, captions) {
      const live = a.boats
        .filter(alive)
        .map((b) => ({ b, p: fleetPosition(a, b, frac, d.frames[a.tick + a.moveTicks - b.progress]) }));
      const tags = [];
      const depots = a.depots.map(center);
      for (const { b, p } of live) {
        const ink = colors[b.team];
        if (b.carry != null) {
          arc(c, p, 27, colors[b.carry], 3);
          drawFlag([p[0] + 20, p[1] - 11], colors[b.carry], true);
        }
        const left = b.grab || b.lay || b.refill;
        if (left) {
          const duration = b.grab ? a.grabTicks : b.lay ? a.layTicks : a.refillTicks;
          arc(c, p, 29, ink, 4, 0, 360 * (1 - (left - frac) / duration));
        }
        sub(c, p, b.heading, ink);
        // Prefer the same side of each boat; avoid covering a nearby hull.
        const sites = [
          [0, -33],
          [0, 33],
          [49, 0],
          [-49, 0],
          [40, -30],
          [-40, 30],
        ].map(([dx, dy]) => [
          Math.max(26, Math.min(W - 26, p[0] + dx)),
          Math.max(15, Math.min(W - 15, p[1] + dy)),
        ]);
        const free = ([x, y]) =>
          !captions.some(([cx, cy]) => Math.abs(x - cx) < 75 && Math.abs(y - cy) < 33) &&
          !depots.some(([cx, cy]) => Math.abs(x - cx) < 42 && Math.abs(y - cy) < 30) &&
          !live.some(({ p: q }) => Math.abs(x - q[0]) < 41 && Math.abs(y - q[1]) < 29) &&
          !tags.some((tag) => Math.abs(x - tag.x) < 49 && Math.abs(y - tag.y) < 26);
        const [x, y] = sites.find(free) || sites[0];
        tags.push({ x, y, b, ink });
      }
      for (const { x, y, b, ink } of tags) {
        c.fillStyle = '#041626ef';
        c.fillRect(x - 23, y - 13, 46, 26);
        label(name(b), x, y, 20, ink, 43, 700, 'center', true);
      }
    }

    function chart(base, a, t) {
      c.drawImage(base, 0, 0, W, W);
      if (a.inset) {
        const edge = a.inset * C;
        c.beginPath();
        c.rect(0, 0, W, W);
        c.rect(edge, edge, W - 2 * edge, W - 2 * edge);
        c.fillStyle = '#cd334648';
        c.fill('evenodd');
        c.strokeStyle = '#f99976';
        c.lineWidth = 2;
        c.strokeRect(edge, edge, W - 2 * edge, W - 2 * edge);
      }
      const captions = objectives(a, t - a.tick);
      for (const ping of a.pings) {
        const phase = (t - ping.tick) / d.hz / 1.5;
        if (phase < 1) {
          c.save();
          c.globalAlpha = 0.68;
          fan(c, center(ping.pos), ping.angle, ping.cells, phase, true, flags ? a.mineScanRange : null);
          c.restore();
        }
        for (const q of ping.echoes) arc(c, center(q), 22, gold, 2);
      }
      for (const shot of a.shots) {
        const ink = colors[a.boats[shot.actor].team];
        const f = flight(
          shot.origin,
          shot.path,
          shot.launchAngle,
          (t - shot.fired) / a.torpedoTicks,
          shot.target,
        );
        line(c, f.trail, ink + 'bb', 2.6);
        missile(c, f.at, f.angle, ink, 55);
      }
      const blasts = new Set();
      for (const e of events) {
        if (e.tick > t) break;
        if (!explosive.has(e.kind) || !e.pos || age(e, t) >= 0.7) continue;
        if (e.mineType) {
          const key = [e.tick, ...e.pos].join();
          if (!blasts.has(key))
            SeaMap.paint.mineBurst(
              c,
              center(e.pos),
              age(e, t) * 1.5,
              e.mineType,
              e.kind === 'mine_clear',
            );
          blasts.add(key);
        } else splash(c, center(e.pos), age(e, t) * 1.5, '#ff9958');
      }
      vessels(a, t - a.tick, captions);
    }

    function score(a) {
      const columns = Math.min(5, a.teams),
        split = a.teams > 5,
        slot = 686 / columns;
      for (let team = 0; team < a.teams; team++) {
        const x = 22 + (team % columns) * slot,
          y = 85 + Math.floor(team / columns) * 65,
          w = slot - 10;
        const boats = a.boats.filter((b) => b.team === team),
          ink = colors[team];
        const standing = boats.filter(alive).length,
          tally = a.scores[team];
        const title = solo ? name(boats[0]) : code(team);
        const metric = flags ? local('旗', '旗', 'flags') : local('击沉', '擊沉', 'kills');
        c.fillStyle = standing ? ink + '1c' : '#13283a';
        c.fillRect(x, y, w, split ? 57 : 122);
        c.fillStyle = standing ? ink : '#496077';
        c.fillRect(x, y, 4, split ? 57 : 122);
        label(
          title,
          x + 13,
          y + (split ? 20 : 31),
          split ? 23 : 30,
          standing ? ink : dim,
          w - 34,
          700,
          'left',
          true,
        );
        label(
          flags ? tally + '/' + a.target : columns > 3 ? '×' + tally : String(tally),
          x + w - 12,
          y + (split ? 20 : 31),
          split ? 24 : 33,
          white,
          64,
          750,
          'right',
          true,
        );
        if (!split) {
          let status = standing + '/' + boats.length + ' ' + local('存活', '存活', 'alive');
          if (solo) {
            const b = boats[0];
            status = b.hp ? coord(b.pos) + '  ·  HP ' + b.hp : words.sink;
          }
          if (flags) {
            const drop = a.drops?.[team],
              carrier = a.flags[team];
            if (drop)
              status =
                local('落旗', '落旗', 'Dropped') +
                ' ' +
                coord(drop.pos) +
                ' · ' +
                Math.ceil(drop.ticks / d.hz) +
                's';
            else if (carrier != null)
              status = name(a.boats[carrier]) + ' ' + local('持旗', '持旗', 'has flag');
            else status = local('旗在基地', '旗在基地', 'At base');
          }
          label(status, x + 13, y + 74, columns > 3 ? 19 : 22, dim, w - 22, 550);
          if (columns <= 3) label(metric, x + w - 93, y + 31, 20, dim, 85, 500, 'right');
        }
        const bar = (w - 24) / boats.length;
        boats.forEach((b, j) => {
          c.fillStyle = '#40526a';
          c.fillRect(x + 13 + j * bar, y + (split ? 40 : 98), bar - 3, 7);
          c.fillStyle = ink;
          c.fillRect(x + 13 + j * bar, y + (split ? 40 : 98), ((bar - 3) * b.hp) / 2, 7);
        });
      }
    }

    function activity(b, a) {
      if (!b.hp)
        return b.respawn
          ? local('复活', '復活', 'Respawn') + ' ' + Math.ceil(b.respawn / d.hz) + 's'
          : local('沉没', '沉沒', 'Sunk');
      if (b.yielding) return local('暂时让行', '暫時讓路', 'Giving way');
      if (b.loading) return words.loading + ' ' + Math.ceil(b.loading / d.hz) + 's';
      if (b.grab) return words.grab + ' ' + Math.ceil(b.grab / d.hz) + 's';
      if (b.lay) return local('布雷中', '佈雷中', 'Laying mine');
      if (b.carry != null) return local('携旗返航', '攜旗返航', 'Carrying flag') + ' · ' + coord(b.pos);
      if (b.refill) return local('补给', '補給', 'Resupply') + ' ' + Math.ceil(b.refill / d.hz) + 's';
      return (
        FleetIntent.label(b, lang) ||
        (isCaptain(a, b) ? local('玩家', '玩家', 'Player') + ' · ' : '') + coord(b.pos)
      );
    }

    function panel(a, t) {
      score(a);
      const remain = Math.ceil(Math.max(0, a.limit - a.tick) / d.hz) * d.hz;
      label(mode, 27, 972, 26, white, 281, 700);
      label(
        a.boats.filter(alive).length + '/' + count + ' ' + local('存活', '存活', 'afloat'),
        443,
        972,
        23,
        dim,
        150,
        600,
        'right',
      );
      label(
        local('剩余', '剩餘', 'Left') + ' ' + stamp(remain),
        691,
        972,
        23,
        dim,
        210,
        600,
        'right',
        true,
      );
      let current;
      for (const e of events) {
        if (e.tick > t) break;
        const rank = priority[e.kind];
        if (rank && age(e, t) < 0.65 + 0.32 * rank && rank >= (priority[current?.kind] || 0))
          current = e;
      }
      let headline,
        tone = gold;
      if (a.done) {
        if (a.winner == null) headline = local('平局', '平局', 'Draw');
        else {
          const winning = solo
            ? name(a.boats.find((b) => b.team === a.winner))
            : local('队伍 ', '隊伍 ', 'Team ') + code(a.winner);
          headline = winning + local(' 获胜', ' 獲勝', ' wins');
          tone = colors[a.winner];
        }
      } else if (current?.kind === 'command') {
        headline = command(a, current);
        tone = colors[a.boats[current.actor].team];
      } else if (current) {
        const actor = a.boats[current.actor];
        const extra =
          current.kind === 'hit' && current.target != null ? ' ' + name(a.boats[current.target]) : '';
        headline =
          name(actor) +
          '  ' +
          words[
            current.kind === 'mine' && current.mineType === 'proximity' ? 'proximity' : current.kind
          ] +
          extra +
          (current.pos ? '  ·  ' + coord(current.pos) : '');
        tone = colors[actor.team];
      } else
        headline = flags
          ? local('率先送回三面敌旗', '率先送回三面敵旗', 'First to three captures')
          : local('击沉计分，存活取胜', '擊沉計分，存活取勝', 'Kills count. Last afloat wins.');
      c.fillStyle = tone + '19';
      c.fillRect(23, 1001, 674, 57);
      label(headline, 40, 1029, 28, tone, 530, 680);
      label(stamp(a.done || !current ? t : current.tick), 682, 1029, 22, dim, 95, 550, 'right', true);
      // A phone has room for three full-width orders. Prioritise carriers,
      // the current contact and a human seat. Stable IDs break equal ranks.
      const rank = (b) => {
        if (a.done) return (b.team === a.winner ? 100 : 0) + b.kills * 2 + b.hp;
        if (b.carry != null) return 90;
        if (b.grab || b.lay || b.loading) return 80;
        if (current?.actor === b.id) return 70;
        if (isCaptain(a, b)) return 60;
        if ([current?.target, current?.escort, current?.recipient].includes(b.id)) return 50;
        return b.hp ? 10 + b.kills : 0;
      };
      const focus = [...a.boats].sort((u, v) => rank(v) - rank(u)).slice(0, 3);
      if (!a.done) focus.sort((u, v) => u.id - v.id);
      focus.forEach((b, i) => {
        const y = focus.length === 2 ? 1107 + i * 75 : 1095 + i * 55;
        const ink = b.hp ? colors[b.team] : '#8da7bd';
        label(name(b), 34, y, 28, ink, 68, 700, 'left', true);
        for (let n = 0; n < 2; n++) {
          c.fillStyle = b.hp > n ? ink : '#344a60';
          c.fillRect(34 + n * 28, y + 18, 24, 4);
        }
        const text = a.done
          ? b.hp
            ? local('存活', '存活', 'Afloat') + '  ·  ' + coord(b.pos)
            : words.sink
          : activity(b, a);
        label(text, 122, y, 26, b.hp ? white : dim, 370);
        label(local('击沉', '擊沉', 'Kills') + '  ' + b.kills, 685, y, 23, dim, 158, 600, 'right');
      });
    }
    return { events, marks, chart, panel, volume };
  }
  window.FleetMovie = { scene };
})();
