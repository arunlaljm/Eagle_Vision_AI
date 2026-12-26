# Model Training and Evaluation

## Separation from live inference

Generating or assessing synthetic transactions does not train or replace a
model. The current lifecycle is an explicit administrator workflow under
`/api/v1/admin/model-lifecycle`. Candidate artifacts are separate from the
deployed model and promotion requires explicit confirmation.

## Dataset preparation

Preparation currently selects synthetic-origin transactions with an explicit
administrator-reviewed ground-truth label. UNKNOWN and unlabeled rows are
excluded. The runtime transaction fields are mapped into the existing
`prepare_live_transaction` feature pipeline, rather than treating a raw
transaction table as a compatible model dataset. The generated manifest
records feature names, class counts, time ranges, duplicates/conflicts, and a
content-derived dataset version.

Duplicate prepared feature rows are excluded. Rows sharing the same feature
fingerprint but conflicting labels are excluded. Data is sorted by transaction
time and split chronologically into train, validation, and test. Each split
must contain both labels. The final test split is measured but is explicitly
not used for candidate tuning or the promotion gate.

## Candidate evaluation

The candidate XGBoost model is trained with the existing training function.
The candidate and currently deployed model are evaluated on the same
validation and held-out test partitions. Metrics include precision, recall,
F1, PR-AUC, ROC-AUC, confusion matrix, false-positive rate, and false-negative
rate. The baseline and candidate metrics and feature schema are stored with
the candidate record.

Synthetic labels are not produced from AI risk decisions. An administrator
must select CONFIRMED_FRAUD, CONFIRMED_LEGITIMATE, or UNKNOWN and supply a
reason; the action is audited.

## Promotion and rollback

Promotion requires an EVALUATED candidate, an artifact within the managed
candidate directory, matching feature names, explicit administrator
confirmation, and validation PR-AUC and recall that do not degrade from the
deployed baseline. The prior artifact is copied into the registry and the
deployed-model manifest is atomically updated. The model cache is cleared.
Rollback restores the preserved prior artifact and records an audit event.

These gates are intentionally narrow; they are not a certification of model
quality. Review the test-set metrics and data provenance before any promotion.
Do not train or promote against the live shared database without backup,
authorization, and controlled evaluation.

## Current limitations

- Preparation currently targets explicitly labeled synthetic records; it does
  not combine non-synthetic records into a training set.
- Both labels must occur in each chronological split, which may require more
  reviewed data than the generator initially creates.
- The training endpoint performs work in the request process; large datasets
  may exceed client timeouts even if the server continues processing.
- The candidate lifecycle covers XGBoost only. It does not retrain or promote
  the LSTM or graph heuristics.
- Promotion and rollback must be exercised on an isolated database and
  artifact directory before operational use.
- No continuous or automatic learning occurs.
