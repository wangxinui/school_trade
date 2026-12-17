# 校园失物招领与二手交易平台

一个面向高校的失物招领 + 二手交易一体化平台：**丢失可找回、拾获可认领、闲置可流转**。前端为原生 HTML/CSS/JS 单页应用（无构建），后端为 Django REST API，状态机驱动物品全生命周期。

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.x-092E20?logo=django&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue)

---

## 目录

- [项目背景](#项目背景)
- [功能特性](#功能特性)
- [角色与权限](#角色与权限)
- [技术架构](#技术架构)
- [数据模型](#数据模型)
- [状态机](#状态机)
- [业务规则](#业务规则)
- [API 参考](#api-参考)
- [错误码](#错误码)
- [数据看板指标口径](#数据看板指标口径)
- [前端页面](#前端页面)
- [目录结构](#目录结构)
- [快速开始](#快速开始)
- [演示账号](#演示账号)
- [测试](#测试)
- [常用命令](#常用命令)
- [部署](#部署)
- [实现范围与路线图](#实现范围与路线图)

---

## 项目背景

校园内失物招领与二手物品流转长期依赖线下公告栏、群聊，信息零散、难以检索、缺乏认领与交易凭证。本平台将两类需求统一到同一套「物品」模型下，以**校园邮箱轻量认证**为入口，用**状态机 + 流转记录**保证每一次状态变更可追溯，用**审核治理 + 数据看板**支撑运营。

核心价值：

- **找得回**：丢失 / 拾获信息结构化、可组合检索，认领走审批，找回有记录。
- **转得动**：二手交易预订 / 成交 / 取消闭环，同一物品唯一有效预订。
- **管得住**：举报限频、后台审核、违规下架，平台数据可量化。

---

## 功能特性

### 检索（REQ-SEARCH）
- 失物招领（丢失 + 拾获）与二手交易分 Tab 浏览。
- 分类、校区、时间区间、价格区间组合筛选，按发布时间倒序。
- 分页加载，列表展示封面、价格、状态、发布者（昵称脱敏）。

### 发布（REQ-PUB）
- 支持丢失 / 拾获 / 出售三类。
- 服务端校验：标题 4–30 字、分类/校区枚举、地点 ≤40 字、价格 0–9999（≤2 位小数）、描述 ≤500 字。
- 拦截联系方式（手机号 / 微信号），改走站内沟通。
- 图片上传（jpg/png，≤5MB，最多 5 张），服务端校验魔数。

### 认领与审批（REQ-CLAIM）
- 拾获记录可被非发布者认领，提交认领说明。
- 发布者审批：通过 / 驳回（必填原因）。
- 并发认领：允许多人申请，通过其一自动驳回其余（ADR-002）。
- 丢失记录可由发布者标记「已找回」。

### 预订与成交（REQ-ORDER）
- 出售记录可预订、取消、确认成交。
- 同一物品同一时刻仅一条有效预订（行锁 + 状态校验）。

### 举报与治理（REQ-REPORT / REQ-ADMIN）
- 详情页举报，选择原因（虚假信息 / 违禁物品 / 骚扰诈骗 / 重复发布 / 其他）。
- 24 小时内同一用户对同一目标最多举报 3 次。
- 后台审核队列：成立并下架 / 驳回；违规下架必填原因。

### 数据看板（REQ-METRIC）
- 发布量、成交量、成交额、赠送笔数、认领成功率、找回率。
- 发布 / 成交趋势折线、分类分布，支持近 7 / 30 / 90 天与自定义区间。

---

## 角色与权限

| 角色 | 浏览 | 发布 | 认领 | 预订 | 举报 | 审核/下架 | 数据看板 | 封禁用户 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 游客 anonymous | ✅ | — | — | — | — | — | — | — |
| 学生 student | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | — |
| 审核员 reviewer | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| 管理员 admin | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅（预留） |

- 封禁用户：可登录、可浏览，不可发布 / 认领 / 预订 / 举报，写操作返回 403 并展示封禁原因。
- 权限**仅在服务端判定**，前端隐藏入口仅为体验优化。

---

## 技术架构

```
浏览器 SPA（原生 HTML/CSS/JS，hash 路由）
        │  JSON / Bearer Token
        ▼
Django REST Framework（views → services）
        │
   ┌────┼──────────┬───────────┬──────────┐
   │    │          │           │          │
 账号   物品      认领        交易       治理
 auth  items     claims      orders     reports
        │
  物品状态机 state.py（唯一状态改写入口）
        │
        ▼
  SQLite（默认）/ MySQL（环境变量切换）
```

| 层 | 技术选型 | 说明 |
| --- | --- | --- |
| 语言 | Python 3.10+ | 虚拟环境 `hrms3_10`（Anaconda） |
| Web 框架 | Django 5.x + DRF | Pydantic 式序列化 + 统一异常处理 |
| 数据库 | SQLite / MySQL | 默认 SQLite 零配置；MySQL 用 PyMySQL |
| 鉴权 | 自研签名 Token | `django.core.signing` 时间戳签名，有效期可配 |
| 前端 | 原生 HTML/CSS/JS | 无构建、无第三方依赖 |

设计要点：

- **模块边界**：认领 / 交易 / 治理不得直接改写 `items.status`，统一经 `core/state.py`。
- **错误统一**：所有异常归一为 `{code, message, field}` 结构。
- **时间规范**：存储与传输用 UTC（ISO 8601 + `Z`），仅在展示层转东八区。

---

## 数据模型

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| `users` | 账号 | email(唯一)、nickname、role、status、banned_reason |
| `items` | 物品 | owner、type(lost/found/sell)、title、category、campus、location、occurred_at、price、description、status |
| `item_images` | 物品图片 | item、object_key、size_bytes、content_type、sort |
| `claims` | 认领申请 | item、applicant、status、statement、decided_by、decided_at、reason |
| `orders` | 订单 | item、buyer、seller、status、created_at、closed_at |
| `reports` | 举报 | target_type、target_id、reporter、reason_code、detail、status、handled_by、handled_at |
| `item_transitions` | 流转记录 | item、from_status、to_status、operator、operator_type、reason、created_at |

字段与语义详见 `docx/contract.md §3`。

---

## 状态机

`items.status` 只能由 `core/state.py` 改写，每次迁移在同一事务内追加一条 `item_transitions`（BR-01 / BR-07 / BR-09，迁移只追加不回滚）。

### 失物招领（lost / found）

```
draft ──提交──> published ──他人认领──> claim_pending ──通过──> handover ──确认交接──> completed
                    │ 驳回                      │ 驳回            │ 超时
                    ▼                          ▼                ▼
                published                  published          closed
```

### 二手交易（sell）

```
draft ──提交──> published(在售) ──预订──> reserved ──确认成交──> completed
                    │ 下架                    │ 取消/超时
                    ▼                        ▼
                delisted                  published
```

### 通用迁移

| 迁移 | 触发者 | 条件 |
| --- | --- | --- |
| 任意未终态 → removed | 审核员/管理员 | 必填原因 |
| published / claim_pending → expired | 系统 | 丢失 90 天 / 拾获 90 天 / 出售 60 天 |

---

## 业务规则

| 编号 | 规则 |
| --- | --- |
| BR-01 | `items.status` 只能由物品模块状态机改写，每次迁移写入 `item_transitions` |
| BR-02 | 不能认领 / 预订自己发布的记录 |
| BR-04 | 同一物品同一时刻最多一条有效（reserved）订单 |
| BR-05 | 驳回 / 下架必须填写原因 |
| BR-06 | 标题与描述不得包含手机号、微信号 |
| BR-07 | 状态迁移必须同步写流转记录 |
| BR-08 | 时间以 UTC 存储与传输，仅在展示层转东八区 |
| BR-09 | 重复提交同一迁移返回 409，不二次生效 |
| BR-10 | 同一用户 24h 内对同一目标举报 ≤3 次 |
| BR-11 | 免费（price=0）记录不受最低价过滤 |

---

## API 参考

统一前缀 `/api/`，鉴权使用 `Authorization: Bearer <token>`。

### 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/login` | 邮箱登录（无密码，校验域名白名单） |

### 物品

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/items` | 检索列表（type/category/campus/from/to/minPrice/maxPrice/page/size） | 公开 |
| POST | `/items` | 发布物品 | 登录 |
| GET | `/items/{id}` | 详情（含流转记录） | 公开 |
| POST | `/items/{id}/recover` | 标记已找回（lost） | 发布者 |
| POST | `/uploads` | 图片上传（multipart） | 登录 |

### 认领

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/items/{id}/claims` | 认领列表 | 发布者/审核员 |
| POST | `/items/{id}/claims` | 提交认领 | 登录 |
| POST | `/claims/{id}/approve` | 通过认领 | 发布者 |
| POST | `/claims/{id}/reject` | 驳回认领（带 reason） | 发布者 |

### 订单

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| POST | `/items/{id}/orders` | 预订 | 登录 |
| POST | `/orders/{id}/cancel` | 取消预订 | 买家 |
| POST | `/orders/{id}/complete` | 确认成交 | 买家/卖家 |
| GET | `/me/orders` | 我的订单 | 登录 |

### 举报与治理

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| POST | `/reports` | 举报 | 登录 |
| GET | `/me/reports` | 我的举报 | 登录 |
| GET | `/admin/review/queue` | 待处理举报队列 | reviewer/admin |
| POST | `/admin/items/{id}/takedown` | 违规下架（带 reason） | reviewer/admin |
| POST | `/admin/reports/{id}/resolve` | 处理举报（upheld/dismissed） | reviewer/admin |

### 数据看板

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/admin/metrics?from=&to=` | 看板指标 | reviewer/admin |

完整请求 / 响应示例见 `docx/contract.md §4`。

---

## 错误码

所有错误响应统一为 `{ "code", "message", "field" }`，`code` 取值：

| HTTP | code | 含义 |
| --- | --- | --- |
| 400 | INVALID_PARAM | 参数缺失或格式错误 |
| 401 | UNAUTHENTICATED | 未登录或登录失效 |
| 403 | FORBIDDEN | 无权执行该操作 |
| 403 | ACCOUNT_BANNED | 账号被封禁 |
| 404 | NOT_FOUND | 记录不存在或已下架 |
| 409 | STATE_CONFLICT | 状态冲突（非法迁移） |
| 409 | ALREADY_HANDLED | 记录已被处理 |
| 422 | VALIDATION_FAILED | 字段校验失败（含 field） |
| 429 | RATE_LIMITED | 触发频率限制 |
| 500 | INTERNAL_ERROR | 服务器内部错误 |

---

## 数据看板指标口径

严格按 `docx/prd.md §7`：

| 指标 | 口径 |
| --- | --- |
| 发布量 | 区间内 `items.created_at` 落区间且非 draft 的记录数 |
| 成交量 | 区间内 `orders.status=completed` 且 `closed_at` 落区间的订单数 |
| 成交额 | 上述订单对应 item 的 `price` 求和（0 元计入 0） |
| 赠送笔数 | 成交订单中价格为 0 的笔数 |
| 认领成功率 | 通过认领数 ÷ 拾获类发布数（分母 0 → null） |
| 找回率 | 丢失类记录变为 completed 数 ÷ 丢失类发布数（Q-04，交接完成为准） |

分母为 0 时相关比率返回 `null`，前端展示 `—`。

---

## 前端页面

| 页面 | 路由 | 说明 |
| --- | --- | --- |
| 检索 | `#/` | 双 Tab + 筛选 + 分页列表 + 发布悬浮按钮 |
| 发布 | `#/publish` | 三类发布表单 + 图片上传 |
| 详情 | `#/items/{id}` | 图片、信息、状态、主操作、流转记录抽屉、举报 |
| 认领审批 | `#/items/{id}/claims` | 通过 / 驳回 |
| 我的订单 | `#/orders` | 取消 / 确认成交 |
| 后台审核 | `#/admin` | 待处理举报队列 |
| 数据看板 | `#/metrics` | 指标卡 + 趋势 + 分类分布 |

设计规范见 `docx/design.md`、`docx/pages.md`。

---

## 目录结构

```
school_trade/
├── config/                  # Django 项目配置（settings/urls/wsgi/asgi）
├── core/                    # 主应用
│   ├── models.py            # 数据模型（7 张表）
│   ├── state.py             # 物品状态机（唯一状态改写入口）
│   ├── services.py          # 校验、序列化、跨模块业务
│   ├── auth.py              # 签名 token 鉴权 + 权限判定
│   ├── errors.py            # 统一错误结构
│   ├── views.py / urls.py   # HTTP 层与路由
│   ├── migrations/          # 数据库迁移
│   ├── management/commands/ # seed / expire 命令
│   └── tests/               # 测试
├── static/                  # 前端静态资源（css/js）
├── templates/index.html     # SPA 入口
├── docx/                    # 上游规格文档（prd/contract/pages/design/checks/rollback/ADR）
├── manage.py
├── requirements.txt
├── Makefile
└── .env.example
```

---

## 快速开始

> 开发使用 Anaconda 虚拟环境 `hrms3_10`（Python 3.10）。以下 `python` 请替换为你的解释器，例如 `E:\Anaconda\envs\hrms3_10\python.exe`。

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 建库迁移
python manage.py migrate

# 3. 初始化账号 + 演示数据（覆盖全部功能）
python manage.py seed --demo

# 4. 启动开发服务器
python manage.py runserver
```

浏览器打开 <http://127.0.0.1:8000/>。

> 默认使用 SQLite，数据落库于 `db.sqlite3`。切换 MySQL：设置环境变量 `DB_ENGINE=mysql`，并配置 `DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT`（驱动 PyMySQL）。

---

## 演示账号

登录为「校园邮箱无密码登录」，仅校验邮箱域名白名单（默认 `stu.example.edu.cn`，见 `.env.example`）。

| 账号 | 角色 | 说明 |
| --- | --- | --- |
| student1@stu.example.edu.cn | 张三（学生） | 主演示账号 |
| student2@stu.example.edu.cn | 李四（学生） | — |
| student3@stu.example.edu.cn | 王五（学生） | — |
| student4@stu.example.edu.cn | 赵六（学生） | — |
| reviewer@stu.example.edu.cn | 审核员 | 可进审核队列 + 数据看板 |
| admin@stu.example.edu.cn | 管理员 | 审核员能力 + 封禁（预留） |

---

## 测试

```bash
python manage.py test core
```

覆盖：状态机迁移、权限、字段校验、契约结构、认领 / 订单全流程、指标计算。当前共 28 个用例。

---

## 常用命令

```bash
python manage.py seed --demo     # 重建演示数据（清空并重建物品/认领/订单/举报）
python manage.py expire          # 执行超时与过期迁移（预订 48h / 交接 7d / 发布 60·90d）
python manage.py makemigrations core
python manage.py migrate
python manage.py migrate core zero   # 回滚 core 迁移
```

---

## 部署

生产环境建议：

1. 设置 `DEBUG=0`、强随机 `SECRET_KEY`、`ALLOWED_HOSTS`。
2. 数据库切换 MySQL（`DB_ENGINE=mysql`）。
3. 收集静态资源 `python manage.py collectstatic`，由 Nginx 托管 `/static` 与 `/media`。
4. 使用 Gunicorn / uWSGI 作为 WSGI 服务器。

---

## 实现范围与路线图

### 已实现

- P0 核心闭环：登录、检索、发布、认领审批、预订成交、举报审核。
- 数据看板（REQ-METRIC-01）。
- 丢失找回（lost → completed 迁移，Q-04 口径）。

### 待实现（P1）

- 编辑 / 下架自己的发布（REQ-PUB-02）。
- 交接超时通知与关闭（REQ-CLAIM-03 通知部分）。
- 用户封禁 / 解封（REQ-ADMIN-02）。
- 站内通知（REQ-NOTIFY-01）。
- 数据看板指标下钻明细。

---

## 许可证

MIT
