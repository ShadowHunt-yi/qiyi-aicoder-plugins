# API 设计规范（api-design · 内置正本）

> 本文件内置 API 设计规范与模板。用于定义 RESTful、GraphQL、gRPC 接口的设计标准。
> 占位符必须替换为实际信息；不确定处写「待确认：...」，不要留空泛描述。

## 1. 设计原则

| 原则 | 说明 |
|---|---|
| 资源导向 | URL 表示资源，HTTP 方法表示操作 |
| 无状态 | 每次请求携带完整认证信息 |
| 版本管理 | URL 或 Header 显式版本 |
| 一致性 | 错误码、分页、字段命名全局统一 |
| 最小暴露 | 只返回必要字段，敏感字段脱敏 |

## 2. RESTful 设计模板

~~~markdown
# API 设计 — <模块名称>

## 1. 资源定义
| 资源 | 说明 | 核心字段 |
|---|---|---|
| <Resource> | <说明> | <id, name, status, ...> |

## 2. 接口清单
| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | /api/v1/<resources> | 列表查询 | 登录 |
| GET | /api/v1/<resources>/{id} | 详情查询 | 登录 |
| POST | /api/v1/<resources> | 创建 | 登录 |
| PUT | /api/v1/<resources>/{id} | 全量更新 | 登录 |
| PATCH | /api/v1/<resources>/{id} | 部分更新 | 登录 |
| DELETE | /api/v1/<resources>/{id} | 删除 | 管理员 |

## 3. 请求/响应示例
### GET /api/v1/<resources>
**Query 参数**
| 参数 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|
| page | int | 否 | 页码，默认 1 | 1 |
| page_size | int | 否 | 每页条数，默认 20 | 20 |
| sort | string | 否 | 排序字段 | created_at |
| order | string | 否 | 排序方向 | desc |
| keyword | string | 否 | 搜索关键词 | <示例> |

**响应 200**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [],
    "total": 0,
    "page": 1,
    "page_size": 20
  }
}
```

### POST /api/v1/<resources>
**请求体**
```json
{
  "name": "<名称>",
  "status": "active"
}
```

**响应 201**
```json
{
  "code": 0,
  "message": "created",
  "data": {
    "id": "xxx",
    "name": "<名称>",
    "status": "active",
    "created_at": "ISO8601"
  }
}
```

## 4. 错误码定义
| 错误码 | HTTP 状态 | 说明 | 处理建议 |
|---|---|---|---|
| 0 | 200 | 成功 | - |
| 1001 | 400 | 参数错误 | 检查请求参数 |
| 1002 | 401 | 未登录 | 重新登录 |
| 1003 | 403 | 无权限 | 申请权限 |
| 1004 | 404 | 资源不存在 | 检查 ID |
| 1005 | 409 | 资源冲突 | 刷新重试 |
| 1006 | 429 | 请求过限 | 稍后重试 |
| 5000 | 500 | 服务器错误 | 联系管理员 |

## 5. 字段命名规范
| 类型 | 规范 | 示例 |
|---|---|---|
| 字段名 | snake_case | user_name, created_at |
| 枚举值 | snake_case | active, deleted, pending |
| 时间格式 | ISO8601 | 2024-01-01T00:00:00Z |
| 金额 | 分为单位 (int) | 1000 = 10.00 元 |
| ID | string (UUID/雪花) | "550e8400-e29b-41d4-a716-446655440000" |
~~~

## 3. GraphQL 设计模板

~~~markdown
# API 设计 — <模块名称>（GraphQL）

## 1. Schema 定义
```graphql
type <Resource> {
  id: ID!
  name: String!
  status: <Resource>Status!
  createdAt: DateTime!
  updatedAt: DateTime!
}

enum <Resource>Status {
  ACTIVE
  INACTIVE
  DELETED
}

type Query {
  <resource>(id: ID!): <Resource>
  <resources>(filter: <Resource>Filter, page: Int, pageSize: Int): <Resource>Connection!
}

type Mutation {
  create<Resource>(input: Create<Resource>Input!): <Resource>!
  update<Resource>(id: ID!, input: Update<Resource>Input!): <Resource>!
  delete<Resource>(id: ID!): Boolean!
}

input <Resource>Filter {
  status: <Resource>Status
  keyword: String
  createdAtRange: DateRange
}

type <Resource>Connection {
  nodes: [<Resource>!]!
  totalCount: Int!
  pageInfo: PageInfo!
}
```

## 2. 查询示例
```graphql
query Get<Resource>s($filter: <Resource>Filter, $page: Int) {
  <resources>(filter: $filter, page: $page, pageSize: 20) {
    nodes {
      id
      name
      status
    }
    totalCount
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
```

## 3. 错误处理
```json
{
  "errors": [
    {
      "message": "Resource not found",
      "extensions": {
        "code": "NOT_FOUND",
        "resourceId": "xxx"
      }
    }
  ],
  "data": null
}
```
~~~

## 4. gRPC 设计模板

~~~markdown
# API 设计 — <模块名称>（gRPC）

## 1. Proto 定义
```protobuf
syntax = "proto3";
package <package>.v1;

service <Service>Service {
  rpc Get<Resource>(Get<Resource>Request) returns (<Resource>);
  rpc List<Resource>s(List<Resource>sRequest) returns (List<Resource>sResponse);
  rpc Create<Resource>(Create<Resource>Request) returns (<Resource>);
  rpc Update<Resource>(Update<Resource>Request) returns (<Resource>);
  rpc Delete<Resource>(Delete<Resource>Request) returns (google.protobuf.Empty);
}

message <Resource> {
  string id = 1;
  string name = 2;
  <Resource>Status status = 3;
  google.protobuf.Timestamp created_at = 4;
  google.protobuf.Timestamp updated_at = 5;
}

enum <Resource>Status {
  <RESOURCE>_STATUS_UNSPECIFIED = 0;
  <RESOURCE>_STATUS_ACTIVE = 1;
  <RESOURCE>_STATUS_INACTIVE = 2;
}

message Get<Resource>Request {
  string id = 1;
}

message List<Resource>sRequest {
  int32 page = 1;
  int32 page_size = 2;
  string keyword = 3;
}

message List<Resource>sResponse {
  repeated <Resource> items = 1;
  int32 total = 2;
}
```

## 2. 错误码
| gRPC 状态码 | 说明 | 业务映射 |
|---|---|---|
| OK | 成功 | code=0 |
| INVALID_ARGUMENT | 参数错误 | code=1001 |
| UNAUTHENTICATED | 未认证 | code=1002 |
| PERMISSION_DENIED | 无权限 | code=1003 |
| NOT_FOUND | 不存在 | code=1004 |
| ALREADY_EXISTS | 已存在 | code=1005 |
| RESOURCE_EXHAUSTED | 限流 | code=1006 |
| INTERNAL | 服务器错误 | code=5000 |
~~~

## 5. 版本管理策略

| 策略 | 实现方式 | 适用场景 |
|---|---|---|
| URL 版本 | `/api/v1/`, `/api/v2/` | REST（推荐） |
| Header 版本 | `Accept: application/vnd.api.v1+json` | REST |
| Proto 包版本 | `package myapp.v1;` | gRPC |
| Schema 版本 | `@deprecated` 指令 | GraphQL |

## 6. 认证与鉴权

| 方式 | 实现 | 适用场景 |
|---|---|---|
| JWT | `Authorization: Bearer <token>` | 前后端分离 |
| API Key | `X-API-Key: <key>` | 服务间调用 |
| OAuth2 | 授权码 / 客户端凭证 | 第三方接入 |
| mTLS | 双向证书 | 服务网格 |

## 7. 限流策略

| 维度 | 策略 | 实现 |
|---|---|---|
| 全局 | 令牌桶 | Nginx / Gateway |
| 用户 | 滑动窗口 | Redis |
| 接口 | 固定窗口 | 注解 + AOP |

## 8. 使用纪律

- 接口必须有版本，不兼容变更必须升版。
- 响应必须统一格式（code/message/data）。
- 错误码必须全局统一，有文档。
- 敏感字段必须脱敏（手机号、身份证、银行卡）。
- 列表接口必须分页，默认 page_size ≤ 20。
- 所有接口必须有超时和重试策略。
