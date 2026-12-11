"""Independent ML Module DA1: Iris Species Classifier (iris-fastapi-1-zxxi)."""

import os

from app.ml_modules.base import BaseMLModule


def _resolve_iris_url() -> str:
    raw = (os.getenv("APP_URL_IRIS") or "").strip().rstrip("/")
    if not raw or "iris-fastapi-qouo" in raw:
        return "https://iris-fastapi-1-zxxi.onrender.com"
    return raw


class IrisClassifierModule(BaseMLModule):
    module_id = "iris"
    project_code = "DA1"
    display_name = "Iris Classifier API"
    model_name = "Iris Scikit-Learn Classifier"
    model_version = "1.0.0"
    algorithm_summary = "Phân loại 3 loài hoa Iris (Setosa, Versicolor, Virginica) từ 4 đặc trưng hình thái cánh/đài hoa."
    training_pipeline = "Huấn luyện & đóng gói mô hình độc lập trong repo DA1 -> Deploy FastAPI microservice riêng trên Render."
    db_dependency = "CSDL riêng da1_iris (user_profiles & ml_records) + tùy chọn Audit sang telemetry_db"
    base_url = _resolve_iris_url()
    cache_ttl_seconds = 300

    def sample_presets(self) -> list[dict]:
        return [
            {
                "label": "Mẫu Iris Setosa (Cánh nhỏ)",
                "payload": {
                    "sepal_length": 5.1,
                    "sepal_width": 3.5,
                    "petal_length": 1.4,
                    "petal_width": 0.2,
                },
            },
            {
                "label": "Mẫu Iris Versicolor (Trung bình)",
                "payload": {
                    "sepal_length": 6.0,
                    "sepal_width": 2.8,
                    "petal_length": 4.5,
                    "petal_width": 1.5,
                },
            },
            {
                "label": "Mẫu Iris Virginica (Cánh lớn)",
                "payload": {
                    "sepal_length": 6.7,
                    "sepal_width": 3.1,
                    "petal_length": 5.6,
                    "petal_width": 2.4,
                },
            },
        ]

    def execute_upstream(self, payload: dict) -> tuple[int, dict]:
        # Support standard Iris FastAPI POST /predict (allow up to 45s for Render Free cold start)
        return self._http_json(f"{self.base_url}/predict", method="POST", body=payload, timeout=45.0)
