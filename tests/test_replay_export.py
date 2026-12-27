import unittest

from tools.export_replay import page


class ExportTests(unittest.TestCase):
    def test_inline_recording_never_interprets_user_names_as_markup(self):
        html = page({"styles": ["</script><img src=x>"], "hz": 4}, 30.75)
        self.assertNotIn("<img src=x>", html)
        self.assertNotIn("script src=", html)
        self.assertIn("ReplayFilm.open(", html)
        self.assertIn("123", html)
