"""Authorized, per-user notifications projected from committed desk events.

No AI calls, background jobs, schema changes or changes to the case lifecycle.
Latest event per case/type avoids spam; read receipts are isolated audit records,
not CaseTransition events (so they do not alter case history/updated_at).
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from . import case_desk as desk
from . import casework as cw
from .models import AuditEvent, User

RECEIPT = "CaseDeskNotificationReceipt"
WINDOW = timedelta(days=30)
MAX_CASES = 300
MAX_NOTIFICATIONS = 100
EVENTS = tuple("DESK_" + name for name in (
    "SEND", "REASSIGN", "REOPEN", "PROPERTIES", "ACCEPT", "RETURN",
    "REQUEST_INFO", "RESPOND", "SUBMIT", "REVISION", "APPROVE", "RESOLVE",
))


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _receipt_key(uid, key):
    return f"case-desk-notification:{uid}:{key}"


def _current_events(db, ids):
    if not ids:
        return {}
    # Fetch only the latest event of each notification kind per case, rather
    # than replaying notes, checklists, uploads or drafts on every poll.
    latest = db.query(func.max(cw.CaseTransition.id).label("event_id")).filter(
        cw.CaseTransition.case_id.in_(ids), cw.CaseTransition.action.in_(EVENTS)
    ).group_by(cw.CaseTransition.case_id, cw.CaseTransition.action).subquery()
    rows = db.query(cw.CaseTransition).join(latest, cw.CaseTransition.id == latest.c.event_id).all()
    by_case = {}
    for row in rows:
        by_case.setdefault(row.case_id, {})[row.action.removeprefix("DESK_")] = row
    return by_case


def _receipt_ids(db, uid, rows):
    keys = [_receipt_key(uid, row["id"]) for row in rows]
    read = set()
    for i in range(0, len(keys), 250):
        found = db.query(AuditEvent.external_id).filter(
            AuditEvent.subject_type == RECEIPT,
            AuditEvent.subject_id == f"case-notification-user:{uid}",
            AuditEvent.external_id.in_(keys[i:i + 250]),
        ).all()
        read.update(x[0] for x in found)
    return read


def notification_feed(db, p, uid, *, now=None):
    """Return a bounded recent inbox plus still-open actionable events.

    Authorization is reapplied against current case scope/assignee, on every
    read. An officer only receives events from their current assignment cycle.
    """
    cw._require(p)
    now = _utc(now or datetime.now(timezone.utc))
    cutoff = now - WINDOW
    is_cc = desk.is_coordinator(p)
    # Match the board's bounded case scope. A closed case is retained for the
    # recent history window; open cases may have outstanding older actions.
    managed = db.query(cw.CaseTransition.case_id).filter(
        cw.CaseTransition.action.like("DESK_%")
    ).distinct().subquery()
    cases = desk.desk_query(db, p, uid).join(
        managed, managed.c.case_id == cw.CaseAssignment.id
    ).filter(or_(
        cw.CaseAssignment.status != "CLOSED",
        cw.CaseAssignment.updated_at >= cutoff.replace(tzinfo=None),
    )).order_by(
        cw.CaseAssignment.updated_at.desc(), cw.CaseAssignment.id.desc()
    ).limit(MAX_CASES + 1).all()
    limited = len(cases) > MAX_CASES
    cases = cases[:MAX_CASES]
    metadata = desk.latest_metadata(db, [c.id for c in cases])
    events = _current_events(db, [c.id for c in cases])
    rows = []

    for case in cases:
        meta = metadata.get(case.id)
        if not meta or not desk.desk_visible(case, p, uid, meta):
            continue
        # Originating-team read access is not approval/assignment authority.
        # Notify only eligible coordinators or the active assigned officer.
        if is_cc and not desk._coordinator(case, p, uid):
            continue
        if not is_cc and not desk._worker(case, p, uid):
            continue
        stage = meta["stage"]
        ev = events.get(case.id, {})
        # The current assignment cycle starts at the latest send, reassignment
        # or reopen. Do not expose any previous officer's notification history.
        epoch = max((ev[k].id for k in ("SEND", "REASSIGN", "REOPEN") if k in ev), default=0)

        def add(kind, event, *, actionable=False, handled=False):
            if not event or event.actor_id == uid or (not is_cc and event.id < epoch):
                return
            at = _utc(event.happened_at)
            if at < cutoff and not actionable:
                return
            rows.append({
                "id": f"event:{event.id}", "case_id": case.id,
                "case_created_at": _utc(case.created_at).isoformat(),
                "title": case.title, "stage": stage, "kind": kind,
                "actor_id": event.actor_id, "at": at.isoformat(),
                "requires_action": actionable, "handled": handled and not actionable,
                "due_date": meta.get("due_date") or "",
            })

        if is_cc:
            add("ASSIGNMENT_RETURNED", ev.get("RETURN"),
                actionable=stage == "DRAFT" and bool(meta.get("returned")), handled=True)
            # Same approval scope as the case detail's reviewer permission.
            review_scope = p.get("geographic_scope") == "Nationwide" or cw._team(p) == (case.target_scope, case.target_province)
            if review_scope and ev.get("SUBMIT"):
                submitted = ev["SUBMIT"]
                revision = ev.get("REVISION")
                resubmitted = revision and epoch < revision.id < submitted.id
                add("REPORT_RESUBMITTED" if resubmitted else "APPROVAL_REQUIRED",
                    submitted, actionable=stage == "SUBMITTED", handled=True)
            add("INFORMATION_REQUESTED", ev.get("REQUEST_INFO"),
                actionable=stage == "INFORMATION" and bool(meta.get("information")), handled=True)
            add("ASSIGNMENT_ACCEPTED", ev.get("ACCEPT"))
            add("INFORMATION_RECEIVED", ev.get("RESPOND"))
            add("CASE_RESOLVED", max((ev[k] for k in ("APPROVE", "RESOLVE") if k in ev),
                                     key=lambda e: e.id, default=None))
        else:
            for key in ("SEND", "REASSIGN", "REOPEN"):
                event = ev.get(key)
                if event and event.id == epoch:
                    add("CASE_REOPENED" if key == "REOPEN" else "NEW_ASSIGNMENT",
                        event, actionable=stage == "ASSIGNED", handled=True)
            change = ev.get("PROPERTIES")
            if change and cw._json(change.details_json, {}).get("metadata", {}).get("stage") == "ASSIGNED":
                add("ASSIGNMENT_UPDATED", change, actionable=stage == "ASSIGNED", handled=True)
            revision_active = stage == "REVISION" or (
                stage == "INFORMATION" and (meta.get("information") or {}).get("return_stage") == "REVISION")
            add("REVISION_REQUIRED", ev.get("REVISION"), actionable=revision_active, handled=True)
            add("REPORT_APPROVED", max((ev[k] for k in ("APPROVE", "RESOLVE") if k in ev),
                                       key=lambda e: e.id, default=None))
            # Today the same officer records a response. Do not fabricate a
            # coordinator response or self-notify. If a different authorized
            # actor records a response in a future workflow, this maps it.
            add("INFORMATION_AVAILABLE", ev.get("RESPOND"))

        # Due dates are date-only in the existing desk. Treat today/tomorrow
        # in WIB as approaching; an overdue notice appears the following day.
        # One stable key per case, cycle, date and reminder type; no scheduled
        # jobs or repeated notifications on every poll.
        active_stages = ("ASSIGNED", "INVESTIGATING", "INFORMATION", "REVISION", "SUBMITTED", "APPROVED") if is_cc else (
            "ASSIGNED", "INVESTIGATING", "INFORMATION", "REVISION")
        if stage in active_stages and case.assignee_id and meta.get("due_date"):
            try:
                due = date.fromisoformat(meta["due_date"])
            except (TypeError, ValueError):
                continue
            today = now.astimezone(desk.WIB).date()
            if due < today or (not is_cc and due <= today + timedelta(days=1)):
                overdue = due < today
                kind = ("CASE_OVERDUE" if is_cc else "ASSIGNMENT_OVERDUE") if overdue else "DUE_APPROACHING"
                start = due + timedelta(days=1) if overdue else due - timedelta(days=1)
                at = datetime.combine(start, time.min, desk.WIB).astimezone(timezone.utc)
                rows.append({
                    "id": f"due:{case.id}:{epoch}:{due.isoformat()}:{kind}",
                    "case_id": case.id, "case_created_at": _utc(case.created_at).isoformat(),
                    "title": case.title, "stage": stage, "kind": kind,
                    "actor_id": None, "at": at.isoformat(), "requires_action": True,
                    "handled": False, "due_date": due.isoformat(),
                })

    # Outstanding tasks are retained before older informational notices.
    rows.sort(key=lambda row: (row["requires_action"], row["at"], row["id"]), reverse=True)
    limited = limited or len(rows) > MAX_NOTIFICATIONS
    rows = rows[:MAX_NOTIFICATIONS]
    actors = {row["actor_id"] for row in rows if row["actor_id"] is not None}
    names = {u.id: u.full_name or u.email for u in db.query(User).filter(User.id.in_(actors)).all()} if actors else {}
    read = _receipt_ids(db, uid, rows)
    for row in rows:
        row["actor_name"] = names.get(row.pop("actor_id"), "")
        row["read"] = _receipt_key(uid, row["id"]) in read
    return {"notifications": rows, "unread_count": sum(not row["read"] for row in rows),
            "limited": limited, "history_days": WINDOW.days}


def mark_read(db, p, uid, keys):
    """Only persist receipts for notifications currently authorized to this user."""
    current = notification_feed(db, p, uid)
    authorized = {row["id"]: row for row in current["notifications"]}
    for key in set(keys):
        row = authorized.get(key)
        if row is None or row["read"]:
            # A case may have moved/reassigned while the menu was open. No
            # receipt for an inaccessible/stale notification, no scope leak.
            continue
        external_id = _receipt_key(uid, key)
        try:
            with db.begin_nested():
                db.add(AuditEvent(
                    external_id=external_id, subject_type=RECEIPT,
                    subject_id=f"case-notification-user:{uid}", action="READ",
                    actor_id=str(uid), actor_name=p.get("name", ""),
                    changes_json="{}", occurred_at=datetime.now(timezone.utc).isoformat(),
                ))
                db.flush()
        except IntegrityError:
            # Another browser tab may already have saved the same receipt.
            if not db.query(AuditEvent.id).filter_by(external_id=external_id).first():
                raise
    db.commit()
    return notification_feed(db, p, uid)
