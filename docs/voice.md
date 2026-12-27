# 对战语音

打开图形版，点右上角调节图标，选择「播报音色」，点「试听」后再保存。试听使用固定短句，取消会恢复原设置。语速默认 1.55 倍，范围 1.00–2.20 倍。V 同时静音语音与游戏音效。只想关掉播报时，关闭「事件语音」即可。

| 音色 | 播报内容 | 连接 |
|---|---|---|
| Vivi 2.0 · 东北话 | 默认中文，指定东北话 | 豆包语音合成 2.0 |
| 小何 2.0 · 普通话 | 中文普通话 | 豆包语音合成 2.0 |
| 小洁 3.0 · 粤语 | 香港粤语，女声 | 豆包语音合成 3.0 |
| Stokie 3.0 · 英音女声 | 英国英语，女声 | 豆包语音合成 3.0 |
| Tobias 3.0 · 英音男声 | 英国英语，男声 | 豆包语音合成 3.0 |
| Jamie 3.0 · 美式英语 | 美国英语，男声 | 豆包语音合成 3.0 |
| Sarah 3.0 · 通用英语 | 英语，云端女声带美式口音 | 豆包语音合成 3.0 |
| 本机印度英语 | 系统自带的印度英语音色 | 无云端请求 |
| 本机普通话 · 离线 | 系统自带普通话 | 无云端请求 |

新用户默认使用简体界面和东北话。选择界面语言时，播报默认跟随，粤语对应香港繁体。也可直接选择另一种播报音色，这会取消「语音跟随语言」。例如选英式英语界面后再选小何，便可在英文界面听普通话。已有的独立音色选择会保留。“东北来雷”用粤语播报为“東北面有魚雷射過嚟！”，英语为 “Incoming torpedo, north-east.”。声呐回波与水雷的数量分开播报。语音仅读取本艇在场上能看到和听到的信息。来雷、受损等紧急消息会打断低优先级消息，暂停、静音和重开都会停止正在播放或等待中的语音。

印度英语需要设备上安装 `en-IN` 音色，例如 macOS 的 Rishi、Tara 或 Aman。豆包的[语种列表](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-language-support?lang=zh)没有列出印度英语，因此即使已配置云端，选择印度英语也只在本机合成。通用英语允许使用本机其他地区的英语音色。

## 服务和费用

- 启动时，Python 进程从环境变量 `DOUBAO_SPEECH_API_KEY` 读取凭据。缺失或空白时跳过云端调用。需要排查时可在启动游戏的同一终端运行下方检查，只显示变量是否已设置。修改环境变量后重新启动游戏。
- 游戏只向豆包发送[口令表](../submarine/cue_words.py)允许的短句、音色、语速等合成参数。游戏不会上传自由输入的文字、战报、地图、对手真实位置、账号名或麦克风录音。后端不会把密钥写入网页、游戏设置、日志或存档。
- 试听和实战均可能消耗语音额度。用量、音色权限、免费额度与计费以[本账号控制台](https://console.volcengine.com/speech/new/overview?projectName=default)为准。程序不会自行购买资源或变更计费方式。
- 最近 128 条成功合成的口令缓存在本次运行的内存中，按音色、语句、合成速度区分。针对同一句的并发请求共享结果。云端最高合成 2 倍速，更高速度由浏览器稍加快播放。旧设置会保留原语速、语音开关、低电预警等选项。
- 云端等待不占用对局时钟。实战最多等 1.45 秒，试听最多等 6 秒。慢响应可供下一次同句使用。失败后该音色短暂停用 30 秒，可以主动试听重试。网络异常或未配置时优先尝试本机语音。macOS 可用婷婷（普通话）、Sinji（粤语）、Daniel（英式英语）和 Samantha（美式英语）作为备用音色。如果设备无可用语音，保留音效与文字。

```sh
python3 -c 'import os; print("已配置" if os.getenv("DOUBAO_SPEECH_API_KEY","").strip() else "未配置")'
```

## 协议与诊断

[合成客户端](../submarine/doubao.py)对两种接口分别验证完整性。二者均将 24 kHz 单声道 PCM16 音频按顺序解码，再封装为 WAV。音频不完整会丢弃。合成片段整体过响时会统一降低增益，避免换音色后音量突然增大。每次请求生成新的 UUID。

- Vivi 与小何使用[单向流式 HTTP](https://docs.volcengine.com/docs/doubao-voice/unidirectional-streaming-text-to-speech-http?lang=zh)，路径 `/api/v3/tts/unidirectional`，资源 `seed-tts-2.0`。Vivi 的 `additions` 中指定 `explicit_dialect=dongbei`。跳过没有音频的句界帧，只在收到 `code=20000000` 后完成。
- 小洁、Stokie、Tobias、Jamie 和 Sarah 使用[3.0 单向流式 HTTP](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-http-streaming?lang=zh)。按[3.0 音色表](https://docs.volcengine.com/docs/doubao-voice/voice-list-3-0-1?lang=zh)指定路径中的音色 ID，模型为 `doubao-seed-tts-3.0`。云端 `language_code` 依次使用粤语 `yue`、英式英语 `en-GB` 和美国英语 `en`。该接口用模型和音色路由，省略旧版资源头。音频来自 `audio` 事件，以 `final` 和 `is_final=true` 结束。
- [在线自检](../tools/speech_check.py)只在手动运行时调用识别服务。它合成固定句“准备就绪，向东扫描”，把内存中的 WAV 以 Base64 传给[录音识别极速版](https://docs.volcengine.com/docs/doubao-voice/large-model-recording-file-lite-recognition-api?lang=zh)的 `audio.data`。无须外链和麦克风。识别结果忽略空白和标点后须逐字相符。失败时可用状态码和日志 ID 定位问题。合成、识别是两项独立权限。

```sh
# 在线检查会消耗服务额度
python3 -m tools.speech_check
# 以下测试使用模拟响应或本机语音，不调用云端服务
python3 -m unittest tests.test_doubao tests.test_cue_words tests.test_speech_check tests.test_announcer tests.test_voice_local
node --test tests/voice_test.mjs
python3 tools/gui_checks.py
```
