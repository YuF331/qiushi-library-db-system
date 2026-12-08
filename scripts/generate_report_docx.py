"""
将课程设计报告初稿生成排版规范、美观的 Word 文档 (.docx)
字体与排版规范：
- A4 页面，上下左右边距 2.54cm
- 中文正文：宋体 10.5pt（五号），1.25 倍行距；英文/数字：Times New Roman
- 各级标题：黑体加粗（深藏青 #162436）
- 表格：统一浅蓝灰表头底纹 + 清晰细边框 + 单元格内边距
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = PROJECT_ROOT / "docs" / "screenshots"
OUT_PATH = PROJECT_ROOT / "docs" / "计科24_数据库原理及应用_课程设计报告_图书管理系统.docx"


def add_figure_cn(doc: Document, image_name: str, caption: str, width_cm: float = 15.2):
    """居中嵌入高清实机截图，并紧跟带图号的中文图题（图文绑定防分页）。"""
    img_path = SCREENSHOT_DIR / image_name
    if not img_path.exists():
        add_body_p(doc, f"【未找到截图文件：{image_name}】", indent=False)
        return

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(8)
    p_img.paragraph_format.space_after = Pt(4)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(10)
    r = p_cap.add_run(caption)
    set_run_font(r, cn_font="黑体", en_font="Times New Roman", size_pt=9.5, bold=False, color=RGBColor(0x33, 0x41, 0x55))


def set_run_font(run, cn_font: str = "宋体", en_font: str = "Times New Roman", size_pt: float = 10.5, bold: bool = False, color: RGBColor | None = None):
    run.font.name = en_font
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), cn_font)


def set_cell_shading(cell, fill_hex: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def set_table_borders(table, border_color: str = "CBD5E1"):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), border_color)
        borders.append(el)
    tbl_pr.append(borders)


def add_heading_cn(doc: Document, text: str, level: int = 1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6 if level == 1 else 4)
    p.paragraph_format.keep_with_next = True
    size = 15 if level == 1 else 12.5
    color = RGBColor(0x16, 0x24, 0x36) if level == 1 else RGBColor(0x23, 0x38, 0x52)
    run = p.add_run(text)
    set_run_font(run, cn_font="黑体", en_font="Arial", size_pt=size, bold=True, color=color)
    return p


def add_body_p(doc: Document, text: str, indent: bool = True):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_after = Pt(5)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    run = p.add_run(text)
    set_run_font(run, cn_font="宋体", en_font="Times New Roman", size_pt=10.5)
    return p


def add_bullet_p(doc: Document, lead: str, body: str):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.line_spacing = 1.25
    p.paragraph_format.space_after = Pt(3)
    r1 = p.add_run(lead)
    set_run_font(r1, cn_font="黑体", en_font="Arial", size_pt=10.5, bold=True, color=RGBColor(0x16, 0x24, 0x36))
    r2 = p.add_run(body)
    set_run_font(r2, cn_font="宋体", en_font="Times New Roman", size_pt=10.5)
    return p


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)

    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        set_cell_shading(cell, "162436")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(h)
        set_run_font(r, cn_font="黑体", en_font="Arial", size_pt=9.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for i, row_vals in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_vals):
            cell = table.rows[i + 1].cells[j]
            set_cell_shading(cell, bg)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(val)
            set_run_font(r, cn_font="宋体", en_font="Times New Roman", size_pt=9.5)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)
    return table


def build_report() -> Path:
    doc = Document()
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(2.54)
        section.right_margin = Cm(2.54)
        header_p = section.header.paragraphs[0]
        header_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = header_p.add_run("《数据库原理及应用》课程设计报告 · 基于 TiDB 的高校图书管理系统")
        set_run_font(hr, cn_font="宋体", size_pt=8.5, color=RGBColor(0x64, 0x74, 0x8B))

    # ==================== 封面页 ====================
    p_top = doc.add_paragraph()
    p_top.paragraph_format.space_before = Pt(48)
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_course = p_top.add_run("《数据库原理及应用》课程设计报告")
    set_run_font(r_course, cn_font="黑体", en_font="Arial", size_pt=22, bold=True, color=RGBColor(0x16, 0x24, 0x36))

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(14)
    p_sub.paragraph_format.space_after = Pt(42)
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("题目：基于国产分布式数据库 TiDB 的高校图书管理系统（求实图书馆）")
    set_run_font(r_sub, cn_font="黑体", en_font="Arial", size_pt=14, bold=True, color=RGBColor(0x92, 0x60, 0x26))

    add_styled_table(
        doc,
        ["项目信息", "填写内容"],
        [
            ["专业班级", "计算机科学与技术 24 级（请按实际班级填写）"],
            ["学生姓名 / 学号", "（请填写）"],
            ["指导教师", "（请填写）"],
            ["国产数据库管理系统（DBMS）", "TiDB（TiDB Cloud Serverless / 兼容 MySQL 8.0 协议）"],
            ["开发语言与框架", "Python 3.14 / FastAPI / PyMySQL / APScheduler / ECharts 5"],
            ["数据库辅助管理工具", "Navicat Premium 17 / Navicat Premium Lite 17"],
            ["完成日期", "2026 年 12 月"],
        ],
    )
    doc.add_page_break()

    # ==================== 第一章 ====================
    add_heading_cn(doc, "第一章 需求分析", level=1)
    add_heading_cn(doc, "1.1 课程设计背景与系统目标", level=2)
    add_body_p(
        doc,
        "本课程设计围绕高校图书馆日常业务场景，严格依据《计科24-DB课设-任务书》选题 1 要求，采用国产分布式数据库管理系统 TiDB 作为后端数据引擎，结合 Python FastAPI 与现代 Web 前端技术构建“浏览器—服务端—数据库”三层架构图书管理系统，实现用户权限隔离、图书库存原子联动、借阅资格校验与逾期自动计算、馆藏与借阅多维数据统计分析等全流程能力。",
    )

    add_heading_cn(doc, "1.2 角色权限矩阵（RBAC）", level=2)
    add_styled_table(
        doc,
        ["功能模块", "超级管理员 (SUPER_ADMIN)", "普通管理员 (ADMIN)", "读者 (READER)"],
        [
            ["用户账号与角色权限分配", "允许（全角色管理与解锁）", "仅可维护读者信息", "禁止"],
            ["图书增删改、追加入库与审计流水", "允许", "允许", "禁止"],
            ["图书单条件/组合/模糊查询", "允许", "允许", "允许"],
            ["借阅资格核验与借还办理", "允许", "允许", "禁止"],
            ["借阅记录查询与筛选", "全部借阅记录", "全部借阅记录", "仅本人借阅记录"],
            ["馆藏与读者借阅可视化统计", "允许", "允许", "禁止"],
            ["个人信息修改与原密码验证改密", "允许", "允许", "允许"],
        ],
    )

    add_heading_cn(doc, "1.3 核心业务与安全规则", level=2)
    add_bullet_p(doc, "密码与登录安全：", "严禁明文存密，采用 PBKDF2-HMAC-SHA256（260,000 次迭代 + 随机盐）加密存储；修改密码前必须校验原密码；连续登录失败 5 次自动锁定账户 30 分钟；全部 SQL 使用参数化查询防注入。")
    add_bullet_p(doc, "图书删除拦截与库存联动：", "删除图书前检查 borrow_records 是否存在未归还记录，若存在则禁止删除；入库、借出、归还均在数据库显式事务中同步更新 books.available_stock 并写入 inventory_logs 审计流水。")
    add_bullet_p(doc, "借阅资格与逾期计算：", "每位读者最多同时借阅 8 本图书，单本最长借期 60 天；存在逾期未还、借阅量达上限或目标图书库存为 0 时拒绝借阅；归还时若无待归还记录提示“该读者无待归还图书”，否则登记实际归还日期、自动计算逾期天数并恢复库存。")

    # ==================== 第二章 ====================
    add_heading_cn(doc, "第二章 系统总体设计", level=1)
    add_body_p(
        doc,
        "系统采用标准的三层体系结构：表现层基于 HTML5/CSS3/JavaScript 与 ECharts 5 实现三角色自适应工作台与统计大屏；业务逻辑层基于 Python 3.14 与 FastAPI 划分认证安全模块、图书服务模块、借还事务服务模块、统计服务模块以及 APScheduler 定时巡检模块；数据持久层采用国产分布式数据库 TiDB，并配合 Navicat Premium 17（图形化客户端管理工具，注意区分于底层 DBMS）完成建库建模、索引检视与 SQL 执行计划验证。",
    )

    # ==================== 第三章 ====================
    add_heading_cn(doc, "第三章 数据库设计", level=1)
    add_heading_cn(doc, "3.1 逻辑结构设计与第三范式（3NF）规范化", level=2)
    add_body_p(
        doc,
        "系统共设计 7 张满足第三范式（3NF）的核心业务表：roles（角色表）、users（系统用户与读者表）、book_categories（中图法图书分类表）、books（图书与库存表）、borrow_records（借阅记录表）、inventory_logs（库存变更审计日志表）以及 overdue_reminders（到期与逾期提醒表）。通过将角色字典与中图法分类字典独立拆表，彻底消除了非主属性对主键的传递函数依赖，避免了插入、更新与删除异常。",
    )

    add_styled_table(
        doc,
        ["表名", "中文名称", "主键", "关键外键与完整性约束"],
        [
            ["roles", "系统角色表", "role_id", "role_code UNIQUE + CHECK IN (SUPER_ADMIN/ADMIN/READER)"],
            ["users", "用户与读者表", "user_id", "username UNIQUE, card_no UNIQUE, role_id FK, max_borrow_count CHECK(1..30)"],
            ["book_categories", "图书分类表", "category_id", "category_code UNIQUE, category_name UNIQUE"],
            ["books", "图书信息与库存表", "book_id", "book_code/isbn UNIQUE, category_id FK, price>=0, 0<=available_stock<=total_stock"],
            ["borrow_records", "借阅记录表", "record_id", "user_id/book_id/operator_id FK, due_date>=borrow_date, overdue_days>=0"],
            ["inventory_logs", "库存变更日志表", "log_id", "book_id/ref_record_id/operator_id FK, change_type CHECK, stock>=0"],
            ["overdue_reminders", "到期与逾期提醒表", "reminder_id", "record_id/user_id FK, reminder_type IN (DUE_SOON, OVERDUE)"],
        ],
    )

    add_body_p(
        doc,
        "通过 Navicat Premium 17 对真实部署于 TiDB Cloud Serverless（v8.5.3）的 library_db 数据库执行“逆向数据库到模型”，自动还原出全部 7 张核心实体表及 10 条外键参照关系，物理 E-R 模型如图 3-1 所示。",
    )
    add_figure_cn(
        doc,
        "01_navicat_er_model.png",
        "图 3-1  Navicat Premium 17 逆向 TiDB 云端数据库生成的物理 E-R 关系模型图（7 张表、10 条外键）",
    )

    add_heading_cn(doc, "3.2 二级索引设计及优化依据", level=2)
    add_body_p(
        doc,
        "主键与 UNIQUE 约束列已由数据库自动建立唯一索引，本设计严格遵循“避免冗余与过度创建”原则，针对高频检索、外键连接与定时范围扫描创建了 12 个精选二级索引（完整脚本见 sql/02_indexes.sql）：",
    )
    add_styled_table(
        doc,
        ["索引名", "所属表", "索引列", "设计依据与优化效果"],
        [
            ["idx_users_role_status", "users", "(role_id, status)", "按角色筛选用户与读者分页查询"],
            ["idx_books_title / author", "books", "(title) / (author)", "高频书名与作者检索排序"],
            ["idx_books_category_avail", "books", "(category_id, available_stock)", "分类筛选、仅看可借与分类库存聚合"],
            ["idx_borrow_user_status", "borrow_records", "(user_id, status)", "高频核验读者在借数/逾期及列出待归还图书（满足最左前缀）"],
            ["idx_borrow_book_status", "borrow_records", "(book_id, status)", "删除图书前检查未归还记录与热门图书聚合"],
            ["idx_borrow_status_due", "borrow_records", "(status, due_date)", "定时任务与逾期明细走 Index Range Scan 扫描超期记录"],
            ["idx_borrow_date", "borrow_records", "(borrow_date)", "按借阅日期区间筛选及月度趋势统计"],
            ["idx_invlog_book_time", "inventory_logs", "(book_id, created_at)", "单本图书库存流水按时间倒序追溯"],
            ["idx_reminders_user_read", "overdue_reminders", "(user_id, is_read)", "加速未读提醒红点计数查询"],
        ],
    )

    # ==================== 第四章 ====================
    add_heading_cn(doc, "第四章 TiDB 兼容性分析与核心机制实现", level=1)
    add_body_p(
        doc,
        "根据任务书第 5 点数据库兼容性说明，TiDB 在 MySQL 兼容模式下暂不支持传统存储过程、触发器及数据库事件（CREATE EVENT）。为此，本系统将对应数据库编程机制规范迁移至应用层服务与调度框架中，在保证同等强一致性与自动化业务能力的同时，充分发挥了分布式数据库水平扩展优势：",
    )
    add_styled_table(
        doc,
        ["传统库内机制 (DM / openGauss)", "本系统 TiDB 应用层等效实现", "一致性与可靠性保障"],
        [
            ["存储过程（借还校验与异常终止）", "borrow_service.py 显式事务封装（BEGIN / COMMIT / ROLLBACK）", "逾期校验、8 本上限、库存校验与多表写入处于同一 ACID 事务，异常即时回滚"],
            ["触发器（库存自动联动与变更审计）", "同事务内 SELECT ... FOR UPDATE 悲观行锁 + 原子更新库存 + 写 inventory_logs", "防止高并发超借，保证借阅表、图书库存与审计流水三表强一致"],
            ["数据库定时事件（CREATE EVENT）", "后端 APScheduler 周期巡检（scheduler_service.py）+ 手动触发接口", "定时刷新超期记录为 OVERDUE 并幂等生成即将到期（7天内）与已逾期提醒"],
        ],
    )

    # ==================== 第五章 ====================
    add_heading_cn(doc, "第五章 系统测试与验证结果", level=1)
    add_body_p(
        doc,
        "项目内置完整的 Pytest + FastAPI TestClient 端到端自动化测试套件（tests/test_library_system.py），对安全认证、权限隔离、图书删除拦截、借阅事务一致性、归还逾期计算、定时任务幂等性及多维统计 SQL 进行了全量验证，全部 6 大测试模块均 100% 通过：",
    )
    add_styled_table(
        doc,
        ["用例编号", "测试模块", "核心断言与验证内容", "结果"],
        [
            ["TC-01", "密码加密与改密校验", "库内为 pbkdf2_sha256$ 密文；错原密码返 400，正确原密码改密后可登录", "通过"],
            ["TC-02", "登录失败锁定与解锁", "连续输错 5 次返 423 锁定 30 分钟；锁定期间正密亦被拒；超管解锁恢复", "通过"],
            ["TC-03", "三角色 RBAC 权限隔离", "读者访问管理接口返 403 且仅见本人借阅；普通管理员建管理员返 403", "通过"],
            ["TC-04", "模糊查询与未还删书拦截", "书名/作者组合模糊命中准确；存在未归还记录的图书删除返 409 拦截", "通过"],
            ["TC-05", "借还事务与 8 本/60 天规则", "逾期读者被拒且库存不变；正常借阅扣库存并写日志；晚还 5 天算逾期 5 天；第 9 本被拒", "通过"],
            ["TC-06", "定时任务与统计分析", "APScheduler 重复巡检不生成重复提醒；统计接口完整返回 KPI/分类/热书/排行/逾期", "通过"],
        ],
    )
    add_heading_cn(doc, "5.2 TiDB Cloud 实库与系统运行效果实测截图", level=2)
    add_body_p(
        doc,
        "本系统已完整部署并直连真实国产分布式数据库 TiDB Cloud Serverless（8.0.11-TiDB-v8.5.3-serverless，TLS 加密连接）。以下图 5-1 至图 5-6 依次展示了 Navicat Premium 17 云端表结构、多表聚合统计 SQL 运行结果、TiDB 执行计划索引下推验证，以及求实图书馆 Web 端登录界面、ECharts 数据统计大屏与借还原子事务工作台的实机运行效果。",
    )
    add_figure_cn(
        doc,
        "02_navicat_tables.png",
        "图 5-1  Navicat Premium 17 SSL 加密直连 TiDB Cloud Serverless（library_db 全部 7 张表与中文注释）",
    )
    add_figure_cn(
        doc,
        "03_navicat_sql_explain.png",
        "图 5-2  Navicat 中执行热门图书借阅排行 Top 10 复杂统计 SQL（多表连接 + GROUP BY + DENSE_RANK）结果",
    )
    add_figure_cn(
        doc,
        "03b_navicat_explain.png",
        "图 5-3  TiDB 云端 EXPLAIN 执行计划实测（cop[tikv] 算子下推并走 IndexRangeScan 命中 idx_borrow_status_due 索引）",
    )
    add_figure_cn(
        doc,
        "06_web_login.png",
        "图 5-4  求实图书馆 Web 登录界面（Apple 极简浅色外观、TiDB 实时连通状态与三角色快捷登录入口）",
    )
    add_figure_cn(
        doc,
        "04_web_echarts_dashboard.png",
        "图 5-5  求实图书馆 Web 系统数据统计大屏（实时直连 TiDB · library_db，6 项 KPI 与 ECharts 柱状/交互圆环/趋势图）",
    )
    add_figure_cn(
        doc,
        "05_web_workbench.png",
        "图 5-6  求实图书馆 Web 系统借还业务工作台（借书证资格核验、8 本上限 / 60 天借期校验与原子事务办理）",
    )

    # ==================== 第六章 ====================
    add_heading_cn(doc, "第六章 课程设计总结与反思", level=1)
    add_body_p(
        doc,
        "本次课程设计系统践行了从需求分析、概念 E-R 建模、3NF 逻辑规范化、索引与约束设计、ACID 事务控制到 Web 三层架构开发的全流程工程实践。在适配国产分布式数据库 TiDB 的过程中，深入理解了云原生数据库与传统单机数据库在存储过程、触发器及定时事件上的设计取舍，并通过悲观行锁事务、同事务库存审计流水与 APScheduler 后台巡检给出了规范可靠的工程替代方案。在合理运用 AI 辅助工具提升设计与测试效率的同时，始终坚持逐条核验约束语义与自动化测试证据，确保系统高质量交付。",
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_PATH))
    return OUT_PATH


if __name__ == "__main__":
    out = build_report()
    print(f"[OK] Word 版课程设计报告初稿已生成：{out}")
