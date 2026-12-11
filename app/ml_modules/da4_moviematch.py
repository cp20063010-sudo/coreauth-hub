"""Independent ML Module DA4: MovieMatch Studio Recommender (moviematch-api-ystu)."""

import os

from app.db_modules.moviematch_db import query_top_movies_direct
from app.ml_modules.base import BaseMLModule


class MovieMatchRecommenderModule(BaseMLModule):
    module_id = "moviematch"
    project_code = "DA4"
    display_name = "MovieMatch Studio v2.1"
    model_name = "Item-Item Adjusted Cosine CF"
    model_version = "2.1.0 (Top-20 Indexed)"
    algorithm_summary = "Hệ gợi ý 9.742 phim MovieLens (Adjusted Cosine + Significance Weighting), Multi-Movie Taste Mixer & Netflix Artwork."
    training_pipeline = "Tính ma trận thưa CSR & Top-20 láng giềng OFFLINE -> nạp PostgreSQL (public.movies, public.movie_similarities) để tra cứu tức thời."
    db_dependency = "moviematch_db (public.movies + movie_similarities) & telemetry_db (Watchlist Sync)"
    base_url = os.getenv("APP_URL_MOVIEMATCH", "https://moviematch-api-ystu.onrender.com").rstrip("/")
    cache_ttl_seconds = 300

    def sample_presets(self) -> list[dict]:
        return [
            {
                "label": "Gợi ý tương tự: The Matrix (1999 · ID 2571)",
                "payload": {"mode": "similar", "movie_id": 2571, "limit": 5},
            },
            {
                "label": "Gợi ý tương tự: Toy Story (1995 · ID 1)",
                "payload": {"mode": "similar", "movie_id": 1, "limit": 5},
            },
            {
                "label": "Trộn gu AI: Matrix + Inception + Interstellar",
                "payload": {
                    "mode": "mix",
                    "items": [
                        {"movie_id": 2571, "weight": 2.0},
                        {"movie_id": 79132, "weight": 1.5},
                        {"movie_id": 109487, "weight": 1.5},
                    ],
                    "limit": 5,
                },
            },
            {
                "label": "Thống kê tổng quan Dataset MovieLens",
                "payload": {"mode": "stats"},
            },
        ]

    def execute_upstream(self, payload: dict) -> tuple[int, dict]:
        mode = str(payload.get("mode") or "similar")
        if mode == "stats":
            code, data = self._http_json(f"{self.base_url}/api/stats", method="GET", timeout=18.0)
            if code == 200 and isinstance(data, dict):
                direct_top = query_top_movies_direct(limit=3)
                return code, {
                    "summary": data.get("summary"),
                    "top_genres": (data.get("top_genres") or [])[:5],
                    "direct_db_module_sample": direct_top,
                }
            return code, data

        if mode == "mix":
            items = payload.get("items") or [{"movie_id": 2571, "weight": 2.0}, {"movie_id": 79132, "weight": 1.5}]
            limit = int(payload.get("limit") or 5)
            code, data = self._http_json(
                f"{self.base_url}/api/recommendations/mix",
                method="POST",
                body={"items": items, "limit": limit},
                timeout=18.0,
            )
            if code == 200 and isinstance(data, dict):
                return code, {
                    "seeds": [s.get("title") for s in (data.get("seeds") or [])],
                    "top_recommendations": [
                        {
                            "rank": r.get("rank"),
                            "title": r.get("title"),
                            "mix_score": r.get("mix_score"),
                            "matched_count": r.get("matched_count"),
                            "average_rating": r.get("average_rating"),
                        }
                        for r in (data.get("recommendations") or [])[:limit]
                    ],
                }
            return code, data

        movie_id = int(payload.get("movie_id") or 2571)
        limit = int(payload.get("limit") or 5)
        code, data = self._http_json(
            f"{self.base_url}/api/movies/{movie_id}/similar?limit={limit}",
            method="GET",
            timeout=18.0,
        )
        if code == 200 and isinstance(data, dict):
            movie = data.get("movie") or {}
            recs = data.get("recommendations") or data.get("fallback_recommendations") or []
            return code, {
                "seed_movie": {
                    "movie_id": movie.get("movie_id"),
                    "title": movie.get("title"),
                    "genres": movie.get("genres"),
                    "average_rating": movie.get("average_rating"),
                },
                "fallback_used": data.get("fallback_used", False),
                "similar_movies": [
                    {
                        "rank": r.get("rank"),
                        "title": r.get("title"),
                        "similarity": r.get("similarity"),
                        "common_raters": r.get("common_raters"),
                        "average_rating": r.get("average_rating"),
                    }
                    for r in recs[:limit]
                ],
            }
        return code, data
