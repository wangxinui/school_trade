from rest_framework.test import APITestCase

from core.auth import issue_token
from core.models import Item, User

DOMAIN = "stu.example.edu.cn"


class BaseTestCase(APITestCase):
    _seq = 0

    def make_user(self, role=User.Role.STUDENT, status=User.Status.ACTIVE, email=None, nickname=None):
        self._seq += 1
        if email is None:
            email = f"u{self._seq}@{DOMAIN}"
        if nickname is None:
            nickname = f"用户{self._seq}"
        return User.objects.create(email=email, nickname=nickname, role=role, status=status)

    def auth(self, user):
        return {"HTTP_AUTHORIZATION": "Bearer " + issue_token(user)}

    def publish(self, user, **overrides):
        payload = {
            "type": "found",
            "title": "图书馆三楼捡到黑色降噪耳机",
            "category": "电子产品",
            "campus": "东校区",
            "location": "图书馆三楼自习区",
            "occurredAt": "2026-12-12T10:40:00Z",
            "description": "拾获，请描述特征认领",
        }
        payload.update(overrides)
        return self.client.post("/api/items", payload, format="json", **self.auth(user))

    def publish_sell(self, user, **overrides):
        payload = {
            "type": "sell",
            "title": "毕业出 27 寸 2K 显示器",
            "category": "电子产品",
            "campus": "东校区",
            "location": "东区 6 号宿舍楼下自提",
            "occurredAt": "2026-12-09T02:00:00Z",
            "price": 480.00,
            "description": "使用一年半",
        }
        payload.update(overrides)
        return self.client.post("/api/items", payload, format="json", **self.auth(user))
