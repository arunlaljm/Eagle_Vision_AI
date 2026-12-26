from ai_engine.decision_engine.schemas import (
    BehavioralResult,
    DecisionResult,
    DLResult,
    GraphRiskResult,
    MLResult,
    RAGResult,
    TransactionVelocityResult,
    TransactionInput
)


class HybridDecisionEngine:
    """Apply explicit risk rules without averaging unlike model signals."""

    def __init__(
        self,
        high_ml_threshold=0.8,
        moderate_ml_threshold=0.5,
        high_graph_threshold=60.0,
        moderate_graph_threshold=30.0
    ):
        self.high_ml_threshold = high_ml_threshold
        self.moderate_ml_threshold = moderate_ml_threshold
        self.high_graph_threshold = high_graph_threshold
        self.moderate_graph_threshold = moderate_graph_threshold

    def assess(
        self,
        transaction,
        ml_result,
        dl_result,
        graph_result,
        rag_result=None,
        behavioral_result=None,
        velocity_result=None
    ):
        if not isinstance(transaction, TransactionInput):
            raise TypeError("transaction must be a TransactionInput.")
        if ml_result is not None and not isinstance(ml_result, MLResult):
            raise TypeError("ml_result must be an MLResult or None.")
        if dl_result is not None and not isinstance(dl_result, DLResult):
            raise TypeError("dl_result must be a DLResult or None.")
        if graph_result is not None and not isinstance(
            graph_result,
            GraphRiskResult
        ):
            raise TypeError("graph_result must be a GraphRiskResult or None.")
        if rag_result is not None and not isinstance(rag_result, RAGResult):
            raise TypeError("rag_result must be an RAGResult or None.")
        if behavioral_result is not None and not isinstance(
            behavioral_result,
            BehavioralResult
        ):
            raise TypeError(
                "behavioral_result must be a BehavioralResult or None."
            )
        if velocity_result is not None and not isinstance(
            velocity_result,
            TransactionVelocityResult
        ):
            raise TypeError(
                "velocity_result must be a TransactionVelocityResult or None."
            )

        missing_signals = []
        if ml_result is None:
            missing_signals.append("ML fraud probability")
        if dl_result is None:
            missing_signals.append("DL anomaly score")
        if graph_result is None or graph_result.graph_risk_score is None:
            missing_signals.append("graph risk score")
        if behavioral_result is None:
            missing_signals.append("amount deviation baseline")
        elif behavioral_result.status == "INSUFFICIENT_HISTORY":
            missing_signals.append("amount deviation baseline")

        missing_model_signals = [
            signal
            for signal in missing_signals
            if signal != "amount deviation baseline"
        ]
        if missing_model_signals:
            reasons = [
                f"Assessment incomplete: missing {signal}."
                for signal in missing_model_signals
            ]
            if "amount deviation baseline" in missing_signals:
                reasons.append(
                    "Amount deviation is unavailable because the sender "
                    "history is insufficient; it is treated as unknown."
                )
            if behavioral_result is not None:
                reasons.extend(behavioral_result.risk_reasons)
            if velocity_result is not None:
                reasons.extend(self._velocity_reasons(velocity_result))

            ml_probability = (
                ml_result.fraud_probability if ml_result is not None else None
            )
            graph_score = (
                graph_result.graph_risk_score
                if graph_result is not None
                else None
            )
            high_priority = (
                ml_probability is not None
                and ml_probability >= self.high_ml_threshold
            ) or (
                graph_score is not None
                and graph_score >= self.high_graph_threshold
            ) or (
                ml_probability is not None
                and ml_probability >= self.moderate_ml_threshold
                and dl_result is not None
                and dl_result.is_anomaly
            )
            medium_priority = (
                ml_probability is not None
                and ml_probability >= self.moderate_ml_threshold
            ) or (
                dl_result is not None
                and dl_result.is_anomaly
            ) or (
                graph_score is not None
                and graph_score >= self.moderate_graph_threshold
            ) or (
                behavioral_result is not None
                and behavioral_result.status == "READY"
                and behavioral_result.risk_level in {"MEDIUM", "HIGH"}
            )
            fallback_low = (
                ml_probability is not None
                and graph_score is not None
                and ml_probability < self.moderate_ml_threshold
                and graph_score < self.moderate_graph_threshold
                and (dl_result is None or not dl_result.is_anomaly)
                and (
                    behavioral_result is None
                    or behavioral_result.status != "READY"
                    or behavioral_result.risk_level == "LOW"
                )
            )
            risk_level = (
                "HIGH" if high_priority
                else "MEDIUM" if medium_priority
                else "LOW" if fallback_low
                else "INCOMPLETE"
            )
            decision_status = (
                "FALLBACK"
                if risk_level in {"HIGH", "MEDIUM", "LOW"}
                else "INSUFFICIENT_EVIDENCE"
            )
            if high_priority:
                reasons.append(
                    "Available signals crossed an existing configured high-risk threshold."
                )
            elif medium_priority:
                reasons.append(
                    "Available signals crossed an existing configured review threshold."
                )
            elif fallback_low:
                reasons.append(
                    "Fallback decision: available XGBoost and graph scores "
                    "are below their existing review thresholds; missing "
                    "signals remain unknown and were not replaced."
                )
            else:
                reasons.append(
                    "Available evidence is insufficient for a safe "
                    "automatic decision; human review is required."
                )

            return DecisionResult(
                transaction_id=transaction.transaction_id,
                ml_result=ml_result,
                dl_result=dl_result,
                graph_result=graph_result,
                rag_result=rag_result,
                final_risk_level=risk_level,
                risk_reasons=reasons,
                human_review_status=(
                    "NOT_REQUIRED" if fallback_low else "REQUIRED"
                ),
                assessment_complete=False,
                behavioral_result=behavioral_result,
                decision_status=decision_status,
                assessment_path="FALLBACK",
                missing_signals=missing_signals,
                velocity_result=velocity_result
            )

        reasons = []
        if velocity_result is not None:
            reasons.extend(self._velocity_reasons(velocity_result))
        ml_probability = ml_result.fraud_probability
        graph_score = graph_result.graph_risk_score

        if ml_probability >= self.high_ml_threshold:
            reasons.append(
                f"High ML fraud probability ({ml_probability:.3f})."
            )
        elif ml_probability >= self.moderate_ml_threshold:
            reasons.append(
                f"Moderate ML fraud probability ({ml_probability:.3f})."
            )
        else:
            reasons.append(
                f"Low ML fraud probability ({ml_probability:.3f})."
            )

        if dl_result.is_anomaly:
            reasons.append(
                "LSTM reconstruction error "
                f"({dl_result.anomaly_score:.4f}) exceeds the calibrated "
                f"threshold ({dl_result.threshold:.4f})."
            )
        else:
            reasons.append(
                "LSTM reconstruction error is within the calibrated threshold."
            )

        reasons.append(
            f"Graph heuristic risk score is {graph_score:.1f}/100 "
            f"({graph_result.risk_level})."
        )
        reasons.extend(graph_result.risk_reasons)
        if behavioral_result is not None:
            reasons.extend(behavioral_result.risk_reasons)
            if behavioral_result.risk_level in {"MEDIUM", "HIGH"}:
                reasons.append(
                    "Amount deviation contributes to review priority but does "
                    "not independently produce a HIGH hybrid decision."
                )

        high_priority = (
            ml_probability >= self.high_ml_threshold
            or graph_score >= self.high_graph_threshold
            or (
                ml_probability >= self.moderate_ml_threshold
                and dl_result.is_anomaly
            )
        )
        medium_priority = (
            ml_probability >= self.moderate_ml_threshold
            or dl_result.is_anomaly
            or graph_score >= self.moderate_graph_threshold
            or (
                behavioral_result is not None
                and behavioral_result.status == "READY"
                and behavioral_result.risk_level in {"MEDIUM", "HIGH"}
            )
        )

        if high_priority:
            risk_level = "HIGH"
            review_status = "REQUIRED"
        elif medium_priority:
            risk_level = "MEDIUM"
            review_status = "REQUIRED"
        else:
            risk_level = "LOW"
            review_status = "NOT_REQUIRED"
            reasons.append(
                "No configured priority threshold was crossed."
            )

        if rag_result is not None:
            reasons.append(
                "RAG regulatory evidence is supporting context and does not "
                "contribute numerically to transaction risk."
            )

        return DecisionResult(
            transaction_id=transaction.transaction_id,
            ml_result=ml_result,
            dl_result=dl_result,
            graph_result=graph_result,
            rag_result=rag_result,
            final_risk_level=risk_level,
            risk_reasons=reasons,
            human_review_status=review_status,
            assessment_complete=True,
            behavioral_result=behavioral_result,
            decision_status="COMPLETE",
            assessment_path="ENSEMBLE",
            missing_signals=missing_signals,
            velocity_result=velocity_result
        )

    @staticmethod
    def _velocity_reasons(velocity_result):
        if not any((
            velocity_result.prior_sender_attempts,
            velocity_result.prior_same_receiver_attempts,
            velocity_result.prior_receiver_outgoing_attempts
        )):
            return []

        reasons = [
            "Observed transaction velocity in the prior "
            f"{velocity_result.window_hours} hours: "
            f"{velocity_result.prior_sender_attempts} sender attempts "
            f"totalling ₹{velocity_result.prior_sender_amount:.2f}, "
            f"{velocity_result.prior_same_receiver_attempts} attempts to "
            "this receiver, and "
            f"{velocity_result.prior_receiver_outgoing_attempts} outgoing "
            "attempts by this receiver."
        ]
        if velocity_result.seconds_since_previous_sender_attempt is not None:
            reasons.append(
                "Seconds since the sender's previous attempt: "
                f"{velocity_result.seconds_since_previous_sender_attempt:.1f}."
            )
        return reasons
