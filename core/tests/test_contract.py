from .base import BaseTestCase


class ContractListTest(BaseTestCase):
    def test_list_shape_and_pagination(self):
        u = self.make_user()
        for i in range(3):
            self.publish(u, title=f"测试物品标题{i + 1}")
        resp = self.client.get("/api/items", {"type": "found"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        for key in ("items", "page", "size", "total"):
            self.assertIn(key, data)
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["size"], 20)
        self.assertEqual(data["page"], 1)
        self.assertEqual(len(data["items"]), 3)

    def test_list_sorted_by_created_desc(self):
        u = self.make_user()
        self.publish(u, title="第一个物品标题")
        self.publish(u, title="第二个物品标题")
        resp = self.client.get("/api/items", {"type": "found"})
        items = resp.json()["items"]
        self.assertEqual(items[0]["title"], "第二个物品标题")

    def test_error_structure(self):
        resp = self.client.get("/api/items")  # missing type
        self.assertEqual(resp.status_code, 422)
        data = resp.json()
        self.assertEqual(set(data.keys()), {"code", "message", "field"})
        self.assertEqual(data["code"], "VALIDATION_FAILED")

    def test_min_price_gt_max_price(self):
        resp = self.client.get("/api/items", {"type": "sell", "minPrice": "500", "maxPrice": "100"})
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["code"], "VALIDATION_FAILED")

    def test_free_item_bypasses_min_price(self):
        u = self.make_user()
        self.publish_sell(u, title="免费送出闲置书籍一本", price=0)
        self.publish_sell(u, title="便宜出售台灯一盏", price=10)
        self.publish_sell(u, title="高价出售笔记本一台", price=100)
        resp = self.client.get("/api/items", {"type": "sell", "minPrice": "50"})
        titles = {i["title"] for i in resp.json()["items"]}
        self.assertIn("免费送出闲置书籍一本", titles)
        self.assertIn("高价出售笔记本一台", titles)
        self.assertNotIn("便宜出售台灯一盏", titles)
