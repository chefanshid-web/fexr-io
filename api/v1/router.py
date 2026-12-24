"""
api/v1/router.py
----------------
Aggregates all API v1 domain routers.
"""

from fastapi import APIRouter

from api.v1.auth import router as auth_router
from api.v1.intake import router as intake_router
from api.v1.applications import router as applications_router
from api.v1.payments import router as payments_router
from api.v1.admin import router as admin_router
from api.v1.community import router as community_router
from api.v1.support import router as support_router
from api.v1.users import router as users_router
from api.v1.public import router as public_router
from api.v1.simulator import router as simulator_router
from api.v1.profile import router as profile_router
from api.v1.recruiter import router as recruiter_router
from api.v1.analytics import router as analytics_router
from api.v1.ats_check import router as ats_check_router

api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(intake_router)
api_router.include_router(applications_router)
api_router.include_router(payments_router)
api_router.include_router(admin_router)
api_router.include_router(community_router)
api_router.include_router(support_router)
api_router.include_router(users_router)
api_router.include_router(public_router)
api_router.include_router(simulator_router)
api_router.include_router(profile_router)
api_router.include_router(recruiter_router)
api_router.include_router(analytics_router)
api_router.include_router(ats_check_router)
