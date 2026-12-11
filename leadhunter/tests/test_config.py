import unittest

from modules.config import DEFAULT_GROQ_MODEL, _resolve_groq_model


class GroqModelConfigTests(unittest.TestCase):
    def test_retired_model_is_mapped_to_supported_default(self):
        model, notice = _resolve_groq_model("llama-3.1-70b-versatile")

        self.assertEqual(model, DEFAULT_GROQ_MODEL)
        self.assertIn("is retired", notice)

    def test_supported_custom_model_is_preserved(self):
        model, notice = _resolve_groq_model("custom/model")

        self.assertEqual(model, "custom/model")
        self.assertEqual(notice, "")


if __name__ == "__main__":
    unittest.main()
