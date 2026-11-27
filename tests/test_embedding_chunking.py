"""
tests/test_embedding_chunking.py — Unit tests for text chunking, composition, and model config.
"""

import unittest
from config import settings
from services.embedding_service import build_paper_text, chunk_text


class TestEmbeddingAndChunking(unittest.TestCase):
    def test_embedding_model_configuration(self):
        """Verify mandatory Sentence Transformer model and 384 dimensions."""
        self.assertEqual(
            settings.embedding_model,
            "sentence-transformers/all-MiniLM-L6-v2",
        )
        self.assertEqual(settings.vector_size, 384)

    def test_build_paper_text_with_title_and_abstract(self):
        title = "Attention Is All You Need"
        abstract = "The dominant sequence transduction models are based on RNNs."
        result = build_paper_text(title, abstract)
        self.assertIn("Title: Attention Is All You Need", result)
        self.assertIn("Abstract: The dominant sequence", result)

    def test_build_paper_text_title_only(self):
        title = "Graph Neural Networks: A Review"
        result = build_paper_text(title, None)
        self.assertEqual(result, "Title: Graph Neural Networks: A Review")

    def test_build_paper_text_empty_abstract(self):
        title = "Self-Supervised Learning"
        result = build_paper_text(title, "   ")
        self.assertEqual(result, "Title: Self-Supervised Learning")

    def test_chunk_text_empty(self):
        self.assertEqual(chunk_text(""), [])
        self.assertEqual(chunk_text("   "), [])

    def test_chunk_text_short_text_single_chunk(self):
        text = "Deep learning is a subset of machine learning based on neural networks."
        chunks = chunk_text(text, chunk_size=50)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0], text)

    def test_chunk_text_multiple_overlapping_chunks(self):
        words = [f"word_{i}" for i in range(120)]
        text = " ".join(words)
        chunks = chunk_text(text, chunk_size=50, overlap=10)
        self.assertGreater(len(chunks), 2)
        # Check first chunk length
        self.assertEqual(len(chunks[0].split()), 50)
        # Check second chunk starts with the overlapped words
        first_chunk_end = chunks[0].split()[-10:]
        second_chunk_start = chunks[1].split()[:10]
        self.assertEqual(first_chunk_end, second_chunk_start)


if __name__ == "__main__":
    unittest.main()
