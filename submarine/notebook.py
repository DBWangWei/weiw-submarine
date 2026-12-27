"""Live notes for a duel, built exclusively from the player's own observations."""

from collections import Counter, deque

from .game import HZ, View

SOUNDS = {
    "restart": "起步声",
    "move": "螺旋桨",
    "ping": "声呐",
    "fire": "发射声",
    "listen": "远听",
    "pump": "辅机声",
    "mine": "触雷声",
}


def _time(tick):
    return f"{tick / HZ:g}秒"


class Notebook:
    """Summarise heard events, without identifying the source of any echo."""

    def __init__(self):
        self.log = deque(maxlen=6)
        self.previous = None
        self.scan_tick = None
        self.followups = set()
        self.scans = 0
        self.replies = Counter()
        self.shot_tick = None
        self.bearing = None
        self.pairs = self.shifts = 0

    def observe(self, view: View):
        tick = view.tick
        if self.previous is not None:
            if tick <= self.previous:
                return
            if tick > self.previous + 1:
                # Incomplete observation windows cannot count as silence.
                self.scan_tick = self.bearing = None
        self.previous = tick
        prefix = f"{_time(tick):>7}   ({view.pos[0]},{view.pos[1]})  "
        sounds = {s.kind for s in view.sounds}

        # A simultaneous action cannot have been a response to this scan.
        if self.scan_tick is not None:
            self.followups.update(sounds)
            if tick - self.scan_tick >= 4 * HZ:
                self.scans += 1
                self.replies.update(self.followups)
                self.scan_tick = None

        if self.bearing is not None:
            origin, angle = self.bearing
            if view.pos != origin or tick - self.shot_tick > 8 * HZ:
                self.bearing = None
            elif view.sounds:
                # Simultaneous signals cannot be ordered by the listener.
                if len(view.sounds) == 1:
                    diff = abs((view.sounds[0].angle - angle + 180) % 360 - 180)
                    self.pairs += 1
                    self.shifts += diff >= 90
                self.bearing = None

        if "fire" in sounds:
            self.shot_tick = tick
            self.bearing = view.pos, next(s.angle for s in view.sounds if s.kind == "fire")
        if view.sweeps and view.sweeps[-1].tick == tick:
            scan = view.sweeps[-1]
            detail = "无可疑回波"
            if scan.echoes:
                first = scan.echoes[0]
                label = "回波" if len(scan.echoes) == 1 else f"{len(scan.echoes)}条，首条"
                detail = f"{label} {first.angle:03}° {first.low}至{first.high}格"
            self.log.appendleft(f"{prefix}我扫 {scan.angle:03}°  {detail}")
            if self.shot_tick is None or tick - self.shot_tick >= view.rules.reload_ticks:
                self.scan_tick = tick
                self.followups.clear()
        for sound in view.sounds:
            label = SOUNDS.get(sound.kind, "声响")
            self.log.appendleft(f"{prefix}听到{label}  约 {sound.angle:03}°")

    def _experiment(self):
        if self.replies["fire"] >= 2:
            return "他会跟着声呐开火吗？下次扫后横移，听 4 秒内有无发射声。"
        if self.replies["ping"] >= 2:
            return "他会回扫吗？下次扫后先换位，听 4 秒内是否又响起声呐。"
        if self.shifts >= 2:
            return "他发射后会换位吗？下次别沿旧方向盲射，试着复扫核对。"
        return "他在等你先出声吗？下次先听 4 秒，再扫一次，比较前后。"

    def lines(self, view: View) -> list[str]:
        rows = ["最近记录   时间 / 我方坐标 / 信号   ·   最新在上"]
        rows.extend(self.log or ["还没有记录。主动探测和听到的信号会记在这里。"])
        rows += ["", "我扫后 4 秒内听到的信号  ·  排除已知装填期，只计满 4 秒的记录"]
        if self.scans:
            rows.append(
                f"发射声 {self.replies['fire']}/{self.scans}    "
                f"声呐 {self.replies['ping']}/{self.scans}    "
                "同一次扫描每类只计一次"
            )
        else:
            rows.append("还没有符合条件的扫描。")
        rows.append(
            f"发射后 8 秒内，原地听到下一声，来向差至少 90°  {self.shifts}/{self.pairs}"
            if self.pairs
            else "尚无发射后 8 秒内在原地听到的下一声。"
        )
        if self.shot_tick is not None and view.tick < self.shot_tick + view.rules.reload_ticks:
            earliest = _time(self.shot_tick + view.rules.reload_ticks)
            rows.append(
                f"{_time(self.shot_tick)} 听到发射声，按装填 {_time(view.rules.reload_ticks)} 算，最早 {earliest} 可再发。"
            )
        else:
            rows.append("目前装填状态未知。")
        rows.extend(
            [
                "样本有限，没听见也可能漏听。来向有噪声，变化不能证明移动。",
                self._experiment(),
            ]
        )
        return rows
