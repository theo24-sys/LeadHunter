import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


class AppNavigationTests(unittest.TestCase):
    def test_continue_to_analysis_button_moves_to_analysis_step(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(app_path), default_timeout=15).run()

        next(button for button in app.button if button.label == "Load Sample Data").click().run()
        next(
            button
            for button in app.button
            if button.label == "Continue to Analysis"
        ).click().run()

        self.assertEqual(app.session_state["current_step"], 2)
        self.assertEqual(app.session_state["navigation_step"], "2. Website Audit")

        app.radio[0].set_value("3. Lead Triage").run()

        self.assertEqual(app.session_state["current_step"], 3)
        self.assertEqual(app.session_state["navigation_step"], "3. Lead Triage")


if __name__ == "__main__":
    unittest.main()
