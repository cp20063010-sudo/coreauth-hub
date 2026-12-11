"""Central Registry of Independent ML Modules (DA1 - DA4)."""

from app.ml_modules.base import BaseMLModule
from app.ml_modules.da1_iris import IrisClassifierModule
from app.ml_modules.da2_breast_cancer import BreastCancerSvmModule
from app.ml_modules.da3_air_quality import AirQualityForecastModule
from app.ml_modules.da4_moviematch import MovieMatchRecommenderModule

_MODULES: list[BaseMLModule] = [
    IrisClassifierModule(),
    BreastCancerSvmModule(),
    AirQualityForecastModule(),
    MovieMatchRecommenderModule(),
]

_MODULE_BY_ID: dict[str, BaseMLModule] = {m.module_id: m for m in _MODULES}


def list_ml_modules() -> list[dict]:
    return [m.describe() for m in _MODULES]


def get_ml_module(module_id: str) -> BaseMLModule | None:
    return _MODULE_BY_ID.get(module_id)


def get_gateway_summary() -> dict:
    mods = list_ml_modules()
    total_calls = sum(m["stats"]["total_calls"] for m in mods)
    cache_hits = sum(m["stats"]["cache_hits"] for m in mods)
    coalesced = sum(m["stats"]["coalesced_hits"] for m in mods)
    cache_entries = sum(m["cache_entries"] for m in mods)
    open_breakers = sum(1 for m in mods if m["circuit_state"] == "OPEN")
    return {
        "module_count": len(mods),
        "total_gateway_calls": total_calls,
        "cache_hits": cache_hits,
        "cache_hit_pct": round((cache_hits / total_calls) * 100, 1) if total_calls else 0.0,
        "coalesced_calls": coalesced,
        "cached_entries": cache_entries,
        "open_breakers": open_breakers,
    }
