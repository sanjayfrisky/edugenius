"""Structured response JSON parser reliability tests."""

import json
import unittest

from backend.utils.json_parser import parse_json_response


class JsonParserTests(unittest.TestCase):
    def test_unicode_and_bom_are_preserved(self):
        payload = {"summary": ["Café, 東京, and 🧬"]}
        self.assertEqual(parse_json_response("\ufeff" + json.dumps(payload, ensure_ascii=False)), payload)

    def test_standard_json_code_fence_is_supported(self):
        self.assertEqual(parse_json_response('```json\n{"ok": true}\n```'), {"ok": True})

    def test_malformed_and_truncated_json_are_rejected_without_partial_recovery(self):
        for raw in ('{"summary": ["unfinished]}', '{"summary": []'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "Invalid or incomplete JSON"):
                parse_json_response(raw)

    def test_malformed_fence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Malformed Markdown code fence"):
            parse_json_response('```json\n{"ok": true}')

    def test_top_level_array_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "top level"):
            parse_json_response('[{"ok": true}]')


if __name__ == "__main__":
    unittest.main()
