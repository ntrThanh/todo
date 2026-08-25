# Personal Daily Todo Web App

[![CI Pipeline](https://github.com/ntrThanh/todo/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/ntrThanh/todo/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111.0-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Docker-GHCR-2496ED.svg?logo=docker)](https://github.com/features/packages)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

Một ứng dụng web quản lý công việc hàng ngày cá nhân (Personal Daily Todo) tinh gọn, tốc độ cao, được xây dựng với kiến trúc **Server-Side Rendering (SSR)** hiện đại kết hợp **HTMX** & **Alpine.js**, không cần Node.js runtime cho backend.

---

## 🛠 Tech Stack

### Backend
- **Python 3.12+**
- **FastAPI**: Web framework hiệu năng cao, hỗ trợ async và typing chặt chẽ.
- **SQLAlchemy 2.0**: ORM quản lý database.
- **SQLite**: Cơ sở dữ liệu file cục bộ, nhẹ, phù hợp cho personal use.
- **Jinja2**: Template engine cho Server-Side Rendering.
- **Uvicorn**: ASGI Server.

### Frontend
- **Jinja2 Templates**: Render giao diện từ server.
- **HTMX**: Xử lý dynamic interaction, AJAX request, DOM swapping mà không cần viết boilerplate JS.
- **Alpine.js**: Quản lý UI state, toggles, micro-animations cục bộ ở client.
- **Tailwind CSS**: Utility-first CSS framework (load qua Play CDN).
- **Lucide Icons**: Bộ icon hiện đại, tối giản.

---

## 📁 Cấu trúc Thư mục

```text
todo-app/
│
├── .github/                     # Cấu hình GitHub Actions & Dependabot
│   ├── dependabot.yml           # Tự động cập nhật dependencies hàng tuần
│   └── workflows/
│       ├── ci.yml               # CI: Linting (Ruff), Tests (Pytest), Security (pip-audit), Docker Smoke Test
│       └── cd.yml               # CD: Build & Push GHCR, Tự động Deploy Server
│
├── app/
│   ├── main.py                  # Entrypoint khởi tạo FastAPI app, mount static & templates, root endpoints
│   │
│   ├── core/                    # Cấu hình & bảo mật dùng chung cho toàn bộ app
│   │   ├── config.py            # Quản lý settings & đọc biến môi trường (.env) bằng Pydantic Settings
│   │   └── security.py          # Placeholder cho hashing mật khẩu, tokens, auth utilities
│   │
│   ├── database/                # Thiết lập kết nối và session cơ sở dữ liệu
│   │   ├── base.py              # Base class (DeclarativeBase) cho SQLAlchemy ORM models
│   │   └── session.py           # Khởi tạo engine SQLite, sessionmaker và get_db dependency
│   │
│   ├── models/                  # Định nghĩa các SQLAlchemy ORM models (Database tables)
│   │   └── __init__.py
│   │
│   ├── schemas/                 # Định nghĩa các Pydantic schemas (Request/Response validation)
│   │   └── __init__.py
│   │
│   ├── services/                # Chứa business logic (TodoService, CategoryService, TaskEngine, etc.)
│   │   └── __init__.py
│   │
│   ├── routers/                 # Chứa các API routers & page controllers chia theo chức năng
│   │   └── __init__.py
│   │
│   ├── templates/               # Jinja2 HTML templates
│   │   ├── base.html            # Layout chung (Header, Tailwind, HTMX, Alpine, Lucide)
│   │   └── dashboard.html       # Giao diện trang chủ Dashboard
│   │
│   └── static/                  # Static assets (CSS, JS, images, icons)
│       ├── css/
│       │   └── style.css        # CSS tùy biến bổ sung cho transitions và animations
│       └── js/
│           └── main.js          # JS scripts (khởi tạo và re-render Lucide icons sau HTMX swaps)
│
├── tests/                       # Unit tests & Integration tests (51+ tests)
├── docker/                      # Cấu hình containerization
│   ├── Dockerfile               # Build image Python 3.12-slim
│   └── docker-compose.yml       # Chạy ứng dụng qua Docker Compose
│
├── scripts/                     # Scripts hỗ trợ & kiểm thử cục bộ
│   ├── seed_data.py             # Nạp dữ liệu mẫu
│   ├── run_ci_local.bat         # Chạy CI cục bộ trên Windows
│   └── run_ci_local.sh          # Chạy CI cục bộ trên Linux/macOS
│
├── pyproject.toml               # Cấu hình chuẩn cho Pytest, Ruff, Coverage
├── .env.example                 # File mẫu khai báo các biến môi trường
├── .gitignore                   # Danh sách file/folder bỏ qua khi commit Git
├── requirements.txt             # Danh sách dependencies của dự án
└── README.md                    # Tài liệu hướng dẫn sử dụng dự án
```

---

## 🚀 Hướng dẫn Cài đặt & Chạy Local

### 1. Yêu cầu Tiên quyết
- **Python 3.12+** đã được cài đặt trên máy.
- `pip` và `venv` có sẵn.

### 2. Tạo Môi trường ảo (Virtual Environment)
Mở terminal tại thư mục `todo-app`:

```bash
# Tạo virtual environment (.venv)
python -m venv .venv

# Kích hoạt virtual environment:
# Trên Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Hoặc Windows (CMD):
.venv\Scripts\activate.bat
# Trên Linux/macOS:
source .venv/bin/activate
```

### 3. Cài đặt Dependencies
```bash
pip install -r requirements.txt
```

### 4. Cấu hình Biến môi trường
Tạo file `.env` từ file `.env.example`:
```bash
# Trên Windows (PowerShell):
Copy-Item .env.example .env

# Trên Linux/macOS:
cp .env.example .env
```

### 5. Khởi chạy Ứng dụng
Khởi động development server với tính năng auto-reload:

```bash
uvicorn app.main:app --reload --port 8000
```

Truy cập trên trình duyệt:
- **Web App Dashboard:** [http://localhost:8000](http://localhost:8000)
- **Health Check Endpoint:** [http://localhost:8000/health](http://localhost:8000/health)
- **API Documentation (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🧪 Chạy Kiểm thử (Tests)

Để chạy bộ kiểm thử tự động bằng `pytest`:

```bash
pytest
```

---

## 🐳 Chạy bằng Docker (Tùy chọn)

Nếu bạn muốn chạy ứng dụng thông qua Docker Compose:

```bash
# Chạy container
docker compose -f docker/docker-compose.yml up --build

# Dừng container
docker compose -f docker/docker-compose.yml down
```
Ứng dụng sẽ khả dụng tại [http://localhost:8000](http://localhost:8000).

---

## 🔄 CI/CD Pipeline (GitHub Actions)

Dự án được tích hợp sẵn hệ thống CI/CD chuyên nghiệp với **GitHub Actions**:

### 1. Continuous Integration (CI) - `.github/workflows/ci.yml`
Tự động kích hoạt khi có `push` hoặc `pull_request` vào nhánh `master`/`main`:
- **Lint & Code Style**: Kiểm tra định dạng và chuẩn code với `ruff check` và `ruff format --check`.
- **Automated Testing & Coverage**: Chạy toàn bộ 51+ Unit & Integration tests với `pytest` và xuất báo cáo độ phủ mã nguồn (Coverage Report).
- **Security Vulnerability Scan**: Quét lỗ hổng bảo mật của dependencies với `pip-audit`.
- **Docker Smoke Test**: Tự động build Docker Image từ `docker/Dockerfile`, khởi chạy container và kiểm tra endpoint `/health`.

### 2. Continuous Delivery & Deployment (CD) - `.github/workflows/cd.yml`
Tự động kích hoạt khi merge vào `master`/`main` hoặc khi tạo Git Tag phiên bản (`v*.*.*`):
- **Build & Push Docker Image**: Đóng gói và đẩy Docker image lên **GitHub Container Registry (`ghcr.io`)** với các tag `latest`, short SHA, và semantic version.
- **Deploy Server (Tùy chọn)**: Tự động pull image mới và cập nhật dịch vụ qua SSH hoặc Webhook (Render/Railway/Fly.io/VPS).

#### Cấu hình GitHub Secrets để kích hoạt Deploy tự động (Tùy chọn):
| Secret Name | Mô tả |
| :--- | :--- |
| `SSH_HOST` | Địa chỉ IP hoặc hostname của VPS/Server |
| `SSH_USERNAME` | Tên người dùng SSH (mặc định: `root`) |
| `SSH_KEY` | Khóa bảo mật SSH Private Key |
| `SSH_PORT` | Cổng SSH (mặc định: `22`) |
| `DEPLOY_WEBHOOK_URL` | Webhook URL để trigger deploy trên PaaS (Render, Railway, Fly.io,...) |
| `APP_SECRET_KEY` | Secret Key cho ứng dụng trong môi trường Production |

### 3. Chạy kiểm tra CI cục bộ (Local CI Check)
Trước khi tạo commit hoặc mở Pull Request, bạn có thể chạy toàn bộ chuỗi kiểm tra trên máy:

```bash
# Trên Windows:
.\scripts\run_ci_local.bat

# Trên Linux / macOS:
chmod +x ./scripts/run_ci_local.sh
./scripts/run_ci_local.sh
```

### 4. Dependabot (`.github/dependabot.yml`)
Tự động quét và tạo Pull Request nâng cấp dependencies hàng tuần cho cả Python Packages và GitHub Actions Workflows.

