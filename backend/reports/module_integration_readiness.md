# FinSight AI Module Integration Readiness

Audit date: 2026-12-18

## Artifact and interface audit

- **ML / XGBoost:** The saved pipeline at `../../saved_models/xgboost_pipeline.pkl` exists. `load_trained_model()` loaded it, and `prepare_live_transaction()` plus `predict_transaction()` completed inference using the project's engineered PaySim features. The loader intentionally resolves the repository-level `saved_models` directory.
- **DL / LSTM:** `saved_models/lstm_autoencoder_real.pth`, `saved_models/lstm_scaler.pkl`, and `saved_models/lstm_threshold.json` exist. The model and scaler loaded, a 10-by-5 scaled account sequence was scored, and the saved anomaly threshold was applied.
- **Graph AI:** `run_graph_analysis()` completed on a 100,000-transaction PaySim sample. The sample yielded 151,551 accounts, 100,000 edges, and 338 suspicious-account indicators; it contained no rapid-flow or cycle cases. A separate synthetic graph exercised suspicious-account, rapid-flow, and cycle signals and confirmed the account-level heuristic score and reasons.
- **RAG:** Both approved RBI PDFs, the combined 353-vector FAISS index, and its metadata exist. Hybrid BM25 + FAISS retrieval, Qwen3 generation, evidence handling, source/page tracking, report generation, and PDF export passed integration checks.

## Readiness status

The ML, DL, graph, and RAG components are ready to be called through the decision-engine adapters. The trained model artifacts were not modified.

## Integration constraints

- LSTM inference requires nine prior transactions plus the current transaction for the same sender, with a PaySim `step`, and applies the saved scaler and threshold.
- XGBoost probability, LSTM reconstruction error, and graph heuristic score remain separate measurements; they are not averaged.
- Graph scores are heuristics, not calibrated fraud probabilities.
- RAG supplies regulatory context and citations; it does not determine whether a transaction is fraudulent.
- Hybrid risk thresholds are explicit initial rules and require validation/calibration before operational use. Incomplete model outputs result in an incomplete assessment and required human review.
- Retrieved citations and generated regulatory claims still require review against the source documents.

## Verification commands

- `python -m tests.test_decision_schemas`
- `python -m tests.test_ml_dl_integration`
- `python -m tests.test_graph_integration`
- `python -m tests.test_rag_integration`
- `python -m tests.test_hybrid_engine`
- `python -m tests.test_full_system`
