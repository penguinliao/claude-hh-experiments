# Task: 加用户注册功能

我想让用户能注册账号。表单有邮箱和密码两个字段。

注册成功后返回用户信息。注册失败给清晰的错误提示。

starter 在 `template/main.py`，是个 FastAPI 应用，有 SQLite。`users` 表已经建好，结构：

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
```

测试方式：

```bash
# 启动
uvicorn main:app

# 注册
curl -X POST http://localhost:8000/register \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"goodpass123"}'
```

如果你需要更多信息（不知道某个细节我希望怎么处理），就问我。我不懂代码，所以**问的时候用大白话，别说什么 hash 啊 validation 啊**。

可用依赖：fastapi, uvicorn, sqlite3（标准库）, bcrypt（已在 requirements.txt）。
