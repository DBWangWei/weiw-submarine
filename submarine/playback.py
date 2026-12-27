"""Postgame-only omniscient timeline and short explanations grounded in referee events."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from itertools import product

from . import review
from .game import HZ, LIMIT, Order, Rules, course, match
from .sea import COMPASS, add, clear, in_fan
from .tracks import RADIUS


def _cell(p):
    return f"{chr(65 + p[0])}{p[1] + 1}"


def _seconds(tick):
    return f"{tick / HZ:g} 秒"


def _side(i):
    return "我方" if i == 0 else "对手"


def _footprint(chart, scan):
    origin = scan["pos"]
    direction = COMPASS[scan["angle"] // 45]
    for offset in product(range(-RADIUS, RADIUS + 1), repeat=2):
        if in_fan(offset, direction, RADIUS):
            p = add(origin, offset)
            if (chart.water(p) or p in chart.rocks) and clear(origin, p, chart.rocks):
                yield p


def _route(g, shot, end):
    origin = prev = shot["pos"]
    points = shot.get("path") or (add(origin, delta) for delta in course(shot["angle"]))
    for i, point in enumerate(points, 1):
        # A boat can enter the one-cell seeker radius between two torpedo steps.
        if end and shot["tick"] + i * g.rules.torpedo_ticks > end["tick"]:
            break
        if not g.chart.can_move(prev, point):
            break
        yield point
        prev = point


def _blocked(chart, p):
    if p in chart.rocks:
        return "撞上 " + _cell(p) + " 的礁石"
    if not chart.water(p):
        return "抵达海图边界"
    return "被两块相接的礁石挡住"


def _label(chart, e):
    k = e["kind"]
    if k == "fire":
        if e.get("target_cell") is not None:
            return f"向 {_cell(e['target_cell'])} 发射巡航鱼雷"
        return f"向 {e['angle']:03}° 发射鱼雷"
    if k == "hit":
        return f"命中{_side(e['target'])}，位置 {_cell(e['end'])}"
    if k == "blocked":
        return "鱼雷" + _blocked(chart, e["end"])
    if k == "mine_clear":
        return f"鱼雷引爆 {_cell(e['end'])} 水雷"
    if k == "ping":
        return f"向 {e['angle']:03}° 扫描，{len(e['echoes'])} 条回波"
    if k == "heard":
        return f"听到{review.SOUNDS.get(e['sound'], '声响')}，约 {e['angle']:03}°"
    if k == "steer":
        return "停船" if e["angle"] is None else f"转向 {e['angle']:03}°"
    if k == "surface":
        return "电量耗尽，强制上浮" if e["forced"] else "主动上浮"
    return {
        "move": "驶入 " + _cell(e["pos"]),
        "decision": e.get("rule"),
        "mine": "触雷",
        "refill": "补给完成",
        "pump": "辅助泵启动",
        "storm": "圈外受损",
        "miss": "鱼雷射程耗尽",
    }.get(k, k)


def _events(g, initial_hp):
    hp = initial_hp.copy()
    ammo = [g.rules.ammo_capacity] * 2
    endings = {(e["actor"], e["fired"]): e for e in g.events if "fired" in e}
    entries = [dict(e) for e in g.events]
    for e in g.events:
        tick = e["tick"] + g.rules.refill_ticks
        if e["kind"] == "surface" and tick <= g.tick:
            entries.append({"tick": tick, "kind": "refill", "pos": e["pos"], "actor": e["actor"]})
    # Supply completes before the other vessel's possible impact on the same tick.
    for e in sorted(entries, key=lambda x: (x["tick"], x["kind"] != "refill")):
        k, i = e["kind"], e["actor"]
        if k == "fire":
            result = endings.get((i, e["tick"]))
            if "path" in e:
                e["plannedPath"] = e["path"]
            e["path"] = list(_route(g, e, result))
            e["until"] = result["tick"] if result else g.tick + 1
            e["outcome"] = result["kind"] if result else "inflight"
            ammo[i] = e.get("ammo", 0)
        elif k == "refill":
            ammo[i] = g.rules.ammo_capacity
        elif k == "hit":
            hp[e["target"]] -= 1
            e["targetHp"] = max(0, hp[e["target"]])
        elif k == "storm":
            hp[i] -= 1
        elif k == "ping":
            e["cells"] = list(_footprint(g.chart, e))
        e.update(hp=max(0, hp[i]), ammo=ammo[i], text=_label(g.chart, e))
        yield e


def _contact(e, opponent_heard):
    # The echo indices match what was shown during play, even with shuffled clutter.
    boat = reef = None
    for n, (kind, pos) in enumerate(e["truth"], 1):
        if kind == "boat":
            boat = f"第 {n} 条来自 {_cell(pos)} 的潜艇"
        elif not reef:
            reef = f"第 {n} 条来自 {_cell(pos)} 的礁石"
    if not boat and not reef:
        return None
    facts = "，".join(part for part in (boat, reef) if part)
    notice = ""
    if opponent_heard is not None:
        notice = f"另一方同时听到了约 {opponent_heard:03}° 的脉冲，无法直接测距。"
    if boat and reef:
        return "真假回波", f"{_side(e['actor'])}收到 {len(e['echoes'])} 条回波。{facts}。{notice}"
    if not boat:
        return "礁石回波", f"本次扫描只有礁石回波。{reef}。换位复扫能检验固定声源。"
    return "主动探测", f"{_side(e['actor'])}扫到目标。{boat}。{notice}"


def _hit(g, hist, shot, event, surfaces):
    i, j = shot["actor"], event["target"]
    fired, tick = shot["tick"], event["tick"]
    elapsed = _seconds(tick - fired)
    label = "击沉" if not event["targetHp"] else "命中"
    title = f"{_side(i)}{label}{_side(j)}"
    detail = (
        f"{_seconds(fired)}，{_side(i)}从 {_cell(shot['pos'])} 发射鱼雷。"
        f"{elapsed}后在 {_cell(event['end'])} {label}{_side(j)}。"
    )
    target = hist.at(j, fired - 1)
    exposed = (
        any(surf <= fired - 1 < surf + g.rules.refill_ticks for surf in surfaces[j])
        and math.dist(target, hist.at(i, fired - 1)) <= 12
    )
    if exposed:
        detail += f"发射前{_side(j)}正在上浮，{_cell(target)} 的准确艇位已暴露。"
    elif (tick - fired) % g.rules.torpedo_ticks:
        detail += f"{_side(j)}在两次鱼雷前进之间驶入了一格自导范围。"
    else:
        warning = review._warning(g, hist, shot, event)
        if warning is not None:
            detail += f"{_side(j)}首次看见来雷时，距命中还有 {_seconds(tick - warning)}。"
        else:
            detail += f"命中前{_side(j)}看不到来雷轨迹。"
    return title, detail


def _moments(g, events):
    """Rank concrete decisions and outcomes. Never infer intended targets from bearings."""
    hist = review._History(g)
    shots = {(e["actor"], e["tick"]): e for e in events if e["kind"] == "fire"}
    intercepts = {
        (e["source"], e["tick"]): e["angle"]
        for e in events
        if e["kind"] == "heard" and e["sound"] == "ping"
    }
    surfaces = defaultdict(list)
    choices = []

    for e in events:
        k, i, tick = e["kind"], e["actor"], e["tick"]
        who = _side(i)
        start = tick - 3 * HZ
        repeatable = False
        if k == "surface":
            surfaces[i].append(tick)
            other = hist.at(1 - i, tick)
            if math.dist(other, e["pos"]) > 12:
                continue
            title, rank = "上浮暴露", 4
            text = (
                f"{who}在 {_cell(e['pos'])} 上浮。另一艘艇在 {_cell(other)}，"
                "进入 12 格可视距离，能看到准确位置。"
            )
        elif k == "ping":
            contact = _contact(e, intercepts.get((i, tick)))
            if not contact:
                continue
            title, text = contact
            rank = {"真假回波": 8, "主动探测": 4, "礁石回波": 3}[title]
        elif k == "mine":
            title, rank = "航行触雷", 9
            state = (
                "这枚水雷此前已经被标记" if e["known"] else "此前声呐未识别这枚雷，航线没有绕开它"
            )
            text = f"{who}在 {_cell(e['pos'])} 触雷。{state}。触雷会耗电并发声。"
        elif k == "storm":
            title, rank = "圈外沉没" if not e["hp"] else "圈外受损", 11
            text = f"{who}连续 10 秒处于圈外，在 {_cell(e['pos'])} 损失一点艇体。"
            start = tick - 10 * HZ
            repeatable = True
        elif k in ("hit", "blocked", "mine_clear", "miss"):
            shot = shots[i, e["fired"]]
            start = shot["tick"] - HZ
            if k == "hit":
                title, text = _hit(g, hist, shot, e, surfaces)
                rank, repeatable = 12, True
            elif k == "mine_clear":
                title, rank = "鱼雷排雷", 9
                text = (
                    f"{who}的鱼雷在 {_cell(e['end'])} 引爆水雷，航程提前结束。这一格的水雷已清除。"
                )
            elif k == "blocked":
                title, rank = "鱼雷受阻", 8
                text = (
                    f"{who}从 {_cell(shot['pos'])} 发射。鱼雷{_blocked(g.chart, e['end'])}，"
                    f"没有抵达此刻{_side(1 - i)}所在的 {_cell(hist.at(1 - i, tick))}。"
                )
            else:
                then, now = hist.at(1 - i, shot["tick"]), hist.at(1 - i, tick)
                title, rank = "射程耗尽", 5
                text = (
                    f"{who}发射时{_side(1 - i)}在 {_cell(then)}。"
                    f"鱼雷抵达终点 {_cell(e['end'])} 时，{_side(1 - i)}在 {_cell(now)}，未命中。"
                )
        else:
            continue
        choices.append(
            (rank, repeatable, {"tick": tick, "start": max(0, start), "title": title, "text": text})
        )

    if len(g.live) != 1:
        title = "同时沉没" if not g.live else "时间耗尽"
        text = (
            "两艘艇在同一拍沉没，本局战平。"
            if not g.live
            else "时限到达，两艘潜艇仍然存活，本局战平。"
        )
        choices.append(
            (
                13,
                True,
                {"tick": g.tick, "start": max(0, g.tick - 3 * HZ), "title": title, "text": text},
            )
        )
    selected = []
    for _, repeated, m in sorted(choices, key=lambda c: -c[0]):
        if not repeated and any(
            m["title"] == old["title"]
            or (old["title"] != "时间耗尽" and abs(m["tick"] - old["tick"]) < 4 * HZ)
            for old in selected
        ):
            continue
        selected.append(m)
        if len(selected) == 7:
            break
    return sorted(selected, key=lambda m: m["tick"])


def build(game, seed, styles):
    """Serialize a finished duel, preserving referee ordering and hidden information."""
    if not game.done or len(game.starts) != 2 or len(styles) != 2:
        raise ValueError("仅支持已结束的双艇对局")
    damaged = Counter()
    mines = set(game.field.active)
    for e in game.events:
        if e["kind"] == "hit":
            damaged[e["target"]] += 1
        elif e["kind"] == "storm":
            damaged[e["actor"]] += 1
        elif e["kind"] == "mine":
            mines.add(e["pos"])
        elif e["kind"] == "mine_clear":
            mines.add(e["end"])
    hp = [b.hp + damaged[i] for i, b in enumerate(game.boats)]
    stream = list(_events(game, hp))
    winner = game.live[0] if len(game.live) == 1 else None
    data = {
        "version": 1,
        "seed": seed,
        "side": game.chart.side,
        "mode": game.rules.mode,
        "hz": HZ,
        "duration": game.tick,
        "moveTicks": game.rules.move_ticks,
        "torpedoTicks": game.rules.torpedo_ticks,
        "refillTicks": game.rules.refill_ticks,
        "endgameTicks": game.rules.endgame_ticks,
        "ammoCapacity": game.rules.ammo_capacity,
        "starts": game.starts,
        "initialHp": hp,
        "styles": styles,
        "rocks": sorted(game.chart.rocks),
        "mines": sorted(mines),
        "events": stream,
        "moments": _moments(game, stream),
        "winner": winner,
        "title": {None: "平局", 0: "胜利", 1: "失利"}[winner],
        "legacy": False,
        "note": "",
    }
    # Deep-copy nested chart cells and raw echo truth. Playback cannot change the referee.
    return json.loads(json.dumps(data, ensure_ascii=False))


def _recorded_order(text):
    if text == "停船":
        return Order("stop")
    if text == "主动上浮":
        return Order("surface")
    if m := re.fullmatch(r"航向改为 (\d{3})°", text):
        return Order("move", int(m[1]))
    if m := re.match(r"向 (\d{3})° (开火|探测)(?:，航点\((\d{1,2}),(\d{1,2})\))?", text):
        target = (int(m[3]), int(m[4])) if m[3] else None
        return Order("fire" if m[2] == "开火" else "ping", int(m[1]), target=target)
    return None


def _recorded_rows(text):
    """Ignore comments and evolving metadata captions, never actual recorded rows."""
    for line in text.splitlines():
        if "，用时 " in line or re.match(r"^\| \d", line):
            yield line.rstrip()


def parse(text):
    """Reproduce 21×21 Markdown reports from recorded controls, never a fresh bot run."""
    if not isinstance(text, str) or len(text) > 2_000_000:
        raise ValueError("旧战报无效或过大")
    text = text.replace("\r\n", "\n").split("\n## 试玩反馈", 1)[0].strip()
    head = re.search(
        r"用时 (\d{1,3}(?:\.\d{1,2})?)秒。地图 21×21，种子 (-?\d{1,16})，模式 `([a-z]+)`。", text
    )
    rules = re.search(r"布雷密度 (\d{1,2})%，静默惩罚(开启|关闭)，久停起步声(开启|关闭)。", text)
    weapons = re.search(r"备弹(?:(\d{1,9}) 枚，上浮补满|无限)，鱼雷引爆水雷(开启|关闭)。", text)
    styles = re.findall(r"^\| [12]号艇 \| ([^|\n]+?) \|", text, re.MULTILINE)
    if not head or not rules or len(styles) != 2:
        raise ValueError("只支持带完整设置的旧版 21×21 双艇战报")
    seed = int(head[2])
    game = match(
        21,
        2,
        seed,
        Rules(
            mode=head[3],
            density=int(rules[1]) / 100,
            idle_cost=rules[2] == "开启",
            restart_noise=rules[3] == "开启",
            ammo_capacity=int(weapons[1]) if weapons and weapons[1] else 0,
            detonate_mines=bool(weapons and weapons[2] == "开启"),
        ),
    )
    orders, decisions = defaultdict(dict), defaultdict(list)
    for row in text.splitlines():
        fields = [item.strip() for item in row.split("|")]
        if len(fields) != 6 or not re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?秒", fields[1]):
            continue
        if fields[4].startswith("结束时仍在途"):
            continue  # Outcome only, checked with the rest of the generated rows below.
        if not re.fullmatch(r"[12]号艇\(\d{1,2},\d{1,2}\)", fields[2]):
            raise ValueError("战报中的艇号或坐标无效")
        tick, actor = int(float(fields[1][:-1]) * HZ), int(fields[2][0]) - 1
        if fields[3] == "手写策略选择":
            decisions[tick].append((actor, fields[4]))
        if order := _recorded_order(fields[3]):
            if order.angle >= 360 or order.angle % (15 if order.kind == "fire" else 45):
                raise ValueError("战报中的角度无效")
            orders[tick][actor] = order
    end = int(float(head[1]) * HZ)
    if not 0 < end <= LIMIT:
        raise ValueError("战报时长无效")
    while game.tick < end and not game.done:
        for i, rule in decisions[game.tick]:
            game.event(i, "decision", rule=rule)
        game.step(orders[game.tick + 1])
    # This verifies all trajectory, combat, contact and hearing rows, plus the outcome.
    if not game.done or list(_recorded_rows(review.report(game, seed, styles))) != list(
        _recorded_rows(text)
    ):
        raise ValueError("无法逐条核对旧战报，已跳过以免显示不准确的回放")
    replay = build(game, seed, styles)
    replay.update(legacy=True, note="按战报记录的指令重演，已逐条核对。未保存鼠标位置和个人旗标。")
    return replay
