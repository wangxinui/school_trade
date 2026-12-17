"""Data model, mirroring contract.md §3.

Field names and semantics follow the contract; table names use snake_case
(users, items, item_images, claims, orders, reports, item_transitions,
notifications). Notifications are P1 and intentionally omitted for now.
"""
from django.db import models


class User(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "学生"
        REVIEWER = "reviewer", "审核员"
        ADMIN = "admin", "管理员"

    class Status(models.TextChoices):
        ACTIVE = "active", "正常"
        BANNED = "banned", "封禁"

    email = models.EmailField(max_length=120, unique=True)
    nickname = models.CharField(max_length=30)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    banned_reason = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "users"
        indexes = [
            models.Index(fields=["role", "status"], name="idx_users_role_status"),
        ]

    @property
    def is_banned(self):
        return self.status == self.Status.BANNED

    @property
    def display_nickname(self):
        # 展示脱敏：首字 + **（design.md §1.4）
        return (self.nickname[:1] + "**") if self.nickname else "**"

    def __str__(self):
        return self.email


class Item(models.Model):
    class Type(models.TextChoices):
        LOST = "lost", "丢失"
        FOUND = "found", "拾获"
        SELL = "sell", "出售"

    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        PUBLISHED = "published", "发布中"
        CLAIM_PENDING = "claim_pending", "待审"
        HANDOVER = "handover", "待交接"
        RESERVED = "reserved", "已预订"
        COMPLETED = "completed", "已完成"
        DELISTED = "delisted", "已下架"
        REMOVED = "removed", "已移除"
        EXPIRED = "expired", "已过期"
        CLOSED = "closed", "已关闭"

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="items")
    type = models.CharField(max_length=10, choices=Type.choices)
    title = models.CharField(max_length=30)
    category = models.CharField(max_length=20)
    campus = models.CharField(max_length=10)
    location = models.CharField(max_length=40)
    occurred_at = models.DateTimeField()
    price = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    description = models.CharField(max_length=500, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "items"
        indexes = [
            models.Index(fields=["status", "type", "created_at"], name="idx_items_list"),
            models.Index(fields=["status", "category", "created_at"], name="idx_items_cat"),
            models.Index(fields=["status", "campus", "created_at"], name="idx_items_campus"),
            models.Index(fields=["status", "price", "created_at"], name="idx_items_price"),
            models.Index(fields=["owner", "status"], name="idx_items_owner"),
        ]

    def __str__(self):
        return f"#{self.id} {self.title}"


class ItemImage(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="images")
    object_key = models.CharField(max_length=255)
    size_bytes = models.IntegerField()
    content_type = models.CharField(max_length=50)
    sort = models.SmallIntegerField()

    class Meta:
        db_table = "item_images"
        constraints = [
            models.UniqueConstraint(fields=["item", "sort"], name="uk_item_sort"),
        ]


class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "待审"
        APPROVED = "approved", "已通过"
        REJECTED = "rejected", "已驳回"
        WITHDRAWN = "withdrawn", "已撤回"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="claims")
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name="claims")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    statement = models.CharField(max_length=300)
    decided_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="decided_claims"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "claims"
        indexes = [
            models.Index(fields=["item", "status"], name="idx_claims_item_status"),
            models.Index(fields=["applicant", "created_at"], name="idx_claims_applicant"),
        ]


class Order(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "已预订"
        COMPLETED = "completed", "已完成"
        CANCELLED = "cancelled", "已取消"
        EXPIRED = "expired", "已过期"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="orders")
    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="buy_orders")
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sell_orders")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders"
        indexes = [
            models.Index(fields=["item", "status"], name="idx_orders_item_status"),
            models.Index(fields=["buyer", "status"], name="idx_orders_buyer_status"),
            models.Index(fields=["seller", "status"], name="idx_orders_seller_status"),
        ]


class Report(models.Model):
    class TargetType(models.TextChoices):
        ITEM = "item", "物品"
        USER = "user", "用户"

    class Reason(models.TextChoices):
        FAKE = "fake", "虚假信息"
        BANNED = "banned", "违禁物品"
        FRAUD = "fraud", "骚扰诈骗"
        DUPLICATE = "duplicate", "重复发布"
        OTHER = "other", "其他"

    class Status(models.TextChoices):
        PENDING = "pending", "待处理"
        UPHELD = "upheld", "已成立"
        DISMISSED = "dismissed", "已驳回"

    target_type = models.CharField(max_length=10, choices=TargetType.choices)
    target_id = models.BigIntegerField()
    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reports")
    reason_code = models.CharField(max_length=10, choices=Reason.choices)
    detail = models.CharField(max_length=200, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    handled_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="handled_reports"
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reports"
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_reports_status_created"),
            models.Index(fields=["reporter", "target_id", "created_at"], name="idx_reports_reporter"),
        ]


class ItemTransition(models.Model):
    class OperatorType(models.TextChoices):
        USER = "user", "用户"
        SYSTEM = "system", "系统"
        ADMIN = "admin", "管理员"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="transitions")
    from_status = models.CharField(max_length=20)
    to_status = models.CharField(max_length=20)
    operator = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="transitions"
    )
    operator_type = models.CharField(max_length=10, choices=OperatorType.choices)
    reason = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "item_transitions"
        indexes = [
            models.Index(fields=["item", "created_at"], name="idx_transitions_item"),
        ]
