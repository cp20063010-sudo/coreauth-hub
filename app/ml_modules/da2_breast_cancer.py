"""Independent ML Module DA2: Breast Cancer SVM RBF Classifier (breast-cancer-svm-api-nsqn)."""

import os

from app.ml_modules.base import BaseMLModule

BENIGN_SAMPLE = {
    "mean radius": 11.42, "mean texture": 20.38, "mean perimeter": 77.58, "mean area": 386.1,
    "mean smoothness": 0.1425, "mean compactness": 0.2839, "mean concavity": 0.2414,
    "mean concave points": 0.1052, "mean symmetry": 0.2597, "mean fractal dimension": 0.09744,
    "radius error": 0.4956, "texture error": 1.156, "perimeter error": 3.445, "area error": 27.23,
    "smoothness error": 0.00911, "compactness error": 0.07458, "concavity error": 0.05661,
    "concave points error": 0.01867, "symmetry error": 0.05963, "fractal dimension error": 0.009208,
    "worst radius": 14.91, "worst texture": 26.5, "worst perimeter": 98.87, "worst area": 567.7,
    "worst smoothness": 0.2098, "worst compactness": 0.8663, "worst concavity": 0.6869,
    "worst concave points": 0.2575, "worst symmetry": 0.6638, "worst fractal dimension": 0.173,
}

CLEAR_BENIGN_SAMPLE = {
    "mean radius": 12.18, "mean texture": 17.84, "mean perimeter": 77.79, "mean area": 451.1,
    "mean smoothness": 0.1045, "mean compactness": 0.07057, "mean concavity": 0.0249,
    "mean concave points": 0.02941, "mean symmetry": 0.19, "mean fractal dimension": 0.06635,
    "radius error": 0.3661, "texture error": 1.511, "perimeter error": 2.41, "area error": 24.44,
    "smoothness error": 0.005433, "compactness error": 0.01179, "concavity error": 0.01131,
    "concave points error": 0.01519, "symmetry error": 0.0222, "fractal dimension error": 0.003408,
    "worst radius": 12.83, "worst texture": 20.92, "worst perimeter": 82.14, "worst area": 495.2,
    "worst smoothness": 0.114, "worst compactness": 0.09358, "worst concavity": 0.0498,
    "worst concave points": 0.05882, "worst symmetry": 0.2227, "worst fractal dimension": 0.07376,
}

MALIGNANT_SAMPLE = {
    "mean radius": 17.99, "mean texture": 10.38, "mean perimeter": 122.8, "mean area": 1001.0,
    "mean smoothness": 0.1184, "mean compactness": 0.2776, "mean concavity": 0.3001,
    "mean concave points": 0.1471, "mean symmetry": 0.2419, "mean fractal dimension": 0.07871,
    "radius error": 1.095, "texture error": 0.9053, "perimeter error": 8.589, "area error": 153.4,
    "smoothness error": 0.006399, "compactness error": 0.04904, "concavity error": 0.05373,
    "concave points error": 0.01587, "symmetry error": 0.03003, "fractal dimension error": 0.006193,
    "worst radius": 25.38, "worst texture": 17.33, "worst perimeter": 184.6, "worst area": 2019.0,
    "worst smoothness": 0.1622, "worst compactness": 0.6656, "worst concavity": 0.7119,
    "worst concave points": 0.2654, "worst symmetry": 0.4601, "worst fractal dimension": 0.1189,
}


class BreastCancerSvmModule(BaseMLModule):
    module_id = "breast-cancer"
    project_code = "DA2"
    display_name = "Breast Cancer SVM API"
    model_name = "breast-cancer-svm-rbf"
    model_version = "1.0.0"
    algorithm_summary = "Phân loại khối u lành tính / ác tính từ 30 đặc trưng tế bào (Wisconsin Diagnostic) bằng SVM nhân RBF."
    training_pipeline = "Pipeline chuẩn hóa StandardScaler + SVM RBF huấn luyện độc lập trong DA2 -> xuất artifact & API /predict."
    db_dependency = "Độc lập (Auth cục bộ cũ -> sẵn sàng kết nối CoreAuth SSO + telemetry_db)"
    base_url = os.getenv("APP_URL_CANCER", "https://breast-cancer-svm-api-nsqn.onrender.com").rstrip("/")
    cache_ttl_seconds = 300

    def sample_presets(self) -> list[dict]:
        return [
            {
                "label": "Mẫu tế bào lành tính (Benign · 30 đặc trưng)",
                "payload": {"mode": "predict", "features": CLEAR_BENIGN_SAMPLE},
            },
            {
                "label": "Mẫu tế bào nguy cơ cao (Malignant · 30 đặc trưng)",
                "payload": {"mode": "predict", "features": MALIGNANT_SAMPLE},
            },
            {
                "label": "Xem Metadata mô hình (GET /metadata)",
                "payload": {"mode": "metadata"},
            },
        ]

    def execute_upstream(self, payload: dict) -> tuple[int, dict]:
        mode = str(payload.get("mode") or "predict")
        if mode == "metadata":
            return self._http_json(f"{self.base_url}/metadata", method="GET", timeout=18.0)
        features = payload.get("features") or CLEAR_BENIGN_SAMPLE
        return self._http_json(
            f"{self.base_url}/predict",
            method="POST",
            body={"features": features},
            timeout=20.0,
        )
