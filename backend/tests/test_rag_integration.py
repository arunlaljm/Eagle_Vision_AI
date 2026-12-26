import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.decision_engine.rag_integration import (
    RAGInvestigationIntegration
)
from ai_engine.decision_engine.schemas import (
    DLResult,
    GraphRiskResult,
    MLResult,
    TransactionInput
)


def main():
    transaction = TransactionInput(
        transaction_id="txn-rag-001",
        sender_account="account-a",
        receiver_account="account-b",
        amount=500.0,
        transaction_type="CASH_OUT",
        step=10,
        sender_old_balance=1000.0,
        sender_new_balance=500.0,
        receiver_old_balance=0.0,
        receiver_new_balance=500.0
    )
    ml_result = MLResult(fraud_probability=0.82, prediction=1)
    dl_result = DLResult(
        anomaly_score=2.1,
        threshold=1.2,
        is_anomaly=True
    )
    graph_result = GraphRiskResult(
        graph_risk_score=70,
        risk_level="HIGH",
        risk_reasons=["Rapid money flow detected."]
    )
    reasons = [
        "High ML fraud probability.",
        "LSTM anomaly detected.",
        "Graph analysis detected a rapid flow."
    ]

    integration = RAGInvestigationIntegration()
    query = integration.build_investigation_query(
        transaction,
        ml_result,
        dl_result,
        graph_result,
        reasons
    )
    assert "RBI" in query
    assert "early warning signals" in query
    print("Investigation query generation: PASSED")

    result = integration.investigate(
        transaction,
        ml_result,
        dl_result,
        graph_result,
        reasons
    )
    rag_result = result["rag_result"]
    assert rag_result.evidence_found
    print("Hybrid evidence retrieval: PASSED")
    print("Evidence validation: PASSED")

    assert rag_result.findings.strip()
    print("LLM findings generation: PASSED")

    assert rag_result.sources
    assert all(source.document and source.page > 0 for source in rag_result.sources)
    print("Source tracking: PASSED")
    print("RAG integration: PASSED")


if __name__ == "__main__":
    main()
