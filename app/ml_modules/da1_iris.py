"""Independent ML Module DA1: Iris Species Classifier (iris-fastapi-qouo)."""

import os

from app.ml_modules.base import BaseMLModule


class IrisClassifierModule(BaseMLModule):
    module_id = "iris"
    project_code = "DA1"
    display_name = "Iris Classifier API"
    model_name = "Iris Scikit-Learn Classifier"
    model_version = "1.0.0"
    algorithm_summary = "Phân loại 3 loài hoa Iris (Setosa, Versicolor, Virginica) từ 4 đặc trưng hình thái cánh/đài hoa."
    training_pipeline = "Huấn luyện & đóng gói mô hình độc lập trong repo DA1 -> Deploy FastAPI microservice riêng trên Render."
    db_dependency = "Stateless (Không cần DB riêng; tùy chọn ghi Audit sang telemetry_db)"
    base_url = os.getenv("APP_URL_IRIS", "https://iris-fastapi-1-zxxi.onrender.com").rstrip("/")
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
        # Support standard Iris FastAPI POST /predict
        return self._http_json(f"{self.base_url}/predict", method="POST", body=payload, timeout=22.0)
