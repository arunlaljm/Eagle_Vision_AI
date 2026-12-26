import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.rag_pipeline import RAGPipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== EVIDENCE DETECTION TEST ==========")

pipeline = RAGPipeline()

# Test 1: Relevant retrieved evidence
relevant_results = [
    {"similarity_score": 0.62},
    {"similarity_score": 0.55}
]
assert pipeline.check_evidence(relevant_results)
print("Relevant evidence detection: PASSED")

# Test 2: Weak retrieved evidence
weak_results = [
    {"similarity_score": 0.20},
    {"similarity_score": 0.15}
]
assert not pipeline.check_evidence(weak_results)
print("Weak evidence detection: PASSED")

# Test 3: Empty results
assert not pipeline.check_evidence([])
print("Empty evidence detection: PASSED")

print("\nAll evidence detection tests passed!")
