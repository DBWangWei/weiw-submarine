"""Optional Web Audio verification. Run python3 tests/audio_render.py with Playwright Chromium.

No server, network, speakers or microphone required. All samples use OfflineAudioContext.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

SCRIPT = Path(__file__).resolve().parents[1] / "submarine" / "gui" / "audio.js"

CHECK = """
async () => {
  // Reuse the production graph, replacing only its hardware destination.
  window.AudioContext = class extends OfflineAudioContext {
    constructor() { super(2, 2 * 48000, 48000); }
    resume() { return Promise.resolve(); }
  };
  async function render(bearing, volume, paused = false) {
    const audio = new SubAudio();
    if (!audio.unlock()) throw Error("Web Audio graph failed");
    audio.volume(volume);
    audio.pause(paused);
    audio.play("heard_ping", bearing);
    const result = await audio.ctx.startRendering();
    return [0, 1].map(channel => {
      const data = result.getChannelData(channel);
      // Ignore the initial volume smoothing and test the fully decayed tail.
      const rms = array => Math.sqrt(array.reduce((s, v) => s + v * v, 0) / array.length);
      if (rms(data.subarray(48000)) > 1e-8) throw Error("unexpected sound after cue");
      return rms(data.subarray(6000, 24000));
    });
  }
  return {
    east: await render(90, 1),
    west: await render(270, 1),
    north: await render(0, 1),
    quiet: await render(0, .25),
    paused: await render(90, 1, true),
  };
}
"""


def verify(browser_type):
    browser = browser_type.launch(headless=True)
    try:
        page = browser.new_page()
        page.add_script_tag(path=str(SCRIPT))
        results = page.evaluate(CHECK)
        left, right = results["east"]
        assert right > 3 * left > 0
        left, right = results["west"]
        assert left > 3 * right > 0
        left, right = results["north"]
        assert abs(left - right) < 1e-6 and left > 0.01
        assert abs(results["quiet"][0] / left - 0.25) < 0.01
        assert results["paused"] == [0, 0]
        print(browser_type.name, "OfflineAudioContext passed", results)
    finally:
        browser.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        verify(playwright.chromium)
