
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.llm_engine import LLMEngine

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== FIN SIGHT LLM TEST ==========")

llm = LLMEngine()

prompt = """
You are FinSight AI.

Explain what Customer Identification Procedure (CIP)
means in simple language.

Keep your answer within 100 words.
"""

answer = llm.generate_answer(prompt)

assert answer, "LLM returned an empty response!"

print("\nGenerated Answer:")
print(answer)

print("\n========== TEST SUMMARY ==========")
print("Ollama connection: PASSED")
print("Model inference: PASSED")
print("Response generation: PASSED")

print("\nAll LLM tests passed!")
