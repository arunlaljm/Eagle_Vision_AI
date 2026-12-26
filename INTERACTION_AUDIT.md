# Interaction audit

This records focused verification, not a claim that every possible interaction has been exhaustively tested.

| Area | Expected action | Coverage/result |
|---|---|---|
| Vice login/registration | Authenticate/create via FastAPI and show confirmation | Browser-tested against an isolated test database; registration confirmation and authenticated account view appeared. |
| Customer navigation | Navigate overview, transfer, history, account, profile, notifications, settings, help | Navigation and quick-action routes are wired; mobile menu open/close and settings navigation were browser-tested at 390 px. |
| Dashboard activity chart | Change 1D/1W/1M/3M/1Y range | 1M selection/pressed state tested. Chart aggregates only completed backend transactions, with an explicit empty state. |
| Transactions | Filter by backend status and export current records | Existing filters and CSV export are implemented; the full matrix of statuses/export contents was not re-tested in this dashboard styling pass. |
| Transfer | Verify recipient, review, submit, show actual backend status/reasons | Backend integration and a real `UNDER_REVIEW` response were browser-tested. The UI does not claim that a pending/blocked transfer completed. |
| Clipboard and notifications | Copy account number; mark own notification read | Implemented with feedback and authenticated endpoints; not exhaustively re-run after the visual redesign. |
| Sound | Global mute, master volume, per-cue preferences | Local WAV requests succeeded; five per-cue controls and volume slider were visible; global enable/mute was exercised. |
| Account/master-admin controls | Create admin and deactivate non-master admin | Browser-tested earlier against an isolated test database; deactivation retains audit history. |
| Eagle network graph | Show real completed-transfer graph | Empty state and endpoint behavior tested; backend API tests assert real completed-transfer edges. |
| Responsive dashboard | Avoid horizontal overflow; usable mobile navigation | At a 375 px content viewport, the final settings and overview layouts measured 375 px scroll width; mobile navigation opened, closed, and navigated successfully. |
| Reduced motion | Respect OS preference | CSS/GSAP handling is implemented; not browser-tested under every device preference. |

See `TEST_REPORT.md` for automated results and known unverified flows.
