import unittest
from unittest.mock import patch, MagicMock

from fastapi.testclient import TestClient

from app.api import app
from app.agent import ask
from app.config import get_settings
from app.schemas import DocumentMetadata, DocumentSection
from app.search import chunks


class TestApp(unittest.TestCase):
    def setUp(self):
        settings = get_settings().model_copy(update={"generate": False, "hybrid": False})
        for module in ("agent", "search"):
            mock = patch(f"app.{module}.get_settings", return_value=settings)
            mock.start()
            self.addCleanup(mock.stop)
        self.settings = settings

    def test_chunking(self):
        section = DocumentSection(text="a" * 303, metadata=DocumentMetadata(
            doc_type="pdf", doc_name="test", page=2))
        result = list(chunks(section, 150, 20))
        self.assertEqual([len(c.text) for c in result], [150, 150, 43])
        self.assertEqual(result, list(chunks(section, 150, 20)))
        self.assertEqual(result[-1].metadata.page, 2)

    def test_api(self):
        with TestClient(app) as client:
            self.assertTrue(client.get("/health").json()["indexed"])
            self.assertEqual(len(client.get("/sources").json()), 11)
            self.assertEqual(client.post("/ask", json={"question": ""}).status_code, 422)
            data = client.post("/ask", json={"question": "VAST error 303"}).json()
            self.assertIn("303 Empty VAST", data["answer"])
            self.assertIn("[1]", data["answer"])

    def test_abstain(self):
        for q in ["VAST error 999", "what is the weather", "help"]:
            self.assertFalse(ask(q).sources)

    @patch("groq.Groq")
    def test_retry(self, groq):
        self.settings.generate = True
        self.settings.max_generation_retries = 1
        create = groq.return_value.__enter__.return_value.chat.completions.create
        response = MagicMock()
        create.return_value = response
        msg = response.choices[0].message
        msg.content = '{"steps":[{"source":99,"text":"unsupported"}]}'
        result = ask("VAST error 303")
        self.assertEqual(create.call_count, 2)
        self.assertNotIn("unsupported", result.answer)
        msg.content = '{"steps":[{"source":1,"text":"No ads returned"}]}'
        self.assertEqual(ask("VAST error 303").answer, "No ads returned [1]")
