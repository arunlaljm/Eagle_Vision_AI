
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path
import pandas as pd

from ai_engine.graph.graph_builder import build_transaction_graph
from ai_engine.graph.community_detection import detect_communities

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

print("Loading PaySim dataset...")
df = pd.read_csv(DATA_PATH)

sample_df = df.head(100_000).copy()

print("\nBuilding transaction graph...")
graph = build_transaction_graph(sample_df)

print("\nDetecting account communities...")

communities_df = detect_communities(graph)

print("\nTop 10 Communities:")

if not communities_df.empty:
    print(
        communities_df
        .sort_values("account_count", ascending=False)
        .head(10)
        .to_string(index=False)
    )

output_path = BACKEND_ROOT / "saved_models" / "account_communities.csv"
output_path.parent.mkdir(parents=True, exist_ok=True)

communities_df.to_csv(output_path, index=False)

print("\nResults saved to:", output_path)
