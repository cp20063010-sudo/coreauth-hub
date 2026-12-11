"""Independent ML Module DA3: Air Quality PM2.5 Forecast Platform (air-quality-forecast-platform-di2t)."""

import os

from app.ml_modules.base import BaseMLModule


class AirQualityForecastModule(BaseMLModule):
    module_id = "air-quality"
    project_code = "DA3"
    display_name = "Air Quality Forecast Platform"
    model_name = "rf-ensemble-v1"
    model_version = "1.0.0 (R2=0.9491)"
    algorithm_summary = "Dự báo PM2.5 / AQI đa trạm theo chuỗi thời gian (12 trạm quan trắc, RandomForest Ensemble R2=0.9491, MAE=11.21)."
    training_pipeline = "Huấn luyện mô hình hồi quy chuỗi thời gian & lưu artifact độc lập trong DA3 -> phục vụ qua /api/v1/forecasts/latest."
    db_dependency = "DB chuỗi thời gian nội bộ DA3 + đồng bộ trạm yêu thích qua telemetry_db"
    base_url = os.getenv("APP_URL_AQI", "https://air-quality-forecast-platform-di2t.onrender.com").rstrip("/")
    cache_ttl_seconds = 120

    def sample_presets(self) -> list[dict]:
        return [
            {
                "label": "Dự báo PM2.5 mới nhất (12 trạm)",
                "payload": {"mode": "latest", "station": "all"},
            },
            {
                "label": "Lọc riêng trạm Aotizhongxin",
                "payload": {"mode": "latest", "station": "aotizhongxin"},
            },
            {
                "label": "Xem thông số hiệu năng Model (MAE/RMSE/R2)",
                "payload": {"mode": "model"},
            },
        ]

    def execute_upstream(self, payload: dict) -> tuple[int, dict]:
        mode = str(payload.get("mode") or "latest")
        if mode == "model":
            return self._http_json(f"{self.base_url}/api/v1/model", method="GET", timeout=18.0)

        code, data = self._http_json(f"{self.base_url}/api/v1/forecasts/latest", method="GET", timeout=20.0)
        if code == 200 and isinstance(data, dict):
            station = str(payload.get("station") or "all").strip().lower()
            forecasts = data.get("forecasts") or []
            if station and station != "all":
                filtered = [f for f in forecasts if str(f.get("station", "")).lower() == station]
                data = {
                    "generated_at": data.get("generated_at"),
                    "station_filter": station,
                    "count": len(filtered),
                    "forecasts": filtered,
                }
            else:
                data = {
                    "generated_at": data.get("generated_at"),
                    "count": data.get("count", len(forecasts)),
                    "forecasts": forecasts[:6],
                    "note": f"Hiển thị 6 / {len(forecasts)} trạm mới nhất (bấm Mở ứng dụng để xem dashboard đầy đủ).",
                }
        return code, data
