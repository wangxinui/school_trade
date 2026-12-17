"""HTTP layer: thin wrappers over core.services. Authorization lives here;
state mutation lives in core.state (via services)."""
import os
import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .auth import current_user, issue_token, require_active, require_role
from .errors import NotFound, ValidationFailed
from .models import Claim, Item, Order, Report, User

REVIEWER_ROLES = (User.Role.REVIEWER, User.Role.ADMIN)
ADMIN_ROLES = (User.Role.ADMIN,)


def _get_item(item_id):
    try:
        return Item.objects.get(pk=item_id)
    except Item.DoesNotExist:
        raise NotFound()


def _get_claim(claim_id):
    try:
        return Claim.objects.get(pk=claim_id)
    except Claim.DoesNotExist:
        raise NotFound()


def _get_order(order_id):
    try:
        return Order.objects.get(pk=order_id)
    except Order.DoesNotExist:
        raise NotFound()


def _get_report(report_id):
    try:
        return Report.objects.get(pk=report_id)
    except Report.DoesNotExist:
        raise NotFound()


class LoginView(APIView):
    authentication_classes = []

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        if "@" not in email:
            raise ValidationFailed("请输入校园邮箱", field="email")
        domain = email.rsplit("@", 1)[1]
        if domain not in settings.EMAIL_DOMAIN_WHITELIST:
            raise ValidationFailed("仅限校内邮箱", field="email")

        nickname = (request.data.get("nickname") or "").strip()
        user = User.objects.filter(email=email).first()
        if user is None:
            if not nickname:
                nickname = email.split("@")[0]
            nickname = nickname[:30]
            user = User.objects.create(email=email, nickname=nickname)
        return Response(
            {
                "token": issue_token(user),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "nickname": user.nickname,
                    "role": user.role,
                    "status": user.status,
                    "bannedReason": user.banned_reason,
                },
            }
        )


class ItemListCreateView(APIView):
    def get(self, request):
        page, size, total, items = services.search_items(request.query_params)
        return Response(
            {
                "items": [services.serialize_item_list(i) for i in items],
                "page": page,
                "size": size,
                "total": total,
            }
        )

    def post(self, request):
        user = require_active(request)
        item, record = services.create_item(user, request.data)
        data = services.serialize_item_detail(item)
        data["transitionId"] = record.id
        return Response(data, status=201)


class ItemDetailView(APIView):
    def get(self, request, item_id):
        item = _get_item(item_id)
        if item.status in (Item.Status.DRAFT, Item.Status.DELISTED, Item.Status.REMOVED):
            raise NotFound("该记录已下架或不存在")
        return Response(services.serialize_item_detail(item))


class ItemRecoverView(APIView):
    def post(self, request, item_id):
        user = require_active(request)
        item = _get_item(item_id)
        services.mark_recovered(user, item)
        return Response(services.serialize_item_detail(item))


class UploadView(APIView):
    def post(self, request):
        user = require_active(request)
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ValidationFailed("缺少上传文件", field="file")
        if uploaded.size > settings.MAX_IMAGE_BYTES:
            raise ValidationFailed("单张不超过 5MB", field="file")

        head = uploaded.read(8)
        uploaded.seek(0)
        if head[:3] == b"\xff\xd8\xff":
            ext, content_type = "jpg", "image/jpeg"
        elif head[:8] == b"\x89PNG\r\n\x1a\n":
            ext, content_type = "png", "image/png"
        else:
            raise ValidationFailed("仅支持 jpg / png", field="file")

        key = f"items/uploads/{uuid.uuid4().hex}.{ext}"
        dest = os.path.join(settings.MEDIA_ROOT, key)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            for chunk in uploaded.chunks():
                fh.write(chunk)
        return Response({"objectKey": key, "url": services.media_url(key)}, status=201)


class ItemClaimListCreateView(APIView):
    def get(self, request, item_id):
        user = current_user(request)
        item = _get_item(item_id)
        claims = services.list_claims(user, item)
        return Response({"claims": [services.serialize_claim(c) for c in claims]})

    def post(self, request, item_id):
        user = require_active(request)
        item = _get_item(item_id)
        claim = services.create_claim(user, item, request.data.get("statement"))
        return Response(services.serialize_claim(claim), status=201)


class ClaimApproveView(APIView):
    def post(self, request, claim_id):
        user = require_active(request)
        claim = _get_claim(claim_id)
        services.approve_claim(user, claim)
        return Response(services.serialize_claim(claim))


class ClaimRejectView(APIView):
    def post(self, request, claim_id):
        user = require_active(request)
        claim = _get_claim(claim_id)
        services.reject_claim(user, claim, request.data.get("reason"))
        return Response(services.serialize_claim(claim))


class ItemOrderCreateView(APIView):
    def post(self, request, item_id):
        user = require_active(request)
        item = _get_item(item_id)
        order = services.create_order(user, item)
        return Response(
            {
                "id": order.id,
                "itemId": order.item_id,
                "status": order.status,
                "createdAt": services.utc_iso(order.created_at),
            },
            status=201,
        )


class OrderCancelView(APIView):
    def post(self, request, order_id):
        user = require_active(request)
        order = _get_order(order_id)
        services.cancel_order(user, order)
        return Response({"id": order.id, "status": order.status})


class OrderCompleteView(APIView):
    def post(self, request, order_id):
        user = require_active(request)
        order = _get_order(order_id)
        services.complete_order(user, order)
        return Response({"id": order.id, "status": order.status})


class ReportCreateView(APIView):
    def post(self, request):
        user = require_active(request)
        report = services.create_report(user, request.data)
        return Response(services.serialize_report(report), status=201)


class MyReportsView(APIView):
    def get(self, request):
        user = current_user(request)
        reports = user.reports.order_by("-created_at", "-id")
        return Response({"reports": [services.serialize_report(r) for r in reports]})


class MyOrdersView(APIView):
    def get(self, request):
        user = current_user(request)
        orders = Order.objects.filter(
            Q(buyer=user) | Q(seller=user)
        ).order_by("-created_at", "-id")
        return Response({"orders": [services.serialize_order(o) for o in orders]})


class AdminQueueView(APIView):
    def get(self, request):
        user = current_user(request)
        require_role(user, REVIEWER_ROLES)
        reports = Report.objects.filter(status=Report.Status.PENDING).order_by("created_at", "id")
        return Response({"reports": [services.serialize_report(r) for r in reports]})


class AdminTakedownView(APIView):
    def post(self, request, item_id):
        user = current_user(request)
        require_role(user, REVIEWER_ROLES)
        item = _get_item(item_id)
        services.admin_takedown(user, item, request.data.get("reason"))
        return Response(services.serialize_item_detail(item))


class AdminResolveView(APIView):
    def post(self, request, report_id):
        user = current_user(request)
        require_role(user, REVIEWER_ROLES)
        report = _get_report(report_id)
        services.admin_resolve_report(user, report, request.data.get("decision"))
        return Response(services.serialize_report(report))


def _parse_date(value, field):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ValidationFailed("日期格式应为 YYYY-MM-DD", field=field)


class MetricsView(APIView):
    def get(self, request):
        user = current_user(request)
        require_role(user, REVIEWER_ROLES)
        today = timezone.now().date()
        to_date = _parse_date(request.query_params["to"], "to") if request.query_params.get("to") else today
        from_date = (
            _parse_date(request.query_params["from"], "from")
            if request.query_params.get("from")
            else to_date - timedelta(days=30)
        )
        if from_date > to_date:
            raise ValidationFailed("开始日期不能晚于结束日期", field="from")
        return Response(services.metrics(from_date, to_date))
