-- ==============================================================================
-- 《数据库原理及应用》课程设计 —— 图书管理系统 (TiDB 国产分布式数据库)
-- 文件名：01_schema.sql
-- 功能说明：创建数据库及 7 张符合第三范式（3NF）的核心业务表、主外键与完整性约束
-- 适配 DBMS：TiDB v7.5+ / TiDB Cloud Serverless（兼容 MySQL 8.0 协议）
-- 备注：TiDB 支持显式外键约束（tidb_enable_foreign_key）与 CHECK 约束语法；
--       同时在应用层业务事务中做双重校验，确保分布式环境下数据强一致性。
-- ==============================================================================

CREATE DATABASE IF NOT EXISTS library_db
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE library_db;

-- 若重复初始化，按外键依赖逆序清理旧表（谨慎用于开发环境）
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS overdue_reminders;
DROP TABLE IF EXISTS inventory_logs;
DROP TABLE IF EXISTS borrow_records;
DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS book_categories;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS roles;
SET FOREIGN_KEY_CHECKS = 1;

-- ------------------------------------------------------------------------------
-- 1. 角色表 (roles)
-- 说明：实现基于角色的访问控制（RBAC），支持超级管理员、普通管理员与读者三类角色
-- ------------------------------------------------------------------------------
CREATE TABLE roles (
    role_id     INT AUTO_INCREMENT PRIMARY KEY COMMENT '角色主键 ID',
    role_code   VARCHAR(32)  NOT NULL UNIQUE   COMMENT '角色唯一编码：SUPER_ADMIN / ADMIN / READER',
    role_name   VARCHAR(50)  NOT NULL          COMMENT '角色中文名称',
    description VARCHAR(255) DEFAULT ''        COMMENT '角色权限职责说明',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    CONSTRAINT chk_roles_code CHECK (role_code IN ('SUPER_ADMIN', 'ADMIN', 'READER'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统角色表';

-- ------------------------------------------------------------------------------
-- 2. 系统用户表 (users)
-- 说明：统一管理三类用户账号、加密密码、角色权限、读者借书证及登录锁定安全状态
-- ------------------------------------------------------------------------------
CREATE TABLE users (
    user_id               BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户主键 ID',
    username              VARCHAR(50)  NOT NULL UNIQUE      COMMENT '登录账号（唯一）',
    password_hash         VARCHAR(255) NOT NULL             COMMENT 'PBKDF2-SHA256 加盐密码哈希（严禁明文存储）',
    role_id               INT          NOT NULL             COMMENT '所属角色 ID（外键 -> roles.role_id）',
    real_name             VARCHAR(60)  NOT NULL             COMMENT '真实姓名',
    gender                VARCHAR(10)  NOT NULL DEFAULT '保密' COMMENT '性别：男 / 女 / 保密',
    phone                 VARCHAR(20)  DEFAULT NULL         COMMENT '联系电话',
    email                 VARCHAR(100) DEFAULT NULL         COMMENT '电子邮箱',
    card_no               VARCHAR(32)  UNIQUE DEFAULT NULL  COMMENT '读者借书证号（读者角色唯一必填，管理员可为空）',
    department            VARCHAR(100) DEFAULT ''           COMMENT '院系 / 部门',
    max_borrow_count      INT          NOT NULL DEFAULT 8   COMMENT '读者最大可借阅图书数量上限（任务书默认 8 本）',
    failed_login_attempts INT          NOT NULL DEFAULT 0   COMMENT '连续登录失败次数（达 5 次触发锁定）',
    locked_until          DATETIME     DEFAULT NULL         COMMENT '账户自动锁定截止时间（锁定 30 分钟）',
    status                VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE' COMMENT '账号状态：ACTIVE(正常) / DISABLED(禁用)',
    created_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
    updated_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最后更新时间',
    CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES roles (role_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_users_gender CHECK (gender IN ('男', '女', '保密')),
    CONSTRAINT chk_users_status CHECK (status IN ('ACTIVE', 'DISABLED')),
    CONSTRAINT chk_users_max_borrow CHECK (max_borrow_count BETWEEN 1 AND 30),
    CONSTRAINT chk_users_failed_attempts CHECK (failed_login_attempts >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统用户与读者信息表';

-- ------------------------------------------------------------------------------
-- 3. 图书分类表 (book_categories)
-- 说明：依据《中国图书馆分类法》维护图书分类字典，消除图书表中的分类冗余（满足 3NF）
-- ------------------------------------------------------------------------------
CREATE TABLE book_categories (
    category_id   INT AUTO_INCREMENT PRIMARY KEY COMMENT '分类主键 ID',
    category_code VARCHAR(20)  NOT NULL UNIQUE   COMMENT '中图法分类号（如 TP31、I247）',
    category_name VARCHAR(60)  NOT NULL UNIQUE   COMMENT '分类名称',
    description   VARCHAR(255) DEFAULT ''        COMMENT '分类简介',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='图书分类表';

-- ------------------------------------------------------------------------------
-- 4. 图书信息表 (books)
-- 说明：存储图书书目元数据与实时库存（馆藏总册数 total_stock 与当前可借库存 available_stock）
-- ------------------------------------------------------------------------------
CREATE TABLE books (
    book_id         BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '图书主键 ID',
    book_code       VARCHAR(32)    NOT NULL UNIQUE    COMMENT '馆藏书号（唯一业务编码，如 BK-TP-001）',
    title           VARCHAR(200)   NOT NULL           COMMENT '图书名称',
    isbn            VARCHAR(32)    NOT NULL UNIQUE    COMMENT '国际标准书号 ISBN（唯一）',
    author          VARCHAR(120)   NOT NULL           COMMENT '作者',
    publisher       VARCHAR(120)   NOT NULL           COMMENT '出版社',
    publish_date    DATE           NOT NULL           COMMENT '出版日期',
    category_id     INT            NOT NULL           COMMENT '图书分类 ID（外键 -> book_categories.category_id）',
    price           DECIMAL(10, 2) NOT NULL           COMMENT '图书定价（元）',
    total_stock     INT            NOT NULL DEFAULT 1 COMMENT '馆藏总册数（入库总量）',
    available_stock INT            NOT NULL DEFAULT 1 COMMENT '当前可借库存数量（由入库/借阅/归还事务自动维护）',
    location        VARCHAR(80)    DEFAULT ''         COMMENT '馆藏架位（如 三楼理科区 A-04）',
    description     TEXT                              COMMENT '图书内容简介',
    created_at      DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
    updated_at      DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最后更新时间',
    CONSTRAINT fk_books_category FOREIGN KEY (category_id) REFERENCES book_categories (category_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_books_price CHECK (price >= 0),
    CONSTRAINT chk_books_total_stock CHECK (total_stock >= 0),
    CONSTRAINT chk_books_available_stock CHECK (available_stock >= 0 AND available_stock <= total_stock)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='图书信息与库存表';

-- ------------------------------------------------------------------------------
-- 5. 借阅记录表 (borrow_records)
-- 说明：记录每次图书借阅、应还期限（60天）、实际归还、状态及自动计算的逾期天数
-- ------------------------------------------------------------------------------
CREATE TABLE borrow_records (
    record_id     BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '借阅记录主键 ID',
    user_id       BIGINT      NOT NULL              COMMENT '借阅读者 ID（外键 -> users.user_id）',
    book_id       BIGINT      NOT NULL              COMMENT '借阅图书 ID（外键 -> books.book_id）',
    operator_id   BIGINT      DEFAULT NULL          COMMENT '经办管理员 ID（外键 -> users.user_id）',
    borrow_date   DATE        NOT NULL              COMMENT '借阅日期',
    due_date      DATE        NOT NULL              COMMENT '应还日期（默认 borrow_date + 60 天）',
    return_date   DATE        DEFAULT NULL          COMMENT '实际归还日期（未归还时为 NULL）',
    status        VARCHAR(20) NOT NULL DEFAULT 'UNRETURNED' COMMENT '归还状态：UNRETURNED(未归还) / RETURNED(已归还) / OVERDUE(逾期)',
    overdue_days  INT         NOT NULL DEFAULT 0    COMMENT '逾期天数（未逾期为 0）',
    remark        VARCHAR(255) DEFAULT ''           COMMENT '借还备注信息',
    created_at    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
    updated_at    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '记录更新时间',
    CONSTRAINT fk_borrow_user FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_borrow_book FOREIGN KEY (book_id) REFERENCES books (book_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_borrow_operator FOREIGN KEY (operator_id) REFERENCES users (user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_borrow_status CHECK (status IN ('UNRETURNED', 'RETURNED', 'OVERDUE')),
    CONSTRAINT chk_borrow_dates CHECK (due_date >= borrow_date),
    CONSTRAINT chk_borrow_overdue_days CHECK (overdue_days >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='图书借阅与归还记录表';

-- ------------------------------------------------------------------------------
-- 6. 库存变更日志表 (inventory_logs)
-- 说明：因 TiDB 暂不支持传统触发器（TRIGGER），本表配合应用层数据库事务，
--       在每次入库/借阅/归还/盘点时原子性记录库存前后变化，实现等效审计追溯能力。
-- ------------------------------------------------------------------------------
CREATE TABLE inventory_logs (
    log_id        BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '日志主键 ID',
    book_id       BIGINT      NOT NULL              COMMENT '图书 ID（外键 -> books.book_id）',
    change_type   VARCHAR(20) NOT NULL              COMMENT '变更类型：STOCK_IN(入库) / BORROW(借出) / RETURN(归还) / ADJUST(库存调整)',
    change_delta  INT         NOT NULL              COMMENT '可借库存变化量（正数为增加，负数为扣减）',
    before_stock  INT         NOT NULL              COMMENT '变更前可借库存',
    after_stock   INT         NOT NULL              COMMENT '变更后可借库存',
    ref_record_id BIGINT      DEFAULT NULL          COMMENT '关联借阅记录 ID（外键 -> borrow_records.record_id）',
    operator_id   BIGINT      DEFAULT NULL          COMMENT '操作人 ID（外键 -> users.user_id）',
    note          VARCHAR(255) DEFAULT ''           COMMENT '变更说明',
    created_at    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '日志生成时间',
    CONSTRAINT fk_invlog_book FOREIGN KEY (book_id) REFERENCES books (book_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_invlog_record FOREIGN KEY (ref_record_id) REFERENCES borrow_records (record_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_invlog_operator FOREIGN KEY (operator_id) REFERENCES users (user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_invlog_type CHECK (change_type IN ('STOCK_IN', 'BORROW', 'RETURN', 'ADJUST')),
    CONSTRAINT chk_invlog_stock CHECK (before_stock >= 0 AND after_stock >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='图书库存联动变更审计日志表';

-- ------------------------------------------------------------------------------
-- 7. 逾期与到期提醒表 (overdue_reminders)
-- 说明：因 TiDB 暂不支持数据库事件（EVENT），由后端 APScheduler 定时任务周期扫描
--       借阅表并生成即将逾期（7天内到期）与已逾期提醒记录，实现等效自动化业务处理。
-- ------------------------------------------------------------------------------
CREATE TABLE overdue_reminders (
    reminder_id   BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '提醒主键 ID',
    record_id     BIGINT      NOT NULL              COMMENT '关联借阅记录 ID（外键 -> borrow_records.record_id）',
    user_id       BIGINT      NOT NULL              COMMENT '读者 ID（外键 -> users.user_id）',
    reminder_type VARCHAR(20) NOT NULL              COMMENT '提醒类型：DUE_SOON(即将到期) / OVERDUE(已逾期)',
    message       VARCHAR(300) NOT NULL             COMMENT '提醒内容明细',
    is_read       TINYINT(1)  NOT NULL DEFAULT 0    COMMENT '是否已读：0-未读 / 1-已读',
    created_at    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提醒生成时间',
    CONSTRAINT fk_reminder_record FOREIGN KEY (record_id) REFERENCES borrow_records (record_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_reminder_user FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT chk_reminder_type CHECK (reminder_type IN ('DUE_SOON', 'OVERDUE')),
    CONSTRAINT chk_reminder_read CHECK (is_read IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='图书到期与逾期提醒记录表';
