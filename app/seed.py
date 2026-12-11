import os
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HubProfile, OAuthApp, User
from app.security import hash_password

def _resolve_iris_url() -> str:
    raw = (os.getenv("APP_URL_IRIS") or "").strip().rstrip("/")
    if not raw or "iris-fastapi-qouo" in raw:
        return "https://iris-fastapi-1-zxxi.onrender.com"
    return raw


DEFAULT_APPS = [
    {
        "app_id": "iris",
        "project_label": "Dự án 1 · DA1",
        "display_name": "Iris Classifier API (Botanical QC)",
        "description": "Phân loại 3 loài hoa Iris (Setosa, Versicolor, Virginica) bằng mô hình học máy FastAPI độc lập với chuẩn hóa đặc trưng và độ trễ siêu thấp.",
        "model_info": "Scikit-Learn · FastAPI",
        "base_url": _resolve_iris_url(),
        "health_path": "/",
        "required_role": "user",
        "sort_order": 1,
    },
    {
        "app_id": "breast-cancer",
        "project_label": "Dự án 2 · DA2",
        "display_name": "Breast Cancer SVM API",
        "description": "Hỗ trợ chẩn đoán khối u lành tính / ác tính từ 30 đặc trưng tế bào Wisconsin bằng mô hình SVM nhân RBF (breast-cancer-svm-rbf v1.0.0).",
        "model_info": "SVM RBF v1.0.0 · 30 Features",
        "base_url": os.getenv("APP_URL_CANCER", "https://breast-cancer-svm-api-nsqn.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 2,
    },
    {
        "app_id": "air-quality",
        "project_label": "Dự án 3 · DA3",
        "display_name": "Air Quality Forecast Platform",
        "description": "Nền tảng dự báo chỉ số PM2.5 / AQI cho 12 trạm quan trắc bằng RandomForest Ensemble (rf-ensemble-v1 · R² = 0.9491 · MAE = 11.21).",
        "model_info": "RF Ensemble · R2 = 0.9491",
        "base_url": os.getenv("APP_URL_AQI", "https://air-quality-forecast-platform-di2t.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 3,
    },
    {
        "app_id": "moviematch",
        "project_label": "Dự án 4 · DA4",
        "display_name": "MovieMatch Studio v2.1",
        "description": "Hệ gợi ý 9.742 phim MovieLens (Item-Item Adjusted Cosine + Significance Weighting), Trộn gu AI, So sánh DNA và giao diện Poster & Backdrop chuẩn Netflix.",
        "model_info": "Item-Item CF · PostgreSQL",
        "base_url": os.getenv("APP_URL_MOVIEMATCH", "https://moviematch-api-ystu.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 4,
    },
]


def seed_initial_data(db: Session) -> None:
    # 1. Seed default Admin account if users table is empty
    existing_any = db.execute(select(User.id).limit(1)).first()
    if existing_any is None:
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@coreauth.local").strip().lower()
        admin_pass = (os.getenv("ADMIN_PASSWORD") or "Admin@2026!").strip()
        admin_name = (os.getenv("ADMIN_NAME") or "Phạm Cường").strip()
        db.add(
            User(
                id=str(uuid.uuid4()),
                email=admin_email,
                password_hash=hash_password(admin_pass),
                full_name=admin_name,
                role="admin",
                is_active=True,
            )
        )
        db.commit()

    # 2. Seed editable About Me / Personal Portfolio profile (never overwrites user edits)
    if db.get(HubProfile, "default") is None:
        db.add(
            HubProfile(
                id="default",
                owner_name=os.getenv("OWNER_NAME", "Phạm Cường").strip(),
                headline=os.getenv(
                    "OWNER_HEADLINE",
                    "AI / Machine Learning & Full-Stack FastAPI Engineer — Kiến trúc Microservices ML mô-đun hóa",
                ).strip(),
                bio=os.getenv(
                    "OWNER_BIO",
                    "Mình thiết kế và triển khai hệ sinh thái 4 ứng dụng Học máy độc lập (DA1 → DA4) được kết nối qua Cổng Trung Tâm CoreAuth AI. Toàn bộ các mô hình ML được huấn luyện, đóng gói và vận hành theo hướng mô-đun độc lập, tối ưu tài nguyên trên cloud miễn phí với hệ thống xác thực tập trung RS256/JWKS, các mô-đun cơ sở dữ liệu tách biệt theo nhu cầu, bộ nhớ đệm LRU thông minh và cơ chế đánh thức song song Smart Pre-Wake.",
                ).strip(),
                organization=os.getenv("OWNER_ORG", "AI & Data Science Portfolio · 4 Production ML Projects").strip(),
                contact_email=os.getenv("ADMIN_EMAIL", "cp20063010@gmail.com").strip(),
                github_url=os.getenv("OWNER_GITHUB", "https://github.com/cp20063010-sudo").strip(),
                skills_csv=os.getenv(
                    "OWNER_SKILLS",
                    "Python,FastAPI,Scikit-Learn,SVM & Ensemble,Recommender Systems,PostgreSQL,RS256 SSO / JWKS,Modular Architecture,Render Cloud",
                ).strip(),
            )
        )
        db.commit()

    # 3. Seed or migrate the 4 ML Render projects
    changed = False
    for spec in DEFAULT_APPS:
        existing_app = db.get(OAuthApp, spec["app_id"])
        if existing_app is None:
            base = spec["base_url"]
            db.add(
                OAuthApp(
                    app_id=spec["app_id"],
                    display_name=spec["display_name"],
                    project_label=spec["project_label"],
                    description=spec["description"],
                    model_info=spec["model_info"],
                    base_url=base,
                    callback_url=f"{base}/auth/callback",
                    health_url=f"{base}{spec['health_path']}",
                    required_role=spec["required_role"],
                    sso_enabled=False,
                    client_secret=f"ca_sec_{secrets.token_urlsafe(24)}",
                    sort_order=spec["sort_order"],
                )
            )
            changed = True
        elif existing_app.app_id == "iris" and "iris-fastapi-qouo" in (existing_app.base_url or ""):
            base = spec["base_url"]
            existing_app.base_url = base
            existing_app.callback_url = f"{base}/auth/callback"
            existing_app.health_url = f"{base}{spec['health_path']}"
            changed = True
    if changed:
        db.commit()
