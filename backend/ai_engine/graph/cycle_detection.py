
import networkx as nx
import pandas as pd


def detect_transaction_cycles(graph, max_cycle_length=3):

    if not isinstance(graph, nx.DiGraph):
        raise TypeError("Expected a directed NetworkX graph.")

    if max_cycle_length < 2:
        raise ValueError("Cycle length must be at least 2.")

    cycles = []

    # First identify reciprocal transfers (A -> B -> A)
    for source, destination in graph.edges():

        if (
            source != destination
            and graph.has_edge(destination, source)
            and source < destination
        ):
            cycles.append({
                "cycle_length": 2,
                "accounts": f"{source} -> {destination} -> {source}"
            })

    # Limit analysis to highly connected accounts
    top_accounts = sorted(
        graph.degree(),
        key=lambda item: item[1],
        reverse=True
    )[:5000]

    selected_nodes = [account for account, degree in top_accounts]

    subgraph = graph.subgraph(selected_nodes).copy()

    # Detect longer cycles within the selected subgraph
    if max_cycle_length >= 3:

        for cycle in nx.simple_cycles(
            subgraph,
            length_bound=max_cycle_length
        ):

            if len(cycle) < 3:
                continue

            cycle_path = cycle + [cycle[0]]

            cycles.append({
                "cycle_length": len(cycle),
                "accounts": " -> ".join(cycle_path)
            })

    cycles_df = pd.DataFrame(cycles)

    print("\nTransaction cycle detection completed!")
    print("Cycles detected:", len(cycles_df))

    return cycles_df
