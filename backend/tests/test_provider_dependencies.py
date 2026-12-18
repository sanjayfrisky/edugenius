"""Ensure the backend's optional Mistral adapter can be imported."""

import unittest


class ProviderDependencyTests(unittest.TestCase):
    def test_langchain_mistralai_adapter_imports(self):
        from langchain_mistralai import ChatMistralAI

        self.assertTrue(callable(ChatMistralAI))


if __name__ == "__main__":
    unittest.main()
