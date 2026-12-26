
import _bootstrap
import networkx as nx
import pandas as pd

from ai_engine.graph.graph_builder import build_transaction_graph
from ai_engine.graph.graph_metrics import calculate_account_metrics
from ai_engine.graph.suspicious_accounts import identify_suspicious_accounts
from ai_engine.graph.cycle_detection import detect_transaction_cycles
from ai_engine.graph.community_detection import detect_communities


print("\n========== GRAPH VALIDATION STARTED ==========")

# ------------------------------------------------
# TEST 1: Graph construction
# ------------------------------------------------

test_data = pd.DataFrame({
    "nameOrig": ["A", "B", "C", "A"],
    "nameDest": ["B", "C", "A", "C"],
    "amount": [100, 200, 300, 150]
})

graph = build_transaction_graph(test_data)

assert isinstance(graph, nx.DiGraph)
assert graph.number_of_nodes() == 3
assert graph.number_of_edges() == 4

print("TEST 1 PASSED: Graph construction")


# ------------------------------------------------
# TEST 2: Graph metrics
# ------------------------------------------------

metrics = calculate_account_metrics(graph)

assert len(metrics) == 3

account_a = metrics[metrics["account"] == "A"].iloc[0]

assert account_a["out_degree"] == 2
assert account_a["in_degree"] == 1
assert account_a["total_outgoing_amount"] == 250

print("TEST 2 PASSED: Graph metrics")


# ------------------------------------------------
# TEST 3: Suspicious account detection
# ------------------------------------------------

suspicious = identify_suspicious_accounts(metrics)

assert isinstance(suspicious, pd.DataFrame)
assert "risk_signals" in suspicious.columns

print("TEST 3 PASSED: Suspicious account detection")


# ------------------------------------------------
# TEST 4: Cycle detection
# ------------------------------------------------

cycles = detect_transaction_cycles(
    graph,
    max_cycle_length=3
)

assert isinstance(cycles, pd.DataFrame)
assert not cycles.empty
assert (cycles["cycle_length"] == 3).any()

print("TEST 4 PASSED: Cycle detection")


# ------------------------------------------------
# TEST 5: Community detection
# ------------------------------------------------

communities = detect_communities(graph)

assert isinstance(communities, pd.DataFrame)
assert not communities.empty
assert communities["account_count"].sum() == 3

print("TEST 5 PASSED: Community detection")


# ------------------------------------------------
# TEST 6: Empty graph handling
# ------------------------------------------------

empty_graph = nx.DiGraph()

empty_metrics = calculate_account_metrics(empty_graph)

assert empty_metrics.empty

empty_cycles = detect_transaction_cycles(empty_graph)

assert empty_cycles.empty

empty_communities = detect_communities(empty_graph)

assert empty_communities.empty

print("TEST 6 PASSED: Empty graph handling")


print("\n========== VALIDATION SUMMARY ==========")
print("All graph validation tests passed!")
