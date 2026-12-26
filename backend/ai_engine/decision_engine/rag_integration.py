from ai_engine.decision_engine.schemas import (
    DLResult,
    GraphRiskResult,
    MLResult,
    RAGResult,
    SourceReference,
    TransactionInput
)
from ai_engine.rag.rag_pipeline import RAGPipeline


class RAGInvestigationIntegration:

    def __init__(self, rag_pipeline=None):
        self.rag_pipeline = (
            rag_pipeline if rag_pipeline is not None else RAGPipeline()
        )

    @staticmethod
    def build_investigation_query(
        transaction,
        ml_result,
        dl_result,
        graph_result,
        risk_reasons
    ):
        if not isinstance(transaction, TransactionInput):
            raise TypeError("transaction must be a TransactionInput.")
        if not isinstance(ml_result, MLResult):
            raise TypeError("ml_result must be an MLResult.")
        if not isinstance(dl_result, DLResult):
            raise TypeError("dl_result must be a DLResult.")
        if not isinstance(graph_result, GraphRiskResult):
            raise TypeError("graph_result must be a GraphRiskResult.")
        if not isinstance(risk_reasons, list) or not all(
            isinstance(reason, str) and reason.strip()
            for reason in risk_reasons
        ):
            raise ValueError("risk_reasons must be a list of non-empty text.")

        topics = [
            "RBI customer due diligence",
            f"{transaction.transaction_type} transaction identification"
        ]
        if (
            ml_result.fraud_probability >= 0.5
            or dl_result.is_anomaly
            or graph_result.risk_level in ("MEDIUM", "HIGH")
        ):
            topics.extend([
                "fraud risk management",
                "early warning signals",
                "red flagging of accounts"
            ])
        if graph_result.risk_reasons:
            topics.append("rapid money flows and transaction cycles")

        findings = "; ".join(risk_reasons[:5])
        return (
            "What RBI regulatory requirements apply to "
            + ", ".join(topics)
            + (f" given these risk findings: {findings}?" if findings else "?")
        )

    def investigate(
        self,
        transaction,
        ml_result,
        dl_result,
        graph_result,
        risk_reasons,
        top_k=5
    ):
        query = self.build_investigation_query(
            transaction,
            ml_result,
            dl_result,
            graph_result,
            risk_reasons
        )
        result = self.rag_pipeline.generate_answer(query, top_k=top_k)

        rag_result = RAGResult(
            evidence_found=result["evidence_found"],
            findings=result["answer"],
            sources=[
                SourceReference(
                    document=source["document"],
                    page=source["page"],
                    similarity=source["similarity"]
                )
                for source in result["sources"]
            ]
        )
        return {
            "investigation_query": query,
            "rag_result": rag_result
        }
