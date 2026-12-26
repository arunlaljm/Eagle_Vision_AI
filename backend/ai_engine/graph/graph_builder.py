
import networkx as nx


def build_transaction_graph(df):
    """
    Build a directed graph from financial transactions.

    Nodes = Accounts
    Edges = Money transfers
    """

    graph = nx.DiGraph()

    required_columns = [
        "nameOrig",
        "nameDest",
        "amount"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    transactions = df[
        required_columns
    ].dropna()

    for row in transactions.itertuples(index=False):

        sender = row.nameOrig
        receiver = row.nameDest
        amount = float(row.amount)

        if sender == receiver:
            continue

        if graph.has_edge(sender, receiver):

            graph[sender][receiver]["total_amount"] += amount

            graph[sender][receiver]["transaction_count"] += 1

        else:

            graph.add_edge(
                sender,
                receiver,
                total_amount=amount,
                transaction_count=1
            )

    print("\nTransaction graph created!")

    print("Number of accounts:", graph.number_of_nodes())
    print("Number of connections:", graph.number_of_edges())

    return graph
