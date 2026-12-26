import joblib
import logging
import pandas as pd

from ai_engine.decision_engine.schemas import (
    DLResult,
    MLResult,
    TransactionInput
)
from ai_engine.dl.predict_anomaly import (
    MODEL_DIR as LSTM_MODEL_DIR,
    load_anomaly_detector,
    predict_sequence_anomaly
)
from ai_engine.ml.feature_engineering import create_features
from ai_engine.ml.feature_pipeline import prepare_live_transaction
from ai_engine.ml.predict import (
    get_deployed_model_version,
    load_trained_model,
    predict_transaction
)


LSTM_FEATURES = [
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "sender_balance_change",
    "amount_to_sender_balance"
]
SEQUENCE_LENGTH = 10
logger = logging.getLogger("eagle_vision.ai")
_MODEL_FAILURES = (
    EOFError,
    FileNotFoundError,
    ImportError,
    KeyError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError
)


class MLDLIntegration:

    def __init__(self):
        self.ml_model = None
        self.ml_version = "UNAVAILABLE"
        self.ml_status = "UNAVAILABLE"
        self.ml_status_reason = None
        self.lstm_model = None
        self.anomaly_threshold = None
        self.scaler = None
        self.dl_status = "UNAVAILABLE"
        self.dl_status_reason = None

        try:
            self.ml_model = load_trained_model()
            self.ml_version = get_deployed_model_version()
            self.ml_status = "READY"
        except _MODEL_FAILURES as error:
            self.ml_status = "FAILED"
            self.ml_status_reason = (
                f"XGBoost model unavailable ({type(error).__name__})."
            )
            logger.exception("XGBoost model could not be loaded.")

        try:
            self.lstm_model, self.anomaly_threshold = load_anomaly_detector()
            scaler_path = LSTM_MODEL_DIR / "lstm_scaler.pkl"
            if not scaler_path.exists():
                raise FileNotFoundError(
                    f"LSTM scaler not found: {scaler_path}"
                )
            self.scaler = joblib.load(scaler_path)
            self.dl_status = "READY"
        except _MODEL_FAILURES as error:
            self.lstm_model = None
            self.anomaly_threshold = None
            self.scaler = None
            self.dl_status = "FAILED"
            self.dl_status_reason = (
                f"LSTM model unavailable ({type(error).__name__})."
            )
            logger.exception("LSTM model or scaler could not be loaded.")

    @staticmethod
    def _transaction_row(transaction):
        if not isinstance(transaction, TransactionInput):
            raise TypeError("transaction must be a TransactionInput.")
        if transaction.step is None:
            raise ValueError(
                "A PaySim step is required for ML and LSTM inference."
            )

        return {
            "step": transaction.step,
            "type": transaction.transaction_type,
            "amount": transaction.amount,
            "nameOrig": transaction.sender_account,
            "oldbalanceOrg": transaction.sender_old_balance,
            "newbalanceOrig": transaction.sender_new_balance,
            "nameDest": transaction.receiver_account,
            "oldbalanceDest": transaction.receiver_old_balance,
            "newbalanceDest": transaction.receiver_new_balance
        }

    def _prepare_lstm_sequence(self, transaction, history):
        if not isinstance(history, (list, tuple)):
            raise TypeError("history must be a list or tuple of transactions.")

        rows = [self._transaction_row(item) for item in history]
        current_row = self._transaction_row(transaction)
        rows.append(current_row)

        if len(rows) < SEQUENCE_LENGTH:
            raise ValueError(
                f"LSTM inference requires at least "
                f"{SEQUENCE_LENGTH - 1} prior transactions."
            )
        if any(
            row["nameOrig"] != transaction.sender_account
            for row in rows
        ):
            raise ValueError(
                "LSTM history must contain transactions for the same sender."
            )

        rows.sort(key=lambda row: row["step"])
        feature_frame = create_features(pd.DataFrame(rows))
        sequence = feature_frame[LSTM_FEATURES].tail(
            SEQUENCE_LENGTH
        )
        scaled_sequence = self.scaler.transform(sequence)
        return scaled_sequence

    def predict(self, transaction, history):
        current_row = self._transaction_row(transaction)
        raw_frame = pd.DataFrame([current_row])
        if not isinstance(history, (list, tuple)):
            raise TypeError("history must be a list or tuple of transactions.")
        ml_result = None
        ml_status = self.ml_status
        ml_status_reason = self.ml_status_reason
        if self.ml_model is not None:
            try:
                live_features = prepare_live_transaction(raw_frame)
                ml_prediction = predict_transaction(
                    self.ml_model,
                    live_features
                )
                ml_result = MLResult(
                    fraud_probability=ml_prediction["risk_score"],
                    prediction=ml_prediction["prediction"]
                )
                ml_status = "READY"
                ml_status_reason = None
            except _MODEL_FAILURES as error:
                ml_status = "FAILED"
                ml_status_reason = (
                    f"XGBoost inference failed ({type(error).__name__})."
                )
                logger.exception(
                    "XGBoost inference failed for transaction %s",
                    transaction.transaction_id
                )

        dl_result = None
        dl_status = self.dl_status
        dl_status_reason = self.dl_status_reason
        if self.lstm_model is not None:
            if len(history) + 1 < SEQUENCE_LENGTH:
                dl_status = "WARMING_UP"
                dl_status_reason = (
                    f"LSTM inference requires {SEQUENCE_LENGTH - 1} prior "
                    "transactions from this sender."
                )
            else:
                try:
                    scaled_sequence = self._prepare_lstm_sequence(
                        transaction,
                        history
                    )
                    dl_prediction = predict_sequence_anomaly(
                        self.lstm_model,
                        self.anomaly_threshold,
                        scaled_sequence
                    )
                    dl_result = DLResult(
                        anomaly_score=dl_prediction["anomaly_score"],
                        threshold=dl_prediction["threshold"],
                        is_anomaly=dl_prediction["is_anomaly"]
                    )
                    dl_status = "READY"
                    dl_status_reason = None
                except _MODEL_FAILURES as error:
                    dl_status = "FAILED"
                    dl_status_reason = (
                        f"LSTM inference failed ({type(error).__name__})."
                    )
                    logger.exception(
                        "LSTM inference failed for transaction %s",
                        transaction.transaction_id
                    )

        return {
            "ml_result": ml_result,
            "ml_version": self.ml_version,
            "ml_status": ml_status,
            "ml_status_reason": ml_status_reason,
            "dl_result": dl_result,
            "dl_status": dl_status,
            "dl_status_reason": dl_status_reason
        }
