import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.decision_engine.schemas import (
    DecisionResult,
    DLResult,
    GraphRiskResult,
    MLResult,
    RAGResult,
    SourceReference,
    TransactionInput
)


def main():
    transaction = TransactionInput(
        transaction_id="txn-001",
        sender_account="account-a",
        receiver_account="account-b",
        amount=125.50,
        transaction_type="TRANSFER",
        step=10,
        sender_old_balance=500.0,
        sender_new_balance=374.5,
        receiver_old_balance=0.0,
        receiver_new_balance=125.5,
        timestamp=datetime.now(timezone.utc)
    )
    assert transaction.transaction_id == "txn-001"
    print("Transaction input validation: PASSED")

    ml_result = MLResult(fraud_probability=0.72, prediction=1)
    assert 0 <= ml_result.fraud_probability <= 1
    print("ML result schema: PASSED")

    dl_result = DLResult(
        anomaly_score=2.3,
        threshold=1.5,
        is_anomaly=True
    )
    assert dl_result.anomaly_score > dl_result.threshold
    print("DL result schema: PASSED")

    graph_result = GraphRiskResult(
        graph_risk_score=70,
        risk_level="HIGH",
        risk_reasons=["Account participates in a rapid flow."]
    )
    assert graph_result.graph_risk_score <= 100
    print("Graph result schema: PASSED")

    rag_result = RAGResult(
        evidence_found=True,
        findings="Evidence was retrieved.",
        sources=[
            SourceReference(
                document="RBI_Fraud_Risk_Management_2026.PDF",
                page=9,
                similarity=0.65
            )
        ]
    )
    assert rag_result.sources[0].page == 9
    print("RAG result schema: PASSED")

    decision = DecisionResult(
        transaction_id=transaction.transaction_id,
        ml_result=ml_result,
        dl_result=dl_result,
        graph_result=graph_result,
        rag_result=rag_result,
        final_risk_level="HIGH",
        risk_reasons=["High ML risk and strong graph signals."],
        human_review_status="REQUIRED",
        assessment_complete=True
    )
    assert decision.assessment_complete
    print("Final output schema: PASSED")


if __name__ == "__main__":
    main()
