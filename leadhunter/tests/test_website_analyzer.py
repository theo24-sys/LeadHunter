import socket
import unittest
from unittest.mock import Mock, patch

import requests
from modules.website_analyzer import analyze_lead, analyze_website, fetch_website_content


def public_dns_result():
    return [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 443))
    ]


class WebsiteAnalyzerFetchTests(unittest.TestCase):
    def test_missing_website_is_unverified_not_proven_absent(self):
        result = analyze_website("Example", "shop", "Nairobi", "", {})

        self.assertFalse(result["no_website"])
        self.assertEqual(result["verification_status"], "unverified")
        self.assertEqual(result["website_verification_status"], "unverified")
        self.assertIn("existence is unverified", result["key_gaps_summary"])

    @patch("modules.website_analyzer.client.chat.completions.create")
    def test_ai_response_cannot_override_scan_facts(self, mock_create):
        response = Mock()
        response.choices = [Mock(message=Mock(content=(
            '{"no_website": true, "no_ssl": false, '
            '"explanation": "Only the page evidence is discussed.", '
            '"recommended_services": ["Invented service"]}'
        )))]
        mock_create.return_value = response
        fetch_result = {
            "success": True,
            "has_ssl": False,
            "has_viewport_meta": False,
            "has_form": False,
            "has_booking_keywords": False,
            "has_chat_keywords": False,
            "has_social_links": False,
            "meta_description": "",
            "title": "Example",
            "html_snippet": "Example business page",
        }

        analysis = analyze_website(
            "Example",
            "shop",
            "Nairobi",
            "http://example.com",
            fetch_result,
        )

        self.assertFalse(analysis["no_website"])
        self.assertTrue(analysis["no_ssl"])
        self.assertEqual(analysis["verification_status"], "unverified")
        self.assertEqual(analysis["website_verification_status"], "verified")
        self.assertEqual(analysis["recommended_services"], [])
        self.assertEqual(analysis["ai_explanation"], "Only the page evidence is discussed.")

    @patch("modules.website_analyzer.client.chat.completions.create")
    @patch(
        "modules.website_analyzer.fetch_website_content",
        return_value={"success": False, "error": "Request timed out"},
    )
    def test_unreachable_website_is_unavailable_without_ai_analysis(
        self,
        _mock_fetch,
        mock_create,
    ):
        result = analyze_lead({
            "business_name": "Example",
            "category": "shop",
            "location": "Nairobi",
            "website": "https://example.com",
            "source_name": "OpenStreetMap",
            "county": "Nairobi",
        })

        self.assertEqual(result["website_verification_status"], "unavailable")
        self.assertEqual(result["analysis"]["verification_status"], "unavailable")
        self.assertEqual(result["source_name"], "OpenStreetMap")
        mock_create.assert_not_called()

    @patch("modules.website_analyzer.socket.getaddrinfo", return_value=public_dns_result())
    @patch("modules.website_analyzer.requests.Session")
    def test_extracts_basic_website_signals(self, mock_session_class, _mock_dns):
        response = Mock()
        response.status_code = 200
        response.url = "https://example.com/"
        response.encoding = "utf-8"
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.iter_content.return_value = [(
            b"<html><head><title>Example</title>"
            b'<meta name="description" content="A sample site">'
            b'<meta name="viewport" content="width=device-width">'
            b"</head><body><form></form>Book an appointment "
            b'<a href="https://instagram.com/example">Social</a></body></html>'
        )]
        response.raise_for_status.return_value = None

        session = Mock()
        session.get.return_value = response
        mock_session_class.return_value = session

        result = fetch_website_content("example.com")

        self.assertTrue(result["success"])
        self.assertEqual(result["title"], "Example")
        self.assertTrue(result["has_viewport_meta"])
        self.assertTrue(result["has_form"])
        self.assertTrue(result["has_booking_keywords"])
        self.assertTrue(result["has_social_links"])
        self.assertTrue(result["has_ssl"])
        self.assertIn("A sample site", result["meta_description"])
        self.assertTrue(session.get.call_args.kwargs["stream"])
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        self.assertFalse(session.trust_env)

    @patch(
        "modules.website_analyzer.socket.getaddrinfo",
        return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 80))
        ],
    )
    @patch("modules.website_analyzer.requests.Session")
    def test_refuses_private_network_targets(self, mock_session_class, _mock_dns):
        session = Mock()
        mock_session_class.return_value = session

        result = fetch_website_content("http://internal.example")

        self.assertFalse(result["success"])
        self.assertIn("public IP", result["error"])
        session.get.assert_not_called()

    @patch("modules.website_analyzer.socket.getaddrinfo", return_value=public_dns_result())
    @patch("modules.website_analyzer.requests.Session")
    def test_refuses_redirects_to_private_networks(self, mock_session_class, _mock_dns):
        response = Mock()
        response.status_code = 302
        response.headers = {"Location": "http://127.0.0.1/admin"}
        session = Mock()
        session.get.return_value = response
        mock_session_class.return_value = session

        result = fetch_website_content("https://example.com")

        self.assertFalse(result["success"])
        self.assertIn("public IP", result["error"])
        session.get.assert_called_once()

    def test_missing_url_returns_clear_error(self):
        result = fetch_website_content("")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "No URL provided")

    @patch("modules.website_analyzer.requests.Session")
    def test_malformed_url_returns_error_without_creating_session(self, mock_session_class):
        result = fetch_website_content("http://[::1")

        self.assertFalse(result["success"])
        self.assertTrue(result["error"])
        mock_session_class.assert_not_called()

    @patch("modules.website_analyzer.socket.getaddrinfo", return_value=public_dns_result())
    @patch("modules.website_analyzer.requests.Session")
    def test_timeout_returns_error_and_closes_session(self, mock_session_class, _mock_dns):
        session = Mock()
        session.get.side_effect = requests.Timeout("request timed out")
        mock_session_class.return_value = session

        result = fetch_website_content("https://example.com")

        self.assertFalse(result["success"])
        self.assertIn("timed out", result["error"])
        session.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
