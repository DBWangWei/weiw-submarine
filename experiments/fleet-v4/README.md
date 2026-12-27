# 多艇对战复现实验

> 这是 v4 的归档，命令适用于原 Submarine-v4.zip 中的引擎。保留了[当时的脚本](fleet_trials.py)和原始结果。当前版本见 [v5 复现实验](../fleet-v5/README.md)。

这组实验检查自动驾驶是否能交战、装载水雷、布雷、夺取敌旗并送回基地。每局都由 [竞技场裁判](../../submarine/arena.py) 推演到结束。各艇的 [决策程序](../../submarine/arena_ai.py) 只能读取己方视野和公共海图。脚本在裁判完成每一步后读取全局事件来计数。

## 运行

在项目根目录运行下列命令。第一条会重新模拟全部 53 局，逐字节核对 [matches.csv](matches.csv) 与 [summary.md](summary.md)，保留原文件。第二条将结果输出到单独的目录。第三条更新本目录内的两份结果文件。命令只用 Python 标准库，运行期间无需网络、图形界面或语音服务。

```sh
python3 -m tools.fleet_trials --check
python3 -m tools.fleet_trials --out /tmp/submarine-fleet-check
python3 -m tools.fleet_trials
```

如需复查某一局，用该行的 `seed`、`mode`、`styles`、`teams` 创建 `Arena`，并设 `human=False`。例如可这样查看海图 40 上两艇夺旗的关键事件。

```python
from submarine.arena import Arena

game = Arena(40, "ctf", ["aggressive", "scout"], 2, False)
while not game.done:
    state = game.step()
    for event in state["events"]:
        if event["tick"] == game.tick and event["kind"] in ("steal", "return", "score"):
            print(game.tick, event["actor"], event["text"], state["scores"])
```

## 场次与席位

| 模式 | 艇数 | 海图种子 | 局数 |
|---|---:|---|---:|
| 两艇夺旗 `ctf` | 2 | 40 及 0 至 23 | 25 |
| 多艇夺旗 `ctf` | 4、6、8、10 | 各 40、12、3、4 | 16 |
| 单挑 `duel` | 2 | 40、12、3、4 | 4 |
| 自由混战 `ffa` | 10 | 40、12、3、4 | 4 |
| 团队战 `tdm` | 6 | 40、12、3、4 | 4 |

席位从 0 开始，按 `aggressive scout defender escort intercept runner minelayer` 循环分配。自由混战和单挑每艇自成一队，夺旗和团队战按偶数席、奇数席分为两队。全部海图为 21 × 21 格，每秒 4 步，限时 1200 步。夺旗目标为 3 分。

两艇夺旗使用更多海图，专门检查双方都持有敌旗时能否打破僵局。各组策略顺序固定，没有互换席位，结果仅供复现和回归检查，无法据此判断哪个策略更强。

## 如何读记录

- `styles` 按席位排列，`scores` 按队号排列，都用空格分隔。`winner` 是获胜队号，留空表示平局。实际时长为 `ticks / tick_hz` 秒。
- `ping`、`fire`、`hit`、`sink`、`surface` 分别记录扫描、发射、命中、沉没和上浮的次数。`load` 和 `lay` 记录装载与布雷次数。
- `grab` 记录开始夺旗，`steal` 记录成功拿到敌旗，`score` 记录将敌旗带回己方基地并得分。后两项可能相差很大，因为途中沉没会使敌旗归位。
- `stop` 记录航路受阻后停船的次数，`invalid` 记录裁判拒绝执行的指令数。
