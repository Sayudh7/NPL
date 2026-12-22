"""Aggregated API v1 router."""

from fastapi import APIRouter

from app.api.v1 import admin, analytics, auth, health, matches, scorer, tournament

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(tournament.router)
api_v1_router.include_router(matches.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(scorer.router)
