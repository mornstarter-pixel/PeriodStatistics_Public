# 经期管理平台（Web 桌面端）

首次部署请先看：`首次部署说明.md`

技术栈：
- 后端：FastAPI + SQLAlchemy 2.0 + Alembic + SQLite/Postgres + JWT
- 前端：React + Vite + TypeScript + Tailwind + Recharts + React Query

## 1. 项目结构

```text
.
├─ backend/
│  ├─ app/
│  │  ├─ api/
│  │  ├─ core/
│  │  ├─ db/
│  │  ├─ models/
│  │  ├─ schemas/
│  │  └─ services/
│  ├─ alembic/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ alembic.ini
├─ frontend/
│  ├─ src/
│  ├─ Dockerfile
│  ├─ nginx.conf
│  └─ package.json
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

## 2. 环境变量

复制示例：

```bash
cp .env.example .env
```

关键变量：
- `APP_BASE_PATH=/period-management`
- `API_V1_STR=/api/v1`
- `VITE_APP_BASE_PATH=/period-management`
- `VITE_API_BASE_URL=http://localhost:8000/period-management/api/v1`（本地）
- `ADMIN_FORCE_PASSWORD_SYNC=true`（推荐：每次启动自动同步管理员密码为 `.env` 中的 `ADMIN_PASSWORD`）

## 3. Docker 启动

```bash
docker compose up --build
```

启动后：
- 前端：`http://localhost:5173/period-management/`
- 后端文档：`http://localhost:8000/period-management/docs`
- 健康检查：`http://localhost:8000/period-management/health`

## 4. 本地开发

后端：

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

## 5. API 路径前缀（已重构）

所有 API Endpoint 统一在：

- `/period-management/api/v1/*`

例如：
- `POST /period-management/api/v1/auth/login`
- `GET /period-management/api/v1/me`
- `GET /period-management/api/v1/daily?from=...&to=...`

同时文档和健康检查也在前缀下：
- `GET /period-management/docs`
- `GET /period-management/openapi.json`
- `GET /period-management/health`

## 6. 服务器部署（Nginx 反向代理示例）

推荐同域名、按路径分流：

```nginx
location /period-management/api/v1/ {
  proxy_pass http://127.0.0.1:8000;
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  proxy_set_header X-Forwarded-Proto $scheme;
}

location /period-management/ {
  proxy_pass http://127.0.0.1:5173;
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  proxy_set_header X-Forwarded-Proto $scheme;
}
```

如果前后端同域名部署，生产环境建议：

- `VITE_API_BASE_URL=/period-management/api/v1`

## 7. Low-resource server profile (2G RAM / 30G disk)

To reduce OOM and disk IO risk on small cloud instances, this repo now applies:
- `backend` runs single worker and disables uvicorn access log in Docker Compose.
- Docker log rotation is enabled for all services (`max-size=10m`, `max-file=3`).
- Build context is reduced by `backend/.dockerignore` and `frontend/.dockerignore`.
- Frontend build limits Node memory via `NODE_OPTIONS=--max-old-space-size=512`.

Recommended runtime workflow:

```bash
# First deploy
docker compose up -d --build

# Later restarts (do not rebuild every time)
docker compose up -d
```

Daily maintenance:

```bash
docker stats --no-stream
df -h
docker system prune -f
```
