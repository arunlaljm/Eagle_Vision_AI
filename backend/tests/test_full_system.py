import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pymupdf
import pandas as pd

from ai_engine.decision_engine.graph_integration import GraphRiskIntegration
from ai_engine.decision_engine.hybrid_engine import HybridDecisionEngine
from ai_engine.decision_engine.ml_dl_integration import MLDLIntegration
from ai_engine.decision_engine.rag_integration import (
    RAGInvestigationIntegration
)
from ai_engine.decision_engine.schemas import TransactionInput
from ai_engine.rag.pdf_exporter import export_investigation_report
from ai_engine.rag.pdf_exporter import REPORT_DIR
from ai_engine.rag.report_generator import (
    generate_investigation_report,
    validate_investigation_report
)


def build_transaction(
    index,
    step,
    amount,
    sender_balance,
    destination_balance
):
    return TransactionInput(
        transaction_id=f"simulated-{index}",
        sender_account="account-sender-001",
        receiver_account="merchant-001",
        amount=amount,
        transaction_type="CASH_OUT",
        step=step,
        sender_old_balance=sender_balance,
        sender_new_balance=sender_balance - amount,
        receiver_old_balance=destination_balance,
        receiver_new_balance=destination_balance
    )


def main():
    print("\n========== FINSIGHT AI FULL SYSTEM TEST ==========")

    history = []
    sender_balance = 25000.0
    for step in range(1, 10):
        amount = 100.0 + step * 5
        history.append(
            build_transaction(
                step,
                step,
                amount,
                sender_balance,
                0.0
            )
        )
        sender_balance -= amount

    transaction = build_transaction(
        10,
        10,
        175.0,
        sender_balance,
        0.0
    )
    print("Transaction loading: PASSED")

    ml_dl = MLDLIntegration()
    model_results = ml_dl.predict(transaction, history)
    ml_result = model_results["ml_result"]
    dl_result = model_results["dl_result"]
    assert 0.0 <= ml_result.fraud_probability <= 1.0
    print("ML fraud prediction: PASSED")
    assert dl_result.anomaly_score >= 0
    assert dl_result.threshold > 0
    print("DL anomaly detection: PASSED")

    graph_rows = history + [transaction]
    graph_transactions = [
        {
            "nameOrig": item.sender_account,
            "nameDest": item.receiver_account,
            "amount": item.amount,
            "step": item.step
        }
        for item in graph_rows
    ]
    graph_result = GraphRiskIntegration().analyze(
        pd.DataFrame(graph_transactions),
        transaction.sender_account
    )
    assert graph_result.graph_risk_score is not None
    print("Graph analysis: PASSED")

    decision_engine = HybridDecisionEngine()
    assessment = decision_engine.assess(
        transaction,
        ml_result,
        dl_result,
        graph_result
    )
    assert assessment.assessment_complete
    assert assessment.final_risk_level in ("LOW", "MEDIUM", "HIGH")
    assert assessment.risk_reasons
    print("Hybrid decision engine: PASSED")

    rag_integration = RAGInvestigationIntegration()
    investigation = rag_integration.investigate(
        transaction,
        ml_result,
        dl_result,
        graph_result,
        assessment.risk_reasons
    )
    rag_result = investigation["rag_result"]
    assert rag_result.findings
    print("RAG investigation: PASSED")
    assert rag_result.sources
    assert all(source.document and source.page > 0 for source in rag_result.sources)
    print("Evidence source tracking: PASSED")

    report = generate_investigation_report({
        "query": investigation["investigation_query"],
        "answer": rag_result.findings,
        "sources": [
            {
                "document": source.document,
                "page": source.page,
                "similarity": source.similarity
            }
            for source in rag_result.sources
        ],
        "evidence_found": rag_result.evidence_found
    })
    validate_investigation_report(report)
    print("Investigation report: PASSED")

    pdf_path = export_investigation_report(
        report,
        REPORT_DIR / "full_system_integration_report.pdf"
    )
    assert pdf_path.exists() and pdf_path.stat().st_size > 0
    with pymupdf.open(pdf_path) as document:
        pdf_text = " ".join(
            " ".join(page.get_text().split())
            for page in document
        )
    assert report["investigator_query"] in pdf_text
    expected_findings = " ".join(
        report["ai_findings"].split()
    )[:40]
    assert expected_findings in pdf_text
    assert any(
        source["document"] in pdf_text
        and f"Page {source['page']}" in pdf_text
        for source in report["supporting_sources"]
    )
    print("PDF export: PASSED")
    print("Report PDF:", pdf_path)

    print("\nFULL SYSTEM INTEGRATION: PASSED")


if __name__ == "__main__":
    main()
