// UI strings only. Referee events, order names and voice inputs retain their original values.
(() => {
  'use strict';
  let lang = 'zh-CN';

  const en = {
    'SUBMARINE · 潜艇': 'SUBMARINE',
    训练海域: 'Training',
    对战海域: 'Patrol',
    剩余时间: 'Time left',
    对战速度: 'Game speed',
    '本机对局回放 (R)': 'Local replays (R)',
    对局回放: 'Replays',
    复盘: 'Replay',
    '武器、情报与语音设置': 'Weapons, intel and sound settings',
    对战设置: 'Settings',
    '音效开关 (V)': 'Toggle sound (V)',
    静音: 'Mute',
    操作说明: 'How to play',
    关于: 'About',
    '关于 Submarine': 'About Submarine',
    '操作说明 (H)': 'How to play (H)',
    我方潜艇: 'Your sub',
    待命: 'Ready',
    坐标: 'Position',
    航向: 'Course',
    艇体: 'Hull',
    电量: 'Power',
    '每次上浮完成补满鱼雷，装填另计': 'Surfacing restocks your torpedoes. Reload time is separate.',
    备弹: 'Ammo',
    声呐回波: 'Sonar echoes',
    被动监听中: 'Listening…',
    航行日志: 'Ship’s log',
    '听音笔记 (N)': 'Listening notes (N)',
    '听音笔记 ↗': 'Notes ↗',
    '21 格战术海图，鼠标指向瞄准，左键执行指令，右键标记':
      '21-cell tactical chart. Point to aim, click to act, right-click to mark.',
    等待指令: 'Standing by',
    战术指令: 'Orders',
    左键执行: 'Click to act',
    快捷操作: 'Shortcuts',
    '高亮可能的位置 (X)': 'Highlight possible enemy positions (X)',
    推测区: 'Intel',
    左键: 'LMB',
    右键: 'RMB',
    空格: 'Space',
    插旗: 'Flag',
    快扫: 'Scan',
    发射: 'Fire',
    海图图例: 'Chart key',
    旗标: 'Flags',
    关闭: 'Off',
    缩圈: 'Shrinking zone',
    增强监听: 'Long-range sonar',
    补给争夺: 'Depot',
    经典: 'Classic',
    螺旋桨: 'Propeller',
    起步声: 'Restart',
    声呐: 'Sonar',
    发射声: 'Launch',
    水雷爆炸: 'Mine blast',
    辅助泵: 'Pump',
    远听: 'Long-range contact',
    移动: 'Move',
    鱼雷: 'Torpedo',
    停船: 'Stop',
    标记: 'Flag',
    上浮: 'Surface',
    自动导航: 'Autopilot',
    '每格 2.5 秒 · 耗 1 电': '2.5 s · 1 power per cell',
    '左键选目的地，Shift 追加航点。自动绕开礁石和已知水雷。':
      'Click to move. Shift-click to add waypoints. Routes avoid reefs and known mines.',
    发射鱼雷: 'Torpedo',
    '装填 45 秒 · 耗 4 电': '45 s reload · 4 power',
    '橙线为射线，浅色格为自导范围。点击海图发射，命中两次击沉。':
      'Orange shows the course and pale cells show seeker range. Click to fire. Two hits sink a sub.',
    扇形扫描: 'Sonar scan',
    '冷却 8 秒 · 耗 2 电': '8 s cooldown · 2 power',
    '绿扇覆盖 90°、最远 9 格。点击海图探测，对手可能听到。':
      'The green sector covers 90° out to 9 cells. Click to scan. The enemy may hear you.',
    紧急停船: 'Full stop',
    立即执行: 'Immediate',
    '取消整条航线。短暂停船可以避开螺旋桨噪声。':
      'Clear the entire route. Brief stops silence your propeller.',
    手动标记: 'Flags',
    仅自己可见: 'Private',
    '点击插旗，再点移除。旗标不改变航线，右键也可操作。':
      'Click to add or remove a flag, or right-click anytime. Flags leave your route unchanged.',
    上浮补给: 'Resupply',
    '停留 10 秒': '10 s stop',
    '补满电量和鱼雷，12 格内敌方可见。装填单独计时。':
      'Restore power and ammo. Enemies within 12 cells see you. Reload time is separate.',
    '12 格内敌艇可见。残局需在中央补满，外围最多补至 8 电。':
      'Visible within 12 cells. In the endgame only the central depot recharges above 8.',
    上浮敌艇: 'Surfaced foe',
    礁石: 'Reef',
    已知水雷: 'Mine',
    接触雷: 'Contact mine',
    可疑回波: 'Echo',
    复扫重合: 'Overlap',
    我方鱼雷: 'Our torpedo',
    来袭鱼雷: 'Incoming',
    未探测区: 'Unscanned',
    北: 'N',
    东北: 'NE',
    东: 'E',
    东南: 'SE',
    南: 'S',
    西南: 'SW',
    西: 'W',
    西北: 'NW',
    开始对战: 'Start',
    暂停: 'Pause',
    继续对战: 'Resume',
    战报: 'Report',
    连接中: 'Loading',
    重试: 'Retry',
    '暂停 (Esc)': 'Pause (Esc)',
    '开始或继续 (Enter)': 'Start or resume (Enter)',
    当前浏览器无法播放音效: 'Sound effects unavailable in this browser',
    '音效不可用，请检查浏览器的音频支持。': 'No sound effects. Check your browser’s audio support.',
    音效已关闭: 'Sound off',
    音效已开启: 'Sound on',
    '鱼雷 · 耗 4 电': 'Torpedo · 4 power',
    橙色格为自导范围: 'Orange = seeker range',
    途经已知雷: 'Mine in path',
    航点后受阻: 'Blocked after waypoint',
    受阻: 'Blocked',
    水雷: 'Mine',
    已探索: 'Explored',
    未探测: 'Unscanned',
    '左键移动　右键标记': 'Click to move · Right-click to flag',
    '左键扫描　Esc 取消': 'Click to scan · Esc to cancel',
    '左键发射　Esc 取消': 'Click to fire · Esc to cancel',
    '左键插旗　Esc 取消': 'Click to flag · Esc to cancel',
    '方位已固定 · A 自由瞄准': 'Bearing locked · A to free aim',
    '航路预览不可用，请重新瞄准': 'No route preview. Aim again.',
    没有对应的回波: 'No matching echo',
    刚刚: 'Just now',
    尚未扫描: 'No scan yet',
    未收到可疑回波: 'No contacts',
    暂无回波: 'No echoes yet',
    换个位置或方向再扫描: 'Move or turn and scan again',
    按空格向瞄准方向扫描: 'Press Space to scan',
    取探测时的方位并预览鱼雷射线: 'Use the recorded bearing and preview a shot',
    '重合 · 瞄准 ↗': 'Match ↗',
    '瞄准 ↗': 'Aim ↗',
    已结束: 'Ended',
    航行中: 'Moving',
    静止: 'Still',
    '备弹耗尽 · U 上浮': 'Out of ammo · U to surface',
    等待声呐或听音线索: 'Waiting for a contact',
    '来袭鱼雷！立即横移': 'Incoming torpedo! Dodge sideways.',
    '发现来雷，尽快横移！': 'Incoming torpedo! Dodge sideways.',
    鱼雷装填完毕: 'Torpedo ready',
    对局连接中断: 'Match connection lost',
    '先按空格扫描。黄色回波可能来自潜艇，也可能来自礁石。':
      'Press Space to scan. Yellow echoes can come from subs or reefs.',
    '命中敌艇两次获胜。移动、扫描或发射即可开局。': 'Two hits win. Move, scan or fire to start.',
    连接中断: 'Connection lost',
    重新开局: 'Restart',
    上浮期间不能操作: 'Controls locked while surfaced',
    '备弹耗尽，请按 U 上浮': 'Out of ammo. Press U to surface.',
    '电量不足，请按 U 上浮补给': 'Low power. Press U to resupply.',
    '这里是礁石，请点击水域': 'Reef ahead. Click open water.',
    '这里有已知水雷，请另选航点': 'Known mine here. Choose another waypoint.',
    '指令过多，请稍等': 'Command queue full. Please wait.',
    巡航目标需要选在水域: 'Choose a waypoint in open water',
    '航点不可达，请选九步内水域': 'Choose a reachable cell within nine steps',
    对战暂停: 'Paused',
    指挥手册: 'Captain’s guide',
    听音笔记: 'Listening notes',
    '重开会放弃当前对局。同图重开保留对手和出生点。':
      'Restarting ends this match. A rematch keeps the same opponent and starting positions.',
    '对手装填状态未知。': 'Enemy reload status unknown.',
    '坐标 (0,0) 对应 A1。每条记录按当时艇位判断。':
      '(0,0) is A1. Interpret each signal from your position at the time.',
    '暂无听音或扫描记录。': 'No sounds or scans recorded yet.',
    返回海图: 'Back to chart',
    同图重开: 'Rematch',
    换张海图: 'New chart',
    查看逐拍复盘: 'View the full match log',
    '已保存至 replays/': 'Saved to replays/',
    '未能写入复盘目录，请下载保留。': 'Could not save to the replay folder. Download a copy to keep it.',
    下载复盘: 'Download report',
    '点水格巡航绕礁，最多 9 步。选中回波或用方向键则直航。':
      'Click water to route around reefs. Nine steps max. Echoes and arrow keys select a straight shot.',
    '直航 9 步，遇礁停止。橙色浅格表示自导范围。':
      'Up to nine steps straight. Reefs stop the shot. Pale orange cells show seeker range.',
    'Vivi 2.0 · 东北话': 'Vivi 2.0 · Northeast Chinese',
    '小何 2.0 · 普通话': 'Xiaohe 2.0 · Mandarin',
    'Stokie 3.0 · 英音女声': 'Stokie 3.0 · UK female',
    'Tobias 3.0 · 英音男声': 'Tobias 3.0 · UK male',
    '本机普通话 · 离线': 'Local Mandarin · Offline',
    '正在合成…': 'Generating speech…',
    '豆包语音 · 试听成功': 'Doubao voice preview ready',
    '本机语音 · 试听成功': 'Local voice preview ready',
    '未配置豆包密钥 · 使用本机语音': 'No Doubao key · Using local voice',
    '云端较慢 · 本次使用本机语音': 'Cloud delay · Using local voice this time',
    '豆包暂不可用 · 使用本机语音': 'Doubao unavailable · Using local voice',
    '多条消息同时到达 · 使用本机语音': 'Several alerts at once · Using local voice',
    '没有可用的本机音色 · 保留提示音': 'No local voice · Alert tones only',
    请先解除静音: 'Unmute to preview',
    使用本机语音: 'Using local voice',
    未检测到本机普通话音色: 'No local Mandarin voice found',
    '仅发送游戏短句 · 可能计费': 'Only game phrases are sent. Charges may apply.',
    '未配置豆包密钥 · 优先使用本机语音': 'No Doubao key · Local voice preferred',
    鱼雷巡航绕礁: 'Guide torpedoes around reefs',
    '指定水格后按海图绕行。通过航点后沿末段继续，合计最多 9 步。任何鱼雷遇水雷均会引爆并终止。':
      'Choose a waypoint to route around reefs. Torpedoes continue on their last heading for up to nine steps in total. Mines destroy torpedoes on contact.',
    保留敌方历史位置: 'Show past enemy positions',
    最近位置数: 'Recent fixes',
    '只记录目视或能推断出唯一位置的线索。按 X 切换可能区域。':
      'Only sightings and unique position fixes are saved. Press X to see possible positions.',
    事件语音: 'Voice alerts',
    播报音色: 'Voice',
    播报速度: 'Speech rate',
    试听: 'Preview',
    低电量预警: 'Low-power alert',
    '低电时每秒滴答。航线足以耗尽电量时显示预计时间，补给时按实际剩余时间倒数。':
      'A tick sounds every second on low power. If the route will drain the battery, you’ll see the estimated time left. A separate countdown tracks resupply.',
    保存设置: 'Save settings',
    取消: 'Cancel',
    对战设置已保存: 'Settings saved',
    '保存失败，请检查启动窗口。': 'Could not save. Check the game server window.',
    '正在读取本机战报…': 'Loading local reports…',
    '选择已结束的对局，查看双方航迹与关键时刻。':
      'Choose a completed match to see both routes and key moments.',
    '还没有已完成的图形版对局。': 'No completed matches in the graphical game yet.',
    旧版: 'Legacy',
    回放: 'Replay',
    '旧版 ▶': 'Legacy ▶',
    '回放 ▶': 'Replay ▶',
    '战报不完整或版本不兼容，无法还原。': 'This report is incomplete or incompatible with this version.',
    '暂时无法读取战报。': 'Cannot read reports right now.',
    尚未听到信号: 'No signal heard yet',
    '粗略听音方位 · 未测距': 'Approximate bearing · Range unknown',
    没有可见的上浮艇: 'No surfaced enemy in sight',
    // Replay controls and canvas labels.
    我方: 'You',
    敌方: 'Enemy',
    水雷拦截: 'Mine strike',
    触雷: 'Hit mine',
    命中: 'Hit',
    圈外受损: 'Zone damage',
    遭鱼雷命中: 'Hit by torpedo',
    真艇: 'Sub',
    礁石回波: 'Reef echo',
    沉没: 'Sunk',
    已沉没: 'Sunk',
    双艇回放: 'Duel replay',
    关闭回放: 'Close replay',
    '全图视角，青色我方，红色敌方': 'Full chart. Your sub is cyan. The enemy is red.',
    战术讲解: 'Analysis',
    关键时刻: 'Key moments',
    点击回到事发前: 'Jump to lead-up',
    回放进度: 'Replay progress',
    空格键: 'Space',
    左方向键: 'Left arrow',
    右方向键: 'Right arrow',
    '−5 秒': '−5 s',
    '+5 秒': '+5 s',
    音效: 'Effects',
    配乐: 'Music',
    播放速度: 'Playback speed',
    '正在合成竖屏视频…': 'Rendering portrait video…',
    '正在保存…': 'Saving…',
    战报重演: 'Verified replay',
    全图视角: 'Full chart',
    从双方视角看这场对局: 'See the match from both sides',
    '↻ 重播': '↻ Replay',
    '▶ 播放': '▶ Play',
    'Ⅱ 暂停': 'Ⅱ Pause',
    // Connection errors.
    未找到对局: 'Match not found',
    海图设置无效: 'Invalid chart settings',
    无效的导出设置: 'Invalid export settings',
    '对局已过期，请重新开局': 'Match expired. Start a new match.',
    回放不可用: 'Replay unavailable',
    仅可导出已结束的对局: 'Only completed matches can be exported',
    '正在导出，请稍后再试': 'Export in progress. Try again shortly.',
    各队需要相同的战术编成: 'All teams must use matching lineups.',
    参战时须等到终局才能导出全图: 'Finish playing before exporting the full map.',
    '舰队回放不完整。': 'Incomplete fleet replay.',
    '舰队回放缺少时间记录。': 'A tick is missing from this replay.',
    '舰队回放应包含 2 至 10 艘艇。': 'A fleet replay needs 2 to 10 submarines.',
    '导出需要每艘艇的完整回放。': 'Complete tracks for all submarines are required.',
    '舰队事件时间不匹配。': 'The fleet event times are inconsistent.',
    '仅支持完整的 21×21 回放。': 'Only complete 21×21 replays are supported.',
    无效的舰队设置: 'Invalid fleet settings',
    舰队时钟已变化: 'Fleet clock changed',
    无效指令: 'Invalid command',
    语言选项无效: 'Invalid language',
    '无法读取或保存。请检查设置或战报版本。':
      'Could not read or save. Check the settings or report version.',
    缺少对局编号: 'Missing match ID',
    无效的鱼雷目标: 'Invalid torpedo target',
    指令或时钟无效: 'Invalid command or clock',
    '对局时钟已变化，请重新开局': 'Match clock changed. Start a new match.',
    未找到资源: 'Resource not found',
    仅限本机游戏页面: 'Only the local game page can make this request',
    未知请求: 'Unknown request',
    '只接受 JSON 指令': 'Commands must use JSON',
    指令长度无效: 'Invalid command length',
    指令格式无效: 'Invalid command format',
    舰队战: 'Fleet',
    胜利: 'Victory',
    失利: 'Defeat',
    平局: 'Draw',
    对手: 'Opponent',
    双艇战术回放: 'Duel replay',
    'Submarine · 双艇回放': 'Submarine · Duel replay',
    '水雷拦截 · 已清除': 'Mine cleared',
    命中敌艇: 'Enemy hit',
    已停船: 'Stopped',
    '遭鱼雷命中 · −1': 'Torpedo hit · −1',
    '圈外受损 · −1': 'Zone damage · −1',
    '小洁 3.0 · 粵語': 'Xiaojie 3.0 · Cantonese',
    '本机印度英语 · 需要 en-IN 音色': 'Indian English requires a local en-IN voice',
    '东北话 · 简体': 'Northeast Chinese · Simplified',
    '普通话 · 简体': 'Mandarin · Simplified',
    '粵語 · 繁體': 'Cantonese · Traditional',
    航行与情报: 'Navigation and intel',
    听到声呐自动标出范围: 'Highlight area on sonar ping',
    '紫色候选格保留 8 秒。X 可随时切换。':
      'Possible positions appear in purple for 8 seconds. Toggle with X.',
    战术音频: 'Tactical audio',
    战术音效: 'Sound effects',
    背景音乐: 'Background music',
    舰队主题: 'Fleet theme',
    '北大西洋 · 远航': 'North Atlantic · Voyage',
    '珠江 · 夜潮': 'Pearl River · Night tide',
    '印度洋 · 季风': 'Indian Ocean · Monsoon',
    语言与播报: 'Language and speech',
    界面语言: 'Language',
    语音跟随语言: 'Match voice to language',
    电量与补给: 'Power and resupply',
    '导出视频需要本机安装 FFmpeg（支持 H.264 和 AAC）。':
      'Video export needs FFmpeg with H.264 and AAC support.',
    '导出视频需要 Python Playwright。请安装 playwright 和 Chromium。':
      'Install Python Playwright and Chromium to export video.',
    '无效的背景音乐。': 'Invalid music selection.',
    '仅支持完整的 21×21 双艇回放。': 'Only complete 21×21 duel replays are supported.',
    '生成视频失败，请检查本机回放文件。': 'Video export failed. Check the local replay file.',
    '视频生成超时，请稍后重试。': 'Video export timed out. Try again later.',
    '无法写入视频，请检查磁盘空间和目录权限。':
      'Could not write the video. Check disk space and folder permissions.',
    'FFmpeg 编码失败，请确认本机支持 H.264 和 AAC。': 'FFmpeg failed. Check H.264 and AAC support.',
    '请安装 Playwright Chromium 或本机 Google Chrome 后导出。':
      'Install Playwright Chromium or Google Chrome to export video.',
    上浮目视: 'Surface sighting',
    被动听音: 'Passive sonar',
    主动扫描: 'Active sonar',
  };

  // Traditional characters used in the bridge. Handle HK-specific terms before individual glyphs.
  const source =
    '与东两个为乐争于云仅从优会体余侧关内册写准击则刚别动区单却历双发变号后听启呐围图' +
    '场声备复夺实对导尔尽帮并应开弃张弹强当录径态戏战执扫报拦择挡挥损换敌数断无旧时显' +
    '暂术机权条来标桨检横残毕没浅测浏满潜点状独现电监盖盘码确离种竖笔紧红约线练终经结' +
    '绕给继续绿编缩胜舰范获补袭装见观规视览触计认训记讲设识试话该语说请读调负败费资踪' +
    '转载较辅达过运还这进远连迹选里钟钥键长闭间队际静页项须预频鱼黄洁简随题风';
  const target =
    '與東兩個為樂爭於雲僅從優會體餘側關內冊寫準擊則剛別動區單卻歷雙發變號後聽啟納圍圖' +
    '場聲備復奪實對導爾盡幫並應開棄張彈強當錄徑態戲戰執掃報攔擇擋揮損換敵數斷無舊時顯' +
    '暫術機權條來標槳檢橫殘畢沒淺測瀏滿潛點狀獨現電監蓋盤碼確離種豎筆緊紅約線練終經結' +
    '繞給繼續綠編縮勝艦範獲補襲裝見觀規視覽觸計認訓記講設識試話該語說請讀調負敗費資蹤' +
    '轉載較輔達過運還這進遠連跡選裏鐘鑰鍵長閉間隊際靜頁項須預頻魚黃潔簡隨題風';
  const hk = new Map([...source].map((c, i) => [c, target[i]]));
  function traditional(text) {
    return text
      .replaceAll('鼠标', '滑鼠')
      .replaceAll('设置', '設定')
      .replaceAll('复扫', '複掃')
      .replaceAll('视频', '影片')
      .replaceAll('竖屏', '直向')
      .replaceAll('空格键', '空白鍵')
      .replace(/[一-龥]/g, (c) => hk.get(c) || c);
  }

  const cells = (n) => n + (n === '1' ? ' cell' : ' cells');
  const dynamic = [
    [/^1v1 · (.+)$/, (_, mode) => '1v1 · ' + english(mode)],
    [/^抵达 ([A-Z]\d+)，等待指令。$/, 'At $1. Standing by.'],
    [/^左键 · (.+)$/, (_, mode) => 'Click · ' + english(mode)],
    [
      /^瞄准 (\d+°)　扇扫 (\d+°)(?: · (.+))?$/,
      (_, aim, scan, end) => 'Aim ' + aim + ' · Scan ' + scan + (end ? ' · ' + english(end) : ''),
    ],
    [/^清雷 (\w+) · 航程终止 \[F\]$/, 'Clear $1 · Shot ends [F]'],
    [/^巡航至 (\w+) 发射  \[F\]$/, 'Fire via $1 [F]'],
    [/^直航 (\d+°) 发射  \[F\]$/, 'Fire $1 [F]'],
    [/^超出九步或不可达 · (\w+)$/, 'Out of reach · $1'],
    [
      /^([A-Z]\d+) (水雷|礁石|已探索|未探测) · (.+)$/,
      (_, p, cell, nav) => p + ' ' + english(cell) + ' · ' + english(nav),
    ],
    [
      /^([A-Z]\d+) 敌位 · (\d+) 秒前 · (.+)$/,
      (_, p, age, nav) => p + ' fix ' + age + 's ago · ' + english(nav),
    ],
    [/^航行至 (\w+) · 还剩 (\d+) 格$/, (_, p, n) => 'To ' + p + ' · ' + cells(n) + ' left'],
    [/^上浮补给 · (?:剩 )?(\d+) 秒$/, 'Resupply · $1s'],
    [/^(\w+)  已移除标记$/, '$1 · Flag removed'],
    [/^(\w+)  已标记 · 仅作笔记$/, '$1 · Private flag added'],
    [/^已取历史方位 (\d+°) · F 或右侧确认发射$/, 'Echo bearing $1 · F or click Fire'],
    [/^(\d+) 秒前$/, '$1s ago'],
    [/^(\d+–\d+) 格$/, '$1 cells'],
    [/^上浮 (\d+)s$/, 'Up $1s'],
    [/^([东南西北]+) (\d+°)$/, (_, dir, a) => english(dir) + ' ' + a],
    [
      /^(.+) · 约 (\d+°)　(\d+)s 前 ↗$/,
      (_, sound, a, age) => english(sound) + ' · ~' + a + ' · ' + age + 's ago ↗',
    ],
    [
      /^(.+) · (\d+) 秒前 · 可能在 (\d+) 格内$/,
      (_, signal, age, n) => english(signal) + ' · ' + age + 's ago · ' + cells(n),
    ],
    [/^声呐 (\d+°(?: ±45°)?)$/, 'Sonar $1'],
    [/^圈外 · (\d+) 秒后受损$/, 'Outside zone · Damage in $1s'],
    [/^上浮暴露 (\d+) 秒$/, 'Exposed for $1s'],
    [
      /^低电 (\d+\/\d+)(?: · 约 (\d+) 秒耗尽)? · U 上浮$/,
      (_, level, time) =>
        'Low power ' + level + (time ? ' · ~' + time + 's left' : '') + ' · U to surface',
    ],
    [/^辅助泵 (\d+) 秒后发声$/, 'Pump noise in $1s'],
    [/^敌艇上浮 (\w+) · B 瞄准$/, 'Enemy surfaced at $1 · B to aim'],
    [/^敌艇上浮，位置 (\w+)$/, 'Enemy surfaced at $1'],
    [/^记录敌位 (\w+) · (.+)$/, (_, p, source) => 'Enemy fix ' + p + ' · ' + english(source)],
    [/^(?:残局开始|进入残局) · (.+)$/, (_, mode) => 'Endgame · ' + english(mode)],
    [/^听到(.+)，约 (\d+°)$/, (_, sound, a) => english(sound) + ' heard near ' + a],
    [/^触雷 · 电量 −(\d+)$/, 'Mine · −$1 power'],
    [/^鱼雷在 (\w+) 引爆水雷，航程结束$/, 'Mine cleared at $1. Torpedo lost.'],
    [/^(鱼雷|声呐)还需 (\d+) 秒$/, (_, weapon, time) => english(weapon) + ' ready in ' + time + 's'],
    [
      /^(.+)。请确认游戏启动窗口仍在运行，再重新连接。$/,
      (_, err) => english(err) + ' · Check the game server window, then reconnect.',
    ],
    [
      /^海图 (-?\d+)　·　剩余 ([\d:]+)　·　(.+)$/,
      (_, seed, time, mode) => 'Chart ' + seed + ' · ' + time + ' left · ' + english(mode),
    ],
    [
      /^我方扫描后的 4 秒内，共有 (\d+) 次可用观察。听到发射 (\d+) 次，声呐 (\d+) 次。$/,
      'Scans with 4 seconds of follow-up listening · $1. We heard launches after $2 scans and sonar after $3.',
    ],
    [
      /^发射后 8 秒内，我方原地听到不同来向 (\d+) \/ (\d+) 次（相差至少 90°）。$/,
      'While we stayed still, the next sound within 8 seconds of launch shifted by 90° or more in $1 of $2 cases.',
    ],
    [/^推测对手还需 (\d+) 秒装填。$/, 'Estimated enemy reload time remaining · $1s.'],
    [/^(\d+%) · 剩 (\d+) 电$/, '$1 · $2 power left'],
    [/^海图 (-?\d+)$/, 'Chart $1'],
    [/^(触雷|水雷拦截|命中|受阻|圈外受损) ([A-Z]\d+)$/, (_, label, p) => english(label) + ' ' + p],
    [/^(我方|敌方) · (.+)$/, (_, side, text) => english(side) + ' · ' + english(text)],
    [
      /^海图 (-?\d+)  \/  (.+)  \/  (战报重演|全图视角)$/,
      (_, seed, outcome, mode) => 'Chart ' + seed + '  /  ' + english(outcome) + '  /  ' + english(mode),
    ],
    [/^战术讲解　(.+)$/, 'Analysis · $1'],
    [
      /^青线是我方航迹，红线是敌方航迹。地图显示全部水雷，并在扫描时标出回波来源。/,
      'Cyan shows your route and red shows the enemy’s. The chart reveals all mines and the source of each echo. ',
    ],
    [/^(\w+)　艇体 (\d+)　弹 (\d+|∞)$/, '$1 · HP $2 · Ammo $3'],
  ];
  function english(text) {
    if (Object.prototype.hasOwnProperty.call(en, text)) return en[text];
    if (!/[一-龥]/.test(text)) return text;
    for (const [pattern, replacement] of dynamic) {
      if (pattern.test(text)) return text.replace(pattern, replacement);
    }
    if (text.includes('　')) return text.split('　').map(english).join(' · ');
    return text;
  }

  function t(text) {
    if (lang === 'zh-CN' || typeof text !== 'string' || !/[一-龥]/.test(text)) return text;
    if (lang === 'zh-HK') return traditional(text);
    const body = text.trim();
    return text.replace(body, () => english(body));
  }

  // Keep the source text on the node that owns it. Replaced text and attributes
  // are fresh input. A language change can restore even the original whitespace.
  const originals = new WeakMap();
  const excluded = 'script,style,textarea,noscript,[data-localized]';
  const attrs = ['title', 'aria-label'];
  function render(node, attr) {
    const value = attr ? node.getAttribute(attr) : node.data;
    const saved = originals.get(node);
    const last = saved?.[attr];
    const original = last && last.shown === value ? last.original : value;
    if (original == null || (!last && !/[一-龥]/.test(original))) return;
    const shown =
      attr === 'aria-label' && original === '关闭' && lang.startsWith('en') ? 'Close' : t(original);
    const fields = saved || {};
    fields[attr] = { original, shown };
    if (!saved) originals.set(node, fields);
    if (shown === value) return;
    if (attr) node.setAttribute(attr, shown);
    else node.data = shown;
  }
  function walk(node) {
    if (node.nodeType === 3) return render(node, '');
    if (node.nodeType !== 1 || node.matches(excluded)) return;
    for (const attr of attrs) if (node.hasAttribute(attr)) render(node, attr);
    for (const child of node.childNodes) walk(child);
  }
  const host = typeof window === 'undefined' ? globalThis : window;
  const doc = host.document;
  const observer =
    doc &&
    host.MutationObserver &&
    new host.MutationObserver((records) => {
      for (const { type, target, addedNodes, attributeName } of records) {
        if (!target.isConnected) continue;
        const element = target.nodeType === 3 ? target.parentElement : target;
        if (element?.closest(excluded)) continue;
        if (type === 'childList') {
          for (const node of addedNodes) if (node.isConnected) walk(node);
        } else render(target, attributeName || '');
      }
    });
  function set(locale) {
    lang = ['zh-CN', 'zh-HK', 'en', 'en-GB', 'en-US', 'en-IN'].includes(locale) ? locale : 'zh-CN';
    if (!doc?.documentElement) return;
    observer?.disconnect();
    doc.documentElement.lang = lang;
    walk(doc.documentElement);
    if (lang !== 'zh-CN')
      observer?.observe(doc.documentElement, {
        childList: true,
        subtree: true,
        characterData: true,
        attributeFilter: attrs,
      });
  }

  host.SubLang = {
    t,
    set,
    get lang() {
      return lang;
    },
  };
  if (doc?.documentElement) set(doc.documentElement.lang);
})();
