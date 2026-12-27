"""Optional local Mandarin voice check. Run with python3 tests/voice_browser.py.

Use GUI_ENGINE=webkit or GUI_BROWSER as for tools/gui_checks.py. An empty list is
normal on some headless browsers. Intercept speech before any sound is played.
"""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

SCRIPT = Path(__file__).resolve().parents[1] / "submarine" / "gui" / "voice.js"

CHECK = """
async () => {
  const synth = window.speechSynthesis;
  const narrator = new BridgeVoice({play() {}});
  for (let i = 0; synth && !narrator.available() && i < 20; i++) {
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  const calls = [];
  function intercept(u) {
    calls.push([u.voice.name, u.voice.localService, u.lang, u.rate, u.text]);
  }
  if (synth) {
    synth.speak = intercept;
    if (synth.speak !== intercept) throw Error("Could not silence the test voice");
  }
  narrator.unlock();
  const found = narrator.available();
  narrator.update({threats:[], surfaced:[], mines:[]}, {
    tick: 1, hz: 4, threats: [], sounds: [], messages: [], surfaced: [], mines: [],
    sweeps: [{tick:1, echoes:[{}, {}]}], hp: 2, power: 30, capacity: 32,
  });
  return {found, calls};
}
"""


def verify(playwright):
    engine = getattr(playwright, os.getenv("GUI_ENGINE", "chromium"))
    browser = engine.launch(executable_path=os.getenv("GUI_BROWSER"))
    try:
        page = browser.new_page()
        page.add_script_tag(path=str(SCRIPT))
        result = page.evaluate(CHECK)
        if result["found"]:
            (voice,) = result["calls"]
            name, local, lang, rate, text = voice
            assert local and lang.lower().startswith(("zh", "cmn"))
            assert abs(rate - 1.55) < 0.01 and text == "两条回波"
            print(engine.name, "local Mandarin announcement ready", name, lang, rate, text)
        else:
            assert not result["calls"]
            print(engine.name, "no local Mandarin voice, silent fallback passed")
    finally:
        browser.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        verify(playwright)
