"""Central API v1 router aggregator."""

from fastapi import APIRouter

from app.api.ai import router as ai_router
from app.api.allocations import router as allocations_router
from app.api.assets import router as assets_router
from app.api.datasets import router as datasets_router
from app.api.decisions import router as decisions_router
from app.api.demand import router as demand_router
from app.api.geo import router as geo_router
from app.api.observations import router as observations_router
from app.api.overview import router as overview_router
from app.api.scenarios import router as scenarios_router
from app.api.wilayas import router as wilayas_router

api_v1_router = APIRouter()
api_v1_router.include_router(overview_router)
api_v1_router.include_router(wilayas_router)
api_v1_router.include_router(geo_router)
api_v1_router.include_router(assets_router)
api_v1_router.include_router(demand_router)
api_v1_router.include_router(observations_router)
api_v1_router.include_router(scenarios_router)
api_v1_router.include_router(allocations_router)
api_v1_router.include_router(decisions_router)
api_v1_router.include_router(datasets_router)
api_v1_router.include_router(ai_router)
