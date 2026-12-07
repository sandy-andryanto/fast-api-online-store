"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src import config, model  # noqa: F401  (importing model registers the tables)
from src.database import Base, engine
from src.seed import Seed
from src.view_auth import view_auth
from src.view_home import view_home
from src.view_order import view_order
from src.view_profile import view_profile
from src.view_shop import view_shop


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Previously this ran at import time, which made merely importing `main`
    # (tests, tooling, `fastapi dev`'s reloader) hit the database.
    Base.metadata.create_all(bind=engine)
    Seed().run()
    yield


app = FastAPI(lifespan=lifespan)

# Browsers reject `Access-Control-Allow-Origin: *` together with credentials, and the API
# authenticates with a Bearer header (no cookies), so credentials are only enabled when
# explicit origins are configured.
allow_all = "*" in config.CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else config.CORS_ORIGINS,
    allow_credentials=not allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(view_auth)
app.include_router(view_home)
app.include_router(view_profile)
app.include_router(view_order)
app.include_router(view_shop)

app.mount("/uploads", StaticFiles(directory=config.UPLOAD_DIR), name="uploads")
