"""Offline component tests for the Streamlit application. See TEST_CASES.md."""
import ast
import json
import re
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import numpy as np
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

APP = Path(__file__).resolve().parents[1] / "app.py"


def load_components():
    # app.py starts Streamlit at import. Compile only the named source nodes,
    # including the actual run guard, without executing the page or API setup.
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    names = {"pdf_to_text_with_metadata", "split_into_sentences_with_metadata",
             "hybrid_retrieve", "build_user_prompt", "extract_json_from_model_output",
             "extract_element"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            nodes.append(node)
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "SYSTEM_PROMPT":
                nodes.append(node)
            if node.targets[0].id == "can_run":
                guard = compile(ast.Expression(node.value), "app.py", "eval")
    scope = dict(np=np, json=json, re=re, BytesIO=BytesIO, PdfReader=PdfReader)
    exec(compile(ast.Module(nodes, type_ignores=[]), "app.py", "exec"), scope)
    return scope, guard


FIRST = "Methods describe how the monitor was fitted."
LAST = "Results showed a stable reading during the study."
UNKNOWN = "Not explicitly stated in the document."


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, cls.guard = load_components()

    def setUp(self):
        self.api = Mock()
        self.app["client"] = self.api
        self.create = self.api.chat.completions.create
        self.ready = dict(uploaded_file=object(), sentences_data=[FIRST],
                          selected_elements=["User"], api_status="ready", bm25=object())
        self.rows = self.app["split_into_sentences_with_metadata"](
            [{"page_num": 1, "text": FIRST}, {"page_num": 3, "text": LAST}])
        self.bm = Mock()
        self.bm.get_scores.return_value = [0, 1]
        self.model = Mock()
        self.model.encode.return_value = np.array([[0., 1.]])
        self.vectors = np.eye(2)
        self.candidates = {}

    def run_guard(self, **change):
        return eval(self.guard, self.ready | change)

    def retrieve(self, k):
        return self.app["hybrid_retrieve"]("User", self.rows, self.bm,
                                           self.vectors, self.model, top_k=k)

    def extract(self, raw=""):
        self.create.return_value.choices = [Mock(message=Mock(content=raw))]
        return self.app["extract_element"]("User", "Find user", self.rows,
                                          self.bm, self.vectors, self.model, self.candidates)

    def test_G01(self):
        """All five prerequisites present → allow analysis."""
        self.assertTrue(self.run_guard())

    def test_G02(self):
        """No uploaded file → block analysis."""
        self.assertFalse(self.run_guard(uploaded_file=None))

    def test_G03(self):
        """Empty sentence list → block analysis."""
        self.assertFalse(self.run_guard(sentences_data=[]))

    def test_G04(self):
        """No field selected → block analysis."""
        self.assertFalse(self.run_guard(selected_elements=[]))

    def test_G05(self):
        """API status pending → block analysis."""
        self.assertFalse(self.run_guard(api_status="pending"))

    def test_G06(self):
        """Retrieval index absent → block analysis."""
        self.assertFalse(self.run_guard(bm25=None))

    def test_P01(self):
        """Generate a three-page PDF with blank page 2 → retain original pages 1 and 3, text, IDs and sections."""
        buf = BytesIO()
        pdf = Canvas(buf, invariant=1)
        for line in (FIRST, "", LAST):
            if line:
                pdf.drawString(60, 700, line)
            pdf.showPage()
        pdf.save()
        pages = self.app["pdf_to_text_with_metadata"](buf.getvalue())
        rows = self.app["split_into_sentences_with_metadata"](pages)
        self.assertEqual([(r["page"], r["sid"], r["section"], r["text"]) for r in rows],
                         [(1, "S1", "Methods", FIRST), (3, "S2", "Results", LAST)])

    def test_P02(self):
        """Sentences of 29, 30 and 31 characters → retain only the 31-character sentence."""
        text = " ".join("x" * n + "." for n in (28, 29, 30))
        rows = self.app["split_into_sentences_with_metadata"]([dict(page_num=1, text=text)])
        self.assertEqual([r["text"] for r in rows], ["x" * 30 + "."])

    def test_R01(self):
        """Second sentence ranks first, top_k=1 → K1 maps to S2, page 3 and exact source text."""
        hits = self.retrieve(1)
        self.assertEqual(len(hits), 1)
        self.assertEqual([hits[0][k] for k in ("kid", "sid", "page", "text")],
                         ["K1", "S2", 3, LAST])

    def test_R02(self):
        """Opposing lexical and vector scores → both hybrid scores approximately 0.50."""
        self.bm.get_scores.return_value = [1, 0]
        np.testing.assert_allclose([h["hybrid_score"] for h in self.retrieve(2)], [.5, .5], atol=1e-6)

    def test_R03(self):
        """Both score ranges zero and top_k=20 → two finite zero scores without padding."""
        self.bm.get_scores.return_value = [1, 1]
        self.vectors = np.ones((2, 2))
        self.assertEqual([h["hybrid_score"] for h in self.retrieve(20)], [0., 0.])

    def test_E01(self):
        """Valid fenced JSON → preserve evidence and send the matching source reference in the prompt."""
        obj = dict(element_name="User", element_answer="Study team", confidence="Low",
                   evidence_subset=[dict(kid="K1", sid="S2", sentence=LAST)])
        self.assertEqual(self.extract("```json\n" + json.dumps(obj) + "\n```"), obj)
        prompt = self.create.call_args.kwargs["messages"][1]["content"]
        self.assertIn("[K1] (S2) P3 | Results | " + LAST, prompt)
        self.assertEqual(self.candidates["User"][0]["text"], LAST)

    def test_E02(self):
        """Explicit absence with stray evidence → canonical absence message and no citations."""
        result = self.extract(json.dumps(dict(element_answer="NOT EXPLICITLY STATED", evidence_subset=[{}])))
        self.assertEqual((result["element_answer"], result["evidence_subset"]), (UNKNOWN, []))

    def test_E03(self):
        """Malformed JSON → current fallback is low confidence, absence message and no evidence."""
        out = self.extract("{")
        self.assertEqual((out["confidence"], out["element_answer"], out["evidence_subset"]),
                         ("Low", UNKNOWN, []))

    def test_E04(self):
        """Client missing → configuration error, no evidence and no API call."""
        self.app["client"] = None
        out = self.extract()
        self.create.assert_not_called()
        self.assertIn("not configured", out["element_answer"])
        self.assertEqual(out["evidence_subset"], [])

    def test_E05(self):
        """Simulated timeout → explicit API error with low confidence and no evidence."""
        self.create.side_effect = TimeoutError("test timeout")
        out = self.extract()
        self.assertEqual((out["element_answer"], out["confidence"], out["evidence_subset"]),
                         ("API Error: test timeout", "Low", []))

    def test_V01(self):
        """Invented evidence with valid IDs → reject the unsupported citation."""
        raw = json.dumps(dict(element_name="User", element_answer="Nurse", confidence="High",
                              evidence_subset=[dict(kid="K1", sid="S2", sentence="Invented text.")]))
        self.assertEqual(self.extract(raw)["evidence_subset"], [])

    def test_V02(self):
        """JSON array in place of object → return a controlled low-confidence result without evidence."""
        out = self.extract("[]")
        self.assertEqual((out["confidence"], out["evidence_subset"]), ("Low", []))
