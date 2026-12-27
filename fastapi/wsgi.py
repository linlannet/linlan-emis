"""cPanel WSGI 入口：application = ASGIMiddleware(create_app())。

a2wsgi 的 lifespan 分支仅空回应，不会执行 FastAPI lifespan；故在此显式幂等播种
体验租户（对齐 Java DataInitializer），仅告警、不阻断启动。标准 ASGI 部署则由
lifespan 中的 seed_experience_tenant() 负责。
"""
import logging

from a2wsgi import ASGIMiddleware

from app.database import seed_experience_tenant
from app.main import create_app

log = logging.getLogger("emis.wsgi")

try:
    seed_experience_tenant()
except Exception:
    log.warning("体验租户播种失败（仅告警，不阻断启动）", exc_info=True)

application = ASGIMiddleware(create_app())
