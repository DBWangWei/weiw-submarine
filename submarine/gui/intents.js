// Short activity labels for the fleet panel and exported footage.
(() => {
  'use strict';
  const actions = {
    patrol: ['巡逻', '巡邏', 'Patrol'],
    probe: ['声呐探测', '聲納探測', 'Scan'],
    pursue: ['追击', '追擊', 'Pursue'],
    fire: ['发射鱼雷', '發射魚雷', 'Fire'],
    dodge: ['规避来雷', '避開來雷', 'Evade'],
    guard: ['守卫', '守衛', 'Guard'],
    escort: ['护航', '護航', 'Escort'],
    intercept: ['拦截', '攔截', 'Intercept'],
    flank: ['侧翼包抄', '側翼包抄', 'Flank'],
    attack: ['突袭敌旗', '突襲敵旗', 'Raid flag'],
    grab: ['夺旗中', '奪旗中', 'Taking flag'],
    deliver: ['携旗返航', '攜旗返航', 'Bring flag home'],
    recover: ['回收己旗', '收回己旗', 'Recover flag'],
    pickup: ['接力夺旗', '接力奪旗', 'Pick up flag'],
    supply: ['上浮补给', '上浮補給', 'Resupply'],
    reload: ['装填鱼雷', '裝填魚雷', 'Reload'],
    load: ['取水雷', '取水雷', 'Load mines'],
    deploy: ['前往布雷点', '前往佈雷點', 'To mine site'],
    lay: ['布雷中', '佈雷中', 'Laying mine'],
    avoid: ['绕开雷区', '繞開雷區', 'Avoid mines'],
    clear: ['鱼雷排雷', '魚雷排雷', 'Clear mine'],
    yield: ['暂时让行', '暫時讓路', 'Giving way'],
    hold: ['原地待命', '原地待命', 'Hold'],
  };

  function label(boat, lang = 'zh-CN') {
    if (!boat?.intent || boat.hp === 0) return '';
    const { kind, to } = boat.intent;
    const row = actions[kind];
    if (!Array.isArray(row)) return '';
    const text = row[lang.startsWith('en') ? 2 : lang === 'zh-HK' ? 1 : 0];
    if (
      !Array.isArray(to) ||
      to.length !== 2 ||
      !to.every((n) => Number.isInteger(n) && n >= 0 && n < 21)
    )
      return text;
    return text + ' ' + String.fromCharCode(65 + to[0]) + (to[1] + 1);
  }
  window.FleetIntent = { label };
})();
