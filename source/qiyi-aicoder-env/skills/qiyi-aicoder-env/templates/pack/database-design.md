# 数据库设计规范（database-design · 内置正本）

> 本文件内置数据库设计规范与模板。用于定义表结构、索引策略、分库分表、缓存等标准。
> 占位符必须替换为实际信息；不确定处写「待确认：...」，不要留空泛描述。

## 1. 命名规范

| 类型 | 规范 | 示例 |
|---|---|---|
| 库名 | 小写 + 下划线，按业务域 | `order_db`, `user_db` |
| 表名 | 小写 + 下划线，单数 | `order`, `user_address` |
| 字段名 | 小写 + 下划线 | `user_name`, `created_at` |
| 主键 | `id` (bigint 自增或雪花) | `id BIGINT PRIMARY KEY` |
| 外键 | `{关联表}_id` | `user_id`, `order_id` |
| 索引 | `idx_{表}_{字段}` | `idx_order_user_id` |
| 唯一索引 | `uk_{表}_{字段}` | `uk_user_email` |
| 时间字段 | `created_at`, `updated_at` | `DATETIME NOT NULL` |
| 软删除 | `deleted_at` | `DATETIME DEFAULT NULL` |
| 乐观锁 | `version` | `INT DEFAULT 0` |

## 2. 表设计模板

~~~markdown
# 数据库设计 — <模块名称>

## 1. ER 图
```mermaid
erDiagram
    USER ||--o{ ORDER : places
    ORDER ||--|{ ORDER_ITEM : contains
    USER {
        bigint id PK
        varchar user_name
        varchar email
        datetime created_at
    }
    ORDER {
        bigint id PK
        bigint user_id FK
        decimal total_amount
        varchar status
        datetime created_at
    }
    ORDER_ITEM {
        bigint id PK
        bigint order_id FK
        bigint product_id
        int quantity
        decimal price
    }
```

## 2. 表定义
### <表名>
| 字段 | 类型 | 约束 | 默认值 | 说明 |
|---|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | - | 主键 |
| <字段> | VARCHAR(64) | NOT NULL | - | <说明> |
| status | TINYINT | NOT NULL | 0 | 状态：0=禁用 1=启用 |
| created_at | DATETIME | NOT NULL | CURRENT_TIMESTAMP | 创建时间 |
| updated_at | DATETIME | NOT NULL | CURRENT_TIMESTAMP ON UPDATE | 更新时间 |
| deleted_at | DATETIME | DEFAULT NULL | NULL | 软删除时间 |
| version | INT | NOT NULL | 0 | 乐观锁版本 |

**DDL**
```sql
CREATE TABLE `<table_name>` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `<field>` VARCHAR(64) NOT NULL COMMENT '<说明>',
  `status` TINYINT NOT NULL DEFAULT 0 COMMENT '状态：0=禁用 1=启用',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at` DATETIME DEFAULT NULL,
  `version` INT NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_<table>_<field>` (`<field>`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='<表说明>';
```

## 3. 索引策略
| 表 | 索引名 | 字段 | 类型 | 说明 |
|---|---|---|---|---|
| <表> | idx_<表>_<字段> | <字段> | 普通 | <查询场景> |
| <表> | uk_<表>_<字段> | <字段> | 唯一 | <唯一约束> |

**索引原则**
- 单表索引数 ≤ 5
- 区分度 < 20% 的字段不建索引
- 联合索引遵循最左前缀
- 避免索引失效：函数、隐式转换、OR、!=、LIKE '%xxx'

## 4. 查询规范
| 场景 | 规范 | 示例 |
|---|---|---|
| 分页 | 游标分页（深度分页） | `WHERE id > #{lastId} LIMIT 20` |
| 批量 | 每批 ≤ 1000 | `WHERE id IN (...) LIMIT 1000` |
| 统计 | 走从库 | `SELECT COUNT(*) FROM ...` |
| 事务 | 最小粒度 | 只包必要操作 |
~~~

## 3. 分库分表策略

~~~markdown
# 分库分表设计 — <模块名称>

## 1. 分片策略
| 维度 | 策略 | 分片键 | 分片数 |
|---|---|---|---|
| 水平分表 | Hash 取模 | user_id | 16 |
| 水平分库 | 范围分片 | created_at | 按年 |
| 垂直分库 | 按业务域 | - | 按模块 |

## 2. 路由规则
```python
# Hash 分表
def get_table_shard(user_id: int, shard_count: int = 16) -> int:
    return user_id % shard_count

# 范围分库
def get_db_shard(created_at: datetime) -> str:
    return f"order_db_{created_at.year}"
```

## 3. 分片后查询
| 场景 | 方案 | 说明 |
|---|---|---|
| 单分片查询 | 直接路由 | 携带分片键 |
| 跨分片查询 | 汇总 + 排序 | 注意内存 |
| 全局排序 | 中间件 / ES | ShardingSphere / ES |
| 全局 ID | 雪花算法 | 分布式唯一 |

## 4. 扩容策略
| 方式 | 停机 | 复杂度 | 适用场景 |
|---|---|---|---|
| 成倍扩容 | 短暂停 | 低 | 预估增长 |
| 一致性 Hash | 否 | 中 | 动态扩容 |
| 归档冷数据 | 否 | 低 | 历史数据 |
~~~

## 4. 缓存策略

~~~markdown
# 缓存设计 — <模块名称>

## 1. 缓存层级
| 层级 | 技术 | TTL | 场景 |
|---|---|---|---|
| L1 本地 | Caffeine / Guava | 1-5 分钟 | 热点配置 |
| L2 分布式 | Redis | 5-60 分钟 | 业务数据 |
| L3 CDN | Nginx / CDN | 小时-天 | 静态资源 |

## 2. 缓存模式
| 模式 | 读 | 写 | 一致性 | 适用场景 |
|---|---|---|---|---|
| Cache Aside | 先缓存→DB | 先 DB→删缓存 | 最终一致 | 通用 |
| Read Through | 缓存加载 | 缓存更新 | 最终一致 | 读多写少 |
| Write Behind | 缓存 | 异步写 DB | 弱一致 | 高写入 |

## 3. 缓存 Key 设计
```
{业务}:{资源}:{ID}
示例：user:info:1001, order:detail:2001
```

## 4. 缓存问题
| 问题 | 场景 | 解决方案 |
|---|---|---|
| 缓存穿透 | 查询不存在的数据 | 布隆过滤器 / 缓存空值 |
| 缓存击穿 | 热点 Key 过期 | 互斥锁 / 永不过期 |
| 缓存雪崩 | 大量 Key 同时过期 | 随机 TTL / 多级缓存 |

## 5. 更新策略
| 策略 | 实现 | 适用场景 |
|---|---|---|
| 先更新 DB 再删缓存 | 双删 / 延迟双删 | 通用 |
| 订阅 Binlog | Canal → MQ → 删缓存 | 强一致 |
| 设置合理 TTL | 自然过期 | 允许短暂不一致 |
~~~

## 5. 数据迁移模板

~~~markdown
# 数据迁移方案 — <模块名称>

## 1. 迁移概述
- 迁移原因：<分库分表 / 升级 / 合并>
- 数据量：<N 亿>
- 停机窗口：<可接受时间>

## 2. 迁移步骤
| 步骤 | 操作 | 预计耗时 | 回滚方案 |
|---|---|---|---|
| 1 | 全量同步 | N 小时 | 清空新库 |
| 2 | 增量同步 | 持续 | 停止同步 |
| 3 | 数据校验 | N 分钟 | 人工核对 |
| 4 | 切换流量 | 秒级 | 切回旧库 |
| 5 | 观察期 | N 天 | 回滚 |

## 3. 数据校验
```sql
-- 总数校验
SELECT COUNT(*) FROM old_table;
SELECT COUNT(*) FROM new_table;

-- 抽样校验
SELECT * FROM old_table WHERE id = #{sampleId};
SELECT * FROM new_table WHERE id = #{sampleId};
```

## 4. 回滚条件
- [ ] 数据不一致率 > 0.01%
- [ ] 新库响应时间 > 旧库 2 倍
- [ ] 业务错误率 > 1%
~~~

## 6. 使用纪律

- 所有表必须有 `id`, `created_at`, `updated_at` 字段。
- 生产环境禁止 `DROP TABLE`, `TRUNCATE TABLE`，必须走审批。
- 大表变更（>1000 万行）必须在低峰期执行。
- 索引变更必须评估影响，避免锁表。
- 分页查询必须有上限，禁止 `LIMIT 100000, 20`。
- 事务必须最小粒度，禁止长事务（>5 秒）。
- 敏感数据必须加密存储（手机号、身份证、银行卡）。
