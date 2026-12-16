"""cPanel WSGI 入口：application = ASGIMiddleware(create_app())。"""
from a2wsgi import ASGIMiddleware

from app.main import create_app

application = ASGIMiddleware(create_app())
