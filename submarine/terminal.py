"""Keyboard-only real-time client. The live display receives only the player's View."""

import curses
import math
import random
import time
import unicodedata
from collections import deque
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from . import review
from .bots import STYLES, decide, make_pilot, name_of
from .game import ENDGAME, HZ, LIMIT, MOVE, VARIANTS, Order, Rules, at_depot, course, margin, match
from .notebook import Notebook
from .sea import COMPASS, DIRS, add, bearing, delta
from .tracks import overlay

KEYS = "wedcxzaq"
MODES = {"ring": "缩圈", "listen": "增强监听", "depot": "补给争夺", "none": "无干预"}
WORDS = {
    "restart": "起步声",
    "mine": "触雷声",
    "pump": "辅助泵",
    "move": "螺旋桨",
    "ping": "声呐",
    "fire": "发射声",
    "listen": "远听",
}
BOT_NAMES = {
    "tracker": "择机探测",
    "hunter": "频繁探测",
    "silent": "静默游走",
    "camp": "静默伏击",
    "reader": "试探反制",
    "blind": "盲射",
    "drift": "挪格伏击",
}
MIN_SIZE = (24, 80)
LOGS = Path(__file__).resolve().parent.parent / "replays"


def compass(angle):
    return f"{angle:03}°" + COMPASS[round(angle / 45) % 8].upper()


def scan_angle(aim):
    return round(aim / 45) * 45 % 360


def timer(ticks):
    return f"{math.ceil(ticks / HZ)}s" if ticks else "就绪"


def clip(line, width):
    used = 0
    for k, ch in enumerate(line):
        used += 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if used > width:
            return line[:k]
    return line


@lru_cache(maxsize=8)
def marks(chart, sweeps):
    return overlay(chart, sweeps)


class Commands:
    """Keep distinct rapid actions. Coalesce held keys and last-moment turns."""

    def __init__(self):
        self.queue = deque()

    def submit(self, order):
        if not order:
            return
        steering = ("move", "stop")
        if self.queue and order.kind in steering and self.queue[-1].kind in steering:
            self.queue.pop()
        if not self.queue or self.queue[-1] != order:
            self.queue.append(order)

    def take(self):
        return self.queue.popleft() if self.queue else None


class Panel:
    def __init__(self, aim):
        self.aim = aim
        self.log = deque(maxlen=4)
        self.last_sound = None
        self.page = 0
        self.book = Notebook()
        self.known_mines = frozenset()

    def key(self, k, v):
        if k in KEYS:
            return Order("move", KEYS.index(k) * 45)
        if k == "s":
            return Order("stop")
        if k == "u":
            return Order("surface")
        if k in (" ", "p"):
            return Order("ping", scan_angle(self.aim))
        if k == "f":
            return Order("fire", self.aim)
        if k in ("j", "l", "i", "k"):
            self.aim = (self.aim + {"j": -15, "l": 15, "i": -45, "k": 45}[k]) % 360
        elif k in "123456789" and v.sweeps:
            idx = int(k) - 1
            if idx < len(v.sweeps[-1].echoes):
                self.aim = v.sweeps[-1].echoes[idx].angle
        elif k == "t" and self.last_sound is not None:
            self.aim = self.last_sound
        elif k == "b" and v.surfaced:
            self.aim = bearing(delta(v.pos, v.surfaced[0]))
        elif k == "\t" and v.sweeps:
            self.page = (self.page + 1) % max(1, math.ceil(len(v.sweeps[-1].echoes) / 3))
        return None

    def observe(self, v):
        self.book.observe(v)

        def note(text):
            self.log.appendleft(f"{v.tick // HZ:3}s {text}")

        found = v.mines - self.known_mines
        if found:
            note(f"新标水雷 {len(found)} 枚，请绕行")
        self.known_mines = v.mines
        if v.sweeps and v.sweeps[-1].tick == v.tick:
            self.page = 0
            note(f"扫到 {len(v.echoes)} 条疑点" + ("，有礁遮挡" if v.rock else ""))
        for s in v.sounds:
            self.last_sound = s.angle
            note(f"{WORDS[s.kind]} 约 {compass(s.angle)} ±45°")
        for message in v.messages:
            note(message)

    def grid(self, v):
        side = v.chart.side
        cells = {}
        for y in range(side):
            for x in range(side):
                p = x, y
                if margin(side, p) < v.inset:
                    cells[p] = "~"
                elif v.mode == "depot" and v.tick >= ENDGAME and at_depot(v.chart, p):
                    cells[p] = "="
        for p in v.chart.rocks:
            cells[p] = "#"
        prev = v.pos
        for offset in course(self.aim):
            p = add(v.pos, offset)
            if not v.chart.can_move(prev, p):
                break
            cells[p] = ":"
            prev = p
        cells.update(marks(v.chart, v.sweeps))
        for p in v.mines:
            cells[p] = "M"
        for p in v.outgoing:
            cells[p] = "o"
        for p in v.surfaced:
            cells[p] = "!"
        for p, _ in v.threats:
            cells[p] = "*"
        cells[v.pos] = "@"
        return [" ".join(cells.get((x, y), ".") for x in range(side)) for y in range(side)]

    def sidebar(self, v):
        heading = (
            "静止"
            if v.heading is None
            else f"{compass(v.heading)} {(MOVE - v.progress) / HZ:g}s移格"
        )
        status = f"航向 {heading}"
        if v.refill:
            status = f"上浮暴露中 · {timer(v.refill)} 后下潜"
        if v.outside:
            status = f"圈外！{timer(10 * HZ - v.outside % (10 * HZ))} 后受损，向中心走"
        if v.tick < ENDGAME:
            late = f"{timer(ENDGAME - v.tick)} 后进入残局"
        elif v.mode == "ring":
            late = f"安全区 x,y 均在 {v.inset}–{v.chart.side - 1 - v.inset}"
        elif v.mode == "depot":
            late = "中央 = 补满，外围仅补至 8"
        elif v.mode == "listen":
            late = "每 12 秒远听，范围逐步扩大"
        else:
            late = "限时内击沉对方"
        alert = "无近距来雷"
        if v.surfaced:
            alert = f"! 上浮艇 {v.surfaced[0]}  B 瞄准"
        if v.threats:
            pos, a = v.threats[0]
            alert = f"* 来雷 {pos} 航向 {a:03}°"
        aux = f"M 已识别水雷 {len(v.mines)}"
        if v.idle >= 0 and not v.refill:
            next_pump = max(20 * HZ, (v.idle // (10 * HZ) + 1) * 10 * HZ)
            aux += f"  辅助泵 {timer(next_pump - v.idle)}"
        if v.heading is not None and add(v.pos, DIRS[COMPASS[v.heading // 45]]) in v.mines:
            aux = "前方有水雷！按 S 停或改向"
        rows = [
            f"艇体 {v.hp}/2   电量 {v.power}   {v.pos}",
            status,
            f"鱼雷 {timer(v.reload)}    声呐 {timer(v.sonar)}",
            f"瞄准 {compass(self.aim)}   扇扫 {scan_angle(self.aim):03}°",
            late,
            alert,
            aux,
        ]
        if v.sweeps:
            s = v.sweeps[-1]
            rows.append(f"回波  {(v.tick - s.tick) / HZ:.0f}s 前  从 {s.origin}")
            echoes = [
                f"[{j + 1}] {compass(e.angle):<7}  {e.low}–{e.high} 格"
                for j, e in enumerate(s.echoes)
            ]
            if len(echoes) > 3:
                rows[-1] += " Tab翻页"
            rows += echoes[self.page * 3 : self.page * 3 + 3] or ["没有可疑回波"]
        else:
            rows += ["空格扫前方 90°，半径 9 格", "发声也可能暴露方位。"]
        rows += [""] * (11 - len(rows)) + ["最近信号  ·  新消息在上"] + list(self.log)
        rows += [""] * (16 - len(rows))
        rows += [
            "@ 自己  # 礁  : 射线  ~ 圈外",
            "? 疑点  , 旧迹  + 异位重合",
            "r 可疑礁石  R 异位重合礁石",
            "QWE/AD/ZXC 航行   S 停  U 上浮",
            "←→ 微调  ↑↓ 转45°  T 对准听音",
        ]
        return rows


def put(screen, y, x, text, attr=0):
    h, w = screen.getmaxyx()
    if y < h and x < w - 1:
        screen.addstr(y, x, clip(text, w - x - 1), attr)


def screen_ok(screen):
    h, w = screen.getmaxyx()
    return h >= MIN_SIZE[0] and w >= MIN_SIZE[1]


def show(screen, panel, v):
    screen.erase()
    seconds = math.ceil((LIMIT - v.tick) / HZ)
    put(
        screen,
        0,
        0,
        f"SUBMARINE   1 vs 1    {seconds // 60}:{seconds % 60:02}    {MODES[v.mode]}    o 己雷   * 来雷    北 ↑",
        curses.A_BOLD,
    )
    for y, row in enumerate(panel.grid(v), 1):
        for x, char in enumerate(row[::2]):
            style = curses.A_DIM if char == "." else curses.A_NORMAL
            if char in "@!*+?RM":
                style = curses.A_BOLD
            if char in "@!*":
                style |= curses.A_REVERSE
            put(screen, y, 2 * x, char, style)
    for y, row in enumerate(panel.sidebar(v), 1):
        put(screen, y, 44, row, curses.A_BOLD if y in (1, 4, 6, 8) else 0)
    put(screen, 22, 0, "空格 扇扫   数字 对准回波   F 发射   M 听音笔记   H 帮助   Esc 退出")
    put(screen, 23, 0, "方向以北为 0° 顺时针增加。回波记录当时的位置，目标可能已移动。")
    screen.refresh()


def read_key(screen):
    try:
        k = screen.get_wch()
    except curses.error:
        return None
    arrows = {curses.KEY_LEFT: "j", curses.KEY_RIGHT: "l", curses.KEY_UP: "i", curses.KEY_DOWN: "k"}
    return arrows.get(k, k.lower() if isinstance(k, str) else None)


def page(screen, title, rows, keys):
    screen.timeout(100)
    while True:
        screen.erase()
        if not screen_ok(screen):
            put(screen, 0, 0, "请扩大终端至 80 列 × 24 行，Esc 退出。")
        else:
            put(screen, 1, 2, title, curses.A_BOLD)
            for i, row in enumerate(rows):
                put(screen, i + 3, 2, row)
        screen.refresh()
        k = read_key(screen)
        if k == "\x1b" or (screen_ok(screen) and k in keys):
            return k


HELP = [
    "你是 @，敌艇在水下不可见。击中两次获胜，5 分钟未决算平局。",
    "开局双方相隔 7–9 格。先按空格扫一次，没回波就换个方向。",
    "",
    "Q W E    八向持续航行，每 2.5 秒移一格，扣 1 电量。按 S 停船。",
    "A S D    方向键左右微调 15°，上下转 45°。也可用 J/L 和 I/K。",
    "Z X C    航向与瞄准独立。冒号显示鱼雷路线，遇礁截止。",
    "",
    "空格   按最近的八向扇扫，耗 2 电。对手可能听到约 ±45° 的方位。",
    "数字   对准最新回波，如 1 选第一条。T 对准听音，B 对准上浮艇。",
    "F      向瞄准方向发射，耗 4 电。每 2 秒走 1 格，最多 9 步。",
    "U      原地上浮 10 秒补电，12 格内暴露准确位置。零电强制上浮。",
    "",
    "换位置复扫。+ 是多次重合的水格，R 是反复出现的礁石。",
    "来雷 * 靠近 1 格就会追上你。听到发射声就可以开始横移。",
    "图上 M 是扫到的水雷，每次识别率 90%。触雷损失至多 8 电并发声。",
    "20 秒原地不扫会启动辅助泵。移一格或成功扫描，计时就会重置。",
    "按 M 暂停读笔记，试猜对方风格。结束后可以验证判断、换图再战。",
    "",
    "Enter 继续    Esc 退出    请切换到英文输入法",
]


def notebook(screen, panel, v, guesses):
    choices = {str(i + 1): style for i, style in enumerate(STYLES[:-1])}
    label = BOT_NAMES[guesses[-1][1]] if guesses else "尚未判断"
    rows = panel.book.lines(v) + [
        "",
        "你猜对方偏好哪种打法？数字记录猜想，Enter 返回。",
        "  ".join(f"{n} {BOT_NAMES[style]}" for n, style in choices.items()),
        f"上次猜想 · {label}   揭晓前可随时修改。",
    ]
    k = page(screen, "听音笔记   /   时间暂停", rows, (*choices, "\n", "\r"))
    if k in choices:
        guesses.append((v.tick, choices[k]))


def help_lines(variant):
    lines = [
        line
        for line in HELP
        if not (line.startswith("图上 M") and not VARIANTS[variant]["density"])
        and not (line.startswith("20 秒") and not VARIANTS[variant]["idle_cost"])
    ]
    if variant == "wake":
        lines.insert(-2, "实验规则 · 未换格也未探测满 16 秒，下一步起步声可传 9 格。")
    return lines


def play(screen, g, seed, opponent, guesses, variant):
    bot = make_pilot(opponent, seed * 1000 + 1)
    panel = Panel(bearing(delta(g.starts[0], (10, 10)), 45))
    screen.timeout(35)
    due = time.monotonic() + 1 / HZ
    commands = Commands()
    dirty = True
    while not g.done:
        if dirty and screen_ok(screen):
            show(screen, panel, g.view(0))
            dirty = False
        key = read_key(screen)
        if key == "\x1b":
            return False
        if key == "m" and screen_ok(screen):
            notebook(screen, panel, g.view(0), guesses)
            screen.timeout(35)
            due = time.monotonic() + 1 / HZ
            dirty = True
            continue
        if key == "h" or not screen_ok(screen):
            if page(screen, "已暂停", help_lines(variant), ("\n", "\r")) == "\x1b":
                return False
            screen.timeout(35)
            due = time.monotonic() + 1 / HZ
            dirty = True
            continue
        if key:
            commands.submit(panel.key(key, g.view(0)))
            dirty = True
        if time.monotonic() >= due:
            orders = {}
            pending = commands.take()
            if pending:
                orders[0] = pending
            order = decide(g, 1, bot)
            if order:
                orders[1] = order
            g.step(orders)
            panel.observe(g.view(0))
            due = max(due + 1 / HZ, time.monotonic())
            dirty = True
    return True


DIAGNOSES = {
    "1": "回波或听音判断",
    "2": "射向或开火时机",
    "3": "上浮或电量管理",
    "4": "走位、避雷或进圈",
    "0": "还说不清",
}


def opponent_name(opponent):
    return BOT_NAMES[opponent] if isinstance(opponent, str) else opponent.name


def save_review(g, seed, opponent, choice, folder, guesses=()):
    folder.mkdir(exist_ok=True)
    path = folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{seed}.md"
    text = review.report(g, seed, ["human", name_of(opponent)])
    diagnosis = DIAGNOSES.get(choice, "跳过")
    text += f"\n## 试玩反馈\n\n揭晓前所选项目为「{diagnosis}」。\n"
    text += f"\n对方实际策略为「{opponent_name(opponent)}」。\n"
    for tick, guess in guesses:
        text += f"\n- {tick / HZ:g}秒，猜测「{BOT_NAMES[guess]}」。"
    path.write_text(text + "\n", encoding="utf8")
    return path


def record_next(path, key):
    action = {"r": "重打同图", "n": "换图继续"}.get(key, "结束")
    with path.open("a", encoding="utf8") as file:
        file.write(f"\n复盘后选择「{action}」。\n")


def session(screen, seed, mode, opponent, variant="both"):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    if hasattr(curses, "set_escdelay"):
        curses.set_escdelay(35)
    screen.keypad(True)
    actual = random.choice(STYLES[:-1]) if opponent == "unknown" else opponent
    while True:
        guesses = []
        title = f"SUBMARINE    潜艇   /   {MODES[mode]}   /   对手风格赛后揭晓"
        instructions = help_lines(variant)[:-1]
        if (
            page(
                screen,
                title,
                instructions + ["Enter 开始    Esc 退出    请切换到英文输入法"],
                ("\n", "\r"),
            )
            == "\x1b"
        ):
            return
        g = match(21, 2, seed, Rules(mode=mode, **VARIANTS[variant]))
        if not play(screen, g, seed, actual, guesses, variant):
            return
        outcome = "平局" if len(g.live) != 1 else ("胜利" if g.live == [0] else "失利")
        choice = page(
            screen,
            f"{outcome}    /    {g.tick / HZ:g} 秒",
            [
                "揭晓艇位前，回想一个改变胜负的瞬间。哪次决定最关键？",
                "",
                *[f"{key}   {label}" for key, label in DIAGNOSES.items()],
                "",
                "按数字作答，或按 Enter 跳过并看复盘。",
                "选择和再玩意愿只保存在本机本局的复盘文件中。",
            ],
            (*DIAGNOSES, "\n", "\r"),
        )
        guess = BOT_NAMES[guesses[-1][1]] if guesses else "未选择"
        rows = review.lines(g) + [
            f"海图 {seed}   你的判断 · {guess}    对手 · {opponent_name(actual)}"
        ]
        path = None
        try:
            path = save_review(g, seed, actual, choice, LOGS, guesses)
            rows.extend(["", f"完整记录已保存到 replays/{path.name}"])
        except OSError:
            rows.append("无法写入复盘目录，本局摘要仍在上方。")
        if choice == "\x1b":
            return
        rows += [
            "",
            "回想一下，哪次判断改变了结果？再来一次你会改哪一步？",
            "",
            "R 重打同一张图    N 换图    Esc 结束",
        ]
        k = page(screen, "航行结束   /   赛后复盘", rows, ("r", "n"))
        if path:
            try:
                record_next(path, k)
            except OSError:
                pass
        if k == "\x1b":
            return
        if k == "n":
            seed = random.randrange(1000000)
            if opponent == "unknown":
                actual = random.choice(STYLES[:-1])
