
import ollama
import json
import os
from urllib.request import urlopen
from urllib.error import URLError


class LLMEngine:

    def __init__(self, model_name="finsight-llm"):

        self.model_name = model_name
        self.ollama_base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434"
        ).rstrip("/")
        self.client = ollama.Client(host=self.ollama_base_url)

        print("\nInitializing FinSight LLM...")

        # Verify Ollama connection and model availability
        try:
            with urlopen(
                f"{self.ollama_base_url}/api/tags",
                timeout=1.5
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise RuntimeError(
                "Local Ollama service is unavailable."
            ) from error

        available_models = [
            model.get("name") or model.get("model") or ""
            for model in payload.get("models", [])
        ]

        if not any(
            self.model_name in name
            for name in available_models
        ):
            raise RuntimeError(
                f"Model '{self.model_name}' not found. "
                "Check Ollama model installation."
            )

        print("LLM initialized successfully!")

    def generate_answer(self, prompt):
        import json

        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty!")

        system_instruction = (
            "You are FinSight AI, a professional regulatory research "
            "assistant. Return only a concise final answer as the requested "
            "JSON object. Do not describe analysis, provide step-by-step "
            "reasoning, or repeat the question. Use only supplied regulatory "
            "evidence, never invent requirements, and cite document names "
            "and page numbers. Keep the answer to 2-3 sentences, include at "
            "most three concise regulatory requirements, list relevant sources, "
            "and keep the complete response under 250 words."
        )
        response_format = {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "regulatory_requirements": {
                    "type": "array",
                    "maxItems": 3,
                    "items": {"type": "string"}
                },
                "sources": {
                    "type": "array",
                    "maxItems": 5,
                    "items": {"type": "string"}
                },
                "limitations": {"type": "string"}
            },
            "required": [
                "answer",
                "regulatory_requirements",
                "sources",
                "limitations"
            ],
            "additionalProperties": False
        }

        response = self.client.generate(
            model=self.model_name,
            prompt=f"/no_think\n{prompt}",
            system=system_instruction,
            think=False,
            format=response_format,
            options={
                "temperature": 0.1,
                "num_predict": 800,
                "num_ctx": 4096
            }
        )

        answer = json.loads(response.response)
        if not answer["answer"].strip():
            raise RuntimeError("Ollama returned an empty answer.")

        requirements = "\n".join(
            f"{index}. {requirement}"
            for index, requirement in enumerate(
                answer["regulatory_requirements"],
                start=1
            )
        ) or "No specific requirements established from the context."
        sources = "\n".join(
            f"- {source}" for source in answer["sources"]
        ) or "No sources returned."

        formatted_answer = (
            f"Answer:\n{answer['answer'].strip()}\n\n"
            f"Regulatory Requirements:\n{requirements}\n\n"
            f"Sources:\n{sources}\n\n"
            f"Limitations:\n{answer['limitations'].strip()}"
        )

        if len(formatted_answer.split()) > 250:
            raise RuntimeError(
                "Ollama response exceeded the 250-word limit."
            )

        return formatted_answer
