from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import math


def _validate_text(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty text.")


def _validate_nonnegative_number(name: str, value: float) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{name} must be a finite non-negative number.")


@dataclass
class TransactionInput:
    transaction_id: str
    sender_account: str
    receiver_account: str
    amount: float
    transaction_type: str
    sender_old_balance: float
    sender_new_balance: float
    receiver_old_balance: float
    receiver_new_balance: float
    step: int | None = None
    timestamp: datetime | None = None

    def __post_init__(self):
        for field_name in (
            "transaction_id",
            "sender_account",
            "receiver_account",
            "transaction_type"
        ):
            _validate_text(field_name, getattr(self, field_name))

        _validate_nonnegative_number("amount", self.amount)
        for field_name in (
            "sender_old_balance",
            "sender_new_balance",
            "receiver_old_balance",
            "receiver_new_balance"
        ):
            _validate_nonnegative_number(
                field_name,
                getattr(self, field_name)
            )

        if self.step is not None and (
            isinstance(self.step, bool)
            or not isinstance(self.step, int)
            or self.step < 0
        ):
            raise ValueError("step must be a non-negative integer.")
        if self.timestamp is not None and not isinstance(
            self.timestamp,
            datetime
        ):
            raise TypeError("timestamp must be a datetime.")
        if self.step is None and self.timestamp is None:
            raise ValueError("Provide either step or timestamp.")


@dataclass
class MLResult:
    fraud_probability: float
    prediction: int

    def __post_init__(self):
        if (
            isinstance(self.fraud_probability, bool)
            or not isinstance(self.fraud_probability, (int, float))
            or not math.isfinite(self.fraud_probability)
            or not 0 <= self.fraud_probability <= 1
        ):
            raise ValueError("fraud_probability must be between 0 and 1.")
        if isinstance(self.prediction, bool) or self.prediction not in (0, 1):
            raise ValueError("prediction must be 0 or 1.")


@dataclass
class DLResult:
    anomaly_score: float
    threshold: float
    is_anomaly: bool

    def __post_init__(self):
        _validate_nonnegative_number("anomaly_score", self.anomaly_score)
        _validate_nonnegative_number("threshold", self.threshold)
        if not isinstance(self.is_anomaly, bool):
            raise TypeError("is_anomaly must be a boolean.")


@dataclass
class GraphRiskResult:
    graph_risk_score: float | None
    risk_level: str
    risk_reasons: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.graph_risk_score is None:
            if self.risk_level != "UNKNOWN":
                raise ValueError(
                    "A missing graph score must have UNKNOWN risk level."
                )
        else:
            _validate_nonnegative_number(
                "graph_risk_score",
                self.graph_risk_score
            )
            if self.graph_risk_score > 100:
                raise ValueError("graph_risk_score cannot exceed 100.")
            if self.risk_level not in ("LOW", "MEDIUM", "HIGH"):
                raise ValueError("Invalid graph risk level.")
        if not isinstance(self.risk_reasons, list) or not all(
            isinstance(reason, str) and reason.strip()
            for reason in self.risk_reasons
        ):
            raise ValueError("risk_reasons must contain non-empty strings.")


@dataclass
class BehavioralResult:
    current_amount: float
    status: str
    baseline_sample_size: int
    historical_median: float | None
    deviation_ratio: float | None
    risk_level: str
    risk_reasons: list[str] = field(default_factory=list)

    def __post_init__(self):
        _validate_nonnegative_number("current_amount", self.current_amount)
        if self.status not in ("READY", "INSUFFICIENT_HISTORY"):
            raise ValueError("Invalid behavioral assessment status.")
        if (
            isinstance(self.baseline_sample_size, bool)
            or not isinstance(self.baseline_sample_size, int)
            or self.baseline_sample_size < 0
        ):
            raise ValueError("baseline_sample_size must be non-negative.")
        if self.historical_median is not None:
            _validate_nonnegative_number(
                "historical_median",
                self.historical_median
            )
        if self.deviation_ratio is not None:
            _validate_nonnegative_number(
                "deviation_ratio",
                self.deviation_ratio
            )
        if self.risk_level not in ("LOW", "MEDIUM", "HIGH", "UNKNOWN"):
            raise ValueError("Invalid behavioral risk level.")
        if not isinstance(self.risk_reasons, list) or not all(
            isinstance(reason, str) and reason.strip()
            for reason in self.risk_reasons
        ):
            raise ValueError("risk_reasons must contain non-empty strings.")
        if self.status == "READY" and (
            self.baseline_sample_size < 3
            or self.historical_median is None
            or self.historical_median <= 0
            or self.deviation_ratio is None
        ):
            raise ValueError("A ready behavioral result requires a baseline.")
        if self.status == "INSUFFICIENT_HISTORY" and self.risk_level != "UNKNOWN":
            raise ValueError("Insufficient history must have UNKNOWN risk.")


@dataclass
class TransactionVelocityResult:
    window_hours: int
    prior_sender_attempts: int
    prior_sender_amount: float
    prior_same_receiver_attempts: int
    prior_receiver_outgoing_attempts: int
    seconds_since_previous_sender_attempt: float | None

    def __post_init__(self):
        if (
            isinstance(self.window_hours, bool)
            or not isinstance(self.window_hours, int)
            or self.window_hours < 1
        ):
            raise ValueError("window_hours must be a positive integer.")
        for field_name in (
            "prior_sender_attempts",
            "prior_same_receiver_attempts",
            "prior_receiver_outgoing_attempts"
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer.")
        _validate_nonnegative_number(
            "prior_sender_amount",
            self.prior_sender_amount
        )
        if self.seconds_since_previous_sender_attempt is not None:
            _validate_nonnegative_number(
                "seconds_since_previous_sender_attempt",
                self.seconds_since_previous_sender_attempt
            )


@dataclass
class SourceReference:
    document: str
    page: int
    similarity: float

    def __post_init__(self):
        _validate_text("document", self.document)
        if (
            isinstance(self.page, bool)
            or not isinstance(self.page, int)
            or self.page < 1
        ):
            raise ValueError("page must be a positive integer.")
        if (
            isinstance(self.similarity, bool)
            or not isinstance(self.similarity, (int, float))
            or not math.isfinite(self.similarity)
            or not -1 <= self.similarity <= 1
        ):
            raise ValueError("similarity must be between -1 and 1.")


@dataclass
class RAGResult:
    evidence_found: bool
    findings: str
    sources: list[SourceReference] = field(default_factory=list)

    def __post_init__(self):
        if not isinstance(self.evidence_found, bool):
            raise TypeError("evidence_found must be a boolean.")
        _validate_text("findings", self.findings)
        if not isinstance(self.sources, list) or not all(
            isinstance(source, SourceReference)
            for source in self.sources
        ):
            raise TypeError("sources must contain SourceReference values.")
        if self.evidence_found and not self.sources:
            raise ValueError("Evidence found requires at least one source.")


@dataclass
class DecisionResult:
    transaction_id: str
    ml_result: MLResult | None
    dl_result: DLResult | None
    graph_result: GraphRiskResult | None
    rag_result: RAGResult | None
    final_risk_level: str
    risk_reasons: list[str]
    human_review_status: str
    assessment_complete: bool
    behavioral_result: BehavioralResult | None = None
    decision_status: str = "COMPLETE"
    assessment_path: str = "ENSEMBLE"
    missing_signals: list[str] = field(default_factory=list)
    velocity_result: TransactionVelocityResult | None = None

    def __post_init__(self):
        _validate_text("transaction_id", self.transaction_id)
        if self.ml_result is not None and not isinstance(self.ml_result, MLResult):
            raise TypeError("ml_result must be an MLResult or None.")
        if self.dl_result is not None and not isinstance(self.dl_result, DLResult):
            raise TypeError("dl_result must be a DLResult or None.")
        if self.graph_result is not None and not isinstance(
            self.graph_result,
            GraphRiskResult
        ):
            raise TypeError("graph_result must be a GraphRiskResult or None.")
        if self.behavioral_result is not None and not isinstance(
            self.behavioral_result,
            BehavioralResult
        ):
            raise TypeError(
                "behavioral_result must be a BehavioralResult or None."
            )
        if self.velocity_result is not None and not isinstance(
            self.velocity_result,
            TransactionVelocityResult
        ):
            raise TypeError(
                "velocity_result must be a TransactionVelocityResult or None."
            )
        if self.rag_result is not None and not isinstance(self.rag_result, RAGResult):
            raise TypeError("rag_result must be an RAGResult or None.")
        if self.final_risk_level not in (
            "LOW",
            "MEDIUM",
            "HIGH",
            "INCOMPLETE"
        ):
            raise ValueError("Invalid final risk level.")
        if not isinstance(self.risk_reasons, list) or not all(
            isinstance(reason, str) and reason.strip()
            for reason in self.risk_reasons
        ):
            raise ValueError("risk_reasons must contain non-empty strings.")
        if self.human_review_status not in (
            "REQUIRED",
            "PENDING",
            "NOT_REQUIRED"
        ):
            raise ValueError("Invalid human review status.")
        if not isinstance(self.assessment_complete, bool):
            raise TypeError("assessment_complete must be a boolean.")
        if self.decision_status not in (
            "COMPLETE",
            "FALLBACK",
            "INSUFFICIENT_EVIDENCE"
        ):
            raise ValueError("Invalid decision status.")
        if self.assessment_path not in ("ENSEMBLE", "FALLBACK"):
            raise ValueError("Invalid assessment path.")
        if not isinstance(self.missing_signals, list) or not all(
            isinstance(signal, str) and signal.strip()
            for signal in self.missing_signals
        ):
            raise ValueError("missing_signals must contain non-empty strings.")
        if self.assessment_complete and any(
            result is None
            for result in (
                self.ml_result,
                self.dl_result,
                self.graph_result
            )
        ):
            raise ValueError(
                "A complete assessment requires ML, DL, and graph results."
            )
        if self.assessment_complete and (
            self.decision_status != "COMPLETE"
            or self.assessment_path != "ENSEMBLE"
        ):
            raise ValueError("A complete assessment must use the ensemble path.")
        if not self.assessment_complete and self.decision_status == "COMPLETE":
            raise ValueError("An incomplete assessment cannot be complete.")
        if (
            not self.assessment_complete
            and self.final_risk_level == "LOW"
            and self.decision_status != "FALLBACK"
        ):
            raise ValueError(
                "An incomplete assessment can be LOW only through fallback."
            )
        if (
            self.decision_status == "FALLBACK"
            and self.assessment_path != "FALLBACK"
        ):
            raise ValueError("Fallback decisions must use the fallback path.")
        if (
            self.decision_status == "INSUFFICIENT_EVIDENCE"
            and self.final_risk_level == "LOW"
        ):
            raise ValueError(
                "Insufficient evidence cannot be assigned LOW risk."
            )
        if (
            not self.assessment_complete
            and self.human_review_status == "NOT_REQUIRED"
            and not (
                self.decision_status == "FALLBACK"
                and self.assessment_path == "FALLBACK"
                and self.final_risk_level == "LOW"
            )
        ):
            raise ValueError(
                "Only a low-risk fallback may skip review when signals are missing."
            )
