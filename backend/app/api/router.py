from fastapi import APIRouter

from app.api.routers import admin, analytics, auth, cycles, daily, explore, export, mailbox, me, phase

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(cycles.router)
api_router.include_router(daily.router)
api_router.include_router(analytics.router)
api_router.include_router(export.router)
api_router.include_router(admin.router)
api_router.include_router(phase.router)
api_router.include_router(mailbox.router)
api_router.include_router(explore.router)
