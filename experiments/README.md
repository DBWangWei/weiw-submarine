# 复用一场实验

想先看可改动的地方，可以并排打开[潜伏反击](../strategies/ambush.json)、[主动搜索](../strategies/probe.json)和[双艇实验](duel.json)。在项目根目录用 Python 3.9 或更新版本运行。策略、裁判和批量试验都在本机运行，不需要模型、网络、密钥或额外的 Python 包。

```sh
python3 -m submarine.lab experiments/duel.json
python3 -m submarine --seed 40 --policy strategies/ambush.json
python3 -m submarine --seed 40 --demo --policy strategies/ambush.json
```

第一条把两份规则放到同样的 12 张图上，分别用 45 秒和 30 秒装填。每种设置每张图打两局，第二局交换出生点，共 48 局。终端会显示汇总和新建目录。第二条可以亲自挑战潜伏艇，第三条让内置的 `tracker` 代打并显示简短复盘。终端单局用游戏默认参数和命令行选项，批量实验才会读取场景文件。

## 手动做一个对照

1. 复制策略 JSON，给新策略起不同的名字。每 0.25 秒按文件顺序找第一条条件满足且能执行的规则。手写策略只读本艇可见信息。支持的条件和方向见[策略说明](../docs/strategy-format.md)。
2. 比如对手常常听声还击。原版主动搜索观察到至少一次扫后发射声才会尝试横移。把「扫完防反击」里的 `扫后发射声至少` 改成 0，就会从第一次扫描起尝试躲避。其余决策保持原样。[预防横移](../strategies/preempt.json)已写好这一个改动。
3. [读牌实验](prediction.json)把两版放到相同的对手和海图上。用 `python3 -m submarine.lab experiments/prediction.json` 运行。分别看它们打「潜伏反击」和「reader」的结果。复盘里查「手写策略选择」，核对横移是否真的发生。也要看是否增加了触雷或上浮次数。
4. 先记录你希望验证的判断，再改一条规则。在没参与调参的新种子上复测。交换位置的两局共用一张海图，估算误差时应按地图配对。即使独赢数上升，也要查是否更常拖到超时、前 30 秒是否仍有线索。真人体验另按[试玩提纲](../docs/playtest.md)记录。

## 写实验配置

复制 [duel.json](duel.json) 就能开始。字段不可省略，JSON 不支持注释。无效配置、拼写错误、同名对手或未知动作会报错。策略文件相对**实验 JSON 所在目录**定位。

| 字段 | 含义 |
|---|---|
| 版本 | 当前只接受整数 1。 |
| 首个种子、地图数 | 从首个整数种子开始连续取指定张数，至少 1 张。 |
| 边长 | 正方形海图边长 15–100。实验室每局只有两艇。 |
| 策略 | 至少两项。可以都用手写 JSON，也可混用 `tracker`、`hunter`、`silent`、`camp`、`reader`、`blind`、`drift`。不同名字的策略两两换位。 |
| 场景 | 每个名字对应一组规则。空对象 `{}` 用当前默认值。各场景分别从默认值开始，互不继承。 |

N 个策略在每个场景每张图打 N × (N − 1) 局。[四人循环赛](tournament.json)分为默认、关掉静默惩罚、加入起步声三个场景，共 720 局。分别执行下列命令可另存一轮实验。显式指定的结果目录必须尚不存在。

```sh
python3 -m submarine.lab experiments/tournament.json
python3 -m submarine.lab experiments/duel.json --out runs/first-duel
python3 -m submarine.lab experiments/ordnance.json
```

## 场景参数

以下是当前默认值。所有以 `_ticks` 结尾的时间必须是正整数，**4 拍等于 1 秒**。手写策略中带「秒」的字段直接用秒。设定得比总时长更晚的残局不会启动。

| JSON 字段 | 默认值 | 作用 |
|---|---|---|
| `mode` | `"ring"` | 缩圈。可换 `"listen"` 增强监听、`"depot"` 补给争夺、`"none"` 无残局干预 |
| `move_ticks`、`torpedo_ticks` | 10、8 | 潜艇走一格、鱼雷前进一步 |
| `sonar_ticks`、`reload_ticks` | 32、180 | 主动探测冷却、发射后装填 |
| `refill_ticks`、`capacity` | 40、32 | 上浮时长、电池容量。容量是至少 8 的整数 |
| `endgame_ticks`、`limit_ticks` | 480、1200 | 残局开始、对局时限 |
| `ammo_capacity` | 0 | 每艇备弹上限，0 表示无限。图形版为 4。上浮完成时补满，装填独立计时 |
| `detonate_mines` | false | 鱼雷进入水雷格时双双消失，早于自导判定。图形版开启 |
| `bot_guidance` | false | 电脑策略可用观测到的回波或上浮艇来选巡航航点。图形版开启 |
| `density` | 0.06 | 初始水雷密度，取 0–0.15。设为 0 关掉水雷 |
| `mine_detection`、`mine_loss` | 0.9、8 | 每次有效扫描的识别概率 0–1，触雷损失电量为正整数 |
| `clutter` | 0.18 | 礁格生成固定杂波源的概率 0–1 |
| `idle_cost`、`restart_noise` | true、false | 长期静默辅助泵、久停起步声，使用 JSON 布尔值 |
| `idle_after_ticks`、`idle_repeat_ticks` | 80、40 | 首次启动辅助泵前等待、以后两次启动的间隔 |

声呐角度、鱼雷自导距离和艇体耐久等仍由[裁判源码](../submarine/game.py)规定。改动这些常量时保留原始实验，复测用新的结果目录。改动海图生成逻辑后，即使种子相同也不能假定地形相同。

[武器对照实验](ordnance.json)让手写的[备弹管理](../strategies/stock.json)与 tracker 在 8 张地图上交换先后位置，逐项加入排雷、四枚备弹、巡航，再把巡航组的备弹减为两枚做压力测试，共 80 局。可用 `python3 -m submarine.lab --verify experiments/ordnance-v3` 核对这次存档的逐局结果与事件。原始基线与历史配方保留各自的默认规则。

复跑[这一版的武器实验](ordnance-v3/summary.md)时，可额外统计哪几局曾出现空仓。下列命令在项目根目录执行，按场景读取逐局战报。统计口径是一局内任一方至少一次发射至零枚。

```sh
python3 - <<'PY'
import csv
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

run = Path("experiments/ordnance-v3")
total, empty = Counter(), Counter()
with ZipFile(run/"replays.zip") as archive, (run/"matches.csv").open(encoding="utf8") as f:
    for row in csv.DictReader(f):
        case = row["case"]
        total[case] += 1
        empty[case] += "余 0 枚" in archive.read(row["replay"]).decode()
for case in ("再开巡航", "巡航限两枚"):
    print(case, empty[case], "/", total[case])
PY
```

巡航组每艇四枚时，出现空仓的对局为 0/16。减至两枚时为 16/16。这是海图 40–47 和这两份策略下的压力测试。真人更可能选择其他射击和上浮时机，四枚上限是否有足够的决策价值仍需试玩。

## 如何读和复跑存档

每次运行默认新建 `runs/日期-时间-微秒/`。存档以写出 `manifest.json` 为完成标志。没有完成标志的目录可能只执行了一部分。整个目录一起保留，避免只复制汇总表。

- `summary.md` 按场景和对手汇总胜负、平局与局长中位数。每组首张图的两份 Markdown 复盘可直接打开。
- `matches.csv` 每局一行。用 `case`、`seed`、`left`、`right` 定位。后缀 0 和 1 分别代表一号艇和二号艇。记录各自的探测、发射、命中、触雷、辅助泵和上浮次数。空白 `won` 是平局，`ending` 区分超时和同沉。`early` 是前 30 秒有真线索的席位数，范围 0–2。时间列单位为秒，`first_late_hit` 从残局开始计时。
- `replay` 对应 `replays.zip` 里同名的 Markdown。复盘列出当时观测、手写规则的选择与真实位置。选择一条规则后仍可能因同拍触雷等原因执行失败，应核对随后的行动。裁判只在赛后显示真相。
- `experiment.json` 展开了全部场景默认值，策略路径已换成存档自带的 `policy-*.json`。改变工作目录里的原始策略不影响存档。`source.zip` 保存当时的游戏、批量工具、测试和示例文件。复现参赛打法以存档根目录的策略副本为准。
- `manifest.json` 包含 Python 版本、时钟频率、对局数和各文件 SHA-256。`trace_sha256` 是逐局裁判事件的摘要，可以发现胜负不变但中间行动改变的情况。

用当前代码检查已保存的[48 局示例](example-v1/summary.md)。命令先核对文件，再在临时目录用保存的设置和策略复跑，逐字节比较 CSV。只想重新出一份结果时运行第二条。

```sh
python3 -m submarine.lab --verify experiments/example-v1
python3 -m submarine.lab experiments/example-v1/experiment.json
```

如果现有代码已改动，需要复现旧结果，可从自己保留的可信快照运行。建议使用清单中的 Python 版本。以下命令不改动工作目录源码。

```sh
saved="$PWD/experiments/example-v1"
scratch="$(mktemp -d)"
unzip -q "$saved/source.zip" -d "$scratch"
(cd "$scratch" && python3 -m unittest discover && python3 -m submarine.lab --verify "$saved")
```

## 其他保留的试验

- [读对手实验](../docs/prediction.md)演示如何按地图配对，再对照两份复盘找到第一次决策分歧。可运行 `python3 tools/compare.py experiments/prediction-v1 主动搜索 预防横移` 复核。[四人循环赛结果](tournament-v1/summary.md)则对比了三种静默规则。
- [第一版基线](baseline-v1/README.md)有 16,652 局、冻结的裁判和一键校验脚本。[更早的调参记录](archive/README.md)部分缺少配套源码，只用于追溯。
- [终端测试](../tools/terminal_checks.md)在临时目录实际按键、读屏和验证复盘。规则单元测试用 `python3 -m unittest discover`。地图相遇概率可用 `python3 -m doctest tools/encounters.py` 和 `python3 tools/encounters.py` 复查。
- [原有批量程序](../submarine/trials.py)保留了百艇、残局、伏击压力测试。它向标准输出写 CSV。做新的双艇实验优先用实验室，便于把测试和版本一起保存。

## 封存一版项目

在根目录运行 `python3 tools/archive_project.py Submarine-v2.zip` 可生成新的完整项目包并打印 SHA-256。文件已存在时会停止。压缩包包括源码、单元测试、工具、策略、调研和整个 `experiments/`。以后若要把某次实验列为正式参照，先把它的完整结果目录复制到 `experiments/` 下并起新名字。工具会跳过临时缓存、玩家的 `replays/` 和自行运行的 `runs/`。这些记录仍保留在本机，需要时单独备份。

## 舰队战

[多艇实验](fleet-v5.1/README.md)覆盖四种模式、对局编号、相同阵容与互换阵容、感应雷和落旗接力。见[113 局汇总](fleet-v5.1/summary.md)。另有[64 局探雷与补给对照](supply-v5.1/README.md)。旧版的 [v5 对局](fleet-v5/summary.md)和 [v4 的 53 局结果](fleet-v4/summary.md)单独保留。
