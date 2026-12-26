# Eagle Vision AI - Demo Presentation Guide

## Introduction

Eagle Vision AI is a demonstration of banking transaction monitoring with
separate customer and investigator frontends. Vice Banks records customer
transfer attempts; Eagle Vision displays backend decisions and investigation
evidence. Both share one API and database.

## Problem and proposed solution

Rapid payments and interconnected accounts can make suspicious behaviour hard
to spot manually. This project combines a supervised XGBoost score, sequential
LSTM anomaly evidence, graph relationships, and behavioural/velocity signals.
The backend records the actual evidence and applies a review policy.

## Architecture and technologies

Explain the two static applications, FastAPI routes and services, SQLAlchemy
and Alembic persistence, ledger, existing XGBoost/LSTM artifacts, NetworkX
analysis, hybrid rules, and Docker Compose. Do not imply that Docker/browser
validation has passed unless it was run against the current build.

## Dataset and models

The project contains existing model artifacts and training code. Synthetic
generator records are explicitly labeled as synthetic. Human ground truth is
separate from predicted risk. A candidate dataset is prepared only from
explicit reviewed labels; UNKNOWN labels do not enter supervised training.
XGBoost estimates a supervised fraud probability. The LSTM autoencoder
compares sequence reconstruction error with its threshold. Graph analysis
looks at completed account relationships, cycles, and rapid flows.

## Live transaction workflow

1. Initiate a transfer in Vice Banks or through an authorized scenario.
2. Show its actual ID/reference, timestamp, status, and stored prediction.
3. Open the corresponding Eagle Vision investigation/details.
4. Explain signal availability, history context, and hybrid reasons.
5. Verify ledger entries before claiming funds moved.
6. For a held transaction, show the authorized staff action and its audit
   record.

## Generator and scenarios

The admin synthetic generator offers dry-run preview, bounded runs, persisted
progress, pause/resume/stop, and synthetic transaction labels. Use it only
with explicit administrator authorization. Its scenario names include NORMAL,
MIXED, FAN_IN, FAN_OUT, LAYERING, CIRCULAR, RAPID_SUCCESSION, and
AMOUNT_DEVIATION.

The separate scenario endpoint currently supports NORMAL, FAN_IN, LAYERING,
and AMOUNT_DEVIATION using existing synthetic customers and the regular
transaction path. Outcomes are evidence-driven. Do not promise a specific
LOW/MEDIUM/HIGH result; show the actual result and unavailable signals.

Historical bootstrap is separate from live inference and must be called out
as such. It is audited and ledger-backed, but its model risk is INCOMPLETE.

## Suggested 15-minute flow

- 00:00-02:00: introduce the problem, two frontends, API, and shared database.
- 02:00-04:00: show an actual recorded live transaction and its status.
- 04:00-07:00: inspect a held transaction and explain stored model evidence.
- 07:00-09:00: demonstrate authorized approve/reject behavior if a held
  transaction is available.
- 09:00-12:00: run a bounded synthetic pattern and inspect graph/behaviour
  evidence without claiming a predetermined risk.
- 12:00-15:00: compare actual stored predictions, decisions, ledger results,
  audit history, and limitations.

## Results and limitations

Show actual API/UI timestamps, transaction IDs, raw model outputs, and current
database results. Do not invent screenshots, accuracy, test outcomes, labels,
or model behavior. Clearly explain that synthetic scenario labels and AI
predictions are not interchangeable, that historical bootstrap has no live
assessment, and that this platform is not production banking software.
