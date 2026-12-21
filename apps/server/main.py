"""CrowdLens Server FastAPI 应用入口。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect

from api import (
    camera_routes,
    capture_routes,
    detection_routes,
    health_routes,
    scene_routes,
    session_routes,
)
from config import (
    PROJECT_ROOT,
    get_database_url,
    get_detection_weights_path,
    get_minio_config,
)
from database.base import (
    create_database_engine,
    create_database_session_factory,
)
from service.detection_service import DetectionService
from service.errors import ServiceError
from storage import MinioObjectStorage, ObjectStorage, ObjectStorageError

LOGGER = logging.getLogger("server")


# 配置服务日志输出格式
def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


# 创建 FastAPI 应用并绑定数据库、对象存储与检测服务
def create_app(
    database_url: str | None = None,
    storage: ObjectStorage | None = None,
    detection_service: DetectionService | None = None,
    weights_path: Path | None = None,
) -> FastAPI:
    configure_logging()
    resolved_database_url = get_database_url(database_url)
    engine = create_database_engine(resolved_database_url)
    session_factory = create_database_session_factory(engine)
    resolved_storage = storage or MinioObjectStorage(get_minio_config())
    resolved_detection_service = detection_service or DetectionService(
        session_factory,
        resolved_storage,
        weights_path=weights_path or get_detection_weights_path(),
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        # 启动时确认数据库已迁移并尝试初始化 MinIO Bucket
        if not inspect(engine).has_table("scene"):
            engine.dispose()
            raise RuntimeError(
                "数据库尚未迁移，请先在 apps/server 目录执行: .venv/bin/alembic upgrade head"
            )
        try:
            resolved_storage.ensure_bucket()
        except ObjectStorageError as error:
            LOGGER.warning("MinIO 初始化失败，上传接口将在对象存储恢复前返回错误: %s", error)
        yield
        resolved_storage.close()
        engine.dispose()

    application = FastAPI(
        title="CrowdLens Server API",
        version="1.0.0",
        description="CrowdLens 阶段二正式后端：场景/相机/会话管理、图片上传存储、单图检测与查询接口。",
        lifespan=lifespan,
    )
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.storage = resolved_storage
    application.state.detection_service = resolved_detection_service

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 统一将业务异常转换为 JSON 错误响应
    @application.exception_handler(ServiceError)
    async def handle_service_error(request: Request, error: ServiceError) -> JSONResponse:
        LOGGER.warning(
            "业务请求失败 path=%s status=%d code=%s detail=%s",
            request.url.path,
            error.status_code,
            error.code,
            error.message,
        )
        return JSONResponse(
            status_code=error.status_code,
            content={"code": error.code, "detail": error.message, "path": request.url.path},
        )

    application.include_router(health_routes.router)
    application.include_router(scene_routes.router)
    application.include_router(camera_routes.router)
    application.include_router(session_routes.router)
    application.include_router(capture_routes.router)
    application.include_router(detection_routes.router)

    @application.get("/", include_in_schema=False)
    def get_service_index() -> dict:
        return {
            "service": "CrowdLens Server",
            "docs": "/docs",
            "openapi": "/openapi.json",
            "health": "/api/v1/health",
            "studio": "/studio/",
        }

    # 构建后的 Vue Studio 存在时作为静态站点挂载
    studio_dist = PROJECT_ROOT / "apps" / "studio" / "dist"
    if studio_dist.is_dir():
        application.mount(
            "/studio",
            StaticFiles(directory=str(studio_dist), html=True),
            name="studio",
        )
    return application


app = create_app()
