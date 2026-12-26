# Viva Questions and Answers

1. **What problem does Eagle Vision AI address?**  
   It demonstrates how transaction history, model signals, behaviour, and
   account relationships can help staff review potentially suspicious
   transfers.

2. **What are the two applications?**  
   Vice Banks is the customer banking interface. Eagle Vision is the
   investigator/admin interface.

3. **Do they use separate backends?**  
   No. Both are served by the same FastAPI backend and configured database.

4. **Where is a transfer recorded?**  
   The backend transaction service persists it in the shared database.

5. **Does the frontend decide fraud risk?**  
   No. The backend runs the assessment and makes the decision.

6. **What does XGBoost contribute?**  
   A supervised fraud-class prediction and probability from prepared runtime
   features.

7. **What does the LSTM autoencoder contribute?**  
   It compares a sender's recent sequence with its learned reconstruction
   pattern and reports error versus threshold.

8. **Why might LSTM be unavailable?**  
   It needs nine preceding sender transactions for the configured ten-item
   sequence, or its model/scaler may not be available.

9. **What does graph analysis do?**  
   It analyses eligible completed transfers as account relationships and
   derives metrics such as suspicious connectivity, cycles, and rapid flow.

10. **What is behavioural analysis?**  
    It compares amount and transaction activity with available account
    history, including velocity evidence.

11. **What is a hybrid decision?**  
    It applies configured rules to model, graph, behavioural, and velocity
    evidence instead of relying on one score.

12. **Why can XGBoost be low while hybrid risk is high?**  
    Other available evidence, such as a high graph score or combined
    probability and LSTM anomaly, can cross a hybrid rule.

13. **What happens when a model output is missing?**  
    It remains unavailable, the reason is recorded, and the engine uses its
    explicit fallback/safe-review path.

14. **What happens to a LOW live transfer?**  
    If the assessment permits automatic approval, the service updates both
    balances and records matching ledger entries atomically.

15. **What happens to a MEDIUM transfer?**  
    It enters review and does not complete money movement until an authorized
    staff decision.

16. **What happens to a HIGH transfer?**  
    It is blocked and can be investigated; the transfer does not post.

17. **How is duplicate transfer protection implemented?**  
    A unique sender/idempotency-key constraint prevents repeated execution
    for the same request key.

18. **How is ledger integrity checked?**  
    Completed transfers require a matching debit and credit posting; the
    explanation checks those entries before claiming money moved.

19. **What is synthetic data?**  
    Fictional customer and transaction data with explicit synthetic source
    and scenario provenance.

20. **Does generating synthetic data retrain the model?**  
    No. Generation and model training are separate workflows.

21. **Who assigns training ground truth?**  
    An administrator records a reviewed label and reason. AI predictions do
    not automatically become labels.

22. **What does UNKNOWN mean in training preparation?**  
    It has no supervised fraud/legitimate target and is excluded from the
    prepared supervised dataset.

23. **Why use temporal splits?**  
    Training on earlier events and evaluating on later events reduces
    optimistic results caused by time leakage.

24. **Why keep a test split isolated?**  
    It provides a final measurement not used for candidate tuning or the
    promotion gate.

25. **Which metrics are reported?**  
    Precision, recall, F1, PR-AUC, ROC-AUC, confusion matrix, false-positive
    rate, and false-negative rate.

26. **How is a candidate promoted?**  
    It must pass schema and validation checks, meet the configured
    non-degrading validation PR-AUC and recall gate, and receive explicit
    administrator confirmation.

27. **Can the previous model be restored?**  
    Promotion preserves the previous artifact and rollback is an explicit,
    audited operation.

28. **What is historical bootstrap?**  
    An audited, idempotent setup path for chronological synthetic transaction
    history. It uses balanced ledger transfers but intentionally does not run
    live inference.

29. **Why is bootstrap risk INCOMPLETE?**  
    There is no model assessment for those records, so assigning LOW would
    misrepresent the available evidence.

30. **Is the application production-ready banking software?**  
    No. It is a controlled demonstration and needs independent security,
    operational, regulatory, model, and deployment validation.
