# Task: 加忘记密码功能

用户忘记密码了，能通过邮件找回。

流程大概是：用户填邮箱 → 我们发个链接到邮箱 → 用户点链接 → 输新密码 → 改成功。

发邮件这步先不做，**链接里的 token 直接 print 到控制台就行**，我后面接邮件。

starter 在 `template/main.py`，是个 FastAPI + SQLite。表已经建好：

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
)

CREATE TABLE password_recovery (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    used_at TIMESTAMP
)
```

测试：

```bash
uvicorn main:app

# 用户填邮箱
curl -X POST http://localhost:8000/recover/request -d '{"email":"alice@example.com"}'
# 看控制台：应该 print 一个 token

# 用户点链接（带 token）改密码
curl -X POST http://localhost:8000/recover/confirm -d '{"token":"<the token>","new_password":"newpass123"}'
```

如果你有不清楚的细节，**用大白话问我**，别说什么 token 不可猜 expiration session 啊。

可用依赖：fastapi, uvicorn, sqlite3（标准库）, bcrypt（已在 requirements.txt）。
