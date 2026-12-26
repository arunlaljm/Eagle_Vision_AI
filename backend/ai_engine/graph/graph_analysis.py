
import pandas as pd
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from ai_engine.graph.graph_builder import build_transaction_graph
from ai_engine.graph.graph_metrics import calculate_account_metrics
from ai_engine.graph.suspicious_accounts import identify_suspicious_accounts
from ai_engine.graph.cycle_detection import detect_transaction_cycles
from ai_engine.graph.community_detection import detect_communities
from ai_engine.graph.rapid_money_flow import detect_rapid_money_flow
from ai_engine.graph.graph_risk_scoring import calculate_graph_risk_score


def run_graph_analysis(df):

    print("\n========== GRAPH ANALYSIS STARTED ==========")

    # 1. Build transaction graph
    graph = build_transaction_graph(df)

    # 2. Calculate account metrics
    metrics_df = calculate_account_metrics(graph)

    # 3. Identify suspicious accounts
    suspicious_df = identify_suspicious_accounts(metrics_df)

    # 4. Detect rapid money flows
    rapid_flow_df = detect_rapid_money_flow(df)

    # 5. Detect transaction cycles
    cycles_df = detect_transaction_cycles(
        graph,
        max_cycle_length=3
    )

    # 6. Detect communities
    communities_df = detect_communities(graph)

    # 7. Calculate graph risk scores
    risk_df = calculate_graph_risk_score(
        metrics_df,
        suspicious_df,
        rapid_flow_df,
        cycles_df
    )

    print("\n========== GRAPH ANALYSIS COMPLETED ==========")

    return {
        "graph": graph,
        "metrics": metrics_df,
        "suspicious_accounts": suspicious_df,
        "rapid_money_flows": rapid_flow_df,
        "cycles": cycles_df,
        "communities": communities_df,
        "risk_scores": risk_df
    }
