from __future__ import annotations
import io
from pathlib import Path
from typing import Literal
from threading import RLock
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, JSONResponse
from pydantic import BaseModel, Field, ValidationError
from .world.contracts import World as Scene, Draft, Definition, Name
from .runtime import Runtime as WorldRuntime
from pydantic import TypeAdapter
from .world.timeline import Timeline

class Prompt(BaseModel):
    prompt: str = Field(min_length=1, max_length=8192)

class Generate(Prompt):
    bindings: dict[str,str] = Field(default_factory=dict)

class Tick(BaseModel):
    tick: int = Field(ge=0)

class Commit(BaseModel):
    object_id: str = Field(min_length=1, max_length=128)
    seed: int = Field(default=42, ge=0, lt=2 ** 63)
    steps: int = Field(default=20, ge=2, le=1000)
    force: bool = False
    part: str | None = None

class Populate(BaseModel):
    style: Literal['forest','studio','desert']
    count: int=Field(default=12,ge=0)
    seed: int=42

class IK(BaseModel):
    object_id: str
    part: str
    target: tuple[float,float,float]
    tolerance: float=Field(default=.005,gt=0)

class Event(BaseModel):
    object_id: str = Field(min_length=1)
    event: str = Field(min_length=1, max_length=8192)

def create_app(runtime: WorldRuntime) -> FastAPI:
    app = FastAPI(title='GENESIS Lite v0.8', docs_url=None, redoc_url=None)
    lock = RLock()

    @app.middleware('http')
    async def local_origin(request: Request, call_next):
        origin = request.headers.get('origin')
        host = request.headers.get('host', '')
        if host.split(':')[0] not in ('127.0.0.1', 'localhost', 'testserver'):
            return JSONResponse({'detail': 'local host only'}, 403)
        if origin and origin not in (f'http://{host}', f'https://{host}'):
            return JSONResponse({'detail': 'origin rejected'}, 403)
        return await call_next(request)

    @contextmanager
    def guarded():
        with lock:
            try:
                yield
            except (ValueError, ValidationError, RuntimeError, FileNotFoundError, MemoryError) as exc:
                raise HTTPException(400, str(exc)) from exc

    def state() -> dict:
        t = runtime.timeline
        return {'tick': t.tick, 'time': t.tick * t.world.dt, 'scene': t.world.model_dump(mode='json'), 'branches': list(t.branches), 'model_ready': runtime.planner is not None, 'physics_backend': getattr(runtime.physics,'backend_id','reference'), 'renderer': type(runtime.renderer).__name__}

    @app.get('/', response_class=HTMLResponse)
    def index() -> str:
        return (Path(__file__).parent/'world'/'editor.html').read_text(encoding='utf-8')

    @app.get('/state')
    def get_state() -> dict:
        with lock:
            return state()

    @app.post('/edit')
    def edit(scene: Scene) -> dict:
        with guarded():
            runtime.edit(scene)
            return state()

    @app.post('/seek')
    def seek(t: Tick) -> dict:
        with guarded():
            runtime.timeline.seek(t.tick)
            return state()

    @app.post('/step')
    def step(t: Tick) -> dict:
        with guarded():
            runtime.timeline.step(t.tick)
            return state()

    @app.post('/generate')
    def generate(p: Generate) -> dict:
        with guarded():
            runtime.generate(p.prompt,p.bindings)
            return state()

    @app.post('/texture')
    def texture(c: Commit) -> dict:
        with guarded():
            runtime.material(c.object_id, c.seed, c.steps, c.force, c.part)
            return state()

    @app.post('/branch')
    def branch(p: Prompt) -> dict:
        with guarded():
            runtime.timeline.bookmark(p.prompt)
            return state()

    @app.post('/restore')
    def restore(p: Prompt) -> dict:
        with guarded():
            if p.prompt not in runtime.timeline.branches:raise ValueError('unknown branch')
            runtime.timeline.checkout(p.prompt,runtime.timeline.branch_ticks[p.prompt])
            return state()

    @app.get('/export')
    def export() -> Response:
        with lock:
            return JSONResponse(runtime.timeline.dump(), headers={'Content-Disposition': 'attachment; filename=world.json'})

    @app.post('/import')
    def import_world(data: dict) -> dict:
        with guarded():
            try:
                runtime.load_data(data)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f'invalid timeline: {exc}') from exc
            return state()

    @app.post('/draft')
    def draft(data: Draft) -> dict:
        with guarded():
            runtime.apply_draft(data)
            return state()

    @app.post('/plan')
    def plan(data: dict) -> dict:
        from .planning import Plan
        with guarded():
            runtime.apply_plan(Plan.model_validate(data));return state()

    @app.post('/definitions')
    def definitions(data: dict) -> dict:
        with guarded():
            rules=TypeAdapter(dict[Name, Definition]).validate_python(data)
            world=runtime.timeline.world.model_copy(deep=True)
            world.definitions={**world.definitions,**rules}
            runtime.edit(world)
            return state()

    @app.post('/populate')
    def populate(data: Populate) -> dict:
        from .world.environment import populate as build_environment
        with guarded():
            runtime.edit(build_environment(runtime.timeline.world,data.style,data.seed,data.count))
            return state()

    @app.post('/ik')
    def ik(data: IK) -> dict:
        with guarded():
            error=runtime.ik(data.object_id,data.part,data.target,data.tolerance)
            return {**state(),'ik_error_m':error}

    @app.post('/event')
    def event(data: Event) -> dict:
        with guarded():
            runtime.event(data.object_id,data.event)
            return state()

    @app.get('/render')
    def render() -> Response:
        with guarded():
            buf = io.BytesIO()
            runtime.render().save(buf, format='PNG')
            return Response(buf.getvalue(), media_type='image/png', headers={'Cache-Control': 'no-store'})
    return app
