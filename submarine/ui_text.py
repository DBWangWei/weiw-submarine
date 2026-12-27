"""Localised display text for the GUI, leaving referee data and saved reports intact."""

from __future__ import annotations

import re

# Only characters used by the game. Keep the GUI usable offline with standard Python.
_HK = str.maketrans(
    "与东两个为于仅从仓会体侧关内写冲决击则别动却双发变号后吗听启呐响围图场块声处备复"
    "实对导尔尝尽带并应开弹强当录态惩戏战扫抢报择挡损换敌数断无旧时显暂机条来标栏样桨"
    "检横残没测浏满潜点状现电监盘着确离种称类约线终经结绕给续编罚胜脉脱范获补装见规视"
    "览触计认记设证识试该请读负败资赛踪车轨转轮较辅边达过还这进远连迹选针钟长闭间阔队"
    "际随静页顺须预频馈驶验鱼余准",
    "與東兩個為於僅從倉會體側關內寫衝決擊則別動卻雙發變號後嗎聽啟納響圍圖場塊聲處備復"
    "實對導爾嘗盡帶並應開彈強當錄態懲戲戰掃搶報擇擋損換敵數斷無舊時顯暫機條來標欄樣槳"
    "檢橫殘沒測瀏滿潛點狀現電監盤著確離種稱類約線終經結繞給續編罰勝脈脫範獲補裝見規視"
    "覽觸計認記設證識試該請讀負敗資賽蹤車軌轉輪較輔邊達過還這進遠連跡選針鐘長閉間闊隊"
    "際隨靜頁順須預頻饋駛驗魚餘準",
)

_EN = {
    "胜利": "Victory",
    "失利": "Defeat",
    "平局": "Draw",
    "玩家": "Player",
    "择机探测": "Selective sonar",
    "频繁探测": "Frequent sonar",
    "静默游走": "Silent patrol",
    "静默伏击": "Silent ambush",
    "试探反制": "Probe and counter",
    "盲射": "Blind fire",
    "挪格伏击": "Drifting ambush",
    "上浮目视": "Surface sighting",
    "主动扫描": "Active sonar",
    "被动听音": "Passive sonar",
    # The bundled JSON policies. Leave other captains' own names and rules as written.
    "潜伏反击": "Ambush and counter",
    "预防横移": "Pre-emptive evasion",
    "主动搜索": "Active search",
    "备弹管理": "Ammo management",
    "躲开来雷": "Dodge the incoming torpedo",
    "雷前停车": "Stop short of a mine",
    "返回圈内": "Return to the safe zone",
    "低电补给": "Resupply on low power",
    "抢打上浮艇": "Fire at a surfaced sub",
    "听声还击": "Return fire by sound",
    "打完再藏": "Hide after firing",
    "久停挪位": "Move after lying still",
    "静听": "Listen in silence",
    "提前补给": "Resupply early",
    "追新回波": "Fire at the latest echo",
    "扫完防反击": "Evade after scanning",
    "听音确认": "Scan towards a sound",
    "巡扫": "Sweep the sector",
    "短暂停船": "Stop briefly",
    "空仓补弹": "Restock when empty",
    # Live messages. The original Chinese strings also drive sound and speech cues.
    "无效的航点": "Invalid waypoint",
    "这里是礁石，请选择水域": "That is a reef. Choose open water.",
    "目标格有已知水雷，请另选航点": "Known mine there. Choose another waypoint.",
    "航点已满，请等待或重新规划": "Waypoint queue full. Wait or set a new route.",
    "找不到可通行的航线": "No navigable route",
    "已在目标位置": "Already at destination",
    "已选中该航点": "Waypoint already selected",
    "上浮补给中，暂时无法操作": "Controls locked during resupply",
    "已停船": "Stopped",
    "指令队列已满": "Command queue full",
    "请指定可航行的水格": "Choose a navigable cell",
    "无效的指令": "Invalid command",
    "已到达目的地": "Destination reached",
    "上浮补给，附近敌艇可见我方位置": "Surfacing to resupply. Nearby enemies can see you.",
    "新发现的水雷阻断航路，已取消航线": "Route cleared. A newly detected mine blocks the way.",
    "已绕开新发现的水雷": "Rerouted around a new mine",
    "本地复盘保存失败，仍可查看战报": "Could not save locally. You can still view the report.",
    "补给完成，备弹已补满": "Resupply complete. Ammo full.",
    "补给完成": "Resupply complete",
    "航道受阻，已停船": "Route blocked. Stopped.",
    "久停后起步，噪声增大": "Noisy restart after a long stop",
    "备弹耗尽，请按 U 上浮补给": "Out of ammo. Press U to resupply.",
    "电量不足，按 U 上浮": "Low power. Press U to surface.",
    "声呐冷却中": "Sonar recharging",
    "鱼雷装填中": "Torpedo reloading",
    "航点不可达，请选择九步内的水域": "Waypoint out of reach. Choose water within nine steps.",
    "鱼雷受阻，已失效": "Torpedo blocked and lost",
    "遭鱼雷命中，艇体 −1": "Torpedo hit us. Hull −1",
    "命中敌艇！": "Enemy hit!",
    "鱼雷打空，射程耗尽": "Torpedo missed. Out of range.",
    "圈外受损，艇体 −1": "Outside the safe zone. Hull −1",
    # GUI request errors.
    "海图种子必须为整数": "Chart seed must be an integer",
    "无效的规则设置": "Invalid rules",
    "无效的对手": "Invalid opponent",
    "未找到对局": "Match not found",
    "海图设置无效": "Invalid chart settings",
    "无法读取或保存。请检查设置或战报版本。": "Could not read or save. Check the settings or report version.",
    "缺少对局编号": "Missing match ID",
    "无效的鱼雷目标": "Invalid torpedo target",
    "对局已过期，请重新开局": "Match expired. Start a new match.",
    "指令或时钟无效": "Invalid command or clock",
    "对局时钟已变化，请重新开局": "Match clock changed. Start a new match.",
    "未找到资源": "Resource not found",
    "仅限本机游戏页面": "Only the local game page can make this request",
    "未知请求": "Unknown request",
    "只接受 JSON 指令": "Commands must use JSON",
    "指令长度无效": "Invalid command length",
    "指令格式无效": "Invalid command format",
    # Playback labels and commentary.
    "按战报记录的指令重演，已逐条核对。未保存鼠标位置和个人旗标。": (
        "Replayed from recorded commands. Every entry was verified. "
        "Mouse positions and personal flags were not recorded."
    ),
    "停船": "Stopped",
    "电量耗尽，强制上浮": "Forced to surface after running out of power",
    "主动上浮": "Surfaced voluntarily",
    "触雷": "Struck a mine",
    "辅助泵启动": "Auxiliary pump started",
    "圈外受损": "Damage outside the safe zone",
    "鱼雷射程耗尽": "Torpedo ran out of range",
    "鱼雷抵达海图边界": "The torpedo reached the chart edge",
    "鱼雷被两块相接的礁石挡住": "Two adjoining reefs blocked the torpedo",
    "真假回波": "Submarine and reef echoes",
    "礁石回波": "Reef echoes",
    "主动探测": "Active sonar contact",
    "我方命中对手": "You hit the enemy",
    "对手命中我方": "The enemy hit you",
    "我方击沉对手": "You sank the enemy",
    "对手击沉我方": "The enemy sank you",
    "上浮暴露": "Position exposed on surfacing",
    "航行触雷": "Mine strike",
    "圈外沉没": "Sunk outside the safe zone",
    "鱼雷排雷": "Mine cleared by torpedo",
    "鱼雷受阻": "Torpedo blocked",
    "射程耗尽": "Out of range",
    "同时沉没": "Both subs sank",
    "时间耗尽": "Time expired",
    "两艘艇在同一拍沉没，本局战平": "Both subs sank on the same tick. The match was a draw",
    "时限到达，两艘潜艇仍然存活，本局战平": "Both subs survived until time ran out. The match was a draw",
    "本次扫描只有礁石回波": "All echoes in this scan came from reefs",
    "换位复扫能检验固定声源": "Scan again from another position to check for a stationary source",
    "这枚水雷此前已经被标记": "This mine had already been marked",
    "此前声呐未识别这枚雷，航线没有绕开它": "Sonar had missed this mine, so the route led through it",
    "触雷会耗电并发声": "Hitting a mine drains power and makes noise",
    "这一格的水雷已清除": "The mine is now gone",
    # Debrief and detailed Markdown report.
    "对局未结束": "Match in progress",
    "全艇沉没": "All subs sank",
    "结束时鱼雷仍在途": "A torpedo was still in the water at the end",
    "命中前的线索": "Clues before impact",
    "开火前的线索": "Clues before firing",
    "此前 12 秒内没有探测或听音记录": "No scans or sounds recorded in the previous 12 s",
    "命中前没有可见的来雷轨迹": "The incoming torpedo was never visible before impact",
    "提前朝圈内走，给绕礁留出时间": "Head inside the safe zone early to allow time to steer around reefs",
    "给鱼雷预留航行时间，别等到最后一刻开火": "Fire earlier to give your torpedo time to reach its target",
    "换个位置探测，比较两次回波指向的水域": "Scan from a new position and compare the two sets of echoes",
    "看见来雷就尝试横移，比较能否脱离追踪范围": "Move sideways as soon as you see a torpedo to try to escape its seeker",
    "近距离交火时保持移动，等看见来雷再起步可能太晚": "Keep moving at close range. By the time you see a torpedo it may be too late",
    "鱼雷碰到水雷会一起爆炸": "A torpedo and a mine explode on contact",
    "可以先扫清航线，再决定是否绕开": "Scan your route for mines before deciding on a detour",
    "先查射线上的礁石，移到开阔处再开火": "Check for reefs along the firing line and move into open water before firing",
    "向地图内侧复扫，再决定射向": "Scan back into the chart before choosing a bearing",
    "换个位置复扫，确认目标还在原来的射线上": "Scan from a new position to check whether the target is still in your line of fire",
    "记下开火到命中的时间，下一发留出目标移动的余量": "Note the travel time and allow for target movement on your next shot",
    "# Submarine 对局复盘": "# Submarine match report",
    "艇号": "Sub",
    "操控": "Pilot",
    "出生点": "Start",
    "结束位置": "End",
    "探测": "Scans",
    "发射": "Shots",
    "命中": "Hits",
    "上浮": "Surfacings",
    "## 决策与结果": "## Decisions and outcomes",
    "坐标从左上角 (0,0) 起算，向右为东、向下为南": "Coordinates start at (0,0) in the top left. East is right and south is down",
    "正北为 0°，顺时针计角": "Bearings run clockwise from north (0°)",
    "同一时刻的记录按裁判处理顺序列出": "Events on the same tick appear in referee order",
    "回波与真实来源按顺序一一对应": "Echoes and sources are listed in matching order",
    "核对栏只供赛后查看": "The final column is available only after the match",
    "时刻": "Time",
    "艇号与当时位置": "Sub and position",
    "行动或记录": "Action or event",
    "赛后核对": "Post-match verification",
    "手写策略选择": "Custom policy rule",
    "驶入新格": "Moved one cell",
    "此前已标记": "Previously marked",
    "事前未发现": "Previously undetected",
    "长时间原地未探测": "Stationary for too long without scanning",
    "无可疑回波": "No suspicious echoes",
    "开启": "on",
    "关闭": "off",
}

_SOUNDS = {
    "起步声": "a restart",
    "触雷声": "a mine explosion",
    "辅助泵声": "an auxiliary pump",
    "辅机声": "an auxiliary pump",
    "声呐": "a sonar ping",
    "发射声": "a torpedo launch",
    "航行声": "a moving sub",
    "螺旋桨": "a propeller",
    "远程监听信号": "a long-range signal",
    "远听": "a long-range signal",
    "声响": "a sound",
}


def _count(n, noun):
    return f"{n} {noun}" + ("" if n == "1" else "es" if noun in ("echo", "torpedo") else "s")


def _sub(side):
    return "your sub" if side == "我方" else "the enemy sub"


def _subject(side):
    return _sub(side).capitalize()


def _strike(verb):
    return "hit" if verb == "命中" else "sank"


def _echo_source(index, cell, source):
    return f"Echo {index} came from a {'sub' if source == '潜艇' else 'reef'} at {cell}"


# Match complete, known messages. Capture numbers as text so bearings, times and
# coordinates retain their exact precision, including leading zeroes.
_LIVE = (
    (r"航线已设置，共 (\d+) 格", lambda n: f"Route set · {_count(n, 'cell')}"),
    (r"方位需为 (\d+°) 的整数倍", "Use a bearing in multiples of {}"),
    (
        r"扫描完成，(\d+) 条回波，新识别 (\d+) 枚水雷",
        lambda n, m: f"Scan complete · {_count(n, 'echo')} · {_count(m, 'new mine')}",
    ),
    (r"触雷！损失至多 (\d+) 电，发出噪声", "Mine strike! Lost up to {} power and made noise."),
    (r"发射 (\d+°)", "Torpedo launched at {}"),
    (r"鱼雷引爆水雷，已清除 (\(\d+,\d+\))", "Torpedo cleared a mine at {}"),
    (r"辅助泵启动，耗 (\d+) 电并发声", "Auxiliary pump started. Lost {} power and made noise."),
    (r" *(\d[\d.]*)秒 +(\(\d+,\d+\)) +(.+)", lambda t, p, x: f"{t} s   {p}  {_english(x)}"),
    (r"我扫 (\d+°) +(.+)", lambda a, x: f"Scanned {a}  {_english(x)}"),
    (r"回波 (\d+°) (\d+)至(\d+)格", "Echo {} at {}–{} cells"),
    (r"(\d+)条，首条 (\d+°) (\d+)至(\d+)格", "{} echoes, first at {} and {}–{} cells"),
    (
        r"听到(\w+)(?:，| +)约 (\d+°)",
        lambda sound, a: f"Heard {_SOUNDS.get(sound, sound)} near {a}",
    ),
)

_PLAYBACK = (
    (r"向 ([A-Z]\d+) 发射巡航鱼雷", "Launched a guided torpedo towards {}"),
    (r"向 (\d+°) 发射鱼雷", "Launched a torpedo at {}"),
    (r"命中(我方|对手)，位置 (\w+)", lambda who, p: f"Hit {_sub(who)} at {p}"),
    (r"鱼雷撞上 (\w+) 的礁石", "The torpedo struck a reef at {}"),
    (r"鱼雷引爆 (\w+) 水雷", "Torpedo detonated a mine at {}"),
    (r"向 (\d+°) 扫描，(\d+) 条回波", lambda a, n: f"Scanned {a} · {_count(n, 'echo')}"),
    (r"转向 (\d+°)", "Turned to {}"),
    (r"驶入 (\w+)", "Moved to {}"),
    (
        r"(我方|对手)收到 (\d+) 条回波",
        lambda who, n: f"{_subject(who)} received {_count(n, 'echo')}",
    ),
    (r"(我方|对手)扫到目标", lambda who: f"{_subject(who)} detected a target"),
    (r"第 (\d+) 条来自 (\w+) 的(潜艇|礁石)", _echo_source),
    (
        r"另一方同时听到了约 (\d+°) 的脉冲，无法直接测距",
        "The other sub heard the ping near {} but could not tell the range",
    ),
    (
        r"([\d.]+) 秒，(我方|对手)从 (\w+) 发射鱼雷",
        lambda t, who, p: f"At {t} s, {_sub(who)} launched a torpedo from {p}",
    ),
    (
        r"([\d.]+) 秒后在 (\w+) (命中|击沉)(我方|对手)",
        lambda t, p, verb, who: f"{t} s later, it {_strike(verb)} {_sub(who)} at {p}",
    ),
    (
        r"发射前(我方|对手)正在上浮，(\w+) 的准确艇位已暴露",
        lambda who, p: (
            f"Before launch, {_sub(who)} was surfacing, revealing its exact position at {p}"
        ),
    ),
    (
        r"(我方|对手)在两次鱼雷前进之间驶入了一格自导范围",
        lambda who: f"{_subject(who)} entered the one-cell seeker radius between torpedo moves",
    ),
    (
        r"(我方|对手)首次看见来雷时，距命中还有 ([\d.]+) 秒",
        lambda who, t: f"{_subject(who)} first saw the torpedo {t} s before impact",
    ),
    (
        r"命中前(我方|对手)看不到来雷轨迹",
        lambda who: f"{_subject(who)} never saw the incoming torpedo before impact",
    ),
    (r"(我方|对手)在 (\w+) 上浮", lambda who, p: f"{_subject(who)} surfaced at {p}"),
    (
        r"另一艘艇在 (\w+)，进入 12 格可视距离，能看到准确位置",
        "The other sub at {} was within 12 cells and could see the exact position",
    ),
    (r"(我方|对手)在 (\w+) 触雷", lambda who, p: f"{_subject(who)} struck a mine at {p}"),
    (
        r"(我方|对手)连续 10 秒处于圈外，在 (\w+) 损失一点艇体",
        lambda who, p: f"After 10 s outside the safe zone, {_sub(who)} lost one hull point at {p}",
    ),
    (
        r"(我方|对手)的鱼雷在 (\w+) 引爆水雷，航程提前结束",
        lambda who, p: (
            f"{'Your' if who == '我方' else 'The enemy’s'} torpedo detonated a mine at {p}, ending its run early"
        ),
    ),
    (r"(我方|对手)从 (\w+) 发射", lambda who, p: f"{_subject(who)} fired from {p}"),
    (
        r"(鱼雷[^，]+)，没有抵达此刻(我方|对手)所在的 (\w+)",
        lambda blocked, who, p: f"{_english(blocked)}. It never reached {_sub(who)} at {p}",
    ),
    (
        r"(我方|对手)发射时(我方|对手)在 (\w+)",
        lambda who, other, p: f"When {_sub(who)} fired, {_sub(other)} was at {p}",
    ),
    (
        r"鱼雷抵达终点 (\w+) 时，(我方|对手)在 (\w+)，未命中",
        lambda end, who, p: (
            f"By the time the torpedo reached {end}, {_sub(who)} was at {p}. It missed"
        ),
    ),
)


def _settings(n, idle, restart):
    return f"Mine density {n}%, idle penalty {_EN[idle]}, restart noise after a long stop {_EN[restart]}"


def _ammo(count, detonate):
    if count:
        capacity = _count(count, "torpedo") + ", restocked on surfacing"
    else:
        capacity = "Unlimited torpedoes"
    return f"{capacity}. Torpedoes {'can' if detonate == '开启' else 'cannot'} detonate mines"


_REVIEW = (
    (r"(\d+)号艇获胜", "Sub {} won"),
    (r"超时，(\d+) 艘存活", "Time expired with {} subs afloat"),
    (
        r"(.+) · ([\d.]+)秒 · 你是(\d+)号艇",
        lambda result, t, i: f"{_english(result)} · {t} s · You were Sub {i}",
    ),
    (
        r"探测 (\d+) 次，发射 (\d+) 枚，命中 (\d+) 枚",
        lambda n, s, h: f"{_count(n, 'scan')}, {_count(s, 'shot')}, {_count(h, 'hit')}",
    ),
    (r"在(\([\d,]+\))圈外受损", "Took damage outside the safe zone at {}"),
    (r"(听到.+)，没有测距", lambda x: f"{_english(x)}, range unknown"),
    (r"向 (\d+°) 探测，没有可疑回波", "Scanned {}, no suspicious echoes"),
    (
        r"向 (\d+°) 探测，(?:第 (\d+/\d+) 条)?回波为 (.+)",
        lambda a, n, echo: f"Scanned {a}, echo {n + ' ' if n else ''}at {_english(echo)}",
    ),
    (
        r"赛后核对，这条回波来自(.+)",
        lambda x: f"The report confirmed this echo came from a {_english(x)}",
    ),
    (r"此时可见对手上浮，位置为(\([\d,]+\))", "The enemy was visible on the surface at {}"),
    (r"(\d+)号艇从(\([\d,]+\))向 (\d+°) 开火", "Sub {} fired from {} on bearing {}"),
    (r"(\d+)号艇从(\([\d,]+\))经航点(\([\d,]+\))开火", "Sub {} fired from {} via waypoint {}"),
    (r"来雷首次可见，距命中还有 ([\d.]+)秒", "Incoming torpedo first visible, {} s before impact"),
    (
        r"对方实际艇位　开火时(\([\d,]+\))，鱼雷结束时(\([\d,]+\))",
        "The enemy was at {} at launch and {} at the end of the torpedo run",
    ),
    (r"再试一次　(.+)", lambda hint: f"Next time · {_english(hint)}"),
    (
        r"引爆水雷(\([\d,]+\))，两者同时消失",
        "Detonated a mine at {}, destroying both mine and torpedo",
    ),
    (r"命中(\d+)号艇(\([\d,]+\))", "Hit Sub {} at {}"),
    (r"射程耗尽，在(\([\d,]+\))打空", "Missed at {} after running out of range"),
    (r"撞礁，礁石(\([\d,]+\))", "Struck a reef at {}"),
    (r"越过地图边界，下一格为(\([-\d,]+\))", "Left the chart at {}"),
    (r"两块礁石封住了通往(\([\d,]+\))的斜角", "Two reefs blocked diagonal movement to {}"),
    (r"(.+)，用时 ([\d.]+)秒", lambda outcome, t: f"{_english(outcome)} after {t} s"),
    (r"地图 (\d+×\d+)，种子 (-?\d+)，模式 (`[a-z]+`)", "Chart {}, seed {}, mode {}"),
    (r"布雷密度 (\d+)%，静默惩罚(开启|关闭)，久停起步声(开启|关闭)", _settings),
    (r"备弹(?:(\d+) 枚，上浮补满|无限)，鱼雷引爆水雷(开启|关闭)", _ammo),
    (r"(\d+)号艇", "Sub {}"),
    (r"(\d+)号艇(\([\d,]+\))", "Sub {} {}"),
    (r"来自(\d+)号艇(\([\d,]+\))", "From Sub {} at {}"),
    (r"对手在(\([\d,]+\))", "Opponent at {}"),
    (r"礁石(\([\d,]+\))", "reef at {}"),
    (r"潜艇(\([\d,]+\))", "sub at {}"),
    (r"水雷(\([\d,]+\))", "mine at {}"),
    (r"触雷，损失至多 (\d+) 电", "Struck a mine, lost up to {} power"),
    (r"辅助泵启动，损失 (\d+) 电", "Auxiliary pump started, lost {} power"),
    (r"航向改为 (\d+°)", "Changed course to {}"),
    (r"向 (\d+°) 探测，(.+)", lambda a, x: f"Scanned {a} · {_english(x)}"),
    (
        r"(.+)，识别水雷(.+)",
        lambda x, p: f"{_english(x)} · Mines detected at {p.replace('、', ', ')}",
    ),
    (r"(\d+°) (\d+)至(\d+)格", "{} at {}–{} cells"),
    (
        r"向 (\d+°) 开火(?:，航点(\([\d,]+\)))?(?:，余 (\d+) 枚)?",
        lambda a, p, n: f"Fired at {a}" + (f" via {p}" if p else "") + (f", {n} left" if n else ""),
    ),
    (r"([\d.]+)秒 从(\([\d,]+\))发射的鱼雷", "Torpedo launched at {} s from {}"),
    (r"([\d.]+)秒 开火", "Fired at {} s"),
    (r"结束时仍在途，鱼雷位于(\([\d,]+\))", "Torpedo still in transit at {} at match end"),
    (r"([\d.]+)秒", "{} s"),
    (r"([\d.]+)秒 (.+)", lambda t, x: f"{t} s · {_english(x)}"),
)

_PATTERNS = [(re.compile(pattern), value) for pattern, value in _LIVE + _PLAYBACK + _REVIEW]
_HAN = re.compile(r"[一-龥]")


def _english(text):
    if text in _EN:
        return _EN[text]
    if not _HAN.search(text):
        return text
    if "\n" in text:
        return "\n".join(map(_english, text.split("\n")))
    if text.startswith("| ") and text.endswith(" |"):
        return "| " + " | ".join(map(_english, text[2:-2].split(" | "))) + " |"
    if text.endswith("。"):
        return ". ".join(map(_english, text[:-1].split("。"))) + "."
    if text.startswith("第 ") and "，第 " in text:
        return ". ".join(map(_english, text.split("，")))
    for pattern, value in _PATTERNS:
        if match := pattern.fullmatch(text):
            args = match.groups()
            return value(*args) if callable(value) else value.format(*args)
    if "、" in text:
        return ", ".join(map(_english, text.split("、")))
    return text


def translate(text: str, lang: str) -> str:
    """Render a GUI string for display. Unknown locales use the original Chinese."""
    if lang == "zh-HK":
        return text.translate(_HK).replace("復掃", "複掃")
    if lang.startswith("en"):
        return _english(text)
    return text


def localize_playback(data: dict, lang: str) -> dict:
    """Copy only display fields. Event kinds, times, coordinates and hidden truth stay intact."""

    def display(row, *keys):
        return {**row, **{key: translate(row[key], lang) for key in keys if key in row}}

    result = display(data, "title", "note")
    result["styles"] = [translate(style, lang) for style in data.get("styles", [])]
    result["events"] = [display(event, "text") for event in data["events"]]
    result["moments"] = [display(item, "title", "text") for item in data.get("moments", [])]
    return result


def localize_state(state: dict, lang: str) -> dict:
    """Add display strings without modifying the session, audio inputs or archived report."""
    out = dict(state)
    out["displayMessages"] = [translate(text, lang) for text in state["messages"]]
    if "intel" in state:
        intel = state["intel"]
        out["intel"] = dict(
            intel,
            label=translate(intel["label"], lang),
            fixes=[dict(fix, source=translate(fix["source"], lang)) for fix in intel["fixes"]],
        )
    if "notebook" in state:
        book = state["notebook"]
        out["notebook"] = dict(book, log=[translate(line, lang) for line in book["log"]])
    if "result" in state:
        result = out["result"] = dict(state["result"])
        out["displayResult"] = {
            key: translate(result[key], lang) for key in ("title", "bot", "report")
        }
        out["displayResult"]["lines"] = [translate(line, lang) for line in result["lines"]]
    return out
