# 求实图书馆 · 高校图书管理系统

基于国产分布式数据库 **TiDB**、**Python FastAPI** 与 **原生 HTML5 / CSS3 / JavaScript + ECharts 5** 构建的三层架构高校图书管理系统。前端采用 Apple Fluid Interfaces（浅色默认 / 深色双外观）极简视觉语言，后端内置 TiDB 持久 TLS 长连接池、并发聚合统计与强一致版本化读缓存。

---

## 界面预览

| 登录页（Apple 极简居中风格） | 数据统计大屏（实时聚合 + ECharts） |
| :---: | :---: |
| ![登录页](docs/screenshots/06_web_login.png) | ![数据统计大屏](docs/screenshots/04_web_echarts_dashboard.png) |

| 借还业务工作台（原子事务 + 资格核验） | 数据库物理 E-R 模型（3NF · 7 表 10 外键） |
| :---: | :---: |
| ![借还业务工作台](docs/screenshots/05_web_workbench.png) | ![物理 E-R 模型](docs/screenshots/01_navicat_er_model.png) |

---

## 一、核心功能一览

1. **用户与权限管理（RBAC + 安全加固）**
   - 三类角色严格隔离：**超级管理员**（全权限 + 用户角色分配）、**普通管理员**（图书/读者/借还/统计，无角色分配权）、**读者**（图书检索、本人借阅记录、个人信息维护）。
   - 密码采用 **PBKDF2-HMAC-SHA256（260,000 次迭代 + 随机盐）** 加密存储；改密前强制验证原密码。
   - **登录防爆破**：连续登录失败 5 次自动锁定账户 30 分钟，支持超级管理员手动解锁。
2. **图书信息与库存联动管理**
   - 完整维护书号、书名、ISBN、作者、出版社、出版日期、图书分类、价格、总册数、可借库存与架位。
   - 支持单条件/多条件组合模糊检索与分页浏览（采用 `COUNT(*) OVER()` 窗口函数单条 SQL 返回）。
   - **删除保护**：删除前校验是否存在未归还借阅记录，存在则禁止删除并给出明确提示。
   - **库存原子联动**：入库、借阅、归还均在数据库显式事务中配合 `FOR UPDATE` 行锁同步更新库存并记录 `inventory_logs` 审计流水。
3. **借阅与归还办理工作台**
   - 输入借书证号即时核验读者借阅资格（是否逾期、是否达 **8 本** 上限、库存是否 > 0），最长借期 **60 天** 自动计算应还日期。
   - 归还时展示全部未归还图书（无记录提示「该读者无待归还图书」），自动计算逾期天数并恢复库存。
   - 借助后端 **APScheduler 定时任务** 替代 TiDB 暂不支持的 `CREATE EVENT`，周期刷新逾期状态并幂等生成到期/逾期提醒。
4. **查询统计大屏与性能优化**
   - 馆藏 KPI 总览、各类别馆藏柱状图、热门图书 Top 10 交互式圆环图（支持悬停局部环段放大、中央动态读数与书目详情浮层）、月度借还趋势折线图、读者借阅量排行榜与逾期明细表。
   - 本地化 ECharts + FastAPI GZip 压缩、TiDB TLS 持久长连接池与后台预热、6 路并发统计查询、写后自动失效的版本化读缓存与前端静默预热。

---

## 二、快速启动（本地零配置预览模式）

```bash
git clone https://github.com/YuF331/qiushi-library-db-system.git
cd qiushi-library-db-system

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python scripts/init_db.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开浏览器访问：[http://127.0.0.1:8000](http://127.0.0.1:8000)

### 本地演示虚拟账号
> 以下均为本项目种子数据内置的虚拟演示账号与测试数据，请勿在生产环境直接使用。

| 角色 | 展示名 | 账号 | 默认密码 | 借书证号 |
| :--- | :--- | :--- | :--- | :--- |
| 超级管理员 | Rain yu | `superadmin` | `Admin@2026` | - |
| 普通管理员 | 小红 | `librarian` | `Lib@2026` | - |
| 读者（正常状态） | 小明 | `reader01` | `Reader@2026` | `R2024001` |
| 读者（存在逾期，用于测试借阅拦截） | 小军 | `reader03` | `Reader@2026` | `R2024003` |

---

## 三、切换至国产分布式数据库 TiDB Cloud Serverless

1. 登录 [TiDB Cloud](https://tidbcloud.com/) 创建免费 **Serverless** 集群，在 **Connect** 中生成连接密码并获取 `Host`、`Port (4000)`、`User`、`Password`。
2. 复制 `.env.example` 为 `.env`（`.env` 已被 `.gitignore` 严格忽略，切勿提交真实凭证）：
   ```ini
   DB_BACKEND=tidb
   TIDB_HOST=gateway01.<region>.prod.aws.tidbcloud.com
   TIDB_PORT=4000
   TIDB_USER=<your_tidb_user>.root
   TIDB_PASSWORD=<your_tidb_password>
   TIDB_DATABASE=library_db
   TIDB_USE_TLS=true
   ```
3. 运行一键初始化脚本（自动执行 `sql/01_schema.sql`、`sql/02_indexes.sql` 并写入加密种子数据）：
   ```bash
   python scripts/init_db.py
   ```
4. 可选：使用 Navicat 17（选择 MySQL 兼容连接，端口 `4000`，勾选 **使用 SSL**）连接查看 `library_db` 全部 7 张表、外键模型并执行 `sql/04_analytics_queries.sql`。

---

## 四、运行自动化测试

```bash
pytest -v
```

覆盖密码加盐校验与改密、5 次失败锁定与解锁、三角色 RBAC 权限隔离、模糊检索与未还删书拦截、借还原子事务与 8 本/60 天规则、APScheduler 定时巡检幂等性及多维统计接口共 6 大端到端测试模块。
