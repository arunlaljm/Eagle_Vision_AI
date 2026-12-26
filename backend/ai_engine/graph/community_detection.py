
import networkx as nx
import pandas as pd


def detect_communities(graph):

    # Convert directed graph into an undirected graph
    undirected_graph = graph.to_undirected()

    # Remove isolated accounts
    undirected_graph.remove_nodes_from(
        list(nx.isolates(undirected_graph))
    )

    if undirected_graph.number_of_nodes() == 0:
        return pd.DataFrame()

    # Greedy modularity community detection
    communities = nx.community.greedy_modularity_communities(
        undirected_graph,
        weight="total_amount"
    )

    results = []

    for community_id, accounts in enumerate(communities):

        results.append({
            "community_id": community_id,
            "account_count": len(accounts),
            "accounts": ", ".join(list(accounts)[:20])
        })

    communities_df = pd.DataFrame(results)

    print("\nCommunity detection completed!")
    print("Total communities:", len(communities_df))

    return communities_df
