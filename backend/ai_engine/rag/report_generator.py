from datetime import datetime


def validate_investigation_report(report):
    if not isinstance(report, dict):
        raise TypeError("Investigation report must be a dictionary.")

    required_fields = (
        "report_title",
        "generated_at",
        "investigator_query",
        "ai_findings",
        "evidence_status",
        "supporting_sources",
        "limitations"
    )
    missing_fields = [
        field for field in required_fields
        if field not in report
    ]
    if missing_fields:
        raise ValueError(
            "Investigation report is missing required fields: "
            + ", ".join(missing_fields)
        )

    for field in (
        "report_title",
        "generated_at",
        "investigator_query",
        "ai_findings",
        "evidence_status",
        "limitations"
    ):
        if not isinstance(report[field], str) or not report[field].strip():
            raise ValueError(f"Report field '{field}' must be non-empty text.")

    try:
        datetime.fromisoformat(report["generated_at"])
    except ValueError as error:
        raise ValueError(
            "Report field 'generated_at' must be an ISO-8601 timestamp."
        ) from error

    if report["evidence_status"] not in (
        "Relevant evidence retrieved",
        "Insufficient evidence"
    ):
        raise ValueError("Report contains an invalid evidence status.")

    sources = report["supporting_sources"]
    if not isinstance(sources, list):
        raise TypeError("Report supporting_sources must be a list.")

    for source in sources:
        if not isinstance(source, dict):
            raise TypeError("Each report source must be a dictionary.")
        if (
            not isinstance(source.get("document"), str)
            or not source["document"].strip()
        ):
            raise ValueError("Each source must have a document name.")
        if (
            isinstance(source.get("page"), bool)
            or not isinstance(source.get("page"), int)
            or source["page"] < 1
        ):
            raise ValueError("Each source page must be a positive integer.")
        similarity = source.get("similarity")
        if (
            isinstance(similarity, bool)
            or not isinstance(similarity, (int, float))
            or not -1.0 <= similarity <= 1.0
        ):
            raise ValueError(
                "Each source similarity must be a number between -1 and 1."
            )

    return report


def generate_investigation_report(result):
    if not isinstance(result, dict):
        raise TypeError("Investigation result must be a dictionary.")

    query = result.get("query", "")
    answer = result.get("answer", "")
    sources = result.get("sources", [])
    evidence_found = result.get("evidence_found", False)

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Investigation query must be non-empty text.")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Investigation findings must be non-empty text.")
    if not isinstance(evidence_found, bool):
        raise TypeError("evidence_found must be a boolean.")
    if not isinstance(sources, list):
        raise TypeError("Investigation sources must be a list.")
    if evidence_found and not sources:
        raise ValueError("Evidence cannot be marked found without sources.")

    report = {
        "report_title": "FinSight AI Investigation Report",
        "generated_at": datetime.now().astimezone().isoformat(),
        "investigator_query": query,
        "ai_findings": answer,
        "evidence_status": (
            "Relevant evidence retrieved"
            if evidence_found
            else "Insufficient evidence"
        ),
        "supporting_sources": sources,
        "limitations": (
            "Findings are AI-generated and must be "
            "reviewed by a human investigator. "
            "Similarity scores do not prove that a "
            "source supports every generated claim."
        )
    }

    return validate_investigation_report(report)


def format_investigation_report(report):
    validate_investigation_report(report)

    lines = [
        "=" * 50,
        "                 FinSight AI",
        "            INVESTIGATION REPORT",
        "=" * 50,
        "",
        "Investigator Query:",
        report["investigator_query"],
        "",
        "AI Findings:",
        report["ai_findings"],
        "",
        "Supporting Evidence:"
    ]

    if report["supporting_sources"]:
        for source in report["supporting_sources"]:
            lines.append(
                f"- {source['document']} | Page {source['page']} | "
                f"Similarity: {source['similarity']:.4f}"
            )
    else:
        lines.append("No supporting evidence retrieved.")

    lines.extend([
        "",
        "Evidence Status:",
        report["evidence_status"],
        "",
        "Limitations:",
        report["limitations"],
        "",
        "Generated At:",
        report["generated_at"],
        "=" * 50
    ])

    return "\n".join(lines)


def display_investigation_report(report):
    print(format_investigation_report(report))
