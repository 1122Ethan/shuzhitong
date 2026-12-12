-- =====================================================================
-- 商城数据底座 · 建表脚本（MySQL 8.0.12+）
-- 用法：mysql -uroot -p < 01_schema.sql
-- 说明：可重复执行；金额统一 DECIMAL(12,2)；字符集 utf8mb4_general_ci
--       所有字段注释都会被 NL2SQL 当作 schema 知识，请勿删减
-- =====================================================================

SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS `mall`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE `mall`;

DROP VIEW  IF EXISTS `dw_sku_sales`;
DROP VIEW  IF EXISTS `dw_order_daily`;
DROP TABLE IF EXISTS `audit_log`;
DROP TABLE IF EXISTS `behavior_log`;
DROP TABLE IF EXISTS `review`;
DROP TABLE IF EXISTS `refund`;
DROP TABLE IF EXISTS `payment`;
DROP TABLE IF EXISTS `order_item`;
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `cart_item`;
DROP TABLE IF EXISTS `inventory`;
DROP TABLE IF EXISTS `sku`;
DROP TABLE IF EXISTS `product`;
DROP TABLE IF EXISTS `brand`;
DROP TABLE IF EXISTS `category`;
DROP TABLE IF EXISTS `user_address`;
DROP TABLE IF EXISTS `user`;

-- ---------------------------------------------------------------------
-- 用户域
-- ---------------------------------------------------------------------
CREATE TABLE `user` (
  id            BIGINT       NOT NULL AUTO_INCREMENT,
  phone         VARCHAR(20)  NOT NULL              COMMENT '手机号，唯一',
  nickname      VARCHAR(64)  NOT NULL              COMMENT '昵称',
  gender        TINYINT      NOT NULL DEFAULT 0    COMMENT '性别：0未知 1男 2女',
  city          VARCHAR(32)  NOT NULL              COMMENT '常驻城市，分析用',
  register_at   DATETIME     NOT NULL              COMMENT '注册时间',
  first_order_at DATETIME    NULL                  COMMENT '首单时间，用于新老客判定',
  status        TINYINT      NOT NULL DEFAULT 1    COMMENT '状态：1正常 0禁用',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_phone (phone),
  KEY idx_register (register_at),
  KEY idx_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='用户';

CREATE TABLE `user_address` (
  id         BIGINT      NOT NULL AUTO_INCREMENT,
  user_id    BIGINT      NOT NULL,
  receiver   VARCHAR(32) NOT NULL                COMMENT '收件人',
  phone      VARCHAR(20) NOT NULL,
  province   VARCHAR(32) NOT NULL,
  city       VARCHAR(32) NOT NULL                COMMENT '城市，城市维度分析以此为准',
  district   VARCHAR(32) NOT NULL,
  detail     VARCHAR(255) NOT NULL,
  is_default TINYINT     NOT NULL DEFAULT 0      COMMENT '是否默认：1是 0否',
  created_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_user (user_id),
  KEY idx_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='收货地址';

-- ---------------------------------------------------------------------
-- 商品域
-- ---------------------------------------------------------------------
CREATE TABLE `category` (
  id        BIGINT      NOT NULL AUTO_INCREMENT,
  parent_id BIGINT      NOT NULL DEFAULT 0       COMMENT '父类目，0为一级',
  name      VARCHAR(64) NOT NULL                 COMMENT '类目名称',
  level     TINYINT     NOT NULL DEFAULT 1       COMMENT '层级：1一级 2二级',
  sort      INT         NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY idx_parent (parent_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='商品类目';

CREATE TABLE `brand` (
  id      BIGINT      NOT NULL AUTO_INCREMENT,
  name    VARCHAR(64) NOT NULL                   COMMENT '品牌名',
  country VARCHAR(32) NOT NULL DEFAULT '中国'     COMMENT '所属国家',
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='品牌';

CREATE TABLE `product` (
  id          BIGINT        NOT NULL AUTO_INCREMENT,
  category_id BIGINT        NOT NULL              COMMENT '所属一级类目',
  brand_id    BIGINT        NOT NULL,
  title       VARCHAR(255)  NOT NULL              COMMENT '商品标题',
  subtitle    VARCHAR(255)  NOT NULL DEFAULT ''   COMMENT '卖点副标题',
  main_image  VARCHAR(255)  NOT NULL DEFAULT ''   COMMENT '主图地址',
  price_min   DECIMAL(12,2) NOT NULL              COMMENT '最低售价，展示用',
  price_max   DECIMAL(12,2) NOT NULL              COMMENT '最高售价，展示用',
  status      TINYINT       NOT NULL DEFAULT 1    COMMENT '状态：1在架 0下架',
  created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_category (category_id),
  KEY idx_brand (brand_id),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='商品SPU';

CREATE TABLE `sku` (
  id         BIGINT        NOT NULL AUTO_INCREMENT,
  product_id BIGINT        NOT NULL,
  spec_json  VARCHAR(255)  NOT NULL DEFAULT '{}'  COMMENT '规格，如 {"颜色":"黑","容量":"256G"}',
  price      DECIMAL(12,2) NOT NULL               COMMENT '售价，成交价以此为准',
  cost_price DECIMAL(12,2) NOT NULL DEFAULT 0     COMMENT '成本价，用于毛利分析',
  barcode    VARCHAR(64)   NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  KEY idx_product (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='商品SKU';

CREATE TABLE `inventory` (
  id           BIGINT   NOT NULL AUTO_INCREMENT,
  sku_id       BIGINT   NOT NULL,
  stock        INT      NOT NULL DEFAULT 0        COMMENT '可售库存',
  locked_stock INT      NOT NULL DEFAULT 0        COMMENT '锁定库存（已下单未支付）',
  version      INT      NOT NULL DEFAULT 0        COMMENT '乐观锁版本号',
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_sku (sku_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='库存';

CREATE TABLE `review` (
  id         BIGINT       NOT NULL AUTO_INCREMENT,
  product_id BIGINT       NOT NULL,
  sku_id     BIGINT       NOT NULL,
  user_id    BIGINT       NOT NULL,
  order_id   BIGINT       NOT NULL,
  score      TINYINT      NOT NULL                COMMENT '评分 1-5',
  content    VARCHAR(500) NOT NULL DEFAULT '',
  created_at DATETIME     NOT NULL,
  PRIMARY KEY (id),
  KEY idx_product (product_id),
  KEY idx_score (score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='商品评价';

-- ---------------------------------------------------------------------
-- 交易域
-- ---------------------------------------------------------------------
CREATE TABLE `orders` (
  id              BIGINT        NOT NULL AUTO_INCREMENT,
  order_no        VARCHAR(32)   NOT NULL            COMMENT '业务订单号，唯一',
  user_id         BIGINT        NOT NULL,
  total_amount    DECIMAL(12,2) NOT NULL            COMMENT '商品金额合计，不含运费',
  freight_amount  DECIMAL(12,2) NOT NULL DEFAULT 0  COMMENT '运费',
  discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0  COMMENT '优惠金额',
  pay_amount      DECIMAL(12,2) NOT NULL            COMMENT '应付=total+freight-discount',
  status          TINYINT       NOT NULL DEFAULT 0  COMMENT '状态：0待支付 1已支付 2待发货 3已发货 4已完成 5已取消 6退款中 7已退款',
  city            VARCHAR(32)   NOT NULL DEFAULT '' COMMENT '收货城市（冗余，便于城市维度分析）',
  created_at      DATETIME      NOT NULL            COMMENT '下单时间',
  paid_at         DATETIME      NULL                COMMENT '支付时间，GMV按日归集以此为准',
  finished_at     DATETIME      NULL                COMMENT '完成时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_order_no (order_no),
  KEY idx_paid_at (paid_at),
  KEY idx_status_paid (status, paid_at),
  KEY idx_user_time (user_id, created_at),
  KEY idx_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='订单主表';

CREATE TABLE `order_item` (
  id          BIGINT        NOT NULL AUTO_INCREMENT,
  order_id    BIGINT        NOT NULL,
  sku_id      BIGINT        NOT NULL,
  product_id  BIGINT        NOT NULL,
  category_id BIGINT        NOT NULL               COMMENT '一级类目（冗余，避免排行分析多一层join）',
  brand_id    BIGINT        NOT NULL               COMMENT '品牌（冗余）',
  price       DECIMAL(12,2) NOT NULL               COMMENT '成交单价',
  quantity    INT           NOT NULL               COMMENT '购买数量',
  amount      DECIMAL(12,2) NOT NULL               COMMENT '小计=price*quantity',
  PRIMARY KEY (id),
  KEY idx_order (order_id),
  KEY idx_sku (sku_id),
  KEY idx_category (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='订单明细';

CREATE TABLE `payment` (
  id           BIGINT        NOT NULL AUTO_INCREMENT,
  order_id     BIGINT        NOT NULL,
  out_trade_no VARCHAR(64)   NOT NULL              COMMENT '外部交易号，幂等键',
  channel      VARCHAR(16)   NOT NULL              COMMENT '渠道：wechat/alipay',
  amount       DECIMAL(12,2) NOT NULL,
  status       TINYINT       NOT NULL DEFAULT 0    COMMENT '状态：0待支付 1成功 2失败',
  paid_at      DATETIME      NULL,
  created_at   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_out_trade_no (out_trade_no),
  KEY idx_order (order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='支付流水';

CREATE TABLE `refund` (
  id            BIGINT        NOT NULL AUTO_INCREMENT,
  order_id      BIGINT        NOT NULL,
  order_item_id BIGINT        NULL                 COMMENT '整单退为空，部分退指明明细',
  amount        DECIMAL(12,2) NOT NULL             COMMENT '退款金额',
  reason_code   VARCHAR(32)   NOT NULL DEFAULT ''  COMMENT '原因：quality/size/logistics/no_reason',
  status        TINYINT       NOT NULL DEFAULT 0   COMMENT '状态：0申请 1同意 2拒绝 3已退款',
  created_at    DATETIME      NOT NULL,
  refunded_at   DATETIME      NULL                 COMMENT '退款完成时间，退款率按日归集以此为准',
  PRIMARY KEY (id),
  KEY idx_order (order_id),
  KEY idx_refunded (refunded_at),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='退款单';

CREATE TABLE `cart_item` (
  id       BIGINT   NOT NULL AUTO_INCREMENT,
  user_id  BIGINT   NOT NULL,
  sku_id   BIGINT   NOT NULL,
  quantity INT      NOT NULL DEFAULT 1,
  added_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_sku (user_id, sku_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='购物车';

-- ---------------------------------------------------------------------
-- 行为与审计
-- ---------------------------------------------------------------------
CREATE TABLE `behavior_log` (
  id         BIGINT      NOT NULL AUTO_INCREMENT,
  user_id    BIGINT      NOT NULL,
  session_id VARCHAR(64) NOT NULL                COMMENT '会话ID，漏斗按会话去重',
  event_type VARCHAR(16) NOT NULL                COMMENT '事件：expose曝光 click点击 cart加购 order下单',
  product_id BIGINT      NULL,
  sku_id     BIGINT      NULL,
  created_at DATETIME    NOT NULL,
  PRIMARY KEY (id),
  KEY idx_event_time (event_type, created_at),
  KEY idx_user_time (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='用户行为日志';

CREATE TABLE `audit_log` (
  id          BIGINT       NOT NULL AUTO_INCREMENT,
  operator_id BIGINT       NOT NULL,
  action      VARCHAR(64)  NOT NULL              COMMENT '动作：refund_approve/stock_adjust/product_update',
  target      VARCHAR(64)  NOT NULL              COMMENT '对象：refund:123',
  before_json VARCHAR(1000) NOT NULL DEFAULT '',
  after_json  VARCHAR(1000) NOT NULL DEFAULT '',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_operator (operator_id),
  KEY idx_time (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='后台操作审计';

-- ---------------------------------------------------------------------
-- 分析宽表（视图版，10 万订单量级足够；数据再大再改物化表）
-- ---------------------------------------------------------------------
CREATE VIEW `dw_order_daily` AS
SELECT DATE(o.paid_at)                                  AS stat_date,
       SUM(oi.amount)                                   AS gmv,
       COUNT(DISTINCT o.id)                             AS order_cnt,
       COUNT(DISTINCT o.user_id)                        AS pay_user_cnt,
       ROUND(SUM(oi.amount) / COUNT(DISTINCT o.id), 2)  AS aov
FROM orders o
JOIN order_item oi ON oi.order_id = o.id
WHERE o.status IN (1, 2, 3, 4)
  AND o.paid_at IS NOT NULL
GROUP BY DATE(o.paid_at);

CREATE VIEW `dw_sku_sales` AS
SELECT DATE(o.paid_at)      AS stat_date,
       oi.sku_id            AS sku_id,
       oi.product_id        AS product_id,
       oi.category_id       AS category_id,
       SUM(oi.quantity)     AS qty,
       SUM(oi.amount)       AS amt
FROM orders o
JOIN order_item oi ON oi.order_id = o.id
WHERE o.status IN (1, 2, 3, 4)
  AND o.paid_at IS NOT NULL
GROUP BY DATE(o.paid_at), oi.sku_id, oi.product_id, oi.category_id;

-- ---------------------------------------------------------------------
-- 只读账号（AI 只读，最后一道门）——需 root 执行
-- ---------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'mall_ro'@'%' IDENTIFIED BY 'CHANGE_ME_RO_PASSWORD';
GRANT SELECT ON `mall`.* TO 'mall_ro'@'%';
FLUSH PRIVILEGES;
