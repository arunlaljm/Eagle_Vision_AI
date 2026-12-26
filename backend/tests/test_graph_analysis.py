
from _bootstrap import BACKEND_ROOT, REPO_ROOT
import pandas as pd
from pathlib import Path

from ai_engine.graph.graph_analysis import run_graph_analysis

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

print("Loading PaySim dataset...")
df = pd.read_csv(DATA_PATH)

# Initial sample testing
sample_df = df.head(100_000).copy()

results = run_graph_analysis(sample_df)

# Save outputs
output_dir = BACKEND_ROOT / "saved_models" / "graph_analysis"
output_dir.mkdir(parents=True, exist_ok=True)

results["metrics"].to_csv(
    output_dir / "account_metrics.csv",
    index=False
)

results["suspicious_accounts"].to_csv(
    output_dir / "suspicious_accounts.csv",
    index=False
)

results["cycles"].to_csv(
    output_dir / "transaction_cycles.csv",
    index=False
)

results["communities"].to_csv(
    output_dir / "account_communities.csv",
    index=False
)

print("\nAll graph analysis results saved!")
