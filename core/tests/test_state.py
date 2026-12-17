from core.models import Claim, Item, ItemTransition, Order

from .base import BaseTestCase


class StateMachineTest(BaseTestCase):
    def test_create_writes_transition_and_publishes(self):
        u = self.make_user()
        resp = self.publish(u)
        self.assertEqual(resp.status_code, 201)
        item = Item.objects.get(pk=resp.json()["id"])
        self.assertEqual(item.status, "published")
        self.assertTrue(
            ItemTransition.objects.filter(item=item, from_status="draft", to_status="published").exists()
        )

    def test_claim_flow_transitions(self):
        owner = self.make_user()
        applicant = self.make_user()
        self.publish(owner)
        item = Item.objects.get(owner=owner)
        resp = self.client.post(
            f"/api/items/{item.id}/claims", {"statement": "我的耳机"}, format="json", **self.auth(applicant)
        )
        self.assertEqual(resp.status_code, 201)
        item.refresh_from_db()
        self.assertEqual(item.status, "claim_pending")
        self.assertTrue(
            ItemTransition.objects.filter(item=item, from_status="published", to_status="claim_pending").exists()
        )

    def test_approve_then_reapprove_conflict(self):
        owner = self.make_user()
        applicant = self.make_user()
        self.publish(owner)
        item = Item.objects.get(owner=owner)
        self.client.post(f"/api/items/{item.id}/claims", {"statement": "我的"}, format="json", **self.auth(applicant))
        claim = Claim.objects.get(item=item, status="pending")
        r1 = self.client.post(f"/api/claims/{claim.id}/approve", {}, format="json", **self.auth(owner))
        self.assertEqual(r1.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, "handover")
        # 重复审批 -> 409
        r2 = self.client.post(f"/api/claims/{claim.id}/approve", {}, format="json", **self.auth(owner))
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.json()["code"], "ALREADY_HANDLED")

    def test_reject_returns_to_published(self):
        owner = self.make_user()
        applicant = self.make_user()
        self.publish(owner)
        item = Item.objects.get(owner=owner)
        self.client.post(f"/api/items/{item.id}/claims", {"statement": "我的"}, format="json", **self.auth(applicant))
        claim = Claim.objects.get(item=item, status="pending")
        resp = self.client.post(
            f"/api/claims/{claim.id}/reject", {"reason": "特征不符"}, format="json", **self.auth(owner)
        )
        self.assertEqual(resp.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, "published")

    def test_order_full_cycle(self):
        seller = self.make_user()
        buyer = self.make_user()
        self.publish_sell(seller)
        item = Item.objects.get(owner=seller)
        r = self.client.post(f"/api/items/{item.id}/orders", {}, format="json", **self.auth(buyer))
        self.assertEqual(r.status_code, 201)
        item.refresh_from_db()
        self.assertEqual(item.status, "reserved")
        order = Order.objects.get(item=item)
        # 取消 -> 回到 published
        rc = self.client.post(f"/api/orders/{order.id}/cancel", {}, format="json", **self.auth(buyer))
        self.assertEqual(rc.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, "published")

    def test_complete_order_terminal(self):
        seller = self.make_user()
        buyer = self.make_user()
        self.publish_sell(seller)
        item = Item.objects.get(owner=seller)
        self.client.post(f"/api/items/{item.id}/orders", {}, format="json", **self.auth(buyer))
        order = Order.objects.get(item=item)
        r = self.client.post(f"/api/orders/{order.id}/complete", {}, format="json", **self.auth(buyer))
        self.assertEqual(r.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, "completed")
        # 已成交后再取消 -> 409
        rc = self.client.post(f"/api/orders/{order.id}/cancel", {}, format="json", **self.auth(buyer))
        self.assertEqual(rc.status_code, 409)

    def test_second_order_conflict(self):
        seller = self.make_user()
        b1 = self.make_user()
        b2 = self.make_user()
        self.publish_sell(seller)
        item = Item.objects.get(owner=seller)
        self.client.post(f"/api/items/{item.id}/orders", {}, format="json", **self.auth(b1))
        r2 = self.client.post(f"/api/items/{item.id}/orders", {}, format="json", **self.auth(b2))
        self.assertEqual(r2.status_code, 409)

    def test_own_item_claim_forbidden(self):
        owner = self.make_user()
        self.publish(owner)
        item = Item.objects.get(owner=owner)
        resp = self.client.post(f"/api/items/{item.id}/claims", {"statement": "x"}, format="json", **self.auth(owner))
        self.assertEqual(resp.status_code, 403)
