# 安全架构规范（security-architecture · 内置正本）

> 本文件内置安全架构设计规范与模板。用于定义认证鉴权、数据脱敏、密钥管理、安全审计等标准。
> 占位符必须替换为实际信息；不确定处写「待确认：...」，不要留空泛描述。

## 1. 安全架构总览

```mermaid
flowchart TD
    A[用户/客户端] -->|HTTPS| B[接入层 WAF/DDoS]
    B -->|TLS| C[API Gateway]
    C -->|JWT/OAuth2| D[认证服务]
    C -->|RBAC/ABAC| E[鉴权服务]
    D --> F[业务服务]
    E --> F
    F -->|加密| G[数据存储]
    F -->|脱敏| H[日志/审计]
```

## 2. 认证设计模板

~~~markdown
# 认证设计 — <系统名称>

## 1. 认证方式
| 场景 | 方式 | 实现 | Token 有效期 |
|---|---|---|---|
| 用户登录 | 账号密码 + JWT | /api/auth/login | 2h + 7d refresh |
| 第三方登录 | OAuth2 授权码 | /api/auth/oauth/{provider} | 同上 |
| 服务间调用 | API Key + 签名 | Header: X-API-Key | 永久（可吊销） |
| 临时访问 | 短期 Token | /api/auth/temp-token | 15min |

## 2. JWT 结构
```json
{
  "header": {
    "alg": "RS256",
    "typ": "JWT"
  },
  "payload": {
    "sub": "user_id",
    "iss": "auth-service",
    "iat": 1700000000,
    "exp": 1700007200,
    "roles": ["user", "admin"],
    "permissions": ["order:read", "order:write"]
  }
}
```

## 3. Token 刷新流程
```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant A as Auth Service
    C->>G: Request (expired token)
    G->>G: Verify JWT (expired)
    G->>C: 401 Token Expired
    C->>A: POST /auth/refresh {refresh_token}
    A->>A: Verify refresh_token
    A->>C: {access_token, refresh_token}
    C->>G: Request (new token)
```

## 4. 密码策略
| 规则 | 要求 |
|---|---|
| 最小长度 | 8 位 |
| 复杂度 | 大小写 + 数字 + 特殊字符 |
| 存储 | bcrypt(cost=12) 或 Argon2 |
| 历史 | 不能与前 5 次相同 |
| 过期 | 90 天强制修改 |
| 错误锁定 | 5 次错误锁定 30 分钟 |
~~~

## 3. 鉴权设计模板

~~~markdown
# 鉴权设计 — <系统名称>

## 1. 鉴权模型
| 模型 | 适用场景 | 实现复杂度 |
|---|---|---|
| RBAC | 角色明确、权限稳定 | 低 |
| ABAC | 属性动态、规则复杂 | 高 |
| ACL | 资源级精细控制 | 中 |

## 2. RBAC 设计
### 角色定义
| 角色 | 说明 | 权限集 |
|---|---|---|
| admin | 系统管理员 | * |
| user | 普通用户 | order:read, order:write, profile:read |
| guest | 访客 | order:read |

### 权限定义
| 权限 | 资源 | 操作 | 说明 |
|---|---|---|---|
| order:read | 订单 | 读取 | 查看订单 |
| order:write | 订单 | 写入 | 创建/修改订单 |
| order:delete | 订单 | 删除 | 删除订单（管理员） |
| user:manage | 用户 | 管理 | 用户 CRUD（管理员） |

### 权限校验
```python
# 注解方式
@require_permission("order:write")
def create_order(request):
    ...

# 中间件方式
def check_permission(user, resource, action):
    permission = f"{resource}:{action}"
    return permission in get_user_permissions(user)
```

## 3. 数据权限
| 维度 | 规则 | 实现 |
|---|---|---|
| 行级 | 只看自己的数据 | WHERE user_id = #{currentUserId} |
| 列级 | 敏感字段脱敏 | 查询时脱敏 / 视图 |
| 租户级 | 多租户隔离 | WHERE tenant_id = #{tenantId} |
~~~

## 4. 数据脱敏规范

~~~markdown
# 数据脱敏规范

## 1. 脱敏字段
| 字段类型 | 脱敏规则 | 示例 |
|---|---|---|
| 手机号 | 保留前 3 后 4 | 138****1234 |
| 身份证 | 保留前 4 后 4 | 1101****1234 |
| 银行卡 | 保留后 4 | ****1234 |
| 邮箱 | 保留首字母和域名 | z***@example.com |
| 姓名 | 保留姓 | 张*、张** |
| 地址 | 保留省市 | 北京市**** |
| IP | 保留前 2 段 | 192.168.**.** |

## 2. 脱敏实现
```python
# 工具类
class DataMasker:
    @staticmethod
    def mask_phone(phone: str) -> str:
        return phone[:3] + "****" + phone[-4:]
    
    @staticmethod
    def mask_id_card(id_card: str) -> str:
        return id_card[:4] + "****" + id_card[-4:]
    
    @staticmethod
    def mask_email(email: str) -> str:
        user, domain = email.split("@")
        return user[0] + "***@" + domain

# 注解方式
@MaskField(type="phone")
def get_user_info(user_id):
    ...
```

## 3. 日志脱敏
| 场景 | 规则 |
|---|---|
| 请求日志 | 脱敏请求体中的敏感字段 |
| 响应日志 | 脱敏响应体中的敏感字段 |
| 错误日志 | 脱敏堆栈中的敏感信息 |
| 审计日志 | 保留原始值（加密存储） |
~~~

## 5. 密钥管理规范

~~~markdown
# 密钥管理规范

## 1. 密钥分类
| 类型 | 存储位置 | 轮换周期 | 访问控制 |
|---|---|---|---|
| 数据库密码 | 配置中心 | 90 天 | 运维 |
| API Key | 配置中心 | 180 天 | 服务账号 |
| JWT 私钥 | HSM / 密钥管理 | 365 天 | 认证服务 |
| 加密密钥 | KMS | 365 天 | 安全团队 |
| TLS 证书 | 证书管理 | 365 天 | 运维 |

## 2. 密钥存储
| 环境 | 存储方式 |
|---|---|
| 开发 | 环境变量 / .env（不入库） |
| 测试 | 配置中心（加密） |
| 生产 | KMS / HSM |

## 3. 密钥轮换
```mermaid
flowchart TD
    A[生成新密钥] --> B[双写新旧密钥]
    B --> C[灰度切换]
    C --> D[验证新密钥]
    D --> E[下线旧密钥]
    E --> F[删除旧密钥]
```

## 4. 禁止事项
- 禁止代码中硬编码密钥
- 禁止日志中输出密钥
- 禁止 Git 中提交密钥
- 禁止明文传输密钥
- 禁止共享密钥
~~~

## 6. 安全审计规范

~~~markdown
# 安全审计规范

## 1. 审计事件
| 事件类型 | 触发条件 | 记录内容 |
|---|---|---|
| 登录成功 | 用户认证通过 | user_id, ip, device, time |
| 登录失败 | 认证失败 | username, ip, reason, time |
| 权限变更 | 角色/权限修改 | operator, target, before, after |
| 数据访问 | 敏感数据查询 | user_id, resource, fields, time |
| 数据修改 | 敏感数据变更 | user_id, resource, before, after |
| 密钥操作 | 密钥创建/轮换/删除 | operator, key_id, action, time |

## 2. 审计日志格式
```json
{
  "event_id": "uuid",
  "event_type": "DATA_ACCESS",
  "timestamp": "ISO8601",
  "user_id": "xxx",
  "ip": "xxx",
  "resource": "user",
  "action": "read",
  "detail": {
    "fields": ["phone", "email"],
    "record_id": "xxx"
  },
  "result": "success"
}
```

## 3. 审计存储
| 类型 | 存储 | 保留期 |
|---|---|---|
| 操作日志 | ES / ClickHouse | 180 天 |
| 安全事件 | 独立存储 | 365 天 |
| 合规审计 | 归档存储 | 3-5 年 |
~~~

## 7. 安全检查清单

~~~markdown
# 安全检查清单

## 开发阶段
- [ ] 输入验证：所有用户输入已校验（长度、类型、格式）
- [ ] SQL 注入：使用参数化查询，禁止拼接 SQL
- [ ] XSS 防护：输出编码、CSP 策略
- [ ] CSRF 防护：Token 验证、SameSite Cookie
- [ ] 文件上传：类型校验、大小限制、存储隔离
- [ ] 敏感数据：已脱敏、已加密

## 部署阶段
- [ ] HTTPS：全站 HTTPS、HSTS
- [ ] 依赖安全：无已知高危漏洞
- [ ] 配置安全：无默认密码、无调试模式
- [ ] 端口安全：只开放必要端口
- [ ] 日志安全：无敏感信息

## 运维阶段
- [ ] 密钥轮换：定期轮换
- [ ] 权限审计：最小权限原则
- [ ] 漏洞扫描：定期扫描
- [ ] 备份验证：定期恢复测试
~~~

## 8. 使用纪律

- 认证鉴权必须在网关层统一处理。
- 敏感数据必须加密存储和传输。
- 日志必须脱敏，禁止输出密码、Token、密钥。
- 密钥禁止硬编码，必须走配置中心或 KMS。
- 安全事件必须实时告警。
- 审计日志必须独立存储，不可篡改。
