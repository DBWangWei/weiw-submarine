"""Post-match analysis. Only the referee has access to these records."""

import math
from bisect import bisect_left

from .game import HZ, course
from .sea import add, clear

SOUNDS = {
    "restart": "起步声",
    "mine": "触雷声",
    "pump": "辅助泵声",
    "ping": "声呐",
    "fire": "发射声",
    "move": "航行声",
    "listen": "远程监听信号",
}
RESULTS = ("hit", "blocked", "miss", "mine_clear")


def _time(tick):
    return f"{tick / HZ:g}秒"


def _xy(pos):
    return f"({pos[0]},{pos[1]})"


def _name(i):
    return f"{i + 1}号艇"


def _ending(g):
    if not g.done:
        return "对局未结束"
    if not g.live:
        return "全艇沉没"
    if len(g.live) == 1:
        return _name(g.live[0]) + "获胜"
    return f"超时，{len(g.live)} 艘存活"


class _History:
    """Position after movement, before scanning and firing on a given tick."""

    def __init__(self, g):
        self.tracks = [[(0, p)] for p in g.starts]
        self.shots = {}
        for e in g.events:
            if e["kind"] == "move":
                self.tracks[e["actor"]].append((e["tick"], e["pos"]))
            elif e["kind"] == "fire":
                self.shots[e["actor"], e["tick"]] = e

    def at(self, i, tick):
        track = self.tracks[i]
        return track[bisect_left(track, (tick + 1,)) - 1][1]

    def launch(self, result):
        return self.shots[result["actor"], result["fired"]]


def _echo(reading):
    angle, low, high = reading
    return f"{angle:03}° {low}至{high}格"


def _truth(source):
    kind, pos = source
    return ("礁石" if kind == "reef" else "潜艇") + _xy(pos)


def _outcome(g, e):
    end = _xy(e["end"])
    if e["kind"] == "mine_clear":
        return "引爆水雷" + end + "，两者同时消失"
    if e["kind"] == "hit":
        return "命中" + _name(e["target"]) + end
    if e["kind"] == "miss":
        return "射程耗尽，在" + end + "打空"
    if e["end"] in g.chart.rocks:
        return "撞礁，礁石" + end
    if not g.chart.water(e["end"]):
        return "越过地图边界，下一格为" + end
    return "两块礁石封住了通往" + end + "的斜角"


def _warning(g, history, shot, hit):
    """Recheck the same visibility test as Game.view, before impact."""
    for tick in range(shot["tick"] + g.rules.torpedo_ticks, hit["tick"]):
        step = (tick - shot["tick"]) // g.rules.torpedo_ticks
        p = (
            shot["path"][step - 1]
            if shot.get("path")
            else add(shot["pos"], course(shot["angle"])[step - 1])
        )
        q = history.at(hit["target"], tick)
        if math.dist(p, q) <= 5 and clear(p, q, g.chart.rocks):
            return tick
    return None


def _clues(g, hist, player, before, shot):
    # Same-tick signals could not inform a decision already submitted.
    recent = {}
    launch_sound = None
    for e in g.events:
        if e["tick"] >= before:
            break
        if (
            shot
            and e["actor"] == player
            and e["kind"] == "heard"
            and e["sound"] == "fire"
            and e["source"] == shot["actor"]
            and e["tick"] == shot["tick"]
        ):
            launch_sound = e
        if e["tick"] < before - 12 * HZ:
            continue
        if (
            e["kind"] == "surface"
            and len(g.boats) == 2
            and e["actor"] != player
            and before - e["tick"] <= g.rules.refill_ticks
            and math.dist(e["pos"], hist.at(player, before - 1)) <= 12
        ):
            recent["surface"] = e
        if e["actor"] == player and e["kind"] in ("ping", "heard"):
            recent[e["kind"]] = e
    rows = []
    if launch_sound or "heard" in recent:
        e = launch_sound or recent["heard"]
        rows.append(f"{_time(e['tick'])} 听到{SOUNDS[e['sound']]}，约 {e['angle']:03}°，没有测距。")
    if "ping" in recent:
        e = recent["ping"]
        readings = e["echoes"]
        prefix = f"{_time(e['tick'])} 向 {e['angle']:03}° 探测"
        if readings:
            aim = shot["angle"] if shot and shot["actor"] == player else e["angle"]
            index = min(
                range(len(readings)), key=lambda k: abs((readings[k][0] - aim + 180) % 360 - 180)
            )
            label = "回波" if len(readings) == 1 else f"第 {index + 1}/{len(readings)} 条回波"
            rows.append(f"{prefix}，{label}为 {_echo(readings[index])}。")
            rows.append("赛后核对，这条回波来自" + _truth(e["truth"][index]) + "。")
        else:
            rows.append(prefix + "，没有可疑回波。")
    if "surface" in recent:
        rows.append(f"此时可见对手上浮，位置为{_xy(recent['surface']['pos'])}。")
    return rows or ["此前 12 秒内没有探测或听音记录。"]


def lines(g, player=0) -> list[str]:
    """A short terminal debrief focused on the last setback, or a hit."""
    hist = _History(g)
    stats = g.stats[player]
    rows = [
        f"{_ending(g)} · {_time(g.tick)} · 你是{_name(player)}",
        f"探测 {stats.pings} 次，发射 {stats.shots} 枚，命中 {stats.hits} 枚。",
    ]
    result = next(
        (
            e
            for e in reversed(g.events)
            if e.get("target") == player
            or (e["actor"] == player and e["kind"] in ("miss", "blocked", "storm", "mine_clear"))
        ),
        None,
    )
    if result is None:
        result = next(
            (e for e in reversed(g.events) if e["actor"] == player and e["kind"] == "hit"), None
        )
    if result is None or result["kind"] == "storm":
        if result:
            rows.append(f"{_time(result['tick'])} 在{_xy(result['pos'])}圈外受损。")
            hint = "提前朝圈内走，给绕礁留出时间。"
        elif stats.shots:
            rows.append("结束时鱼雷仍在途。")
            hint = "给鱼雷预留航行时间，别等到最后一刻开火。"
        else:
            hint = "换个位置探测，比较两次回波指向的水域。"
        rows.extend(_clues(g, hist, player, result["tick"] if result else g.tick + 1, None))
    else:
        shot = hist.launch(result)
        actor, fired, end = shot["actor"], shot["tick"], result["tick"]
        incoming = actor != player
        rows.append("命中前的线索" if incoming else "开火前的线索")
        rows.extend(_clues(g, hist, player, end if incoming else fired, shot))
        aim = (
            "经航点" + _xy(shot["target_cell"])
            if "target_cell" in shot
            else f"向 {shot['angle']:03}° "
        )
        rows.append(f"{_time(fired)} {_name(actor)}从{_xy(shot['pos'])}{aim}开火。")
        if incoming:
            warning = _warning(g, hist, shot, result)
            if warning is not None:
                rows.append(f"{_time(warning)} 来雷首次可见，距命中还有 {_time(end - warning)}。")
            else:
                rows.append("命中前没有可见的来雷轨迹。")
            if warning is not None and end - warning >= g.rules.move_ticks:
                hint = "看见来雷就尝试横移，比较能否脱离追踪范围。"
            else:
                hint = "近距离交火时保持移动，等看见来雷再起步可能太晚。"
        elif result["kind"] == "mine_clear":
            hint = "鱼雷碰到水雷会一起爆炸。可以先扫清航线，再决定是否绕开。"
        elif result["kind"] == "blocked":
            hint = (
                "先查射线上的礁石，移到开阔处再开火。"
                if result["end"] in g.chart.rocks or g.chart.water(result["end"])
                else "向地图内侧复扫，再决定射向。"
            )
        elif result["kind"] == "miss":
            hint = "换个位置复扫，确认目标还在原来的射线上。"
        else:
            hint = "记下开火到命中的时间，下一发留出目标移动的余量。"
        rows.append(_time(end) + " " + _outcome(g, result) + "。")
        if not incoming and len(g.boats) == 2:
            start, finish = hist.at(1 - player, fired), hist.at(1 - player, end)
            rows.append(f"对方实际艇位　开火时{_xy(start)}，鱼雷结束时{_xy(finish)}。")
    return rows + ["再试一次　" + hint]


def _details(g, hist, e):
    kind = e["kind"]
    if kind == "ping":
        readings = "、".join(map(_echo, e["echoes"])) or "无可疑回波"
        sources = "、".join(map(_truth, e["truth"]))
        mines = "、".join(map(_xy, e["mines"]))
        suffix = "，识别水雷" + mines if mines else ""
        return f"向 {e['angle']:03}° 探测，{readings}{suffix}", sources
    if kind == "mine":
        return f"触雷，损失至多 {g.rules.mine_loss} 电", "此前已标记" if e[
            "known"
        ] else "事前未发现"
    if kind == "pump":
        return f"辅助泵启动，损失 {e['loss']} 电", "长时间原地未探测"
    if kind == "heard":
        source = e["source"]
        return (
            f"听到{SOUNDS[e['sound']]}，约 {e['angle']:03}°",
            "水雷" + _xy(e["location"])
            if "location" in e
            else "来自" + _name(source) + _xy(hist.at(source, e["tick"])),
        )
    if kind == "decision":
        return "手写策略选择", e["rule"]
    if kind == "steer":
        return ("停船" if e["angle"] is None else f"航向改为 {e['angle']:03}°"), ""
    if kind == "move":
        return "驶入新格", ""
    if kind == "surface":
        return ("电量耗尽，强制上浮" if e["forced"] else "主动上浮"), ""
    if kind == "storm":
        return "圈外受损", ""
    if kind == "fire":
        other = 1 - e["actor"]
        actual = "对手在" + _xy(hist.at(other, e["tick"])) if len(g.boats) == 2 else ""
        what = f"向 {e['angle']:03}° 开火"
        if "target_cell" in e:
            what += "，航点" + _xy(e["target_cell"])
        if "ammo" in e:
            what += f"，余 {e['ammo']} 枚"
        return what, actual
    if kind in RESULTS:
        shot = hist.launch(e)
        label = f"{_time(e['fired'])} 从{_xy(shot['pos'])}发射的鱼雷"
        return label, _outcome(g, e)
    return kind, ""


def report(g, seed, styles) -> str:
    """Return the referee log as Markdown, with no file or game mutations."""
    hist = _History(g)
    settings = (
        f"布雷密度 {g.rules.density:.0%}，静默惩罚{'开启' if g.rules.idle_cost else '关闭'}，"
        f"久停起步声{'开启' if g.rules.restart_noise else '关闭'}。"
    )
    if g.rules.ammo_capacity or g.rules.detonate_mines or g.rules.bot_guidance:
        ammo = f"{g.rules.ammo_capacity} 枚，上浮补满" if g.rules.ammo_capacity else "无限"
        detonate = "开启" if g.rules.detonate_mines else "关闭"
        settings += f"备弹{ammo}，鱼雷引爆水雷{detonate}。"
    rows = [
        "# Submarine 对局复盘",
        "",
        (
            f"{_ending(g)}，用时 {_time(g.tick)}。地图 {g.chart.side}×{g.chart.side}，"
            f"种子 {seed}，模式 `{g.rules.mode}`。"
        ),
        "",
        settings,
        "",
        "| 艇号 | 操控 | 出生点 | 结束位置 | 探测 | 发射 | 命中 | 上浮 | 圈外受损 |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for i, b in enumerate(g.boats):
        s = g.stats[i]
        rows.append(
            f"| {_name(i)} | {styles[i]} | {_xy(g.starts[i])} | {_xy(b.pos)} | "
            f"{s.pings} | {s.shots} | {s.hits} | {s.surfaces} | {s.storm_hits} |"
        )
    rows.extend(
        [
            "",
            "## 决策与结果",
            "",
            "坐标从左上角 (0,0) 起算，向右为东、向下为南。正北为 0°，顺时针计角。",
            "同一时刻的记录按裁判处理顺序列出。回波与真实来源按顺序一一对应。核对栏只供赛后查看。",
            "",
            "| 时刻 | 艇号与当时位置 | 行动或记录 | 赛后核对 |",
            "|---|---|---|---|",
        ]
    )
    for e in g.events:
        decision, truth = _details(g, hist, e)
        rows.append(
            f"| {_time(e['tick'])} | {_name(e['actor'])}{_xy(e['pos'])} | {decision} | {truth} |"
        )
    for t in g.torpedoes:
        rows.append(
            f"| {_time(g.tick)} | {_name(t.owner)} | {_time(t.fired)} 开火 | "
            f"结束时仍在途，鱼雷位于{_xy(t.pos)} |"
        )
    return "\n".join(rows) + "\n"
