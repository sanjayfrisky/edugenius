"""Study-pack public response schema completeness tests."""

import unittest

from pydantic import ValidationError

from backend.models.study_pack import StudyPack


def _pack():
    return {
        "summary": ["Cells convert nutrients into energy."],
        "sections": [],
        "mcqs": [
            {"question": f"Question {index}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
             "answer": "A", "explanation": "A is supported by the lecture."}
            for index in range(20)
        ],
        "short_questions": [
            {"question": f"Short question {index}?", "answer": "A complete model answer."}
            for index in range(5)
        ],
        "glossary": [{"term": "célula", "definition": "Unidad básica 🧬."}],
        "study_order": ["Cell structure", "Cell function"],
    }


class StudyPackSchemaTests(unittest.TestCase):
    def test_complete_schema_accepts_unicode_and_existing_contract(self):
        pack = StudyPack.model_validate(_pack())
        self.assertEqual(len(pack.mcqs), 20)
        self.assertEqual(len(pack.short_questions), 5)
        self.assertEqual(pack.glossary[0].term, "célula")

    def test_mcq_count_must_be_exactly_twenty(self):
        pack = _pack()
        pack["mcqs"].pop()
        with self.assertRaises(ValidationError):
            StudyPack.model_validate(pack)
        pack = _pack()
        pack["mcqs"].append(dict(pack["mcqs"][0]))
        with self.assertRaises(ValidationError):
            StudyPack.model_validate(pack)

    def test_mcq_options_answer_and_explanation_must_be_complete(self):
        for update in (
            {"answer": "E"},
            {"options": {"A": "One", "B": "Two", "C": "Three"}},
            {"explanation": "  "},
        ):
            with self.subTest(update=update):
                pack = _pack()
                pack["mcqs"][0].update(update)
                with self.assertRaises(ValidationError):
                    StudyPack.model_validate(pack)

    def test_short_answer_count_and_model_answer_are_required(self):
        pack = _pack()
        pack["short_questions"] = pack["short_questions"][:4]
        with self.assertRaises(ValidationError):
            StudyPack.model_validate(pack)
        pack = _pack()
        pack["short_questions"][0]["answer"] = " "
        with self.assertRaises(ValidationError):
            StudyPack.model_validate(pack)

    def test_summary_and_study_order_cannot_be_missing(self):
        for key in ("summary", "study_order"):
            pack = _pack()
            pack[key] = []
            with self.subTest(key=key), self.assertRaises(ValidationError):
                StudyPack.model_validate(pack)


if __name__ == "__main__":
    unittest.main()
