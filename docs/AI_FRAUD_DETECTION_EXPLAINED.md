# AI Fraud Detection Explained

## What happens during a live transfer

The transfer API records the attempt and calls the existing assessment
pipeline. It prepares runtime features from the transaction and account
history, obtains available model and graph signals, calculates behavioural
evidence, and passes those results to the hybrid decision engine. The
transaction, prediction, reasons, model availability, and evidence are saved
for staff review. A missing signal stays unavailable; it is not changed into a
zero-risk score.

## Technical signals

### XGBoost

The deployed XGBoost pipeline receives the runtime feature schema through
`prepare_live_transaction`. Its output includes the positive-class fraud
probability and predicted class. The active model version is stored with the
assessment. A probability is a model estimate, not a confirmed fraud label.

### LSTM autoencoder

The sequence model evaluates the sender's ordered transactions and reports a
reconstruction error against its calibrated threshold. The configured
sequence length is 10, which means 9 preceding sender transactions are needed
for a full sequence. Before warm-up, its status and reason are recorded as
unavailable/warming up.

### Graph analysis

The existing NetworkX pipeline analyses eligible completed transfer edges.
Available graph evidence includes account metrics, suspicious-account
heuristics, rapid flows, cycles, communities, and risk scores. A blocked,
rejected, or pending transfer is not a completed graph money-flow edge.

### Behaviour and velocity

The backend calculates amount deviation from sender history and tracks recent
sender, receiver, and related-account attempts. The evidence explains whether
there was a usable history baseline and what velocity counts were observed.
Attempt records can inform behaviour while remaining distinct from completed
money movement.

## Hybrid decision

The hybrid engine uses configured thresholds and explicit rules; it does not
average unlike probabilities and scores. In the current engine, XGBoost
thresholds are 0.5 (moderate) and 0.8 (high); graph thresholds are 30 and 60
on a 0-100 scale. Anomalous LSTM output, behavioural deviation, and velocity
can contribute review priority. High priority produces HIGH; otherwise
review-worthy evidence produces MEDIUM; LOW requires no configured priority
threshold. Missing evidence follows the engine's explicit fallback path and
is recorded in `missing_signals`.

Risk is distinct from action. A complete LOW decision can execute a live
transfer; MEDIUM is held for staff review; HIGH is blocked. An incomplete or
failed assessment follows the safe review path. Historical bootstrap entries
are marked INCOMPLETE because no live model decision was run.

## Explain This Decision

The staff explanation endpoint reads the persisted transaction, prediction,
history context, signal statuses, decision reasons, and ledger postings. Its
simple explanation is written for a presentation; its technical explanation
includes raw model outputs, status/reason, model version, history counts,
missing evidence, final decision, and money movement verification. It does not
recompute or invent a model result.

## Simple presentation explanation

1. A customer starts a transfer.
2. The backend checks the accounts and gathers available history.
3. XGBoost estimates fraud probability; the LSTM checks a sender sequence;
   graph and behavioural features inspect relationships and activity.
4. The hybrid rules combine the available evidence. A model probability is
   only one signal, so a low probability can coexist with a higher hybrid
   decision when other evidence warrants review.
5. The backend records the result and applies the matching money action.
6. Staff can inspect the stored evidence and the ledger/audit history.

Model accuracy or effectiveness must not be claimed without evaluation on a
properly labeled, isolated test set.
