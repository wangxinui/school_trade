"""Scheduled state transitions (rollback.md M-07): reservation timeout,
handover timeout, and listing expiry. All system transitions go through the
state machine and are recorded with operator_type='system'."""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core import state
from core.models import Item, Order


class Command(BaseCommand):
    help = "执行超时与过期迁移（预订 48h、交接 7d、发布 60/90d）"

    def handle(self, *args, **options):
        now = timezone.now()

        # 预订超时：reserved 订单超过 48h -> 取消并回到 published
        reserve_cutoff = now - timedelta(hours=settings.RESERVE_TIMEOUT_HOURS)
        expired_orders = Order.objects.filter(
            status=Order.Status.RESERVED, created_at__lte=reserve_cutoff
        ).select_for_update()
        for order in expired_orders:
            with transaction.atomic():
                item = Item.objects.select_for_update().get(pk=order.item_id)
                order.status = Order.Status.EXPIRED
                order.closed_at = now
                order.save(update_fields=["status", "closed_at"])
                state.apply_transition(item, Item.Status.PUBLISHED, operator_type="system")
            self.stdout.write(f"订单 #{order.id} 超时取消")

        # 交接超时：handover 超过 7d -> closed
        handover_cutoff = now - timedelta(days=settings.HANDOVER_TIMEOUT_DAYS)
        handover_items = Item.objects.filter(
            status=Item.Status.HANDOVER, updated_at__lte=handover_cutoff
        )
        for item in handover_items:
            with transaction.atomic():
                locked = Item.objects.select_for_update().get(pk=item.pk)
                state.apply_transition(locked, Item.Status.CLOSED, operator_type="system", reason="超时未确认")
            self.stdout.write(f"物品 #{item.id} 交接超时关闭")

        # 发布超期：published / claim_pending 超期 -> expired
        for item_type, days in settings.EXPIRE_DAYS.items():
            cutoff = now - timedelta(days=days)
            stale = Item.objects.filter(
                type=item_type,
                status__in=[Item.Status.PUBLISHED, Item.Status.CLAIM_PENDING],
                created_at__lte=cutoff,
            )
            for item in stale:
                with transaction.atomic():
                    locked = Item.objects.select_for_update().get(pk=item.pk)
                    state.apply_transition(locked, Item.Status.EXPIRED, operator_type="system", reason="超期未结束")
                self.stdout.write(f"物品 #{item.id} 已过期")

        self.stdout.write("完成")
