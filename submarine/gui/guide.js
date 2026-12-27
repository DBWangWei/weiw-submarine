// Self-contained help for the live bridge. All copy is local and trusted.
(() => {
  'use strict';

  const style = `
    #dialog:has(.subGuide) { width: min(810px, 95vw); padding: 18px 22px; }
    #dialog:has(.subGuide) .modalHeader { margin-bottom: 8px; }
    #dialog:has(.subGuide) #actions { margin-top: 12px; }
    .subGuide { --amber: #ffd071; --lilac: #e0beff; font-size: 14px; }
    .subGuide nav { display: flex; flex-wrap: wrap; border-block: 1px solid #426077; }
    .subGuide nav button {
      flex: 1 0 auto; padding: 8px 9px; font-size: 13px; color: #c5dfef;
      font-weight: 600; text-align: center; line-height: 1.45;
    }
    .subGuide nav button:is(:hover, :focus-visible) { background: #25465d; color: var(--aqua); }
    .subGuide .sg-scroll {
      position: relative; overflow-y: auto; overscroll-behavior: contain;
      max-height: min(640px, calc(90dvh - 188px)); scrollbar-color: #476985 transparent;
    }
    .subGuide section { padding: 18px 12px 18px 0; border-bottom: 1px solid #304f68; }
    .subGuide section:focus { outline: none; }
    .subGuide section:focus-visible h3 { text-decoration: underline; text-underline-offset: 4px; }
    .subGuide h3 {
      margin: 0 0 12px; font-size: clamp(16px, 2vw, 19px); line-height: 1.45;
      color: #f4faff; letter-spacing: .01em; text-wrap: pretty;
    }
    .subGuide h3 span {
      font: 600 13px var(--mono); color: var(--aqua); padding-right: 12px;
      border-right: 1px solid #42848a; margin-right: 12px; vertical-align: 2px;
    }
    .subGuide kbd {
      display: inline-block; padding: 0 5px; margin-inline: 2px; border: 1px solid #58738d;
      border-radius: 4px; background: #152c42; color: #e4f3ff; font: 600 12px/1.5 var(--mono);
      vertical-align: 1px; white-space: nowrap;
    }
    .subGuide dl {
      display: grid; grid-template-columns: minmax(110px, 19%) 1fr;
      align-items: baseline; gap: 10px 18px; margin: 10px 0 0;
    }
    .subGuide dt { color: #e9f6ff; font-weight: 600; }
    .subGuide dd { margin: 0; color: #c3d7e6; }
    .subGuide .sg-mark {
      display: inline-grid; place-items: center; width: 32px; height: 26px;
      border-radius: 6px; margin-right: 8px; color: var(--amber); background: #453821;
      border: 1px solid currentColor; font: 700 14px var(--mono);
    }
    .subGuide .sg-mark.past { color: var(--lilac); background: #342749; }
    .subGuide .sg-mark.cross { color: #f7f5be; background: #353b38; }
    .subGuide .sg-note {
      margin: 12px 0 0; padding: 9px 14px; border-left: 3px solid var(--amber);
      background: #ffc76b0d; color: #f9dfaf;
    }
    .subGuide .sg-demo {
      display: grid; grid-template-columns: 1fr minmax(205px, 34%);
      align-items: center; gap: 16px; margin: 0; padding-top: 12px;
    }
    .subGuide .sg-demo img { width: 100%; height: auto; border: 1px solid #41647c; border-radius: 5px; }
    .subGuide figcaption { color: #cfe4f4; }
    .subGuide .sg-demo b { display: block; font: 600 18px/1.7 var(--mono); color: var(--lilac); }
    @media (max-width: 650px) {
      #dialog:has(.subGuide) { padding: 12px; }
      .subGuide nav button { flex-basis: 25%; font-size: 12px; padding: 6px 3px; }
      .subGuide dl { grid-template-columns: 1fr; gap: 2px; }
      .subGuide dt:not(:first-child) { margin-top: 10px; }
      .subGuide .sg-demo { grid-template-columns: 1fr; gap: 8px; }
      .subGuide .sg-demo b { display: inline; padding-right: 10px; }
      .subGuide section { padding-right: 3px; }
    }
    @media (max-height: 440px) {
      .subGuide .sg-scroll { max-height: 56dvh; }
    }`;

  function html(lang = 'zh-CN') {
    const t = (cn, hk, en) => (lang.startsWith('en') ? en : lang === 'zh-HK' ? hk : cn);
    const key = (name) => `<kbd>${name}</kbd>`;
    const space = key(t('空格', '空白鍵', 'Space'));
    const mark = (n, cls = '') => `<span class="sg-mark ${cls}">${n}</span>`;
    const list = (...entries) =>
      '<dl>' +
      entries.map(([term, definition]) => `<dt>${term}</dt><dd>${definition}</dd>`).join('') +
      '</dl>';
    const mineIcon = (id) => {
      if (!window.SeaMap || !window.document?.createElement) return '';
      const icon = document.createElement('canvas');
      SeaMap.legend(icon, id);
      return (
        '<img width="28" height="28" style="vertical-align:middle" alt="" src="' +
        icon.toDataURL() +
        '"> '
      );
    };
    const note = (text) => `<aside class="sg-note">${text}</aside>`;
    const sections = [
      [
        t('回波', '回波', 'Echoes'),
        t(
          '扫描后，海图上的数字代表什么？',
          '掃描之後，海圖上啲數字點睇？',
          'What do the numbers on the chart mean?',
        ),
        t(
          `<strong>单挑目标</strong>　5 分钟内命中敌艇两次。超时或同一拍沉没算平局。指向海图，按 ${space} 发出第一轮声呐，计时随即开始。`,
          `<strong>單挑目標</strong>　5 分鐘內擊中敵艇兩次。夠鐘或者兩艘艇同一拍沉沒就打和。指向海圖，撳 ${space} 發出第一輪聲納，即刻開始計時。`,
          `<strong>In a duel</strong>, land two hits in five minutes. A timeout or both subs sinking on the same tick means a draw. Point at the chart and press ${space} to scan and start the clock.`,
        ) +
          list(
            [
              mark('1') + t('黄色', '黃色', 'Amber'),
              t(
                '对应左侧最新一轮的第 1 条回波。编号顺序随机，数字放在候选格中间。每条都可能来自潜艇或礁石，编号不表示距离、威胁或敌艇数量。',
                '對應左邊最新一輪嘅第 1 條回波。編號次序隨機，數字放喺候選格中間。每條都可能嚟自潛艇或者礁石，編號唔代表距離、威脅或者敵艇數目。',
                'Echo 1 matches the first row of your latest scan. The order is random. Each number sits among possible source cells. A reef can return an echo too, so the numbers tell you neither distance nor enemy count.',
              ),
            ],
            [
              mark('+', 'cross') + t('重合', '重疊', 'Overlap'),
              t(
                '从不同位置扫描，有多个读数都能由这一格解释。固定礁石也会重合。最近 3 次扫描会叠加，标记在 24 秒内淡出。',
                '喺唔同位置掃描，有幾次讀數都對得上呢一格。固定礁石一樣會重疊。海圖會疊加最近 3 次掃描，標記喺 24 秒內淡出。',
                'Scans from different positions point to the same cell. A fixed reef can do this too. The last three scans overlap on the chart and fade over 24 seconds.',
              ),
            ],
            [
              mark('#1', 'past') + t('紫色', '紫色', 'Purple'),
              t(
                '最近一次确认的敌位。#2 更早。目视上浮艇或线索只剩唯一水格时才记录。敌艇可能已移动，悬停可看过去多久。',
                '最近一次確認嘅敵艇位置，#2 再早啲。見到敵艇上浮，或者線索只剩低一格水域先會記錄。敵艇可能已經移動，滑鼠移上去可以睇過咗幾耐。',
                'The last confirmed enemy position. #2 is older. A surface sighting or a single possible cell gives a fix. Hover for its age. The enemy may already have moved.',
              ),
            ],
            [
              '090° · 6–8',
              t(
                `从扫描时的艇位朝东约 6 到 8 格。点击回波或按 ${key('1–9')} 取当时的方位，不会自动追踪。横移一格，等 8 秒冷却结束再扫，比较两次读数。`,
                `由掃描嗰刻嘅艇位向東約 6 至 8 格。撳回波或者 ${key('1–9')} 取當時方位，唔會自動追蹤。橫移一格，等 8 秒冷卻完再掃，比較兩次讀數。`,
                `About 6–8 cells east of where you scanned. Click the echo or press ${key('1–9')} to use its old bearing. The aim stays fixed. Move sideways one cell and scan again after the 8-second cooldown.`,
              ),
            ],
          ),
      ],
      [
        t('听音', '聽音', 'Listening'),
        t(
          '听到约 045° 的声呐，敌艇在哪？',
          '聽到約 045° 嘅聲納，敵艇喺邊？',
          'I heard a ping at 045°. Where is the enemy?',
        ),
        t(
          '这是被动听音。以你听到声响时的艇位为准，正北为 000°，顺时针到正东为 090°。045° 表示声源大致在东北，误差可达 45°，所以正北到正东都有可能。它没有给出距离，也没有告诉你敌艇朝哪边扫。',
          '呢個係被動聽音。以你聽到聲嗰刻嘅艇位為準，正北係 000°，順時針到正東係 090°。045° 表示聲源大約喺東北，誤差可以去到 45°，所以正北至正東都有可能。單靠呢個提示，唔知相距幾遠，亦唔知敵艇向邊度掃。',
          'Passive sonar reports the direction the sound came from, relative to your position when you heard it. Bearings run clockwise from north (000°) to east (090°). A 045° report means roughly northeast. With up to 45° of error, the source could be anywhere from north to east. Its range and the direction the enemy scanned remain unknown.',
        ) +
          list(
            [
              t('扇区内 ≤ 12 格', '扇區內 ≤ 12 格', 'Inside · ≤ 12 cells'),
              t(
                '敌艇成功发出声呐脉冲，你在对方 90° 扇区内，且两艇之间没有礁石遮挡，就能听到。主动回波半径只有 9 格，隔 10 格时你听得见它，它这次却扫不到你。',
                '敵艇成功發出聲納脈衝，你喺對方 90° 扇區入面，兩艇之間亦冇礁石擋住，就聽得到。主動回波半徑只有 9 格，相隔 10 格你聽到佢，佢今次就掃唔到你。',
                'You hear a successful ping inside the enemy’s 90° scan sector if no reef blocks the sound. Active echoes reach only 9 cells. At 10 cells you can hear a ping without appearing on that scan.',
              ),
            ],
            [
              t('扇区外 ≤ 4 格', '扇區外 ≤ 4 格', 'Outside · ≤ 4 cells'),
              t(
                '近距离即使对方背向你扫描，也能听到。超过 4 格就要在扇区内。距离按两艇间直线计算，普通声呐无法穿过礁石。',
                '近距離就算對方背住你掃都聽得到。超過 4 格就要喺扇區入面。距離按兩艇之間嘅直線計，普通聲納穿唔過礁石。',
                'At close range you can hear the ping even if the enemy scans away from you. Both limits use straight-line distance. Reefs block ordinary sonar in either case.',
              ),
            ],
          ) +
          `<figure class="sg-demo"><img src="hearing.png" alt="${t('听到敌方声呐后的紫色推测区', '聽到敵方聲納之後嘅紫色推測區', 'Purple candidate area after an enemy sonar ping')}"><figcaption><b>${key('X')} ${key('T')} ${key('N')}</b>${t(
            '听到敌方声呐时，紫色推测区默认亮起 8 秒。它综合听音、扫描和敌艇可移动范围，时间越久可能范围越大。X 手动切换，T 取最新听音方位，N 翻看笔记。',
            '聽到敵方聲納，紫色推測區預設會亮起 8 秒。佢綜合聽音、掃描同敵艇移動範圍，時間愈耐可能範圍愈大。X 手動切換，T 取最新聽音方位，N 睇筆記。',
            'The purple area appears for 8 seconds by default after an enemy ping. It combines sounds, scans and possible movement, so it can grow over time. X toggles it, T aims along the latest sound bearing and N opens your notes.',
          )}</figcaption></figure>`,
      ],
      [
        t('鱼雷', '魚雷', 'Torpedoes'),
        t('鱼雷会穿过水雷吗？', '魚雷可唔可以穿過水雷？', 'Can a torpedo pass through a mine?'),
        note(
          t(
            '不能。鱼雷进入仍有水雷的格子时，两者立即引爆并消失。先判定触雷，再判定命中。即使敌艇就在旁边，这一发也会停在雷格。',
            '唔得。魚雷一入仲有水雷嘅格，兩者即刻引爆消失。先判定觸雷，再判定命中。就算敵艇喺隔籬，呢一發都會停喺水雷嗰格。',
            'No. A torpedo that enters a live mine cell detonates the mine and is destroyed. This happens before the hit check, even with an enemy in the next cell.',
          ),
        ) +
          list(
            [
              t('单挑接触雷', '單挑接觸雷', 'Duel contact mines'),
              t(
                '每次有效扫到一枚水雷，有 90% 概率标出其位置。没标记也可能有雷，旧标记也可能已被对手清除。航行会避开已知雷，鱼雷巡航只绕礁。开火前检查整条航线，必要时换位或先排雷。',
                '每次有效掃到一枚水雷，有 90% 機會標出位置。冇標記都可能有雷，舊標記亦可能已被對手清除。航行會避開已知水雷，魚雷巡航只會繞礁。開火前睇清楚成條航線，有需要就換位或者先排雷。',
                'Each clear scan has a 90% chance to mark a mine. An unmarked cell may still be mined, and an old mark may be stale. Your sub routes around known mines. Guided torpedoes avoid reefs only. Check the entire route and move or clear a mine before taking the shot.',
              ),
            ],
            [
              key('A') + ' / ' + key('F'),
              t(
                'A 恢复鼠标瞄准。巡航默认开启，点水格指定航点，抵达后沿末段继续。固定方位时按 F 直射，左右方向键每次微调 15°。鱼雷每 2 秒走一格，合计最多 9 步。碰礁或出界立即失效。',
                'A 恢復滑鼠瞄準。巡航預設開啟，撳水格指定航點，到達之後沿最後一段繼續。固定方位時撳 F 直射，左右方向鍵每次微調 15°。魚雷每 2 秒行一格，最多 9 步。撞礁或者出界即刻失效。',
                'A restores mouse aim. Guidance is on by default. Click water to set a waypoint, after which the torpedo continues on its last heading. With a bearing pinned, F fires straight. Adjust by 15° with the arrow keys. A torpedo moves one cell every 2 seconds for up to nine steps. Reefs and the chart edge stop it.',
              ),
            ],
            [
              t('橙色自导区', '橙色自導區', 'Orange seeker'),
              t(
                '走出第一步后，敌艇在鱼雷同格或上下左右相邻一格即可命中，斜角不算。来雷在 5 格以内且无遮挡时才看得见，发现后尽快横移。',
                '行完第一步之後，敵艇同魚雷喺同一格或者上下左右隔一格就會命中，斜角唔計。來雷喺 5 格內而且冇遮擋先睇到，見到就盡快橫移。',
                'After its first step, a torpedo hits a sub in its own cell or one cell north, south, east or west. Diagonals are outside seeker range. Incoming torpedoes become visible within five cells with a clear line of sight. Dodge sideways promptly.',
              ),
            ],
          ),
      ],
      [
        t('航行', '航行', 'Power'),
        t(
          '斜走一格和横走一格耗电一样吗？',
          '斜行同橫行一格，用電一唔一樣？',
          'Does moving diagonally cost extra power?',
        ),
        t(
          '<strong>一样。</strong> 横、竖、斜走一格都耗 1 电、用时 2.5 秒。满电 32。左键点水域自动寻路，按住 Shift 再点可追加航点。途中转向保留进度，停船会清空航线和移动进度。',
          '<strong>一樣。</strong> 橫、直、斜行一格都用 1 電、需時 2.5 秒。滿電 32。左鍵撳水域自動搵路，撳住 Shift 再點就可以加航點。中途轉向保留進度，停船會清空航線同移動進度。',
          '<strong>No.</strong> Every cell costs one power and takes 2.5 seconds, including diagonal moves. A full battery holds 32. Click water to plot a route. Shift-click to add waypoints. Turning keeps your progress. Stopping clears the route and resets movement progress.',
        ) +
          list(
            [
              t('扫描与开火', '掃描同開火', 'Scan and fire'),
              t(
                '一次有效扫描耗 2 电，一发鱼雷耗 4 电。开局备弹 4 枚，每发装填 45 秒。潜艇触雷额外损失至多 8 电并发出噪声，艇体不直接受损。',
                '每次有效掃描用 2 電，每發魚雷用 4 電。開局有 4 枚魚雷，每發裝填 45 秒。潛艇觸雷會額外扣最多 8 電兼發出噪音，唔會直接扣艇體。',
                'A scan costs 2 power. A shot costs 4. You start with four torpedoes and need 45 seconds to reload after each shot. Striking a mine costs up to 8 extra power and makes noise without directly damaging the hull.',
              ),
            ],
            [
              key('U') + t(' 上浮', ' 上浮', ' Surface'),
              t(
                '可提前上浮，电量耗尽时强制上浮。原地停留 10 秒补电、补弹，12 格内敌艇可见你的准确位置。补给不会修复艇体，也不会跳过装填。',
                '可以提早上浮，冇電就要強制上浮。原地停留 10 秒補電、補彈，12 格內嘅敵艇會見到你嘅準確位置。補給唔會修復艇體，亦唔會跳過裝填。',
                'Surface early or run out of power and surface automatically. You stay still for 10 seconds to recharge and restock. Enemies within 12 cells see your exact position. Hull damage and the reload timer remain.',
              ),
            ],
            [
              t('辅助泵', '輔助泵', 'Idle pump'),
              t(
                '默认规则下，连续 20 秒没换格也没扫描，辅助泵会发声并耗 2 电，之后每 10 秒再耗 4、6、8 电，单次最多 8 电。换格、有效扫描或上浮可重置计时。',
                '預設規則下，連續 20 秒冇換格亦冇掃描，輔助泵會發聲兼用 2 電，之後每 10 秒再用 4、6、8 電，每次最多 8 電。換格、有效掃描或者上浮都可以重設計時。',
                'Under the default rules, 20 seconds without changing cells or scanning starts a noisy pump. It draws 2 power, then 4, 6 and up to 8 every 10 seconds. Move a cell, complete a scan or surface to reset it.',
              ),
            ],
          ),
      ],
      [
        t('设置', '設定', 'Settings'),
        t('电量显示、声音和辅助选项', '電量顯示、聲音同輔助選項', 'Battery display, sound and assists'),
        t(
          '点右上角调节按钮进入对战设置。设置时暂停，保存后在本机沿用。',
          '撳右上角調節掣入對戰設定。設定期間會暫停，儲存之後喺呢部機繼續用。',
          'Use the sliders button at the top right. The match pauses while you adjust settings. Save to keep your choices on this device.',
        ) +
          list(
            [
              t('电量与预警', '電量同提示', 'Battery alerts'),
              t(
                '电量显示剩余值和容量。例如 16/32 表示剩一半，悬停看百分比。低电提醒默认 10%（剩 3 电），也可选 5%（剩 1 电）或关闭。当前航线足以耗光电量时，低电提示会估算还能走多久，不预扣扫描、射击或触雷的消耗。',
                '電量顯示剩餘值同容量。例如 16/32 即係剩返一半，滑鼠移上去睇百分比。低電提示預設 10%（剩 3 電），亦可以揀 5%（剩 1 電）或者關閉。航線夠長會耗盡電量，低電提示就會估計仲行到幾耐，未計掃描、射擊或者觸雷嘅用電。',
                '16/32 means half a charge. Hover for the percentage. The low-power warning defaults to 10% (3 left). Choose 5% (1 left) or off. If your route will drain the battery, the warning estimates time left from movement alone. Scans, shots and mines can shorten it.',
              ),
            ],
            [
              key('V') + t(' 声音', ' 聲音', ' Sound'),
              t(
                '首次使用默认开启音效和事件语音，背景音乐关闭。第一次点击或按键后浏览器才允许播放。V 或扬声器按钮可整体静音和恢复。也可在设置中分别开关音效、播报和音乐。',
                '第一次用預設開啟音效同事件語音，背景音樂就關閉。第一次點擊或者撳鍵之後，瀏覽器先可以播放。V 或者喇叭掣可以全部靜音同恢復，亦可以喺設定逐項開關音效、播報同音樂。',
                'Sound effects and event speech are on by default. Music starts off. The browser enables audio after your first click or keypress. Press V or use the speaker to mute or restore all sound. Settings also has separate switches for effects, speech and music.',
              ),
            ],
            [
              t('语言与音色', '語言同聲線', 'Language'),
              t(
                '语言菜单同时切换界面和默认播报。也可单独选择音色，例如英文界面配中文播报。选好语速，试听再保存。云端播报需要联网，使用本机音色可离线播放。',
                '語言選單會一齊切換介面同預設播報，亦可以另外揀聲線，例如英文介面配中文播報。揀好語速，試聽完再儲存。雲端播報要上網，本機聲線就可以離線播放。',
                'The language menu sets the interface and default voice together. You can override the voice, for example to hear Chinese on an English interface. Set the speech rate and preview it before saving. Cloud speech needs a connection. Local voices work offline.',
              ),
            ],
            [
              t('舰队音乐', '艦隊音樂', 'Fleet music'),
              t(
                '开启背景音乐后，可选北大西洋、珠江或印度洋三首主题曲。编队时展开「分队配乐」，观战时可切换想听的队伍。音乐不影响规则。',
                '開啟背景音樂之後，可以揀北大西洋、珠江或者印度洋三首主題曲。編隊時打開「分隊配樂」，觀戰時可以揀聽邊隊。音樂唔影響規則。',
                'Turn on music and choose a fleet theme from the North Atlantic, Pearl River or Indian Ocean. Assign themes under Music by team, then switch teams while spectating. Music does not affect the rules.',
              ),
            ],
            [
              t('巡航与情报', '巡航同情報', 'Assists'),
              t(
                '关闭巡航后，鼠标按 15° 刻度直射。可单独关闭听到敌方声呐后的自动高亮，仍可按 X 手动查看。敌位历史默认保留 5 个，可选择 1–10 个或隐藏。',
                '關閉巡航之後，滑鼠按 15° 刻度直射。可以另外關閉聽到敵方聲納之後嘅自動高亮，照樣可以撳 X 手動睇。敵艇歷史位置預設保留 5 個，可以揀 1–10 個或者隱藏。',
                'Turn off guidance to aim straight in 15° steps with the mouse. You can disable automatic highlighting after a ping and still press X. Keep the default five position fixes, choose 1–10 or hide them.',
              ),
            ],
          ),
      ],
      [
        t('模式', '模式', 'Modes'),
        t('单挑残局与舰队战', '單挑殘局同艦隊戰', 'Duel endgames and fleet battles'),
        list(
          [
            t('缩圈', '縮圈', 'Shrinking zone'),
            t(
              '默认第 120 秒开始缩圈，每 15 秒收一层，最小 3×3 格。连续在圈外每 10 秒损失 1 点艇体。',
              '預設第 120 秒開始縮圈，每 15 秒收一層，最細 3×3 格。連續喺圈外每 10 秒扣 1 點艇體。',
              'By default the safe zone starts shrinking after 120 seconds. It contracts one layer every 15 seconds down to 3×3 cells. Every 10 consecutive seconds outside costs one hull point.',
            ),
          ],
          [
            t('其他残局', '其他殘局', 'Alternatives'),
            t(
              '增强监听每 12 秒提供一次范围渐大的粗略方位，可穿礁。补给争夺只有中央 5×5 格能充满，外围最多补至 8 电，已有电量更高则保留。也可使用无残局干预模式。',
              '增強監聽每 12 秒提供一次範圍逐漸擴大嘅粗略方位，可以穿礁。補給爭奪只有中央 5×5 格可以充滿，外圍最多補至 8 電，本身更高就保留。亦可以用冇殘局干預嘅模式。',
              'Enhanced listening gives a bearing every 12 seconds within a growing range, even through reefs. In depot mode only the central 5×5 fully recharges you. Elsewhere you recharge to 8 or keep a higher charge. A fourth mode has no endgame intervention.',
            ),
          ],
          [
            t('舰队战', '艦隊戰', 'Fleet battles'),
            t(
              '可旁观 2–10 艘电脑潜艇，也可接管一艘。每艇 48 电、4 枚鱼雷，装填 12 秒、声呐冷却 6 秒、上浮 5 秒。单挑、自由混战和 2–5 队团战每格 1.5 秒，沉没不重生，最后存活的一方获胜。',
              '可以旁觀 2–10 艘電腦潛艇，亦可以接管一艘。每艇 48 電、4 枚魚雷，裝填 12 秒、聲納冷卻 6 秒、上浮 5 秒。單挑、自由混戰同 2–5 隊團戰每格 1.5 秒，沉沒唔會重生，最後生還嗰方勝出。',
              'Watch 2–10 computer-controlled subs or take command of one. Each carries 48 power and four torpedoes. Reload takes 12 seconds, sonar cooldown 6 and resupply 5. Fleet duels, free-for-all and team battles (2–5 teams) use 1.5 seconds per cell. The last side afloat wins. No respawns.',
            ),
          ],
          [
            t('战术组合', '戰術組合', 'Lineups'),
            t(
              '团队生存和夺旗战按每队设置潜艇数，最多共 10 艘。3 队各 3 艘即 9 艘。勾选相同组合会按 A 队同步战术。取消勾选即可单独修改。等人数的两队可交换阵容。观战能看到每艇当前意图，参战时需要共享地图才能看队友意图。',
              '團隊生存同奪旗戰用每隊潛艇數，全場最多 10 艘。3 隊各 3 艘即 9 艘。勾選相同組合就會按 A 隊同步戰術。取消後可獨立修改。兩隊人數相同時可以交換陣容。觀戰可見每艇意圖，參戰時要共享地圖先見到隊友意圖。',
              'In team battles and CTF, set boats per team. Three teams of three mean nine boats, with ten allowed in total. Match all team lineups copies A and links corresponding strategies. Uncheck to edit independently. Two equal teams can swap lineups. Spectators see current orders for every boat. Players see allied intentions only with sharing on.',
            ),
          ],
          [
            t('亲自指挥', '親自指揮', 'Take command'),
            t(
              '选「参战」后在「我的艇位」选艇。1 全队进攻，2 防守，0 恢复开局战术。也可在右侧给每艘队友单独下令。命令不改变你的航线。训练和参战都可在时钟旁调速，默认 1×，范围 0.25× 到 4×。倒计时均为游戏内时间。',
              '揀「參戰」後喺「我的艇位」揀艇。1 全隊進攻，2 防守，0 恢復開局戰術。亦可以喺右邊逐艇下令。指令唔會改變你嘅航線。訓練同參戰都可喺時鐘旁調速，預設 1×，範圍 0.25× 到 4×。倒數按遊戲時間計。',
              'Choose Play and pick a boat. Use 1 to attack, 2 to defend and 0 to resume original strategies. Give individual orders beside each ally without changing your course. The clock offers 0.25×–4× in training and live play, starting at 1×. Timers use game seconds.',
            ),
          ],
          [
            t('护我追旗', '護我追旗', 'Guard + chase'),
            t(
              '夺旗战有至少两名队友时按 3。根据已知位置派一艘近艇护航，其余追夺己旗。己旗安全后，追旗艇自动转进攻。持旗艇优先返航。可随时重新分派。',
              '奪旗戰有至少兩名隊友時按 3。按已知位置派一艘近艇護航，其餘追回己旗。己旗安全後，追旗艇自動轉進攻。持旗艇優先返航。可以隨時再分派。',
              'In CTF with at least two allies, press 3 to assign a nearby escort using available reports. Others recover your flag, then attack once it is safe. Carriers prioritise returning home. Reassign at any time.',
            ),
          ],
          [
            t('全队共享地图', '全隊共享地圖', 'Share team map'),
            t(
              '团队生存和夺旗战默认共享。关闭后，双方每艘艇独立探测。队色虚线圆点是队友最后报告的位置，标签标明延迟。可选 0 到 2 秒，默认 1 秒。即使设为 0，也只看位置，看不到艇况、航线和扫描结果。比分、队伍存活总数和旗帜状态仍然公开。',
              '團隊生存同奪旗戰預設共享。關閉後，雙方每艘艇獨立探測。隊色虛線圓點係隊友最後回報嘅位置，標籤註明延遲。可選 0 到 2 秒，預設 1 秒。即使設成 0，亦只見位置，睇唔到艇況、航線同掃描結果。比分、隊伍生還總數同旗幟狀態仍然公開。',
              'On by default in teams and CTF. Switch off for independent sonar on both sides. Dotted circles show reported ally positions. Choose a delay from 0 to 2 game seconds, default 1. Even at zero, no allied health, routes or sonar are shared. Scores, team counts and flag status remain public.',
            ),
          ],
          [
            t('复现对局', '重現對局', 'Repeat a game'),
            t(
              '电脑对战默认每局改变开局阵位、巡逻方向、侧翼偏好和争格顺序。航速、弹道、开火时机规则不变。取消「每局随机变化」，输入同一对局编号，保留海图、模式和阵容即可重现。',
              '電腦對戰預設每局改變開局陣位、巡邏方向、側翼偏好及爭位次序。航速、彈道及開火規則不變。取消「每局隨機變化」，輸入同一對局編號，保留海圖、模式及陣容即可重現。',
              'Bot matches vary starting formation, patrols, flanks and tied claims. Speed, shots and reloads follow the same rules. To replay the same match, uncheck Vary each match and enter the match ID with the same map, mode and lineup.',
            ),
          ],
          [
            t('迎面相遇', '迎面相遇', 'Traffic'),
            t(
              '一格只容一艇。两艇可以同时交换位置，也能跟进刚腾出的格子。争空格时随机选一艇先走，其余让行不耗电。久堵会改道，目标仍被占用时停船。',
              '每格只容一艇。兩艇可以同時交換位置，亦可以駛入啱啱騰空嘅格。爭空格會隨機揀一艇先行，讓路唔耗電。持續受阻會改道，目標仍被佔用就停船。',
              'One boat per cell. Boats may swap or enter vacated cells together. Tied arrivals get a random right of way. Waiting costs no power. Boats reroute around a blockage and stop if their destination stays occupied.',
            ),
          ],
          [
            t('夺旗', '奪旗', 'Capture the flag'),
            t(
              '两队每格 1 秒，沉没后 20 秒重生。在敌方基地夺旗 3 秒，成功后恢复艇体、电量和备弹。携旗艇向 7 格内的敌人暴露位置，沉没后落旗保留 10 秒。队友抵达可立即接旗，守方触碰或超时则归位。双方可同时夺旗，送回基地时己方旗也必须在家才能得分。先得 3 分或 5 分钟结束时领先者获胜。',
              '兩隊每格 1 秒，沉沒後 20 秒重生。喺敵方基地奪旗需時 3 秒，成功後會補滿艇體、電量同備彈。帶旗艇會向 7 格內嘅敵人暴露位置，沉沒後旗會留喺原地 10 秒。隊友可以即時接旗，守方掂到或時間到就歸位。兩隊可以同時奪旗，帶返基地嗰陣己方旗都要喺度先可以得分。先得 3 分或者 5 分鐘完場時領先就贏。',
              'Two teams move one cell per second and respawn after 20 seconds. Grab the enemy flag for 3 seconds at their base to restore hull, power and ammo. Enemies within 7 cells see the carrier. When a carrier sinks, a teammate can pick up the flag for 10 seconds. A defender touching it or a timeout returns it home. Both teams can hold flags, but yours must be home to score. Reach 3 points first or lead after 5 minutes to win.',
            ),
          ],
          [
            mineIcon('depot') + t('雷库与布雷', '雷庫同佈雷', 'Depot and mines'),
            t(
              '夺旗战中按 G 前往己方雷库，A 队 G11，B 队 O11。停满 4 秒才补满 3 枚，中断后按 G 重新装雷。路过不停车。B 点选目标格，抵达后自动布雷。L 在当前格布雷。需要停留 0.5 秒，S 取消。基地、雷库和已有雷的位置不可布。每艇场上最多 3 枚，引爆或被鱼雷排除后腾出名额。',
              '奪旗戰按 G 到己方雷庫，A 隊 G11，B 隊 O11。停滿 4 秒先補滿 3 枚，中斷後按 G 重新裝雷。路過唔會停船。B 點選目標格，到達後自動佈雷。L 喺目前位置佈雷。需停留 0.5 秒，S 取消。基地、雷庫同已有雷嘅位置唔可以佈雷。每艇最多同時佈 3 枚，引爆或被魚雷清除後可再佈。',
              'In CTF, G goes to your depot (A at G11, B at O11). Stay docked 4s to fill three slots. G restarts an interrupted load. Passing through keeps your course. B selects a cell and lays on arrival. L lays here. Hold for 0.5s or cancel with S. Keep bases, depots and occupied mine sites clear. Up to three mines per boat may be active. A detonation or torpedo clearance frees a slot.',
            ),
          ],
          [
            mineIcon('mine') + t('接触雷', '接觸雷', 'Contact'),
            t(
              '红色尖刺是海图原有的水雷。驶入该格才会爆炸，最多损失 8 电，不扣艇体。红色水花只在触雷点炸开。',
              '紅色尖刺係海圖原有嘅水雷。駛入嗰格先會引爆，最多扣 8 電，唔扣艇體。紅色水花只喺觸雷點炸開。',
              'Red spikes mark a contact mine. Entering its cell costs up to 8 power without hull damage. A small red burst marks the impact.',
            ),
          ],
          [
            mineIcon('proximity') + t('感应雷', '感應雷', 'Proximity'),
            t(
              'P 扫描时，金色内圈 4 格内才能发现敌方感应雷。绿色外圈 9 格仍能发现敌艇和接触雷。礁石挡住两种探测。黑底金边菱形标出感应雷。队色虚线框标出 3×3 范围，含四个斜角。任一敌艇进入就会引爆，范围内所有敌艇各损失 1 点艇体和最多 8 电，友艇安全。两声短鸣后金色冲击波扩散。鱼雷可安全排雷。',
              '按 P 掃描，金色內圈 4 格內先探到敵方感應雷。綠色外圈 9 格仍可探到敵艇同接觸雷。礁石會遮擋兩種探測。黑底金邊菱形標示感應雷。隊色虛線框標示 3×3 範圍，包括四個斜角。敵艇進入就引爆，範圍內所有敵艇各扣 1 點艇體同最多 8 電，友艇安全。兩聲短鳴後會見到金色衝擊波。魚雷可安全排雷。',
              'Use P to scan. Enemy proximity mines require the inner gold sector (4 cells). The green sector still finds subs and contact mines out to 9 cells. Reefs block both. A gold-edged black diamond marks a proximity mine. Its team-coloured 3×3 outline includes the diagonals. An enemy entering it triggers two clicks and a gold shock wave. Every enemy inside loses one hull point and up to 8 power. Allies are safe. A torpedo can clear the mine safely.',
            ),
          ],
          [
            t('整局视频', '整局影片', 'Full-match video'),
            t(
              '四种电脑对战都可随时导出整局 MP4，观战无需暂停。参战时请在终局后导出。视频为 9∶16 竖屏，沿用声音和配乐开关。重新编队前请先保存。',
              '四種電腦對戰都可以隨時匯出整局 MP4，觀戰唔使暫停。參戰時要完場先可以匯出。影片為 9∶16 直向，沿用聲音及配樂設定。重新編隊前請先儲存。',
              'Export a full 9:16 MP4 during any bot match, even while watching. If playing, wait until the result. Audio follows the sound and music settings. Save before starting the next match.',
            ),
          ],
        ),
      ],
      [
        t('回放', '回放', 'Replay'),
        t('赛后查看双方视角', '賽後睇雙方視角', 'See both sides after a duel'),
        list(
          [
            key('R'),
            t(
              '打开本机已完成对局，或在结算页点双艇回放。回放揭示双方航迹、雷区和回波真相。旧战报按记录指令重演，核对通过后才会显示。',
              '打開本機已完成嘅對局，或者喺結算頁撳雙艇回放。回放會顯示雙方航跡、雷區同回波真相。舊戰報會按記錄指令重演，核對過先會顯示。',
              'Open completed local matches or choose the replay after a duel. It reveals both tracks, mines and echo sources. Earlier reports replay recorded orders after verification.',
            ),
          ],
          [
            space + key('←') + key('→'),
            t(
              '空格播放或暂停，左右键跳转 5 秒。点击关键时刻回到事发前，拖动时间轴或调节倍速查看细节。Esc 返回。',
              '空白鍵播放或者暫停，左右鍵跳轉 5 秒。撳關鍵時刻返到事發之前，拖動時間軸或者調整倍速睇細節。Esc 返回。',
              'Play or pause with Space. Arrow keys jump five seconds. Choose a key moment to stop just before it, scrub the timeline or change speed. Esc returns.',
            ),
          ],
          [
            'HTML / MP4',
            t(
              '在回放里保存 HTML 可离线交互查看。导出竖屏 MP4 可分享整局，倍速只压缩播放时间。战报下载保留原始记录，便于核对。',
              '喺回放儲存 HTML，可以離線互動查看。匯出直向 MP4 可以分享成局，倍速只會縮短播放時間。下載戰報會保留原始記錄，方便核對。',
              'Save an interactive HTML replay for offline use, or export a portrait MP4. The video covers the whole duel at an accelerated pace. A downloaded match report retains the original record for verification.',
            ),
          ],
        ),
      ],
      [
        t('按键', '按鍵', 'Controls'),
        t('鼠标与快捷键', '滑鼠同快捷鍵', 'Mouse and keyboard'),
        list(
          [
            key('Enter') + key('Esc'),
            t(
              '开始或继续。Esc 取消选中指令，再按暂停。',
              '開始或者繼續。Esc 取消指令，再撳就暫停。',
              'Start or resume. Esc cancels the selected command, then pauses.',
            ),
          ],
          [
            key('M') + key('Shift') + key('S'),
            t(
              '左键移动，Shift 加点，S 停船。暗水域尚未探索。',
              '左鍵移動，Shift 加航點，S 停船。暗水域仲未探索。',
              'Click to move. Shift-click adds a waypoint. S stops. Dark water is unexplored.',
            ),
          ],
          [
            key('G'),
            t(
              '右键或 G 插旗，再点移除。旗标仅作笔记。',
              '右鍵或者 G 插旗，再撳移除。旗標只係筆記。',
              'Right-click or use G to mark a cell. Repeat to remove. Personal flags are notes only.',
            ),
          ],
          [
            key('P') + space,
            t(
              'P 后点击扫描，或直接按空格快扫。绿色扇区每次转 45°。',
              'P 之後點擊掃描，或者直接撳空白鍵快掃。綠色扇區每次轉 45°。',
              'P then click to scan, or press Space for a quick scan. The green sector turns in 45° steps.',
            ),
          ],
          [
            key('1–9') + key('T') + key('B'),
            t(
              '按编号选回波，T 取听音方位，B 瞄准可见上浮艇。',
              '按編號揀回波，T 取聽音方位，B 瞄準見到嘅上浮艇。',
              'Pick an echo by number. T takes the latest sound bearing. B aims at a visible surfaced enemy.',
            ),
          ],
          [
            key('A') + key('←') + key('→') + key('F'),
            t(
              'A 恢复自由瞄准，左右键微调，F 发射。',
              'A 恢復自由瞄準，左右鍵微調，F 發射。',
              'A restores free aim. Arrow keys fine-tune. F fires.',
            ),
          ],
          [
            key('U') + key('X') + key('N'),
            t(
              '上浮补给、切换推测区、查看听音笔记。',
              '上浮補給、切換推測區、睇聽音筆記。',
              'Surface to resupply, toggle the candidate area or open listening notes.',
            ),
          ],
          [
            key('C') + key('G') + key('B') + key('L'),
            t(
              '舰队夺旗战中，C 在敌方基地夺旗，G 取雷，B 定点布雷，L 原地布雷。',
              '艦隊奪旗戰入面，C 喺敵方基地奪旗，G 取雷，B 定點佈雷，L 原地佈雷。',
              'In CTF, C takes the flag, G goes to your depot, B selects a mine site and L lays here.',
            ),
          ],
          [
            key('1') + key('2') + key('3') + key('0'),
            t(
              '全队进攻、防守、护我追旗（夺旗战）、恢复自主。',
              '全隊進攻、防守、護我追旗（奪旗戰）、恢復自主。',
              'Attack, defend, guard + chase (CTF), resume original roles.',
            ),
          ],
          [
            key('V') + key('R') + key('H'),
            t(
              '静音或恢复、回放、打开或关闭本指南。',
              '靜音或者恢復、回放、打開或者關閉本指南。',
              'Toggle mute, open replays or toggle this guide.',
            ),
          ],
        ),
      ],
    ];
    const topic = (i) => 'sg-topic-' + i;
    return `<article class="subGuide" data-localized lang="${t('zh-CN', 'zh-HK', 'en')}">
      <style>${style}</style>
      <nav aria-label="${t('指南目录', '指南目錄', 'Guide topics')}">${sections
        .map(([label], i) => `<button type="button" aria-controls="${topic(i)}">${label}</button>`)
        .join('')}</nav>
      <div class="sg-scroll" tabindex="0">${sections
        .map(
          ([, title, body], i) =>
            `<section id="${topic(i)}" tabindex="-1" aria-labelledby="${topic(i)}-title">
          <h3 id="${topic(i)}-title"><span>0${i + 1}</span>${title}</h3>${body}
        </section>`,
        )
        .join('')}</div>
    </article>`;
  }

  // The dialog is rebuilt on each opening. Keep jumps local to its scrolling pane.
  window.document?.addEventListener('click', (event) => {
    const button = event.target.closest('.subGuide nav button');
    if (!button) return;
    const target = document.getElementById(button.getAttribute('aria-controls'));
    target.focus({ preventScroll: true });
    target.parentElement.scrollTop = target.offsetTop;
  });
  function about(lang) {
    const t = (cn, hk, en) => (lang.startsWith('en') ? en : lang === 'zh-HK' ? hk : cn);
    const repository = 'https://github.com/DBWangWei/weiw-submarine';
    return `<article class="aboutPage" data-localized>
      <img width="144" height="144" src="submarine.svg" alt="">
      <div class="aboutVersion">${t('版本', '版本', 'Version')} 5.2</div>
      <p>${t(
        '声呐传回两条回波，一条来自礁石，另一条可能是正在转向的潜艇。现在开火，还是换个角度再扫一次？扫描也可能暴露你的方位。',
        '聲納傳返兩條回波，一條來自礁石，另一條可能係轉緊方向嘅潛艇。即刻開火，定換個角度再掃一次？每次掃描，對手都可能聽見你。',
        'Two echoes come back. One is a reef. The other could be a submarine changing course. Fire now, or move and scan again? Every ping can give away your bearing.',
      )}</p>
      <p>${t(
        '在单挑中练习听音辨位，在舰队战中指挥队友夺旗、护航，或让两支电脑舰队对战。复盘时切换到全图，看看哪一次判断改变了战局。',
        '單挑時練習聽聲辨位，艦隊戰可以指揮隊友奪旗、護航，或者安排兩隊電腦潛艇對戰。賽後睇全圖，搵出邊次判斷改變戰局。',
        'Practise tracking by ear in a duel, lead a flag raid with an escort, or pit two bot fleets against each other. Review the full chart to find the decision that turned the match.',
      )}</p>
      <p>${t(
        '欢迎在 GitHub 上参与开发、报告问题，或分享你的战术和试玩建议。',
        '歡迎喺 GitHub 參與開發、報告問題，或者分享戰術同試玩建議。',
        'Contribute, report a bug or share a strategy and playtest notes on GitHub.',
      )}<br><a href="${repository}" target="_blank" rel="noopener noreferrer">${repository}</a></p>
      <footer><span>${t('作者', '作者', 'Author')}　Wei Wang（weiwcs AT ust.hk）</span>
      <span>${t('开发协作', '開發協作', 'Development assistance')}　Codex</span></footer>
    </article>`;
  }

  window.SubGuide = { html, about };
})();
