import os
import unittest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.parser import parse_resume_text
from backend.app.analyzer import _analyze_with_editorial_rules

TEXT = """Sample Candidate
candidate@example.test
SKILLS
- Python, React, FastAPI
PROJECTS
- Built a service for synthetic records.
PROJECTS
- Improved query performance by 20%.
"""


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.keys = patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-key", "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": ""})
        self.keys.start()
        self.addCleanup(self.keys.stop)
        self.addCleanup(self.client.close)

    def test_default_and_sample_never_call_external_provider(self):
        with patch("backend.app.analyzer._analyze_with_gemini", new_callable=AsyncMock) as provider:
            result = self.client.post("/api/analyze", data={"text": TEXT})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(self.client.get("/api/sample").status_code, 200)
            provider.assert_not_awaited()
            for value in result.json()["scores"].values():
                self.assertTrue(0 <= value <= 100)

    def test_explicit_opt_in_calls_configured_provider(self):
        doc = parse_resume_text(TEXT)
        fake = _analyze_with_editorial_rules(doc)
        with patch("backend.app.analyzer._analyze_with_gemini", new_callable=AsyncMock, return_value=fake) as provider:
            result = self.client.post("/api/analyze", data={"text": TEXT, "allow_external_ai": "true"})
            self.assertEqual(result.status_code, 200)
            provider.assert_awaited_once()

    def test_repeated_headings_have_unique_item_ids(self):
        parsed = parse_resume_text(TEXT)
        ids = [item.id for section in parsed.sections for item in section.items]
        self.assertEqual(len(ids), len(set(ids)))

    def test_upload_limits_and_formats(self):
        response = self.client.post("/api/analyze", files={"file": ("sample.txt", TEXT.encode())})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.post("/api/analyze", files={"file": ("x.exe", b"data")}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", files={"file": ("bad.pdf", b"not a PDF")}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", files={"file": ("big.txt", b"x" * (5 * 1024 * 1024 + 1))}).status_code, 413)
        self.assertEqual(self.client.post("/api/analyze", data={"text": "x" * 100001}).status_code, 413)
        self.assertEqual(self.client.post("/api/analyze", data={"text": TEXT, "job_description": "x" * 20001}).status_code, 413)
        self.assertEqual(self.client.post("/api/analyze", data={"text": "   "}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
