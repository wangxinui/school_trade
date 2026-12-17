"""Business logic: validation, serialization, and cross-module service calls.

Module boundaries (contract.md §1): claims/orders/reports never write
items.status directly — they always route through `core.state`.
"""
import os
import re
from datetime import datetime, time as dt_time, timedelta, timezone as dt_tz
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from . import state
from .errors import (
    AlreadyHandled,
    Forbidden,
    RateLimited,
    StateConflict,
    ValidationFailed,
)
from .models import Claim, Item, ItemImage, ItemTransition, Order, Report, User

# ---- enums ----
TYPES = {"lost", "found", "sell"}
CATEGORIES = {"证件", "电子产品", "书籍", "生活用品", "其他"}
CAMPUSES = {"东校区", "西校区", "南校区", "北校区"}
REPORT_REASONS = {"fake", "banned", "fraud", "duplicate", "other"}

_PHONE_RE = re.compile(r"1[3-9]\d{9}")
_WECHAT_RE = re.compile(
    r"(微信|wx|vx|wechat)\s*[:：]?\s*[a-zA-Z0-9_-]{5,20}|v\s*[:：]\s*[a-zA-Z0-9_-]{5,20}",
    re.IGNORECASE,
)
_NON_SYMBOL_RE = re.compile(r"[0-9A-Za-z\u4e00-\u9fff]")


# ---- time (BR-08: UTC in/out, UTC+8 only in the client) ----
def utc_iso(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = timezone.make_aware(dt, dt_tz.utc)
    return dt.astimezone(dt_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_datetime(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = timezone.make_aware(dt, dt_tz.utc)
    return dt.astimezone(dt_tz.utc)


def parse_price(value):
    if isinstance(value, bool):
        return None
    if value in (None, ""):
        return None
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if d < 0 or d > Decimal("9999.99"):
        return None
    if d.as_tuple().exponent < -2:
        return None
    return d.quantize(Decimal("0.01"))


def _price_value(price):
    return float(price) if price is not None else None


def media_url(object_key):
    if not object_key:
        return None
    return settings.MEDIA_URL + object_key


# ---- serialization ----
def serialize_user(user):
    return {"id": user.id, "nickname": user.display_nickname}


def serialize_transition(t):
    return {
        "id": t.id,
        "fromStatus": t.from_status,
        "toStatus": t.to_status,
        "operatorType": t.operator_type,
        "operator": t.operator.display_nickname if t.operator else None,
        "reason": t.reason,
        "createdAt": utc_iso(t.created_at),
    }


def serialize_item_list(item):
    cover = item.images.order_by("sort").first()
    return {
        "id": item.id,
        "type": item.type,
        "title": item.title,
        "category": item.category,
        "campus": item.campus,
        "location": item.location,
        "occurredAt": utc_iso(item.occurred_at),
        "price": _price_value(item.price),
        "status": item.status,
        "coverKey": cover.object_key if cover else None,
        "coverUrl": media_url(cover.object_key) if cover else None,
        "imageCount": item.images.count(),
        "owner": serialize_user(item.owner),
    }


def serialize_item_detail(item):
    data = serialize_item_list(item)
    data["description"] = item.description
    data["ownerId"] = item.owner_id
    data["images"] = [
        {"objectKey": img.object_key, "url": media_url(img.object_key), "sort": img.sort}
        for img in item.images.order_by("sort")
    ]
    data["transitions"] = [
        serialize_transition(t) for t in item.transitions.order_by("created_at", "id")
    ]
    return data


def serialize_claim(claim):
    return {
        "id": claim.id,
        "itemId": claim.item_id,
        "status": claim.status,
        "statement": claim.statement,
        "reason": claim.reason,
        "createdAt": utc_iso(claim.created_at),
        "decidedAt": utc_iso(claim.decided_at),
        "applicant": serialize_user(claim.applicant),
    }


def serialize_order(order, viewer_id=None):
    cover = order.item.images.order_by("sort").values_list("object_key", flat=True).first()
    return {
        "id": order.id,
        "itemId": order.item_id,
        "itemTitle": order.item.title,
        "itemType": order.item.type,
        "status": order.status,
        "buyerId": order.buyer_id,
        "sellerId": order.seller_id,
        "buyer": serialize_user(order.buyer),
        "seller": serialize_user(order.seller),
        "price": _price_value(order.item.price),
        "coverUrl": media_url(cover),
        "createdAt": utc_iso(order.created_at),
        "closedAt": utc_iso(order.closed_at),
    }


def serialize_report(report):
    return {
        "id": report.id,
        "targetType": report.target_type,
        "targetId": report.target_id,
        "reasonCode": report.reason_code,
        "detail": report.detail,
        "status": report.status,
        "createdAt": utc_iso(report.created_at),
        "handledAt": utc_iso(report.handled_at),
    }


# ---- validation ----
def _check_contact(text, field):
    if _PHONE_RE.search(text) or _WECHAT_RE.search(text):
        raise ValidationFailed("请勿填写联系方式，改用站内沟通", field=field)


def validate_item_payload(data):
    item_type = data.get("type")
    if item_type not in TYPES:
        raise ValidationFailed("请选择物品类型", field="type")

    title = (data.get("title") or "").strip()
    if not (4 <= len(title) <= 30):
        raise ValidationFailed("标题需 4–30 个字", field="title")
    if not _NON_SYMBOL_RE.search(title):
        raise ValidationFailed("标题不能为纯符号", field="title")
    _check_contact(title, "title")

    category = data.get("category")
    if category not in CATEGORIES:
        raise ValidationFailed("请选择分类", field="category")

    campus = data.get("campus")
    if campus not in CAMPUSES:
        raise ValidationFailed("请选择校区", field="campus")

    location = (data.get("location") or "").strip()
    if not location:
        raise ValidationFailed("请填写具体地点", field="location")
    if len(location) > 40:
        raise ValidationFailed("地点不超过 40 字", field="location")

    occurred_at = parse_datetime(data.get("occurredAt"))
    if occurred_at is None:
        raise ValidationFailed("请填写时间", field="occurredAt")
    if item_type in ("lost", "found") and occurred_at > timezone.now():
        raise ValidationFailed("时间不能晚于当前", field="occurredAt")

    description = (data.get("description") or "").strip() or None
    if description and len(description) > 500:
        raise ValidationFailed("描述不超过 500 字", field="description")
    if description:
        _check_contact(description, "description")

    if item_type == "sell":
        price = parse_price(data.get("price"))
        if price is None:
            raise ValidationFailed("价格需在 0–9999 之间", field="price")
    else:
        if data.get("price") not in (None, "", 0, "0", "0.00"):
            raise ValidationFailed("该类型不填价格", field="price")
        price = None

    return {
        "type": item_type,
        "title": title,
        "category": category,
        "campus": campus,
        "location": location,
        "occurred_at": occurred_at,
        "price": price,
        "description": description,
    }


def _bind_images(item, image_keys):
    keys = image_keys or []
    if len(keys) > settings.MAX_IMAGE_COUNT:
        raise ValidationFailed(f"最多 {settings.MAX_IMAGE_COUNT} 张图片", field="images")
    for sort, key in enumerate(keys):
        key = str(key).strip()
        if not key or ".." in key or key.startswith(("/", "\\")) or "\\" in key:
            raise ValidationFailed("图片标识非法", field="images")
        full = os.path.join(settings.MEDIA_ROOT, key)
        if not os.path.isfile(full):
            raise ValidationFailed("图片不存在或已失效", field="images")
        lower = key.lower()
        content_type = "image/png" if lower.endswith(".png") else "image/jpeg"
        ItemImage.objects.create(
            item=item,
            object_key=key,
            size_bytes=os.path.getsize(full),
            content_type=content_type,
            sort=sort,
        )


# ---- items ----
def create_item(user, data):
    payload = validate_item_payload(data)
    with transaction.atomic():
        item = Item.objects.create(owner=user, status=Item.Status.DRAFT, **payload)
        _bind_images(item, data.get("imageKeys"))
        item, record = state.apply_transition(
            item, Item.Status.PUBLISHED, operator=user, operator_type="user"
        )
    return item, record


def search_items(params):
    queryset = Item.objects.filter(
        status__in=[
            Item.Status.PUBLISHED,
            Item.Status.CLAIM_PENDING,
            Item.Status.HANDOVER,
            Item.Status.RESERVED,
        ]
    )

    item_types = [t for t in str(params.get("type", "")).split(",") if t]
    if not item_types:
        raise ValidationFailed("请选择链路类型", field="type")
    invalid = [t for t in item_types if t not in TYPES]
    if invalid:
        raise ValidationFailed("链路类型不合法", field="type")
    queryset = queryset.filter(type__in=item_types)

    category = params.get("category")
    if category:
        queryset = queryset.filter(category=category)

    campus = params.get("campus")
    if campus:
        queryset = queryset.filter(campus=campus)

    from_dt = parse_datetime(params.get("from"))
    to_dt = parse_datetime(params.get("to"))
    if from_dt:
        queryset = queryset.filter(occurred_at__gte=from_dt)
    if to_dt:
        queryset = queryset.filter(occurred_at__lte=to_dt)

    min_price = parse_price(params.get("minPrice"))
    max_price = parse_price(params.get("maxPrice"))
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValidationFailed("价格区间不合法", field="minPrice")
    if min_price is not None:
        # BR-11: 免费（price=0）不受 minPrice 过滤
        queryset = queryset.filter(Q(price__gte=min_price) | Q(price=0))
    if max_price is not None:
        queryset = queryset.filter(price__lte=max_price)

    page = _int_param(params.get("page"), 1, 1, 10**6)
    size = _int_param(params.get("size"), 20, 1, 50)

    total = queryset.count()
    items = queryset.order_by("-created_at", "-id")[(page - 1) * size: page * size]
    return page, size, total, list(items)


def _int_param(value, default, low, high):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


# ---- claims ----
def create_claim(user, item, statement):
    statement = (statement or "").strip()
    if not statement:
        raise ValidationFailed("请填写认领说明", field="statement")
    if len(statement) > 300:
        raise ValidationFailed("认领说明不超过 300 字", field="statement")
    if user.id == item.owner_id:
        raise Forbidden("不能认领自己发布的记录")
    with transaction.atomic():
        locked = Item.objects.select_for_update().get(pk=item.pk)
        if locked.type != Item.Type.FOUND:
            raise Forbidden("仅拾获记录可认领")
        if locked.status != Item.Status.PUBLISHED:
            raise StateConflict()
        claim = Claim.objects.create(item=locked, applicant=user, statement=statement)
        state.apply_transition(locked, Item.Status.CLAIM_PENDING, operator=user, operator_type="user")
    return claim


def list_claims(user, item):
    # contract: 发布者或审核员可见审批列表
    if user.id != item.owner_id and user.role not in (User.Role.REVIEWER, User.Role.ADMIN):
        raise Forbidden()
    return list(item.claims.order_by("created_at", "id"))


def approve_claim(user, claim):
    with transaction.atomic():
        locked = Claim.objects.select_for_update().get(pk=claim.pk)
        if locked.item.owner_id != user.id:
            raise Forbidden()
        if locked.status != Claim.Status.PENDING:
            raise AlreadyHandled("该申请已被处理")
        item = Item.objects.select_for_update().get(pk=locked.item_id)
        if item.status != Item.Status.CLAIM_PENDING:
            raise StateConflict()
        locked.status = Claim.Status.APPROVED
        locked.decided_by = user
        locked.decided_at = timezone.now()
        locked.save(update_fields=["status", "decided_by", "decided_at"])
        # ADR-002 / AC-CLAIM-03: 其余待审申请置为 rejected
        Claim.objects.filter(item=item, status=Claim.Status.PENDING).exclude(pk=locked.pk).update(
            status=Claim.Status.REJECTED, decided_by=user, decided_at=timezone.now(),
            reason="已由他人认领",
        )
        state.apply_transition(item, Item.Status.HANDOVER, operator=user, operator_type="user")
    return locked


def reject_claim(user, claim, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("驳回必须填写原因", field="reason")
    if len(reason) > 200:
        raise ValidationFailed("原因不超过 200 字", field="reason")
    with transaction.atomic():
        locked = Claim.objects.select_for_update().get(pk=claim.pk)
        if locked.item.owner_id != user.id:
            raise Forbidden()
        if locked.status != Claim.Status.PENDING:
            raise AlreadyHandled("该申请已被处理")
        item = Item.objects.select_for_update().get(pk=locked.item_id)
        if item.status != Item.Status.CLAIM_PENDING:
            raise StateConflict()
        locked.status = Claim.Status.REJECTED
        locked.decided_by = user
        locked.decided_at = timezone.now()
        locked.reason = reason
        locked.save(update_fields=["status", "decided_by", "decided_at", "reason"])
        state.apply_transition(item, Item.Status.PUBLISHED, operator=user, operator_type="user", reason=reason)
    return locked


# ---- orders ----
def create_order(user, item):
    if user.id == item.owner_id:
        raise Forbidden("不能预订自己发布的记录")
    with transaction.atomic():
        locked = Item.objects.select_for_update().get(pk=item.pk)
        if locked.type != Item.Type.SELL:
            raise Forbidden("仅出售记录可预订")
        if locked.status != Item.Status.PUBLISHED:
            raise StateConflict()
        # BR-04: 同一 item 至多一条有效订单
        if Order.objects.filter(item=locked, status=Order.Status.RESERVED).exists():
            raise StateConflict("该物品已被预订")
        order = Order.objects.create(item=locked, buyer=user, seller_id=locked.owner_id)
        state.apply_transition(locked, Item.Status.RESERVED, operator=user, operator_type="user")
    return order


def cancel_order(user, order):
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if locked.buyer_id != user.id:
            raise Forbidden()
        if locked.status != Order.Status.RESERVED:
            raise AlreadyHandled("该订单已被处理")
        item = Item.objects.select_for_update().get(pk=locked.item_id)
        locked.status = Order.Status.CANCELLED
        locked.closed_at = timezone.now()
        locked.save(update_fields=["status", "closed_at"])
        state.apply_transition(item, Item.Status.PUBLISHED, operator=user, operator_type="user")
    return locked


def complete_order(user, order):
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if user.id not in (locked.buyer_id, locked.seller_id):
            raise Forbidden()
        if locked.status != Order.Status.RESERVED:
            raise StateConflict("该订单已不可成交")
        item = Item.objects.select_for_update().get(pk=locked.item_id)
        locked.status = Order.Status.COMPLETED
        locked.closed_at = timezone.now()
        locked.save(update_fields=["status", "closed_at"])
        state.apply_transition(item, Item.Status.COMPLETED, operator=user, operator_type="user")
    return locked


# ---- lost recovery (找回率口径，Q-04：发布者确认找回) ----
def mark_recovered(user, item):
    if user.id != item.owner_id:
        raise Forbidden("仅发布者可标记找回")
    with transaction.atomic():
        locked = Item.objects.select_for_update().get(pk=item.pk)
        if locked.type != Item.Type.LOST:
            raise Forbidden("仅丢失记录可标记找回")
        if locked.status != Item.Status.PUBLISHED:
            raise StateConflict()
        state.apply_transition(locked, Item.Status.COMPLETED, operator=user, operator_type="user", reason="已找回")
    return locked


# ---- metrics (contract.md API-ADMIN-METRICS，口径 prd.md §7) ----
def metrics(from_date, to_date):
    # from_date / to_date 为 date；按 UTC 自然日闭区间统计
    start = datetime.combine(from_date, dt_time.min, tzinfo=dt_tz.utc)
    end = datetime.combine(to_date, dt_time.max, tzinfo=dt_tz.utc)

    items_in_range = Item.objects.filter(created_at__range=(start, end)).exclude(status=Item.Status.DRAFT)
    publish_count = items_in_range.count()

    deals = Order.objects.filter(status=Order.Status.COMPLETED, closed_at__range=(start, end))
    deal_count = deals.count()
    deal_amount = float(deals.aggregate(s=Sum("item__price"))["s"] or Decimal("0"))
    giveaway_count = deals.filter(item__price=0).count()

    approved_count = Claim.objects.filter(
        status=Claim.Status.APPROVED, decided_at__range=(start, end)
    ).count()
    found_published = items_in_range.filter(type=Item.Type.FOUND).count()
    claim_success_rate = round(approved_count / found_published, 4) if found_published else None

    recovered_count = ItemTransition.objects.filter(
        to_status=Item.Status.COMPLETED, created_at__range=(start, end), item__type=Item.Type.LOST
    ).count()
    lost_published = items_in_range.filter(type=Item.Type.LOST).count()
    recovery_rate = round(recovered_count / lost_published, 4) if lost_published else None

    # 趋势：按日聚合，>90 天按周聚合（design.md）
    daily = []
    cursor = from_date
    while cursor <= to_date:
        daily.append(cursor)
        cursor += timedelta(days=1)

    pub_map = {
        row["d"]: row["c"]
        for row in items_in_range.annotate(d=TruncDate("created_at")).values("d").annotate(c=Count("id"))
    }
    deal_map = {
        row["d"]: row["c"]
        for row in deals.annotate(d=TruncDate("closed_at")).values("d").annotate(c=Count("id"))
    }

    if len(daily) <= 90:
        trend = [
            {"date": d.isoformat(), "publish": pub_map.get(d, 0), "deal": deal_map.get(d, 0)}
            for d in daily
        ]
    else:
        weekly = {}
        for d in daily:
            week_start = d - timedelta(days=d.weekday())
            bucket = weekly.setdefault(week_start, {"date": week_start.isoformat(), "publish": 0, "deal": 0})
            bucket["publish"] += pub_map.get(d, 0)
            bucket["deal"] += deal_map.get(d, 0)
        trend = [weekly[k] for k in sorted(weekly)]

    cat_map = {
        row["category"]: row["c"]
        for row in items_in_range.values("category").annotate(c=Count("id"))
    }
    category_dist = [
        {"category": cat, "count": cnt}
        for cat, cnt in sorted(cat_map.items(), key=lambda kv: -kv[1])
    ]

    return {
        "from": from_date.isoformat(),
        "to": to_date.isoformat(),
        "publishCount": publish_count,
        "dealCount": deal_count,
        "dealAmount": round(deal_amount, 2),
        "giveawayCount": giveaway_count,
        "claimSuccessRate": claim_success_rate,
        "recoveryRate": recovery_rate,
        "trend": trend,
        "categoryDist": category_dist,
    }


# ---- reports ----
def create_report(user, data):
    target_type = data.get("targetType")
    if target_type not in (Report.TargetType.ITEM, Report.TargetType.USER):
        raise ValidationFailed("举报目标类型不合法", field="targetType")
    target_id = data.get("targetId")
    if target_id in (None, ""):
        raise ValidationFailed("缺少举报目标", field="targetId")
    reason_code = data.get("reasonCode")
    if reason_code not in REPORT_REASONS:
        raise ValidationFailed("请选择举报原因", field="reasonCode")
    detail = (data.get("detail") or "").strip() or None
    if reason_code == Report.Reason.OTHER and not detail:
        raise ValidationFailed("选择“其他”时必须填写说明", field="detail")
    if detail and len(detail) > 200:
        raise ValidationFailed("说明不超过 200 字", field="detail")

    # BR-10: 同一用户 24h 内对同一目标最多 3 次
    since = timezone.now() - timedelta(hours=24)
    recent = Report.objects.filter(
        reporter=user, target_type=target_type, target_id=target_id, created_at__gte=since
    ).count()
    if recent >= settings.REPORT_RATE_LIMIT:
        raise RateLimited()

    report = Report.objects.create(
        target_type=target_type,
        target_id=target_id,
        reporter=user,
        reason_code=reason_code,
        detail=detail,
        status=Report.Status.PENDING,
    )
    return report


# ---- admin ----
def admin_takedown(user, item, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("下架必须填写原因", field="reason")
    if len(reason) > 200:
        raise ValidationFailed("原因不超过 200 字", field="reason")
    with transaction.atomic():
        locked = Item.objects.select_for_update().get(pk=item.pk)
        state.apply_transition(locked, Item.Status.REMOVED, operator=user, operator_type="admin", reason=reason)
    return locked


def admin_resolve_report(user, report, decision):
    if decision not in ("upheld", "dismissed"):
        raise ValidationFailed("处理结论不合法", field="decision")
    with transaction.atomic():
        locked = Report.objects.select_for_update().get(pk=report.pk)
        if locked.status != Report.Status.PENDING:
            raise AlreadyHandled("该举报已被处理")
        locked.handled_by = user
        locked.handled_at = timezone.now()
        if decision == "upheld":
            locked.status = Report.Status.UPHELD
            if locked.target_type == Report.TargetType.ITEM:
                item = Item.objects.select_for_update().get(pk=locked.target_id)
                state.apply_transition(
                    item, Item.Status.REMOVED, operator=user, operator_type="admin", reason="举报成立"
                )
        else:
            locked.status = Report.Status.DISMISSED
        locked.save(update_fields=["status", "handled_by", "handled_at"])
    return locked
