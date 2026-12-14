-- =============================================================
-- 迁移到官方四表结构（sales_analysis_db）
--
-- 目的：让 Dify 工作流能原封不动地跑官方 DSL 里的 SQL
--       （官方 SQL 里写死了 TABLE_SCHEMA = 'sales_analysis_db'）
--
-- 数据来源：现有 mall 库（15 表 / 6 万用户 / 3 万订单 / 4 万明细）
-- 目标结构：官方 4 张核心表（星型模型）
--
-- 执行：sudo mysql < 99-迁移到官方四表.sql
-- =============================================================

-- -------------------------------------------------------------
-- 1. 建库
-- -------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS sales_analysis_db
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_general_ci;

USE sales_analysis_db;

-- -------------------------------------------------------------
-- 2. 建表（字段名与官方 ER 图完全一致）
-- -------------------------------------------------------------

DROP TABLE IF EXISTS order_item;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS product;
DROP TABLE IF EXISTS user;

CREATE TABLE user (
  id            BIGINT       NOT NULL AUTO_INCREMENT COMMENT '用户ID',
  username      VARCHAR(120) NOT NULL DEFAULT ''      COMMENT '用户名',
  city          VARCHAR(60)  NOT NULL DEFAULT ''      COMMENT '城市',
  register_time DATETIME     NULL                     COMMENT '注册时间',
  PRIMARY KEY (id),
  KEY idx_city (city),
  KEY idx_register_time (register_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';

CREATE TABLE product (
  id           BIGINT        NOT NULL AUTO_INCREMENT COMMENT '商品ID',
  product_name VARCHAR(255)  NOT NULL DEFAULT ''      COMMENT '商品名称',
  category     VARCHAR(64)   NOT NULL DEFAULT ''      COMMENT '分类',
  price        DECIMAL(12,2) NOT NULL DEFAULT 0.00    COMMENT '单价',
  PRIMARY KEY (id),
  KEY idx_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='商品表';

CREATE TABLE orders (
  id           BIGINT        NOT NULL AUTO_INCREMENT COMMENT '订单ID',
  user_id      BIGINT        NOT NULL                 COMMENT '用户ID',
  total_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00    COMMENT '总金额',
  order_time   DATETIME      NULL                     COMMENT '下单时间',
  PRIMARY KEY (id),
  KEY idx_user_id (user_id),
  KEY idx_order_time (order_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订单表';

CREATE TABLE order_item (
  id          BIGINT        NOT NULL AUTO_INCREMENT COMMENT '明细ID',
  order_id    BIGINT        NOT NULL                 COMMENT '订单ID',
  product_id  BIGINT        NOT NULL                 COMMENT '商品ID',
  quantity    INT           NOT NULL DEFAULT 0       COMMENT '购买数量',
  total_price DECIMAL(12,2) NOT NULL DEFAULT 0.00    COMMENT '小计金额',
  PRIMARY KEY (id),
  KEY idx_order_id (order_id),
  KEY idx_product_id (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订单明细表';

-- -------------------------------------------------------------
-- 3. 灌数据（从 mall 库映射过来）
--    只取有效数据：订单取已支付/已完成，明细只取这些订单的
-- -------------------------------------------------------------

-- 3.1 用户：nickname → username，register_at → register_time
INSERT INTO sales_analysis_db.user (id, username, city, register_time)
SELECT
  u.id,
  COALESCE(NULLIF(u.nickname, ''), CONCAT('用户', u.id)),
  COALESCE(u.city, ''),
  u.register_at
FROM mall.`user` u
WHERE u.id IS NOT NULL;

-- 3.2 商品：title → product_name，一级类目名 → category，price_min → price
INSERT INTO sales_analysis_db.product (id, product_name, category, price)
SELECT
  p.id,
  COALESCE(NULLIF(p.title, ''), CONCAT('商品', p.id)),
  COALESCE(c.name, '未分类'),
  COALESCE(p.price_min, 0)
FROM mall.product p
LEFT JOIN mall.category c ON c.id = p.category_id
WHERE p.id IS NOT NULL;

-- 3.3 订单：pay_amount → total_amount；时间取下单时间（无则用支付时间）
INSERT INTO sales_analysis_db.orders (id, user_id, total_amount, order_time)
SELECT
  o.id,
  o.user_id,
  COALESCE(o.pay_amount, 0),
  COALESCE(o.created_at, o.paid_at)
FROM mall.orders o
WHERE o.user_id IS NOT NULL
  AND o.status IN (1, 2, 3, 4);      -- 已支付 / 待发货 / 已发货 / 已完成

-- 3.4 明细：amount → total_price，只取上面那批订单的明细
INSERT INTO sales_analysis_db.order_item (id, order_id, product_id, quantity, total_price)
SELECT
  oi.id,
  oi.order_id,
  oi.product_id,
  COALESCE(oi.quantity, 0),
  COALESCE(oi.amount, 0)
FROM mall.order_item oi
JOIN sales_analysis_db.orders o ON o.id = oi.order_id
WHERE oi.product_id IS NOT NULL;

-- -------------------------------------------------------------
-- 4. 授权只读账号（Dify 用 mall_ro 连）
-- -------------------------------------------------------------
CREATE USER IF NOT EXISTS 'mall_ro'@'%' IDENTIFIED BY 'mall_ro_2026';
GRANT SELECT ON sales_analysis_db.* TO 'mall_ro'@'%';
FLUSH PRIVILEGES;

-- -------------------------------------------------------------
-- 5. 校验：四张表各多少行、金额是否对得上
-- -------------------------------------------------------------
SELECT 'user'       AS tbl, COUNT(*) AS rows_cnt FROM sales_analysis_db.user
UNION ALL SELECT 'product',    COUNT(*) FROM sales_analysis_db.product
UNION ALL SELECT 'orders',     COUNT(*) FROM sales_analysis_db.orders
UNION ALL SELECT 'order_item', COUNT(*) FROM sales_analysis_db.order_item;

-- 订单总额 vs 明细总额（应该基本一致，允许几分钱误差）
SELECT
  (SELECT ROUND(SUM(total_amount), 2) FROM sales_analysis_db.orders)    AS 订单总额,
  (SELECT ROUND(SUM(total_price), 2)  FROM sales_analysis_db.order_item) AS 明细总额;

-- 抽样看几行，确认字段对得上
SELECT * FROM sales_analysis_db.user        LIMIT 3;
SELECT * FROM sales_analysis_db.product     LIMIT 3;
SELECT * FROM sales_analysis_db.orders      LIMIT 3;
SELECT * FROM sales_analysis_db.order_item  LIMIT 3;
