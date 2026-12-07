-- ==============================================================================
-- 《数据库原理及应用》课程设计 —— 图书管理系统 (TiDB)
-- 文件名：04_analytics_queries.sql
-- 功能说明：模块四（查询统计模块）核心 SQL 查询集合，集中展示多表连接、
--           子查询、聚合函数、GROUP BY、HAVING 与窗口函数（DENSE_RANK）的规范用法。
-- ==============================================================================

USE library_db;

-- ------------------------------------------------------------------------------
-- 查询 1：馆藏图书总览统计（图书种类数、总册数、可借册数、在借册数、逾期未还数）
-- ------------------------------------------------------------------------------
SELECT
    COUNT(*)                                                AS book_species_count,
    COALESCE(SUM(total_stock), 0)                           AS total_copies,
    COALESCE(SUM(available_stock), 0)                       AS available_copies,
    COALESCE(SUM(total_stock - available_stock), 0)         AS borrowed_copies,
    (
        SELECT COUNT(*)
        FROM borrow_records
        WHERE return_date IS NULL
          AND (status = 'OVERDUE' OR due_date < CURRENT_DATE())
    )                                                       AS overdue_unreturned_count
FROM books;

-- ------------------------------------------------------------------------------
-- 查询 2：各图书分类馆藏与借阅占比统计（LEFT JOIN + GROUP BY + 多维聚合）
-- ------------------------------------------------------------------------------
SELECT
    c.category_code,
    c.category_name,
    COUNT(DISTINCT b.book_id)                               AS species_count,
    COALESCE(SUM(b.total_stock), 0)                         AS total_copies,
    COALESCE(SUM(b.available_stock), 0)                     AS available_copies,
    COALESCE(SUM(b.total_stock - b.available_stock), 0)     AS borrowed_copies
FROM book_categories c
LEFT JOIN books b ON b.category_id = c.category_id
GROUP BY c.category_id, c.category_code, c.category_name
ORDER BY total_copies DESC, c.category_code ASC;

-- ------------------------------------------------------------------------------
-- 查询 3：热门图书借阅排行榜 Top 10（多表连接 + GROUP BY + 窗口函数排名）
-- ------------------------------------------------------------------------------
SELECT
    DENSE_RANK() OVER (ORDER BY COUNT(br.record_id) DESC)   AS rank_no,
    b.book_code,
    b.title,
    b.author,
    c.category_name,
    COUNT(br.record_id)                                     AS borrow_times,
    b.available_stock,
    b.total_stock
FROM books b
INNER JOIN book_categories c ON b.category_id = c.category_id
LEFT JOIN borrow_records br  ON b.book_id = br.book_id
GROUP BY b.book_id, b.book_code, b.title, b.author, c.category_name, b.available_stock, b.total_stock
HAVING COUNT(br.record_id) > 0
ORDER BY borrow_times DESC, b.book_code ASC
LIMIT 10;

-- ------------------------------------------------------------------------------
-- 查询 4：读者借阅量排行榜（三表连接 + 条件聚合 CASE WHEN + 窗口函数）
-- ------------------------------------------------------------------------------
SELECT
    DENSE_RANK() OVER (ORDER BY COUNT(br.record_id) DESC)   AS rank_no,
    u.card_no,
    u.real_name,
    u.department,
    COUNT(br.record_id)                                     AS total_borrow_count,
    SUM(CASE WHEN br.return_date IS NULL THEN 1 ELSE 0 END) AS active_borrow_count,
    SUM(CASE WHEN br.status = 'OVERDUE' OR (br.return_date IS NULL AND br.due_date < CURRENT_DATE())
             THEN 1 ELSE 0 END)                             AS overdue_count
FROM users u
INNER JOIN roles r           ON u.role_id = r.role_id
LEFT JOIN borrow_records br  ON u.user_id = br.user_id
WHERE r.role_code = 'READER'
GROUP BY u.user_id, u.card_no, u.real_name, u.department
ORDER BY total_borrow_count DESC, u.card_no ASC;

-- ------------------------------------------------------------------------------
-- 查询 5：当前逾期未还读者名单及逾期明细（动态计算逾期天数）
-- ------------------------------------------------------------------------------
SELECT
    br.record_id,
    u.card_no,
    u.real_name,
    u.phone,
    u.department,
    b.book_code,
    b.title,
    br.borrow_date,
    br.due_date,
    GREATEST(DATEDIFF(CURRENT_DATE(), br.due_date), br.overdue_days) AS current_overdue_days
FROM borrow_records br
INNER JOIN users u ON br.user_id = u.user_id
INNER JOIN books b ON br.book_id = b.book_id
WHERE br.return_date IS NULL
  AND (br.status = 'OVERDUE' OR br.due_date < CURRENT_DATE())
ORDER BY current_overdue_days DESC, br.due_date ASC;

-- ------------------------------------------------------------------------------
-- 查询 6：图书删除前关联检查（子查询示例：找出当前存在未归还记录、禁止删除的图书）
-- ------------------------------------------------------------------------------
SELECT
    b.book_id,
    b.book_code,
    b.title,
    b.available_stock,
    b.total_stock
FROM books b
WHERE EXISTS (
    SELECT 1
    FROM borrow_records br
    WHERE br.book_id = b.book_id
      AND br.return_date IS NULL
)
ORDER BY b.book_code;
