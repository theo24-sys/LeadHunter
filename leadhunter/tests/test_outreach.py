import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules.outreach import generate_outreach_messages


class OutreachEvidenceTests(unittest.TestCase):
    def setUp(self):
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Draft message"))]
        )
        self.create_mock = patch(
            "modules.outreach.client.chat.completions.create",
            return_value=response,
        )
        self.create = self.create_mock.start()
        self.addCleanup(self.create_mock.stop)

    def _prompts(self, analysis):
        generate_outreach_messages(
            "Example Business",
            "clinic",
            "Nairobi",
            analysis,
        )
        return [
            call.kwargs["messages"][1]["content"]
            for call in self.create.call_args_list
        ]

    def test_missing_website_evidence_does_not_create_claims_or_service_recommendations(self):
        prompts = self._prompts({
            "evidence": {},
            "strengths": "No direct website evidence available.",
            "recommended_services": [],
        })

        for prompt in prompts:
            self.assertIn("A missing website URL does not prove", prompt)
            self.assertIn("do not imply that you inspected a website", prompt)
            self.assertIn(
                "None supported by the available evidence. "
                "Do not invent a gap or recommend a service.",
                prompt,
            )
        self.assertNotIn("NO website at all", prompts[0])

    def test_contact_form_gap_is_shared_as_a_page_observation(self):
        prompts = self._prompts({
            "no_contact_form": True,
            "strengths": "A public HTML page responded.",
            "recommended_services": [],
        })

        for prompt in prompts:
            self.assertIn(
                "No contact form was detected on the scanned page.",
                prompt,
            )


if __name__ == "__main__":
    unittest.main()
