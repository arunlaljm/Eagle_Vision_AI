import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.decision_engine.ml_dl_integration import MLDLIntegration
from ai_engine.decision_engine.schemas import TransactionInput


def build_transaction(index, step, amount, old_balance, transaction_type="CASH_OUT"):
    return TransactionInput(
        transaction_id=f"txn-{index}",
        sender_account="account-100",
        receiver_account="merchant-200",
        amount=amount,
        transaction_type=transaction_type,
        step=step,
        sender_old_balance=old_balance,
        sender_new_balance=old_balance - amount,
        receiver_old_balance=0.0,
        receiver_new_balance=amount
    )


def main():
    integration = MLDLIntegration()
    print("XGBoost model loading: PASSED")
    print("LSTM model loading: PASSED")

    history = [
        build_transaction(index, index, 100 + index * 10, 5000 + index * 500)
        for index in range(1, 10)
    ]
    current = build_transaction(
        10,
        10,
        200.0,
        10000.0,
        transaction_type="TRANSFER"
    )
    result = integration.predict(current, history)

    assert 0.0 <= result["ml_result"].fraud_probability <= 1.0
    print("XGBoost prediction: PASSED")

    dl_result = result["dl_result"]
    assert dl_result.anomaly_score >= 0
    assert dl_result.threshold == integration.anomaly_threshold
    assert dl_result.is_anomaly == (
        dl_result.anomaly_score > dl_result.threshold
    )
    print("LSTM anomaly prediction: PASSED")
    print("ML + DL integration: PASSED")
    print("ML fraud probability:", result["ml_result"].fraud_probability)
    print("DL reconstruction error:", dl_result.anomaly_score)
    print("Calibrated anomaly threshold:", dl_result.threshold)

    warming_up = integration.predict(current, history[:8])
    assert 0.0 <= warming_up["ml_result"].fraud_probability <= 1.0
    assert warming_up["dl_result"] is None
    assert warming_up["dl_status"] == "WARMING_UP"
    print("Insufficient LSTM history status: PASSED")


if __name__ == "__main__":
    main()
