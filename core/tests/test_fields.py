from .base import BaseTestCase


class FieldValidationTest(BaseTestCase):
    def test_title_too_short(self):
        u = self.make_user()
        resp = self.publish(u, title="短")
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["field"], "title")

    def test_title_too_long(self):
        u = self.make_user()
        resp = self.publish(u, title="长" * 31)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["field"], "title")

    def test_description_with_phone_blocked(self):
        u = self.make_user()
        resp = self.publish(u, description="请联系我 13812345678")
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["field"], "description")

    def test_sell_requires_price(self):
        u = self.make_user()
        resp = self.publish_sell(u, price=None)
        # price=None overwritten but payload keeps sell type; validate missing price
        resp2 = self.client.post(
            "/api/items",
            {
                "type": "sell", "title": "毕业出售显示器一台", "category": "电子产品",
                "campus": "东校区", "location": "宿舍楼下", "occurredAt": "2026-12-09T02:00:00Z",
            },
            format="json", **self.auth(u),
        )
        self.assertEqual(resp2.status_code, 422)
        self.assertEqual(resp2.json()["field"], "price")

    def test_found_with_price_rejected(self):
        u = self.make_user()
        resp = self.publish(u, price=10)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["field"], "price")
