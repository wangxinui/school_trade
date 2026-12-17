from core.models import Item, ItemTransition, Order, User

from .base import BaseTestCase


class RecoverMigrationTest(BaseTestCase):
    def test_owner_marks_lost_recovered(self):
        owner = self.make_user()
        self.publish(owner, type="lost", title="丢失物品一个")
        item = Item.objects.get(owner=owner, type="lost")
        resp = self.client.post(f"/api/items/{item.id}/recover", {}, format="json", **self.auth(owner))
        self.assertEqual(resp.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, "completed")
        self.assertTrue(
            ItemTransition.objects.filter(item=item, from_status="published", to_status="completed").exists()
        )

    def test_non_owner_cannot_recover(self):
        owner = self.make_user()
        intruder = self.make_user()
        self.publish(owner, type="lost", title="丢失物品一个")
        item = Item.objects.get(owner=owner, type="lost")
        resp = self.client.post(f"/api/items/{item.id}/recover", {}, format="json", **self.auth(intruder))
        self.assertEqual(resp.status_code, 403)


class MetricsTest(BaseTestCase):
    def _reviewer(self):
        return self.make_user(role=User.Role.REVIEWER)

    def test_metrics_computed(self):
        reviewer = self._reviewer()
        seller = self.make_user()
        buyer = self.make_user()

        self.publish_sell(seller, title="成交物品甲一个", price=100)
        item = Item.objects.filter(owner=seller, type="sell").first()
        self.client.post(f"/api/items/{item.id}/orders", {}, format="json", **self.auth(buyer))
        order = Order.objects.get(item=item)
        self.client.post(f"/api/orders/{order.id}/complete", {}, format="json", **self.auth(buyer))

        self.publish(seller, type="lost", title="丢失物品乙一个")
        lost = Item.objects.filter(owner=seller, type="lost").first()
        self.client.post(f"/api/items/{lost.id}/recover", {}, format="json", **self.auth(seller))

        resp = self.client.get("/api/admin/metrics", **self.auth(reviewer))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["dealCount"], 1)
        self.assertEqual(data["dealAmount"], 100.0)
        self.assertEqual(data["giveawayCount"], 0)
        self.assertEqual(data["recoveryRate"], 1.0)
        self.assertGreaterEqual(data["publishCount"], 2)
        for key in ("trend", "categoryDist", "claimSuccessRate"):
            self.assertIn(key, data)

    def test_metrics_permission_denied(self):
        student = self.make_user()
        resp = self.client.get("/api/admin/metrics", **self.auth(student))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["code"], "FORBIDDEN")

    def test_metrics_empty_interval(self):
        reviewer = self._reviewer()
        resp = self.client.get(
            "/api/admin/metrics?from=2030-01-01&to=2030-01-31", **self.auth(reviewer)
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["publishCount"], 0)
        self.assertIsNone(data["claimSuccessRate"])
        self.assertIsNone(data["recoveryRate"])
        self.assertEqual(len(data["trend"]), 31)
        self.assertEqual(data["trend"][0]["publish"], 0)
        self.assertEqual(data["categoryDist"], [])
