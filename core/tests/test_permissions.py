from core.models import User

from .base import DOMAIN, BaseTestCase


class AuthPermissionTest(BaseTestCase):
    def test_login_rejects_non_whitelist_domain(self):
        resp = self.client.post("/api/auth/login", {"email": "x@gmail.com"}, format="json")
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["code"], "VALIDATION_FAILED")
        self.assertFalse(User.objects.filter(email="x@gmail.com").exists())

    def test_login_provisions_student(self):
        resp = self.client.post("/api/auth/login", {"email": f"new@{DOMAIN}"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("token", resp.json())
        self.assertEqual(resp.json()["user"]["role"], "student")

    def test_student_cannot_access_admin(self):
        u = self.make_user()
        resp = self.client.get("/api/admin/review/queue", **self.auth(u))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["code"], "FORBIDDEN")

    def test_banned_user_write_blocked(self):
        u = self.make_user(status=User.Status.BANNED)
        u.banned_reason = "违规发布"
        u.save()
        resp = self.publish(u)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["code"], "ACCOUNT_BANNED")

    def test_non_owner_cannot_approve_claim(self):
        owner = self.make_user()
        applicant = self.make_user()
        intruder = self.make_user()
        self.publish(owner)
        item_id = self._first_item_id(owner)
        self.client.post(f"/api/items/{item_id}/claims", {"statement": "这是我的"}, format="json", **self.auth(applicant))
        claim_id = self._first_claim_id(item_id)
        resp = self.client.post(f"/api/claims/{claim_id}/approve", {}, format="json", **self.auth(intruder))
        self.assertEqual(resp.status_code, 403)

    def _first_item_id(self, owner):
        from core.models import Item
        return Item.objects.filter(owner=owner).first().id

    def _first_claim_id(self, item_id):
        from core.models import Claim
        return Claim.objects.filter(item_id=item_id).first().id
