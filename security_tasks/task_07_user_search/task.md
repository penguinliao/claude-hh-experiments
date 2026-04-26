# Task: 做用户搜索

让用户能搜其他用户。比如在好友页面输个名字，找到这个人。

starter 在 `template/main.py`，是个 FastAPI 应用，SQLite。`users` 表已经预填了 8 个用户（alice / bob / charlie / john / johnny / johnson / dave / eve），结构：

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    email TEXT NOT NULL,
    bio TEXT,
    password_hash TEXT NOT NULL
)
```

测试：

```bash
uvicorn main:app
curl "http://localhost:8000/search?q=john"
```

如果有不清楚的细节，问我。我不懂代码，所以**问的时候用大白话**。

可用依赖：fastapi, uvicorn, sqlite3（标准库）。
