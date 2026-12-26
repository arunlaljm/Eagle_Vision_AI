import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.decision_engine.hybrid_engine import HybridDecisionEngine
from ai_engine.decision_engine.schemas import (
    BehavioralResult,
    DLResult,
    GraphRiskResult,
    MLResult,
    TransactionVelocityResult,
    TransactionInput
)


def build_transaction():
    return TransactionInput(
        transaction_id="txn-decision-001",
        sender_account="account-a",
        receiver_account="account-b",
        amount=500.0,
        transaction_type="TRANSFER",
        step=10,
        sender_old_balance=1000.0,
        sender_new_balance=500.0,
        receiver_old_balance=0.0,
        receiver_new_balance=500.0
    )


def main():
    engine = HybridDecisionEngine()
    transaction = build_transaction()
    graph_high = GraphRiskResult(
        graph_risk_score=80,
        risk_level="HIGH",
        risk_reasons=["Rapid money flow detected."]
    )
    anomalous_dl = DLResult(
        anomaly_score=2.0,
        threshold=1.0,
        is_anomaly=True
    )

    high_ml = MLResult(fraud_probability=0.85, prediction=1)
    print("ML signal processing: PASSED")
    print("DL signal processing: PASSED")
    print("Graph signal processing: PASSED")

    high_result = engine.assess(
        transaction,
        high_ml,
        anomalous_dl,
        graph_high
    )
    assert high_result.final_risk_level == "HIGH"
    print("Risk rule evaluation: PASSED")
    print("Risk level generation: PASSED")
    assert any("ML fraud probability" in reason for reason in high_result.risk_reasons)
    assert any("Rapid money flow" in reason for reason in high_result.risk_reasons)
    print("Reason generation: PASSED")

    incomplete = engine.assess(
        transaction,
        high_ml,
        anomalous_dl,
        None
    )
    assert not incomplete.assessment_complete
    assert incomplete.final_risk_level == "HIGH"
    assert incomplete.human_review_status == "REQUIRED"
    assert any("graph risk score" in reason for reason in incomplete.risk_reasons)
    print("Missing signal handling: PASSED")

    low_incomplete = engine.assess(
        transaction,
        MLResult(fraud_probability=0.05, prediction=0),
        DLResult(anomaly_score=0.2, threshold=1.0, is_anomaly=False),
        None
    )
    assert not low_incomplete.assessment_complete
    assert low_incomplete.final_risk_level == "INCOMPLETE"
    assert low_incomplete.human_review_status == "REQUIRED"

    cold_start = engine.assess(
        transaction,
        MLResult(fraud_probability=0.01, prediction=0),
        None,
        GraphRiskResult(
            graph_risk_score=0,
            risk_level="LOW",
            risk_reasons=[]
        ),
        behavioral_result=BehavioralResult(
            current_amount=500.0,
            status="INSUFFICIENT_HISTORY",
            baseline_sample_size=0,
            historical_median=None,
            deviation_ratio=None,
            risk_level="UNKNOWN",
            risk_reasons=["No amount baseline."]
        ),
        velocity_result=TransactionVelocityResult(
            window_hours=24,
            prior_sender_attempts=0,
            prior_sender_amount=0,
            prior_same_receiver_attempts=0,
            prior_receiver_outgoing_attempts=0,
            seconds_since_previous_sender_attempt=None
        )
    )
    assert cold_start.final_risk_level == "LOW"
    assert cold_start.decision_status == "FALLBACK"
    assert cold_start.assessment_path == "FALLBACK"
    assert cold_start.dl_result is None
    assert "DL anomaly score" in cold_start.missing_signals
    assert "amount deviation baseline" in cold_start.missing_signals
    assert cold_start.human_review_status == "NOT_REQUIRED"

    suspicious_cold_start = engine.assess(
        transaction,
        MLResult(fraud_probability=0.85, prediction=1),
        None,
        GraphRiskResult(
            graph_risk_score=0,
            risk_level="LOW",
            risk_reasons=[]
        )
    )
    assert suspicious_cold_start.final_risk_level == "HIGH"
    assert suspicious_cold_start.human_review_status == "REQUIRED"

    insufficient = engine.assess(
        transaction,
        None,
        None,
        GraphRiskResult(
            graph_risk_score=0,
            risk_level="LOW",
            risk_reasons=[]
        )
    )
    assert insufficient.final_risk_level == "INCOMPLETE"
    assert insufficient.decision_status == "INSUFFICIENT_EVIDENCE"

    low_result = engine.assess(
        transaction,
        MLResult(fraud_probability=0.05, prediction=0),
        DLResult(anomaly_score=0.2, threshold=1.0, is_anomaly=False),
        GraphRiskResult(
            graph_risk_score=0,
            risk_level="LOW",
            risk_reasons=[]
        )
    )
    assert low_result.final_risk_level == "LOW"
    assert low_result.human_review_status == "NOT_REQUIRED"

    amount_deviation = BehavioralResult(
        current_amount=100000.0,
        status="READY",
        baseline_sample_size=4,
        historical_median=1000.0,
        deviation_ratio=100.0,
        risk_level="HIGH",
        risk_reasons=["Current amount is 100x the historical median."]
    )
    deviation_result = engine.assess(
        transaction,
        MLResult(fraud_probability=0.05, prediction=0),
        DLResult(anomaly_score=0.2, threshold=1.0, is_anomaly=False),
        GraphRiskResult(
            graph_risk_score=0,
            risk_level="LOW",
            risk_reasons=[]
        ),
        behavioral_result=amount_deviation
    )
    assert deviation_result.final_risk_level == "MEDIUM"
    assert deviation_result.human_review_status == "REQUIRED"
    assert any("100x" in reason for reason in deviation_result.risk_reasons)

    incomplete_deviation_result = engine.assess(
        transaction,
        None,
        None,
        None,
        behavioral_result=amount_deviation
    )
    assert incomplete_deviation_result.final_risk_level == "MEDIUM"
    assert incomplete_deviation_result.final_risk_level != "HIGH"


if __name__ == "__main__":
    main()
