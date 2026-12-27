# Submarine 早期试验档案

这里保存了 3 份逐局 CSV、7 个调参与统计脚本及 7 个终端与校验脚本。脚本只在文件名后加了 `.txt`，内容未改。各阶段的引擎、AI 源码快照和命令行输出未完整留存。脚本能说明当时计划比较什么，实际局数只按 CSV 统计。现版结论见[试玩报告](../../docs/playtest.md)。

## 逐局记录

下表行数不计表头，种子范围含两端。已按地图边长、人数、规则、模式和左右席位组合逐组核对，每组的种子均无缺漏或重复。

| 文件 | 数据行 | 种子 | 覆盖范围 |
| --- | ---: | --- | --- |
| [submarine_tracker.csv](submarine_tracker.csv) | 2,400 | 2000–2199 | 21×21 双艇，每个种子 12 局，共 16 列。 |
| [submarine-historical-trials.csv](submarine-historical-trials.csv) | 2,412 | 双艇 3000–3199，百艇 3000–3005 | 同样的双艇安排，另有 100×100 百艇缩圈、无干预各 6 局。新增剩余艇数和圈外受损次数，共 18 列。 |
| [submarine-matrix.csv](submarine-matrix.csv) | 1,800 | 4000–4099 | 21×21 双艇缩圈，每个种子 18 局，共 23 列。**全部 1,800 条均与[扩展矩阵](../../docs/matrix.csv)对应行逐字段相同，合并时请勿重复计算。** |

前两表的每组 12 局中，`tracker` 自对战分别测试缩圈、增强监听、补给争夺和无干预。另 8 局采用缩圈，`tracker` 分别与 `hunter`、`silent`、`camp`、`blind` 互换席位。两表没有记录完整规则参数，无法凭种子确认对应哪套调参设置。百艇的 `left`、`right` 只列出前两个席位，`winner` 是获胜艇编号。

旧矩阵用 `tracker` 对 `camp` 交换席位，比较无水雷和静止代价（`classic`）、仅水雷（`mines`）、仅静止代价（`idle`）及两者都开（`both`）。水雷开启时密度参数为 0.06。`both` 还包括 `hunter` 与 `silent`，四种策略两两换位共 1,200 局，其余三组各 200 局。比较规则效果时应只取各组共有的 `tracker` 对 `camp`。

## 调参和压力测试脚本

- [第一轮](submarine_tuning.py.txt)和[第二轮](submarine_tuning2.py.txt)各列 8 组参数，均用种子 0–79 测试 `hunter` 缩圈自对战。元组依次表示艇走一格的时钟步数、鱼雷走一步的时钟步数、装填秒数。每秒 4 步，所以 `(10, 8, 45)` 表示艇每格 2.5 秒、鱼雷每步 2 秒、装填 45 秒。两轮合计范围为艇每格 2–3 秒、鱼雷每步 1.5–2.5 秒、装填 30–45 秒，具体组合见脚本。输出中的 `3-5` 只统计 180 秒及以上、未满 300 秒的局，`zone` 统计发生过圈外受损的局数。
- [出生距离与电量试验](sub_tune3.py.txt)用种子 0–119 测试 `tracker` 缩圈自对战。无遮挡的直线距离和电量共 7 组。32 电测试 7–9、8–10、8–11 格，44 电测试 8–11 格，48 电测试 8–10、7–9、8–12 格。前 30 秒获得线索的比例按 240 个席位算，局长比例按 120 局算。
- [挪格伏击压力测试](submarine_stress.py.txt)用种子 6000–6099。伏击艇空闲满 14 秒后择机走一格再停，按当时的 `STYLES[:-1]` 逐个对手换边。脚本只打印汇总，无法仅凭它确认当时的对手名单或实际完成局数。

这 4 个脚本会在进程内改写全局参数、替换出生函数或替换 AI 类，且依赖当时的默认规则。建议只作查阅。现版增加了新策略，使用相同种子也可能得到不同的对阵和结果。

## 汇总工具与现版入口

- [submarine_stats.py.txt](submarine_stats.py.txt)依赖 `hunter` 双艇自对战，以上三份档案都缺少该组。另一个版本 [submarine_stats_t.py.txt](submarine_stats_t.py.txt) 已验证可读取前两表，使用时显式传入 CSV 路径，旧默认路径已失效。
- [sub_mstats.py.txt](sub_mstats.py.txt) 包含后来增加的 `reader` 对阵。已验证可汇总扩展矩阵，读取旧矩阵时会因缺少该组而中断。

从项目根目录运行现版实验，逐局 CSV 输出到标准输出。下面是新试验示例，用于对比同类问题，无法还原历史版本。

```sh
python3 -m submarine.trials --start 3000 --seeds 200 --fleets 6 --variant classic
python3 -m submarine.trials --matrix --start 4000 --seeds 100
python3 -m submarine.trials --stress --start 6000 --seeds 100 --variant both
```

## 终端与校验脚本的原件

[早期终端按键](checks/submarine_pty.py.txt)、[整局和重开](checks/submarine_round.py.txt)、[异位复扫](checks/submarine_first.py.txt)、[记录猜想](checks/submarine_new_pty.py.txt)和[加速结算](checks/check_round_final.py.txt)是五次实际调试时用过的脚本。部分写入玩家复盘目录，依赖固定路径、旧的中文提示或旧计时实现。请用[已整理的五项终端测试](../../tools/terminal_checks.md)检查当前版本，避免污染真人记录。

[旧统计断言](checks/verify_submarine_stats.py.txt)留有胜局数、早期线索和局长的原始断言。[基线清单生成脚本](checks/sub_baseline.py.txt)写入固定位置，重跑会覆盖旧清单，仅供查阅。当前验证入口是[基线检查](../baseline-v1/README.md)。此处额外收录的七份脚本均在原名后追加了 `.txt`，没有改写内容。
