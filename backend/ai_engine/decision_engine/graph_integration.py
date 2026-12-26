import pandas as pd

from ai_engine.decision_engine.schemas import GraphRiskResult
from ai_engine.graph.graph_analysis import run_graph_analysis


class GraphRiskIntegration:

    @staticmethod
    def summarize(analysis, account_id):
        if not isinstance(analysis, dict):
            raise TypeError("Graph analysis must be a result dictionary.")
        if account_id is None or not str(account_id).strip():
            raise ValueError("account_id must be non-empty.")

        risk_scores = analysis.get("risk_scores")
        if not isinstance(risk_scores, pd.DataFrame):
            raise ValueError("Graph analysis is missing risk_scores.")
        if not {"account", "graph_risk_score", "graph_risk_level"}.issubset(
            risk_scores.columns
        ):
            raise ValueError("Graph risk output has an invalid schema.")

        account_scores = risk_scores.loc[
            risk_scores["account"] == account_id
        ]
        if account_scores.empty:
            return GraphRiskResult(
                graph_risk_score=None,
                risk_level="UNKNOWN",
                risk_reasons=[
                    "Account is absent from the analyzed transaction graph."
                ]
            )

        row = account_scores.iloc[0]
        score = float(row["graph_risk_score"])
        risk_level = str(row["graph_risk_level"])
        reasons = []

        suspicious = analysis.get("suspicious_accounts")
        if isinstance(suspicious, pd.DataFrame) and not suspicious.empty:
            matches = suspicious.loc[
                suspicious["account"] == account_id
            ]
            if not matches.empty:
                suspicious_row = matches.iloc[0]
                indicators = [
                    name
                    for name in (
                        "high_in_degree",
                        "high_out_degree",
                        "high_incoming_amount",
                        "high_outgoing_amount"
                    )
                    if bool(suspicious_row.get(name, False))
                ]
                reasons.append(
                    "Suspicious-account indicators: "
                    + (", ".join(indicators) or "risk signals detected")
                    + "."
                )

        rapid_flows = analysis.get("rapid_money_flows")
        if isinstance(rapid_flows, pd.DataFrame) and not rapid_flows.empty:
            account_columns = (
                "intermediary_account",
                "source_account",
                "destination_account"
            )
            matching_columns = [
                column
                for column in account_columns
                if column in rapid_flows.columns
            ]
            if matching_columns and rapid_flows[matching_columns].eq(
                account_id
            ).to_numpy().any():
                reasons.append(
                    "Account is involved in a detected rapid money flow."
                )

        cycles = analysis.get("cycles")
        if isinstance(cycles, pd.DataFrame) and not cycles.empty:
            cycle_column = next(
                (
                    column
                    for column in ("accounts", "cycle_accounts", "cycle")
                    if column in cycles.columns
                ),
                None
            )
            if cycle_column:
                for value in cycles[cycle_column].dropna():
                    cycle_accounts = {
                        part.strip()
                        for part in str(value).split("->")
                    }
                    if str(account_id) in cycle_accounts:
                        reasons.append(
                            "Account participates in a detected transaction cycle."
                        )
                        break

        if not reasons:
            reasons.append(
                "No suspicious-account, rapid-flow, or cycle indicator "
                "was identified for this account."
            )

        return GraphRiskResult(
            graph_risk_score=score,
            risk_level=risk_level,
            risk_reasons=reasons
        )

    def analyze(self, transactions, account_id):
        if not isinstance(transactions, pd.DataFrame):
            raise TypeError("transactions must be a pandas DataFrame.")
        if transactions.empty:
            raise ValueError("transactions cannot be empty.")

        analysis = run_graph_analysis(transactions)
        return self.summarize(analysis, account_id)
