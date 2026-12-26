
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path
import pandas as pd

from ai_engine.graph.graph_builder import build_transaction_graph
from ai_engine.graph.cycle_detection import detect_transaction_cycles

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

print("Loading PaySim dataset...")
df = pd.read_csv(DATA_PATH)

# Use a sample for initial graph analysis
sample_df = df.head(100_000).copy()

print("\nBuilding transaction graph...")
graph = build_transaction_graph(sample_df)

print("\nDetecting transaction cycles...")

cycles_df = detect_transaction_cycles(
    graph,
    max_cycle_length=3
)

if not cycles_df.empty:
    print("\nDetected transaction cycles:")
    print(cycles_df.head(20).to_string(index=False))
else:
    print("No transaction cycles found.")

output_path = BACKEND_ROOT / "saved_models" / "transaction_cycles.csv"
output_path.parent.mkdir(parents=True, exist_ok=True)

cycles_df.to_csv(output_path, index=False)

print("\nResults saved to:", output_path)
