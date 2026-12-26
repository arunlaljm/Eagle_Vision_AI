
from ai_engine.rag.hybrid_retriever import HybridRetriever
from ai_engine.rag.llm_engine import LLMEngine

MIN_EVIDENCE_SIMILARITY = 0.55


class RAGPipeline:

    def __init__(self):
        print("\nInitializing RAG Pipeline...")
        self.retriever = HybridRetriever()
        print("RAG Pipeline initialized!")
        self.llm = LLMEngine()

    def build_context(self, retrieved_results):

        if not retrieved_results:
            return "No relevant information found in the available documents."

        context_parts = []

        for rank, result in enumerate(retrieved_results, start=1):

            source = result["source"]
            page = result["page"]
            text = result["text"]

            context = (
                f"[Source {rank}]\n"
                f"Document: {source}\n"
                f"Page: {page}\n"
                f"Content:\n{text}"
            )

            context_parts.append(context)

        return "\n\n".join(context_parts)

    def build_prompt(self, query, retrieved_results):

        context = self.build_context(retrieved_results)

        prompt = f"""
You are FinSight AI, a regulatory research assistant.

Answer the investigator's question using ONLY
the retrieved RBI document context.

STRICT RULES:

1. Use only facts explicitly supported by the context.
2. Never invent RBI rules or regulatory requirements.
3. Do not assume missing information.
4. If evidence is insufficient, clearly say so.
5. Do not expose internal reasoning or thinking.
6. Give a concise, structured answer.
7. Cite the exact source document and page number
   for every important regulatory claim.
8. Do not cite a source unless it supports the claim.

RESPONSE FORMAT:

Answer:
Provide a clear explanation.

Regulatory Requirements:
List only requirements supported by the context.

Sources:
Mention document name and page numbers.

Limitations:
Mention anything that could not be established
from the retrieved context.

INVESTIGATOR QUESTION:
{query}

RETRIEVED DOCUMENT CONTEXT:
{context}

FINAL ANSWER:
"""

        return prompt

    def run(self, query, top_k=5):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer.")

        print("\nProcessing investigator query...")

        retrieved_results = self.retriever.retrieve(
            query=query,
            top_k=top_k
        )

        context = self.build_context(retrieved_results)

        prompt = self.build_prompt(
            query,
            retrieved_results
        )

        return {
            "query": query,
            "retrieved_results": retrieved_results,
            "context": context,
            "prompt": prompt
        }

    def check_evidence(
        self,
        retrieved_results,
        min_similarity=MIN_EVIDENCE_SIMILARITY
    ):
        if not retrieved_results:
            return False

        relevant_results = [
            result
            for result in retrieved_results
            if result["similarity_score"] >= min_similarity
        ]

        return len(relevant_results) > 0

    def generate_answer(self, query, top_k=5):
        result = self.run(query, top_k)
        retrieved_results = result["retrieved_results"]
        has_evidence = self.check_evidence(retrieved_results)

        if not has_evidence:
            return {
                "query": query,
                "answer": (
                    "The available documents do not provide "
                    "sufficient evidence to answer this question."
                ),
                "sources": [],
                "evidence_found": False
            }

        answer = self.llm.generate_answer(result["prompt"])

        return {
            "query": query,
            "answer": answer,
            "sources": [
                {
                    "document": item["source"],
                    "page": item["page"],
                    "similarity": item["similarity_score"]
                }
                for item in retrieved_results
                if item["similarity_score"] >= MIN_EVIDENCE_SIMILARITY
            ],
            "evidence_found": True
        }