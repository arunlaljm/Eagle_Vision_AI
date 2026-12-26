import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pymupdf

from ai_engine.rag.document_ingestion import ingest_all_documents
from ai_engine.rag.document_loader import load_pdf_document
from ai_engine.rag.rag_pipeline import RAGPipeline
from ai_engine.rag.report_generator import generate_investigation_report
from ai_engine.rag.vector_store import load_vector_store


class EmptyRetriever:
    def retrieve(self, query, top_k):
        return []


class RelevantRetriever:
    def retrieve(self, query, top_k):
        return [{
            "chunk_id": 1,
            "source": "RBI_KYC_Directions_2025.PDF",
            "page": 24,
            "text": "Customer identity requirements.",
            "similarity_score": 0.9
        }]


class FailingLLM:
    def generate_answer(self, prompt):
        raise RuntimeError("LLM service unavailable")


class RAGErrorHandlingTests(unittest.TestCase):

    def test_empty_query(self):
        pipeline = RAGPipeline.__new__(RAGPipeline)
        pipeline.retriever = EmptyRetriever()
        with self.assertRaisesRegex(ValueError, "query"):
            pipeline.run("   ")

    def test_invalid_pdf(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.pdf"
            path.write_text("not a PDF", encoding="utf-8")
            with self.assertRaises(pymupdf.FileDataError):
                load_pdf_document(path)

    def test_missing_documents(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_directory = Path(directory) / "missing"
            with patch(
                "ai_engine.rag.document_ingestion.DOCUMENT_DIR",
                missing_directory
            ):
                with self.assertRaises(FileNotFoundError):
                    ingest_all_documents()

            empty_directory = Path(directory) / "empty"
            empty_directory.mkdir()
            with patch(
                "ai_engine.rag.document_ingestion.DOCUMENT_DIR",
                empty_directory
            ):
                with self.assertRaisesRegex(FileNotFoundError, "No PDF"):
                    ingest_all_documents()

    def test_missing_index(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "ai_engine.rag.vector_store.EMBEDDING_DIR",
                Path(directory)
            ):
                with self.assertRaises(FileNotFoundError):
                    load_vector_store()

    def test_empty_retrieval(self):
        pipeline = RAGPipeline.__new__(RAGPipeline)
        pipeline.retriever = EmptyRetriever()
        pipeline.llm = FailingLLM()
        result = pipeline.generate_answer("unmatched query")
        self.assertFalse(result["evidence_found"])
        self.assertEqual(result["sources"], [])

    def test_llm_failure_is_propagated(self):
        pipeline = RAGPipeline.__new__(RAGPipeline)
        pipeline.retriever = RelevantRetriever()
        pipeline.llm = FailingLLM()
        with self.assertRaisesRegex(RuntimeError, "LLM service unavailable"):
            pipeline.generate_answer("customer identity")

    def test_invalid_report(self):
        with self.assertRaisesRegex(ValueError, "query"):
            generate_investigation_report({})


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        RAGErrorHandlingTests
    )
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)

    print("Empty query validation: PASSED")
    print("Invalid PDF handling: PASSED")
    print("Missing document handling: PASSED")
    print("Missing index handling: PASSED")
    print("Empty retrieval handling: PASSED")
    print("LLM error propagation: PASSED")
    print("Invalid report handling: PASSED")


if __name__ == "__main__":
    main()
