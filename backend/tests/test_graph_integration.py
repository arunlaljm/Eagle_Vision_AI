
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from ai_engine.graph.graph_analysis import run_graph_analysis
from ai_engine.decision_engine.graph_integration import GraphRiskIntegration

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

print("Loading PaySim dataset...")

df = pd.read_csv(DATA_PATH)

# Use a manageable sample for initial integration testing
sample_df = df.head(100_000).copy()

results = run_graph_analysis(sample_df)

assert results["graph"].number_of_nodes() > 0
print("Graph construction: PASSED")
assert "risk_signals" in results["suspicious_accounts"].columns
print("Suspicious account detection: PASSED")
assert isinstance(results["rapid_money_flows"], pd.DataFrame)
print("Rapid money-flow analysis: PASSED")
assert isinstance(results["cycles"], pd.DataFrame)
print("Cycle detection: PASSED")

account_id = results["risk_scores"].iloc[0]["account"]
graph_result = GraphRiskIntegration.summarize(results, account_id)
assert graph_result.graph_risk_score is not None
assert graph_result.risk_level in {"LOW", "MEDIUM", "HIGH"}
assert graph_result.risk_reasons
print("Graph risk integration: PASSED")

synthetic_transactions = []
for index in range(6):
    sender = f"sender-{index}"
    receiver = f"receiver-{index}"
    amount = 1000.0 + index * 10
    step = index * 2
    synthetic_transactions.extend([
        {
            "nameOrig": sender,
            "nameDest": "hub-account",
            "amount": amount,
            "step": step
        },
        {
            "nameOrig": "hub-account",
            "nameDest": receiver,
            "amount": amount * 0.9,
            "step": step + 1
        }
    ])
synthetic_transactions.append({
    "nameOrig": "hub-account",
    "nameDest": "sender-0",
    "amount": 950.0,
    "step": 2
})
synthetic_analysis = run_graph_analysis(
    pd.DataFrame(synthetic_transactions)
)
assert not synthetic_analysis["suspicious_accounts"].loc[
    synthetic_analysis["suspicious_accounts"]["account"] == "hub-account"
].empty
assert not synthetic_analysis["rapid_money_flows"].loc[
    synthetic_analysis["rapid_money_flows"]["intermediary_account"]
    == "hub-account"
].empty
assert any(
    "hub-account" in {
        account.strip()
        for account in str(cycle).split("->")
    }
    for cycle in synthetic_analysis["cycles"]["accounts"]
)
synthetic_graph_result = GraphRiskIntegration.summarize(
    synthetic_analysis,
    "hub-account"
)
assert synthetic_graph_result.graph_risk_score == 90
assert len(synthetic_graph_result.risk_reasons) >= 3
print("Synthetic suspicious, rapid-flow, and cycle signals: PASSED")

print("\n========== INTEGRATION SUMMARY ==========")

with TemporaryDirectory() as temporary_directory:
    output_dir = Path(temporary_directory)
    for key, value in results.items():
        if key == "graph":
            print("Graph nodes:", value.number_of_nodes())
            print("Graph edges:", value.number_of_edges())

        elif isinstance(value, pd.DataFrame):
            print(f"{key}: {len(value)} records")
            value.to_csv(output_dir / f"{key}.csv", index=False)

print("\nGraph integration test completed!")
