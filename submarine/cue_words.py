"""Validate the Mandarin cue keys emitted by gui/voice.js and localise them for speech."""

import re

# Keep all regional voices on the same set of allowed game events. The first
# translation is shared by the English voices, the second is spoken Cantonese.
_CUES = {
    "声呐就绪，向东扫描": ("Sonar ready. Scanning east.", "聲納準備好喇，向東掃描。"),
    "对战胜利": ("Victory!", "贏咗！"),
    "对战失利": ("Defeat.", "輸咗。"),
    "平局": ("A draw.", "打成平手。"),
    "圈外受损": ("Hull damage outside the zone.", "喺圈外受損。"),
    "遭鱼雷命中，艇体受损": ("Torpedo hit! Hull damaged.", "中咗魚雷，艇身受損！"),
    "水雷引爆": ("Mine detonated.", "水雷爆炸！"),
    "鱼雷命中": ("Torpedo impact.", "魚雷命中！"),
    "夺旗成功": ("Flag taken.", "攞到旗！"),
    "成功交旗": ("Flag captured.", "交旗成功！"),
    "艇体受损": ("Hull damaged.", "艇身受損。"),
    "触雷": ("We've hit a mine!", "撞到水雷！"),
    "触雷，电量过低": ("We've hit a mine! Battery low.", "撞到水雷，就嚟冇電！"),
    "已出圈": ("Outside the safe zone.", "出咗安全區。"),
    "电量耗尽": ("Battery flat.", "冇電喇！"),
    "敌艇上浮": ("Enemy sub surfaced.", "敵艇浮咗上嚟。"),
    "命中敌艇": ("Enemy sub hit.", "打中敵艇！"),
    "上浮补给": ("Surfacing for supplies.", "上浮補給。"),
    "补给完成": ("Resupply complete.", "補給完畢。"),
    "最后一枚已发射": ("Last torpedo away.", "最後一枚魚雷射咗出去。"),
    "鱼雷发射": ("Torpedo away.", "魚雷發射！"),
    "已清除水雷": ("Mine cleared.", "清除咗水雷。"),
    "鱼雷受阻": ("Torpedo blocked.", "魚雷受阻。"),
    "未命中": ("Missed.", "射唔中。"),
    "备弹用尽": ("No torpedoes left.", "冇晒魚雷喇。"),
    "航路受阻": ("Route blocked.", "前面過唔到。"),
    "绕开水雷": ("Avoiding mines.", "繞開水雷。"),
    "开始缩圈": ("Safe zone shrinking.", "開始縮圈喇。"),
    "装填完毕": ("Torpedo ready.", "魚雷裝好喇。"),
    "辅助泵启动": ("Auxiliary pump on.", "輔助泵開咗。"),
    "到达航点": ("Waypoint reached.", "到咗航點。"),
    "已停船": ("Engines stopped.", "停咗船。"),
    "航线已设定": ("Course set.", "航線定好喇。"),
}
_DIRECTIONS = {
    "北": "north",
    "东北": "north-east",
    "东": "east",
    "东南": "south-east",
    "南": "south",
    "西南": "south-west",
    "西": "west",
    "西北": "north-west",
}
_SOUNDS = {
    "来雷": ("Incoming torpedo", "有魚雷射過嚟！"),
    "方发射声": ("Launch heard", "有發射聲。"),
    "方声呐": ("Sonar ping", "有聲納聲。"),
    "方爆炸": ("Explosion", "有爆炸聲。"),
    "方泵声": ("Pump noise", "有水泵聲。"),
    "方动静": ("Contact", "有動靜。"),
    "方起步声": ("Engine starting", "有引擎啟動聲。"),
    "方螺旋桨": ("Propeller noise", "有螺旋槳聲。"),
}
_CUES.update(
    {
        direction + suffix: (f"{sound}, {bearing}.", direction.replace("东", "東") + "面" + yue)
        for direction, bearing in _DIRECTIONS.items()
        for suffix, (sound, yue) in _SOUNDS.items()
    }
)

# Zero has its own wording. The client uses Chinese through ten, then ASCII
# digits. Three digits cover even the full 21 x 21 chart.
_NUMBERS = dict(
    zip(
        "一两三四五六七八九十",
        ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"],
    )
)
_COUNT = rf"[{''.join(_NUMBERS)}]|1[1-9]|[2-9][0-9]|[1-9][0-9]{{2}}"
_BATTERY = re.compile(rf"电量还剩({_COUNT})格")
_SCAN = re.compile(rf"(?:无回波|({_COUNT})条回波)(?:，({_COUNT})枚水雷)?")


def _quantity(count, singular, plural):
    number = _NUMBERS.get(count, count)
    return f"{number} {singular if count == '一' else plural}"


def _yue(count):
    return "兩" if count == "两" else count


def translate(text: str, lang: str) -> str:
    """Reject free-form text in every language, including Mandarin passthrough."""
    if not isinstance(text, str) or lang not in ("zh", "zh-HK", "en", "en-GB", "en-US", "en-IN"):
        raise ValueError("无效的播报请求")
    if text in _CUES:
        english, cantonese = _CUES[text]
    elif battery := _BATTERY.fullmatch(text):
        english = f"Battery down to {_quantity(battery[1], 'bar', 'bars')}."
        cantonese = f"得返{_yue(battery[1])}格電。"
    elif scan := _SCAN.fullmatch(text):
        echoes, mines = scan.groups()
        english = _quantity(echoes, "echo", "echoes").capitalize() if echoes else "No echoes"
        cantonese = f"{_yue(echoes)}個回波" if echoes else "冇回波"
        if mines:
            english += ", " + _quantity(mines, "mine", "mines")
            cantonese += f"，有{_yue(mines)}枚水雷"
        english += "."
        cantonese += "。"
    else:
        raise ValueError("无效的播报请求")
    if lang == "zh":
        return text
    return cantonese if lang == "zh-HK" else english
