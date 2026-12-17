"""Unified error model {code, message, field}, codes from contract.md §7."""
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response


class ApiError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "INVALID_PARAM"

    def __init__(self, message, field=None, code=None, status_code=None):
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.field = field
        super().__init__(message)


class Unauthenticated(ApiError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "UNAUTHENTICATED"

    def __init__(self, message="未登录或登录已失效"):
        super().__init__(message)


class Forbidden(ApiError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"

    def __init__(self, message="无权执行该操作"):
        super().__init__(message)


class AccountBanned(ApiError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "ACCOUNT_BANNED"

    def __init__(self, reason=None):
        super().__init__(reason or "账号已被封禁")


class NotFound(ApiError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"

    def __init__(self, message="记录不存在或已下架"):
        super().__init__(message)


class StateConflict(ApiError):
    status_code = status.HTTP_409_CONFLICT
    code = "STATE_CONFLICT"

    def __init__(self, message="当前状态不允许该操作"):
        super().__init__(message)


class AlreadyHandled(ApiError):
    status_code = status.HTTP_409_CONFLICT
    code = "ALREADY_HANDLED"

    def __init__(self, message="该记录已被处理"):
        super().__init__(message)


class ValidationFailed(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "VALIDATION_FAILED"

    def __init__(self, message, field=None):
        super().__init__(message, field=field)


class RateLimited(ApiError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMITED"

    def __init__(self, message="该目标已举报，请等待处理"):
        super().__init__(message)


def exception_handler(exc, context):
    # 延迟导入，避免与 rest_framework.views 的循环导入
    from rest_framework.views import exception_handler as drf_exception_handler

    if isinstance(exc, ApiError):
        return Response(
            {"code": exc.code, "message": str(exc.detail), "field": exc.field},
            status=exc.status_code,
        )

    # Map framework/ORM exceptions onto the contract error codes.
    if isinstance(exc, Http404):
        return Response(
            {"code": "NOT_FOUND", "message": "记录不存在或已下架", "field": None},
            status=status.HTTP_404_NOT_FOUND,
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        # DRF's generic 403/401/400 get normalized to our codes.
        code = {
            status.HTTP_401_UNAUTHORIZED: "UNAUTHENTICATED",
            status.HTTP_403_FORBIDDEN: "FORBIDDEN",
            status.HTTP_400_BAD_REQUEST: "INVALID_PARAM",
            status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        }.get(response.status_code, "INVALID_PARAM")
        detail = response.data
        message = detail if isinstance(detail, str) else "请求参数有误"
        return Response({"code": code, "message": message, "field": None}, status=response.status_code)

    return Response(
        {"code": "INTERNAL_ERROR", "message": "服务器内部错误", "field": None},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
