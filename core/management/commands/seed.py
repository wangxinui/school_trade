"""Seed role accounts and a demo dataset covering every feature.

`seed --demo` rebuilds business data (items / claims / orders / reports) so
each action has a matching operable item. All state changes go through the
state machine / services, never a direct status write.
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from core import services, state
from core.models import Item, Report, User


def _iso(days_ago=1):
    return (timezone.now() - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Command(BaseCommand):
    help = "创建账号，--demo 重建覆盖全功能的演示数据"

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="重建演示物品/认领/订单/举报数据")

    def handle(self, *args, **options):
        domain = settings.EMAIL_DOMAIN_WHITELIST[0]
        accounts = [
            ("admin", "管理员", User.Role.ADMIN),
            ("reviewer", "审核员", User.Role.REVIEWER),
            ("student1", "张三", User.Role.STUDENT),
            ("student2", "李四", User.Role.STUDENT),
            ("student3", "王五", User.Role.STUDENT),
            ("student4", "赵六", User.Role.STUDENT),
        ]
        users = {}
        for local, nickname, role in accounts:
            email = f"{local}@{domain}"
            user, created = User.objects.get_or_create(
                email=email, defaults={"nickname": nickname, "role": role}
            )
            if not created and user.role != role:
                user.role = role
                user.save(update_fields=["role"])
            users[local] = user
            self.stdout.write(f"{'创建' if created else '已存在'} {email} ({role})")

        if not options["demo"]:
            self.stdout.write("提示：加 --demo 生成演示数据")
            return

        # 重建业务数据（Item 级联删除 claims/orders/images/transitions）
        Report.objects.all().delete()
        Item.objects.all().delete()

        zs, ls, ww, zl = users["student1"], users["student2"], users["student3"], users["student4"]
        reviewer, admin = users["reviewer"], users["admin"]

        def mk(owner, type_, title, category, campus, location, desc, days_ago=1, price=None):
            payload = {
                "type": type_, "title": title, "category": category, "campus": campus,
                "location": location, "occurredAt": _iso(days_ago), "description": desc,
            }
            if type_ == "sell":
                payload["price"] = price if price is not None else 0
            return services.create_item(owner, payload)[0]

        # ---------- 失物招领（found：他人可认领） ----------
        # 1) 张三的拾获，王五已申请 -> claim_pending，张三可"去审批"
        it = mk(zs, "found", "拾到一串钥匙（挂小熊挂件）", "生活用品", "东校区", "教学楼 B 座一楼大厅", "银色钥匙两把，挂棕色小熊挂件", 1)
        services.create_claim(ww, it, "我周三丢的，两把钥匙一个棕色小熊挂件")

        # 2) 李四的拾获，published -> 张三可"认领"
        mk(ls, "found", "图书馆三楼捡到黑色降噪耳机", "电子产品", "东校区", "图书馆三楼自习区 A 区", "黑色头戴式，请描述品牌特征认领", 2)

        # 3) 李四的拾获，张三已申请 -> claim_pending（申请人视角"已有申请"）
        it3 = mk(ls, "found", "操场看台捡到一张校园卡", "证件", "西校区", "操场看台第二排", "卡面信息已隐藏，请核对学号后四位", 1)
        services.create_claim(zs, it3, "卡尾号 2333，看台第二排丢的")

        # 4) 王五的拾获，李四申请且已通过 -> handover（待交接）
        it4 = mk(ww, "found", "东食堂捡到长柄雨伞一把", "生活用品", "南校区", "东食堂二楼", "蓝色长柄伞，周三中午捡到", 2)
        c4 = services.create_claim(ls, it4, "蓝色长柄，伞柄有刻字，周三丢的")
        services.approve_claim(ww, c4)

        # 5) 李四的拾获，王五申请->通过->已交接 -> completed（找回）
        it5 = mk(ls, "found", "教学楼捡到银色保温杯", "生活用品", "东校区", "教学楼 C 座 305", "银色保温杯，杯身有卡通贴纸", 3)
        c5 = services.create_claim(ww, it5, "银色杯子，杯身贴着一个宇航员贴纸")
        services.approve_claim(ls, c5)
        state.transition(it5, Item.Status.COMPLETED, operator=ls, operator_type="user", reason="已核对交接")

        # 6) 王五的拾获，published -> 另一个可认领
        mk(ww, "found", "体育馆捡到运动手环", "电子产品", "北校区", "体育馆羽毛球场", "黑色手环，屏幕有划痕", 1)

        # ---------- 失物招领（lost：自己发布） ----------
        mk(zs, "lost", "丢失蓝色校园卡", "证件", "东校区", "东食堂一楼", "卡套为蓝色，绑了根黑绳", 3)
        mk(ls, "lost", "丢失一个黑色钱包", "生活用品", "西校区", "图书馆门口", "黑色对折钱包，内有证件", 2)
        # 已找回（找回率演示：lost -> completed）
        lost_done = mk(zs, "lost", "丢失无线耳机（已找回）", "电子产品", "东校区", "教学楼 B 座 302", "黑色半入耳，已找回", 2)
        services.mark_recovered(zs, lost_done)
        lost_exp = mk(zs, "lost", "丢失旧款数据线一根", "其他", "南校区", "宿舍楼下", "已不重要，随缘找回", 95)
        state.transition(lost_exp, Item.Status.EXPIRED, operator_type="system", reason="超期未找回")

        # ---------- 二手交易（sell） ----------
        # 可预订
        mk(ls, "sell", "毕业出 27 寸 2K 显示器", "电子产品", "东校区", "东区 6 号宿舍楼下自提", "使用一年半，无坏点，带升降支架", 1, price=480.00)
        mk(ww, "sell", "九成新大学英语教材一套", "书籍", "西校区", "西区 3 号宿舍", "几乎全新，笔记少，可小刀", 2, price=60.00)
        # 免费（BR-11：0 元）
        mk(zl, "sell", "免费送闲置收纳盒两个", "生活用品", "南校区", "南区 8 号宿舍", "九成新，免费自取", 1, price=0)

        # 张三预订李四的显示器 -> reserved（张三可取消/成交）
        sell_item = mk(ls, "sell", "出九成新山地自行车", "生活用品", "东校区", "东区车棚", "铝合金车架，21 速，可看车", 1, price=650.00)
        services.create_order(zs, sell_item)

        # 王五预订李四的书籍 -> 已成交 completed
        book = mk(ls, "sell", "出二手台灯一盏", "生活用品", "西校区", "西区 2 号宿舍", "暖光护眼，正常使用", 2, price=35.00)
        order = services.create_order(ww, book)
        services.complete_order(ww, order)

        # 张三自己的在售（本人视角：不显示预订）
        mk(zs, "sell", "出闲置蓝牙音箱", "电子产品", "东校区", "东区 5 号宿舍", "音质不错，箱说齐全", 1, price=120.00)

        # ---------- 举报与治理（admin/reviewer） ----------
        # 待处理举报 -> 后台审核队列可"成立并下架/驳回"
        reported = mk(zl, "sell", "超低价出全新平板电脑", "电子产品", "北校区", "北区 1 号宿舍", "全新未拆封，仅此一台，先到先得", 1, price=88.00)
        services.create_report(zs, {
            "targetType": "item", "targetId": reported.id, "reasonCode": "fake", "detail": "价格明显异常，怀疑虚假信息",
        })
        # 已成立 -> 关联物品已下架 removed
        bad = mk(zl, "sell", "代写论文代做实验", "其他", "北校区", "线上", "详情见描述", 1, price=9999.00)
        rep = services.create_report(ls, {
            "targetType": "item", "targetId": bad.id, "reasonCode": "banned", "detail": "违禁内容",
        })
        services.admin_resolve_report(admin, rep, "upheld")
        # 已驳回 -> 物品仍在售
        ok_item = mk(ww, "sell", "出售全新篮球一个", "其他", "北校区", "体育馆门口", "标准七号球，未打气", 1, price=50.00)
        rep2 = services.create_report(zs, {
            "targetType": "item", "targetId": ok_item.id, "reasonCode": "duplicate", "detail": "疑似重复发布",
        })
        services.admin_resolve_report(reviewer, rep2, "dismissed")

        total = Item.objects.count()
        self.stdout.write(self.style.SUCCESS(f"演示数据已就绪：共 {total} 条物品，覆盖发布/检索/认领/审批/预订/成交/举报/审核"))
