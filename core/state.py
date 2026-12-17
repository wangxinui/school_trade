"""Item state machine (BR-01/BR-07/BR-09).

Only this module mutates `items.status`, and every migration also appends an
`ItemTransition` row inside the same transaction. Transitions are append-only.
"""
from django.db import transaction

from .errors import StateConflict
from .models import Item, ItemTransition

# from -> allowed to (prd.md §5.1/5.2, contract.md §6).
ALLOWED = {
    "draft": {"published"},
    # published -> completed 仅对 lost（发布者确认找回，Q-04），类型条件在服务层校验
    "published": {"claim_pending", "delisted", "reserved", "removed", "expired", "completed"},
    "claim_pending": {"handover", "published", "removed", "expired"},
    "handover": {"completed", "closed", "removed"},
    "reserved": {"published", "completed", "removed"},
}

TERMINAL = {"completed", "closed", "removed", "expired", "delisted"}


def can_transition(from_status, to_status):
    if from_status in TERMINAL:
        return False
    if to_status == "removed":
        # "任意 → removed"（审核员下架），限定未终态。
        return True
    return to_status in ALLOWED.get(from_status, set())


def apply_transition(locked_item, to_status, operator=None, operator_type="user", reason=None):
    """Mutate an already-locked item, appending the transition row. Caller must
    hold the row lock (select_for_update) and an open transaction."""
    from_status = locked_item.status
    if not can_transition(from_status, to_status):
        raise StateConflict()
    record = ItemTransition.objects.create(
        item=locked_item,
        from_status=from_status,
        to_status=to_status,
        operator=operator,
        operator_type=operator_type,
        reason=reason,
    )
    locked_item.status = to_status
    locked_item.save(update_fields=["status", "updated_at"])
    return locked_item, record


def transition(item, to_status, operator=None, operator_type="user", reason=None):
    """Lock the row, validate the state hop, persist status + transition atomically."""
    with transaction.atomic():
        locked = Item.objects.select_for_update().get(pk=item.pk)
        return apply_transition(locked, to_status, operator, operator_type, reason)
