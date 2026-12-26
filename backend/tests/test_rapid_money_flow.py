
from _bootstrap import BACKEND_ROOT, REPO_ROOT
import pandas as pd
from pathlib import Path

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

print("Loading PaySim dataset...")
df = pd.read_csv(DATA_PATH)

print("Dataset loaded:", df.shape)

print("\nFinding intermediary accounts...")

# Find accounts appearing as both sender and receiver
sender_accounts = set(df["nameOrig"].unique())
receiver_accounts = set(df["nameDest"].unique())

intermediary_accounts = sender_accounts.intersection(
    receiver_accounts
)

print("Potential intermediary accounts:", len(intermediary_accounts))

# Select transactions involving intermediary accounts
sample_df = df[
    df["nameOrig"].isin(intermediary_accounts) |
    df["nameDest"].isin(intermediary_accounts)
].copy()

print("Selected transactions:", len(sample_df))

print("\nTesting rapid money flow detection...")

from ai_engine.graph.rapid_money_flow import (
    detect_rapid_money_flow
)

rapid_flows = detect_rapid_money_flow(
    sample_df,
    max_step_difference=1,
    min_amount_ratio=0.70
)

output_path = BACKEND_ROOT / "saved_models" / "rapid_money_flows.csv"
output_path.parent.mkdir(parents=True, exist_ok=True)

rapid_flows.to_csv(output_path, index=False)

print("\nResults saved to:", output_path)
