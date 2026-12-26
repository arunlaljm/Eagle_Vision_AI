from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.live_event import LiveEvent
from app.models.notification import Notification
from app.models.user import User


_ALLOWED_TRANSITIONS = {
    ("PENDING_APPROVAL", "APPROVE"): "ACTIVE",
    ("UNDER_REVIEW", "APPROVE"): "ACTIVE",
    ("PENDING_APPROVAL", "UNDER_REVIEW"): "UNDER_REVIEW",
    ("ACTIVE", "UNDER_REVIEW"): "UNDER_REVIEW",
    ("PENDING_APPROVAL", "BLOCK"): "BLOCKED",
    ("ACTIVE", "BLOCK"): "BLOCKED",
    ("UNDER_REVIEW", "BLOCK"): "BLOCKED",
    ("BLOCKED", "FREEZE"): "FROZEN",
    ("FROZEN", "UNFREEZE"): "ACTIVE",
    ("FROZEN", "UNBLOCK"): "ACTIVE",
    ("ACTIVE", "FREEZE"): "FROZEN",
    ("UNDER_REVIEW", "FREEZE"): "FROZEN",
    ("PENDING_APPROVAL", "FREEZE"): "FROZEN",
    ("BLOCKED", "UNBLOCK"): "ACTIVE"
}


def decide_account(
    db: Session,
    account_number: str,
    investigator: User,
    action: str,
    reason: str
) -> Account:
    account = db.query(Account).filter(
        Account.account_number == account_number
    ).with_for_update().first()
    if account is None:
        raise ApplicationError(404, "ACCOUNT_NOT_FOUND", "Account was not found.")
    if account.behaviour_profile == "SIMULATION_CUSTOMER":
        raise ApplicationError(404, "ACCOUNT_NOT_FOUND", "Account was not found.")

    previous_status = account.status
    if action == "UNBLOCK":
        if previous_status != "BLOCKED":
            raise ApplicationError(
                409,
                "ACCOUNT_NOT_BLOCKED",
                "Only a blocked account can be unblocked."
            )
        block_record = db.query(AuditLog).filter(
            AuditLog.entity_type == "Account",
            AuditLog.entity_id == str(account.id),
            AuditLog.action == "ACCOUNT_BLOCK"
        ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).first()
        restore_status = (
            block_record.details.get("previous_status")
            if block_record else None
        )
        if restore_status not in {"ACTIVE", "UNDER_REVIEW", "PENDING_APPROVAL"}:
            raise ApplicationError(
                409,
                "ACCOUNT_RESTORE_STATE_INVALID",
                "The account's previous permitted status could not be verified."
            )
        new_status = restore_status
    elif action == "UNFREEZE":
        if previous_status != "FROZEN":
            raise ApplicationError(
                409,
                "ACCOUNT_NOT_FROZEN",
                "Only a frozen account can be unfrozen."
            )
        new_status = "ACTIVE"
    else:
        new_status = _ALLOWED_TRANSITIONS.get((previous_status, action))
        if new_status is None:
            raise ApplicationError(
                409,
                "INVALID_ACCOUNT_TRANSITION",
                f"Action {action} is not valid for an account in {previous_status}."
            )

    changed = db.query(Account).filter(
        Account.id == account.id,
        Account.status == previous_status
    ).update(
        {Account.status: new_status},
        synchronize_session=False
    )
    if changed != 1:
        db.rollback()
        raise ApplicationError(
            409,
            "ACCOUNT_STATE_CHANGED",
            "The account status changed before this action could be applied."
        )

    now = datetime.now(timezone.utc)
    db.add(AuditLog(
        actor_user_id=investigator.id,
        action=f"ACCOUNT_{action}",
        entity_type="Account",
        entity_id=str(account.id),
        details={
            "account_number": account.account_number,
            "previous_status": previous_status,
            "new_status": new_status,
            "reason": reason.strip(),
            "actor_username": investigator.username,
            "occurred_at": now.isoformat()
        }
    ))
    if action == "BLOCK":
        title = "Account Restricted"
        message = (
            "Your account has been restricted following a security review. "
            "Please contact support for further assistance."
        )
    elif action == "FREEZE":
        title = "Account Temporarily Frozen"
        message = (
            "Your account has been temporarily frozen. "
            "Transactions are unavailable until the restriction is reviewed."
        )
    elif action == "UNBLOCK":
        title = "Account Access Restored"
        message = (
            "Your account is active again. "
            "You can continue using the available banking services."
        )
    elif action == "UNFREEZE":
        title = "Account Unfrozen"
        message = (
            "Your account freeze has been lifted. "
            "You can now continue with eligible transactions."
        )
    else:
        title = "Account status updated"
        message = "Your account status has changed."
    db.add(Notification(
        user_id=account.user_id,
        title=title,
        message=message,
        payload={
            "account_number": account.account_number,
            "status": new_status,
            "event_type": f"account.{action.lower()}"
        }
    ))
    db.add(LiveEvent(
        event_type=f"account.{action.lower()}",
        entity_type="Account",
        entity_id=str(account.id),
        customer_user_id=account.user_id,
        staff_visible=True,
        payload={
            "account_number": account.account_number,
            "status": new_status,
            "previous_status": previous_status,
            "reason": reason.strip(),
            "actor_user_id": investigator.id
        }
    ))
    db.commit()
    db.refresh(account)
    return account
