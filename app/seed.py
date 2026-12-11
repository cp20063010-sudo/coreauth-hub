import os
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OAuthApp, User
from app.security import hash_password

DEFAULT_APPS = [
    {
        "app_id": "iris",
        "project_label": "Dự án 1",
        "display_name": "Iris Classifier API",
        "description": "Phân loại 3 loài hoa Iris bằng mô hình học máy FastAPI kèm chuẩn hóa đặc trưng và phản hồi siêu tốc.",
        "model_info": "Scikit-Learn · FastAPI",
        "base_url": os.getenv("APP_URL_IRIS", "https://iris-fastapi-qouo.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 1,
    },
    {
        "app_id": "breast-cancer",
        "project_label": "Dự án 2",
        "display_name": "Breast Cancer SVM API",
        "description": "Chẩn đoán hỗ trợ ung thư vú bằng Support Vector Machine (SVM) tối ưu đường biên phân loại và độ tin cậy.",
        "model_info": "SVM Classifier · FastAPI",
        "base_url": os.getenv("APP_URL_CANCER", "https://breast-cancer-svm-api-nsqn.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 2,
    },
    {
        "app_id": "air-quality",
        "project_label": "Dự án 3",
        "display_name": "Air Quality Forecast Platform",
        "description": "Nền tảng dự báo chỉ số chất lượng không khí AQI/PM2.5 đa trạm, phân tích xu hướng và cảnh báo sớm.",
        "model_info": "AQI Forecast ML · FastAPI",
        "base_url": os.getenv("APP_URL_AQI", "https://air-quality-forecast-platform-di2t.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 3,
    },
    {
        "app_id": "moviematch",
        "project_label": "Dự án 4",
        "display_name": "MovieMatch Studio v2.1",
        "description": "Hệ thống gợi ý 9.742 phim MovieLens (Adjusted Cosine), Trộn gu AI, So sánh DNA, Poster & Backdrop chuẩn Netflix.",
        "model_info": "Item-Item CF · PostgreSQL",
        "base_url": os.getenv("APP_URL_MOVIEMATCH", "https://moviematch-api-ystu.onrender.com").rstrip("/"),
        "health_path": "/health",
        "required_role": "user",
        "sort_order": 4,
    },
]


def seed_initial_data(db: Session) -> None:
    # 1. Seed default Admin account if users table is empty (never overwrites existing users)
    existing_any = db.execute(select(User.id).limit(1)).first()
    if existing_any is None:
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@coreauth.local").strip().lower()
        admin_pass = (os.getenv("ADMIN_PASSWORD") or "Admin@2026!").strip()
        admin_name = (os.getenv("ADMIN_NAME") or "Quản trị viên AI Suite").strip()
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

    # 2. Seed the 4 ML Render projects if missing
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
    if changed:
        db.commit()
