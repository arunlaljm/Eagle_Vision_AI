
import sys
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TEST_DIR.parent
for project_root in (TEST_DIR, BACKEND_DIR, BACKEND_DIR.parent):
    root_string = str(project_root)
    if root_string not in sys.path:
        sys.path.insert(0, root_string)

from ai_engine.rag.rag_pipeline import RAGPipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


print("\n========== RAG PIPELINE TEST ==========")

pipeline = RAGPipeline()

query = "How should a bank verify customer identity?"

result = pipeline.run(
    query=query,
    top_k=5
)

# Test 1: Query
assert result["query"] == query
print("\nQuery processing: PASSED")

# Test 2: Retrieved documents
assert len(result["retrieved_results"]) > 0
print("Document retrieval: PASSED")

# Test 3: Context generation
assert len(result["context"]) > 0
assert "RBI_KYC_Directions_2025" in result["context"]
print("Context generation: PASSED")

# Test 4: Prompt generation
assert "INVESTIGATOR QUESTION" in result["prompt"]
assert "RETRIEVED DOCUMENT CONTEXT" in result["prompt"]
print("Prompt generation: PASSED")

# Test 5: Source references
assert "Page:" in result["context"]
print("Source reference generation: PASSED")

print("\n========== PIPELINE OUTPUT ==========")

print("\nInvestigator Query:")
print(result["query"])

print("\nGenerated Context:")
print(result["context"][:1500])

print("\nGenerated Prompt:")
print(result["prompt"][:2000])

print("\n========== TEST SUMMARY ==========")
print("All RAG Pipeline tests passed!")
