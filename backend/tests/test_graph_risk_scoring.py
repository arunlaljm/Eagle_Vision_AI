
import _bootstrap
import pandas as pd

from ai_engine.graph.graph_risk_scoring import (
    calculate_graph_risk_score
)

metrics_df = pd.DataFrame({
    "account": ["A", "B", "C", "D"]
})

suspicious_df = pd.DataFrame({
    "account": ["A"]
})

rapid_flow_df = pd.DataFrame({
    "intermediary_account": ["B"]
})

cycles_df = pd.DataFrame({
    "cycle_accounts": [
        ["C", "D"]
    ]
})

results = calculate_graph_risk_score(
    metrics_df,
    suspicious_df,
    rapid_flow_df,
    cycles_df
)

print("\nTest Results:")
print(results)

assert results.loc[
    results["account"] == "A", "graph_risk_score"
].iloc[0] == 40

assert results.loc[
    results["account"] == "B", "graph_risk_score"
].iloc[0] == 30

assert results.loc[
    results["account"] == "C", "graph_risk_score"
].iloc[0] == 20

assert results.loc[
    results["account"] == "D", "graph_risk_score"
].iloc[0] == 20

print("\nAll graph risk scoring tests passed!")
