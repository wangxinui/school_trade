# 接口与数据契约 · 校园失物招领与二手交易平台

| 项 | 内容 |
| --- | --- |
| 版本 | v0.1（评审中） |
| 阶段 | ③ 架构与工程设计 |
| 决策人 | 技术负责人 |
| 上游 | [prd.md](prd.md)、[pages.md](pages.md)、[adr/](adr/README.md) |
| 完成判据 | 契约覆盖全部页面动作；错误码齐全；数据结构能支撑全部验收条件 |

本文件是前后端与 Agent 实现的唯一接口依据。页面按本文件调用，实现按本文件断言，任何一方想改都必须走变更规则。

---

## 1. 模块边界

| 模块 | 拥有的数据 | 对外暴露 | 禁止 |
| --- | --- | --- | --- |
| 账号与权限 | users | 身份与角色判定、封禁状态 | 不碰 items |
| 物品 | items、item_images、item_transitions | 发布、编辑、检索、状态迁移 | 不允许其他模块直写 `items.status` |
| 认领 | claims | 申请、审批 | 不直写状态，经物品模块迁移 |
| 交易 | orders | 预订、取消、成交 | 同上 |
| 治理 | reports | 举报、审核 | 下架经物品模块迁移 |
| 通知 | notifications | 生成与查询 | 不读业务表做判断，只消费事件 |
| 看板 | 无自有表 | 聚合查询 | 只读，不写任何业务表 |

依赖方向：认领、交易、治理 → 物品 → 账号。反向依赖一律不允许，尤其物品模块不得调用认领或交易。

## 2. 通用约定

| 项 | 约定 |
| --- | --- |
| 鉴权 | `Authorization: Bearer <token>`；无 token 且需登录的接口返回 401 |
| 内容类型 | 请求与响应均为 `application/json; charset=utf-8` |
| 时间 | 请求与响应统一 ISO 8601 UTC（`2026-12-14T10:20:00Z`），前端按东八区展示 |
| 分页 | 请求 `page`（从 1 开始）、`size`（默认 20，上限 50）；响应 `{ items, page, size, total }` |
| 错误结构 | `{ code, message, field }`，`field` 仅字段级错误时返回 |
| 幂等 | 状态迁移类接口重复提交返回 409，不二次生效（BR-09） |
| 越权 | 一律 403，且不返回目标资源是否存在的信息 |
| 请求追踪 | 响应头返回 `X-Request-Id`，与审计记录关联 |

## 3. 数据模型

### 3.1 users

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK, 自增 | |
| email | varchar(120) | 唯一，非空 | 校园邮箱，域名须在白名单 |
| nickname | varchar(30) | 非空 | 展示时脱敏 |
| role | enum | 非空，默认 student | student / reviewer / admin |
| status | enum | 非空，默认 active | active / banned |
| banned_reason | varchar(200) | 可空 | 仅 status=banned 时非空 |
| created_at | timestamp | 非空 | UTC |

索引：`uk_users_email(email)`、`idx_users_role_status(role, status)`。

### 3.2 items

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| owner_id | bigint | 非空，FK users | 发布者 |
| type | enum | 非空 | lost / found / sell |
| title | varchar(30) | 非空 | 4–30 字 |
| category | varchar(20) | 非空 | 证件 / 电子产品 / 书籍 / 生活用品 / 其他 |
| campus | varchar(10) | 非空 | 四校区枚举 |
| location | varchar(40) | 非空 | |
| occurred_at | timestamp | 非空 | lost / found 为发生时间；sell 为可交易时间 |
| price | decimal(7,2) | 可空 | 仅 sell 非空；0 表示免费 |
| description | varchar(500) | 可空 | |
| status | enum | 非空 | 见 §6 |
| created_at / updated_at | timestamp | 非空 | |

约束：`CHECK (type = 'sell' OR price IS NULL)`、`CHECK (type <> 'sell' OR price IS NOT NULL)`。

索引（对应 ADR-003）：`idx_items_list(status, type, created_at DESC)`、`idx_items_cat(status, category, created_at DESC)`、`idx_items_campus(status, campus, created_at DESC)`、`idx_items_price(status, price, created_at DESC)`、`idx_items_owner(owner_id, status)`。

### 3.3 item_images

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| item_id | bigint | FK items，非空 | |
| object_key | varchar(255) | 非空 | 对象存储 key，不存完整 URL |
| size_bytes | int | 非空 | 服务端 HEAD 校验后写入 |
| content_type | varchar(50) | 非空 | 校验后写入 |
| sort | tinyint | 非空 | 0–4 |

约束：单条记录最多 5 张，服务端在绑定接口内用计数加事务保证；`uk_item_sort(item_id, sort)`。

### 3.4 claims

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| item_id | bigint | FK items | |
| applicant_id | bigint | FK users | |
| status | enum | 非空 | pending / approved / rejected / withdrawn |
| statement | varchar(300) | 非空 | 认领说明，用于核验 |
| decided_by | bigint | 可空 | 审批人 |
| decided_at | timestamp | 可空 | |
| reason | varchar(200) | 可空 | 驳回原因，status=rejected 时非空 |

索引：`idx_claims_item_status(item_id, status)`、`idx_claims_applicant(applicant_id, created_at DESC)`。

### 3.5 orders

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| item_id | bigint | FK items | 唯一有效订单由状态保证 |
| buyer_id / seller_id | bigint | FK users | seller_id 冗余存储便于查询 |
| status | enum | 非空 | reserved / completed / cancelled / expired |
| created_at / closed_at | timestamp | | |

约束：同一 item 上 `status = 'reserved'` 的记录唯一（部分唯一索引）。

### 3.6 reports

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| target_type | enum | 非空 | item / user |
| target_id | bigint | 非空 | |
| reporter_id | bigint | FK users | |
| reason_code | enum | 非空 | fake / banned / fraud / duplicate / other |
| detail | varchar(200) | 可空 | reason_code=other 时非空 |
| status | enum | 非空 | pending / upheld / dismissed |
| handled_by / handled_at | bigint / timestamp | 可空 | |

索引：`idx_reports_status_created(status, created_at DESC)`、`idx_reports_reporter(reporter_id, target_id, created_at)`（用于 BR-10 频次判断）。

### 3.7 item_transitions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| item_id | bigint | FK items | |
| from_status / to_status | enum | 非空 | |
| operator_id | bigint | 可空 | 系统操作为空，operator_type=system |
| operator_type | enum | 非空 | user / system / admin |
| reason | varchar(200) | 可空 | 下架、驳回、关闭时必填 |
| created_at | timestamp | 非空 | |

只追加，不提供 UPDATE / DELETE 接口。索引：`idx_transitions_item(item_id, created_at)`。

### 3.8 notifications

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | bigint | PK | |
| user_id | bigint | FK users | 接收人 |
| type | enum | 非空 | claim_new / claim_decided / order_changed / item_removed / report_resolved |
| payload | json | 非空 | 跳转所需的最小信息 |
| dedup_key | varchar(120) | 可空 | 合并键：`{type}:{target_id}:{yyyymmdd}` |
| count | int | 默认 1 | 合并后的条数 |
| read_at | timestamp | 可空 | |

索引：`idx_notify_user(user_id, read_at, created_at DESC)`、`uk_notify_dedup(dedup_key)`。

## 4. 接口清单

| 编号 | 方法与路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| API-AUTH-LOGIN | POST `/api/auth/login` | 邮箱登录，校验域名白名单 | 公开 |
| API-ITEM-LIST | GET `/api/items` | 条件检索 | 公开 |
| API-ITEM-DETAIL | GET `/api/items/{id}` | 详情 | 公开 |
| API-ITEM-CREATE | POST `/api/items` | 发布 | 登录且未封禁 |
| API-ITEM-UPDATE | PATCH `/api/items/{id}` | 编辑 | 本人，且状态为 published |
| API-ITEM-DELIST | POST `/api/items/{id}/delist` | 发布者下架 | 本人 |
| API-UPLOAD-PRESIGN | POST `/api/uploads/presign` | 申请直传地址 | 登录且未封禁 |
| API-ITEM-IMAGE-BIND | POST `/api/items/{id}/images` | 绑定图片并二次校验 | 本人 |
| API-CLAIM-CREATE | POST `/api/items/{id}/claims` | 提交认领 | 登录，非发布者 |
| API-CLAIM-LIST | GET `/api/items/{id}/claims` | 审批列表 | 发布者或审核员 |
| API-CLAIM-APPROVE | POST `/api/claims/{id}/approve` | 通过 | 发布者 |
| API-CLAIM-REJECT | POST `/api/claims/{id}/reject` | 驳回，必带 reason | 发布者 |
| API-HANDOVER-CONFIRM | POST `/api/items/{id}/handover/confirm` | 确认交接 | 发布者或获批申请人 |
| API-ORDER-CREATE | POST `/api/items/{id}/orders` | 预订 | 登录，非卖家 |
| API-ORDER-CANCEL | POST `/api/orders/{id}/cancel` | 取消预订 | 买家 |
| API-ORDER-COMPLETE | POST `/api/orders/{id}/complete` | 确认成交 | 买家或卖家 |
| API-ORDER-LIST | GET `/api/me/orders` | 我的订单 | 登录 |
| API-REPORT-CREATE | POST `/api/reports` | 提交举报 | 登录且未封禁 |
| API-REPORT-LIST | GET `/api/me/reports` | 我的举报进度 | 登录 |
| API-ADMIN-QUEUE | GET `/api/admin/review/queue` | 审核队列 | reviewer / admin |
| API-ADMIN-TAKEDOWN | POST `/api/admin/items/{id}/takedown` | 违规下架，必带 reason | reviewer / admin |
| API-ADMIN-RESOLVE | POST `/api/admin/reports/{id}/resolve` | 处理举报 | reviewer / admin |
| API-ADMIN-BAN | POST `/api/admin/users/{id}/ban` | 封禁，必带 reason | admin |
| API-ADMIN-UNBAN | POST `/api/admin/users/{id}/unban` | 解封 | admin |
| API-ADMIN-METRICS | GET `/api/admin/metrics` | 看板指标 | reviewer / admin |
| API-NOTIFY-LIST | GET `/api/me/notifications` | 通知列表 | 登录 |
| API-NOTIFY-READ | POST `/api/me/notifications/read` | 标记已读 | 登录 |

### 4.1 关键契约示例

**API-ITEM-LIST**

```
GET /api/items?type=found&category=电子产品&campus=东校区
    &from=2026-11-14T00:00:00Z&to=2026-12-14T00:00:00Z
    &minPrice=0&maxPrice=500&page=1&size=20
```

```json
{
  "items": [
    {
      "id": 1001, "type": "found", "title": "图书馆三楼捡到一副黑色降噪耳机",
      "category": "电子产品", "campus": "东校区", "location": "图书馆三楼自习区 A 区",
      "occurredAt": "2026-12-12T10:40:00Z", "price": null, "status": "published",
      "coverKey": "items/1001/0.jpg", "imageCount": 3,
      "owner": { "id": 88, "nickname": "林**" }
    }
  ],
  "page": 1, "size": 20, "total": 37
}
```

约束：`type` 必传（对应页面 Tab，REQ-SEARCH-01）；`minPrice > maxPrice` 返回 400；`price = 0` 的记录不受 `minPrice` 过滤（BR-11）。

**API-ITEM-CREATE**

```json
{
  "type": "sell", "title": "毕业出 27 寸 2K 显示器，带升降支架",
  "category": "电子产品", "campus": "东校区", "location": "东区 6 号宿舍楼下自提",
  "occurredAt": "2026-12-09T02:00:00Z", "price": 480.00,
  "description": "使用一年半，无坏点"
}
```

成功 201，返回完整资源与 `transitionId`。失败：`type=sell` 缺 `price` → 422 `field=price`；`type=found` 带 `price` → 422 `field=price`；描述含手机号 → 422 `field=description`。

**API-CLAIM-APPROVE**

请求体可带 `note`。服务端在同一事务内完成：目标申请置 approved、其余 pending 置 rejected（reason="已由他人认领"，见 ADR-002）、物品 `claim_pending → handover`、写流转记录、生成通知。

失败：已处理 → 409 `STATE_CONFLICT`；非发布者 → 403；物品状态不是 `claim_pending` → 409。

**API-ADMIN-METRICS**

```
GET /api/admin/metrics?from=2026-11-14&to=2026-12-14
```

```json
{
  "publishCount": 412, "dealCount": 38, "dealAmount": 18240.00,
  "giveawayCount": 5, "claimSuccessRate": 0.62, "recoveryRate": 0.41,
  "trend": [{ "date": "2026-12-01", "publish": 18, "deal": 3 }]
}
```

口径严格按 `prd.md` 第 7 节；分母为 0 时相关比率返回 `null`，前端展示"—"（AC-METRIC-02）。

## 5. 索引与查询形态

| 索引 | 服务的查询 |
| --- | --- |
| idx_items_list | Tab 切换后无筛选条件的首屏列表 |
| idx_items_cat | 分类筛选 |
| idx_items_campus | 校区筛选 |
| idx_items_price | 价格区间筛选（sell） |
| idx_items_owner | 我的发布按状态分组 |

查询实现要求：一律带 `status` 前置条件（未结束状态集合可枚举），禁止无 status 条件的全表扫描；`total` 用独立 count 并做 10 秒短缓存。

## 6. 状态与接口映射

| 目标状态 | 触发接口 | 前置状态 | 拒绝码 |
| --- | --- | --- | --- |
| published（首次） | API-ITEM-CREATE | — | 403（封禁）、422 |
| published（编辑） | API-ITEM-UPDATE | published | 409 |
| claim_pending | API-CLAIM-CREATE | published 且 type=found | 403（本人发布）、409 |
| handover | API-CLAIM-APPROVE | claim_pending | 403、409 |
| published（驳回回落） | API-CLAIM-REJECT | claim_pending | 403、409、422（缺 reason） |
| completed（招领） | API-HANDOVER-CONFIRM | handover | 403、409 |
| published（下架回落） | API-CLAIM-REJECT | claim_pending | 同上 |
| delisted | API-ITEM-DELIST | published | 403、409 |
| reserved | API-ORDER-CREATE | published 且 type=sell | 403（卖家本人）、409 |
| published（取消回落） | API-ORDER-CANCEL | reserved | 403、409 |
| completed（交易） | API-ORDER-COMPLETE | reserved | 403、409 |
| removed | API-ADMIN-TAKEDOWN | 任意未终态 | 403、409、422 |
| closed / expired | 定时任务 | handover / published | 无接口触发 |

定时任务不对外暴露接口，其状态迁移必须写 `item_transitions`，`operator_type = system`。

## 7. 错误码

| HTTP | code | 场景 | 前端处理（对应 pages.md） |
| --- | --- | --- | --- |
| 400 | INVALID_PARAM | 参数缺失或格式错误 | 定位到字段并提示 |
| 401 | UNAUTHENTICATED | 未登录或 token 失效 | 跳登录并回跳 |
| 403 | FORBIDDEN | 越权 | 403 页面或就地禁用（AC-PERM-01） |
| 403 | ACCOUNT_BANNED | 封禁用户写操作 | 展示封禁原因（AC-AUTH-02） |
| 404 | NOT_FOUND | 记录不存在或已下架 | "已下架或不存在"页 |
| 409 | STATE_CONFLICT | 状态不允许该迁移 | 就地提示 + 刷新区块 |
| 409 | ALREADY_HANDLED | 申请或订单已被处理 | "已被处理"并刷新（AC-CLAIM-04） |
| 422 | VALIDATION_FAILED | 字段校验失败 | 字段级提示 + 聚焦 |
| 429 | RATE_LIMITED | 举报频次超限（BR-10） | 提示等待处理（AC-REPORT-02） |
| 500 | INTERNAL_ERROR | 未预期错误 | 通用失败提示 + 保留内容 |

## 8. 可检查的非功能指标

| 维度 | 指标 | 检查方式 |
| --- | --- | --- |
| 性能 | 检索 P95 < 500ms（10 万条） | 压测纳入 CI（CHK-PERF） |
| 安全 | 越权写操作 100% 返回 403 且无数据变更 | 权限用例（CHK-PERM） |
| 安全 | 上传类型与大小服务端二次校验 | 伪造 Content-Type 用例（CHK-UPLOAD） |
| 可观测 | 每个写接口有请求日志、耗时、X-Request-Id | 抽样核对 |
| 可观测 | 状态变更 100% 落 item_transitions | 接口调用数与流转记录数比对 |
| 可观测 | 5xx 比例 > 1% 持续 5 分钟告警 | 告警规则随部署提交 |

## 9. 变更记录

| 版本 | 日期 | 变更 | 决议人 |
| --- | --- | --- | --- |
| v0.1 | 2026-12-14 | 建立数据模型、接口清单、错误码与状态映射 | 待签 |
