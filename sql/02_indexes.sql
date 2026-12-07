-- ==============================================================================
-- 《数据库原理及应用》课程设计 —— 图书管理系统 (TiDB)
-- 文件名：02_indexes.sql
-- 功能说明：针对系统高频检索、连接与定时扫描场景合理创建二级索引，避免冗余创建
-- 备注：主键（PRIMARY KEY）与唯一约束字段（users.username、users.card_no、
--       books.book_code、books.isbn、roles.role_code、book_categories.category_code）
--       已由数据库自动创建唯一索引，本脚本不再重复创建，严格遵守“避免重复索引”原则。
-- ==============================================================================

USE library_db;

-- 1. users 表：按角色筛选用户（超级管理员用户管理、读者列表分页查询）
CREATE INDEX idx_users_role_status
    ON users (role_id, status);

-- 2. users 表：按姓名模糊/前缀搜索读者（借阅查询按读者姓名检索）
CREATE INDEX idx_users_real_name
    ON users (real_name);

-- 3. books 表：按书名查询与排序（高频前导检索，提升图书检索速度）
CREATE INDEX idx_books_title
    ON books (title);

-- 4. books 表：按作者查询（高频单条件及组合查询）
CREATE INDEX idx_books_author
    ON books (author);

-- 5. books 表：按分类与可借库存联合筛选（分类浏览、分类统计与可借图书统计）
CREATE INDEX idx_books_category_avail
    ON books (category_id, available_stock);

-- 6. books 表：按出版社查询
CREATE INDEX idx_books_publisher
    ON books (publisher);

-- 7. borrow_records 表：按（读者 ID, 归还状态）联合索引
--    设计依据：办理借阅时高频校验“该读者当前未还本数/是否存在逾期”以及办理归还时
--    快速列出某读者全部未归还记录；联合索引满足最左前缀原则，无需单独建 user_id 索引。
CREATE INDEX idx_borrow_user_status
    ON borrow_records (user_id, status);

-- 8. borrow_records 表：按（图书 ID, 归还状态）联合索引
--    设计依据：删除图书前高频检查该书是否存在未归还记录，以及热门图书统计 JOIN 聚合。
CREATE INDEX idx_borrow_book_status
    ON borrow_records (book_id, status);

-- 9. borrow_records 表：按（归还状态, 应还日期）联合索引
--    设计依据：定时任务扫描未归还且已超期/即将超期记录，以及逾期名单统计，
--    可直接走索引范围扫描（Index Range Scan），避免全表扫描。
CREATE INDEX idx_borrow_status_due
    ON borrow_records (status, due_date);

-- 10. borrow_records 表：按借阅日期索引
--     设计依据：借阅记录按日期区间筛选及近 30 天借阅趋势统计。
CREATE INDEX idx_borrow_date
    ON borrow_records (borrow_date);

-- 11. inventory_logs 表：按（图书 ID, 创建时间）联合索引，加速单本图书库存流水追溯
CREATE INDEX idx_invlog_book_time
    ON inventory_logs (book_id, created_at);

-- 12. overdue_reminders 表：按（读者 ID, 是否已读）联合索引，加速提醒中心未读统计
CREATE INDEX idx_reminders_user_read
    ON overdue_reminders (user_id, is_read);
