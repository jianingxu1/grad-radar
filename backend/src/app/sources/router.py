from typing import Annotated, cast
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import get_current_user, get_source_admin
from app.core.database import make_get_session
from app.core.db_models import Source
from app.core.settings import get_settings
from app.sources.filters import DEFAULT_FILTER, validate_filter
from app.sources.providers import Platform, board_url, fetch_board
from app.sources.schemas import (
    SourceAdminResponse,
    SourceCreateRequest,
    SourceDetailResponse,
    SourceUpdateRequest,
)


def create_router(session_factory: sessionmaker[Session] | None = None) -> APIRouter:
    router = APIRouter()
    get_session = make_get_session(session_factory)

    @router.get("/v1/sources", response_model=list[SourceDetailResponse])
    def list_sources(
        session: Annotated[Session, Depends(get_session)],
    ) -> list[SourceDetailResponse]:
        return [
            _source_detail(source)
            for source in session.scalars(select(Source).order_by(Source.priority, Source.name))
        ]

    @router.get("/v1/me/source-admin", response_model=SourceAdminResponse)
    def source_admin_status(
        user_id: Annotated[str, Depends(get_current_user)],
    ) -> SourceAdminResponse:
        return SourceAdminResponse(is_admin=user_id in get_settings().source_admin_ids)

    @router.post("/v1/sources", response_model=SourceDetailResponse, status_code=201)
    def create_source(
        request: SourceCreateRequest,
        _admin: Annotated[str, Depends(get_source_admin)],
        session: Annotated[Session, Depends(get_session)],
    ) -> SourceDetailResponse:
        board_name = request.board_name.strip()
        source_name = f"{request.platform}:{board_name.casefold()}"
        if session.scalar(select(Source.id).where(Source.name == source_name)):
            raise HTTPException(status_code=409, detail="source already exists")
        try:
            config = validate_filter(request.filter_config or DEFAULT_FILTER)
            with httpx.Client(timeout=20) as client:
                fetch_board(client, request.platform, board_name, request.platform_config)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(status_code=502, detail="board could not be verified") from error
        source = Source(
            name=source_name,
            url=board_url(request.platform, board_name, request.platform_config),
            platform=request.platform,
            board_name=board_name,
            company_name=request.company_name.strip(),
            filter_config=config,
            platform_config=request.platform_config,
            priority=100,
        )
        session.add(source)
        session.flush()
        detail = _source_detail(source)
        session.commit()
        return detail

    @router.patch("/v1/sources/{source_id}", response_model=SourceDetailResponse)
    def update_source(
        source_id: UUID,
        request: SourceUpdateRequest,
        _admin: Annotated[str, Depends(get_source_admin)],
        session: Annotated[Session, Depends(get_session)],
    ) -> SourceDetailResponse:
        source = session.get(Source, source_id)
        if source is None or source.platform == "github":
            raise HTTPException(status_code=404, detail="board source not found")
        try:
            config = (
                validate_filter(request.filter_config)
                if request.filter_config is not None
                else None
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        if request.enabled and not source.enabled:
            if not source.board_name:
                raise HTTPException(status_code=422, detail="board source has no board name")
            try:
                with httpx.Client(timeout=20) as client:
                    fetch_board(
                        client,
                        cast(Platform, source.platform),
                        source.board_name,
                        source.platform_config,
                    )
            except (ValueError, httpx.HTTPError) as error:
                raise HTTPException(
                    status_code=502, detail="board could not be verified"
                ) from error
        if request.enabled is not None:
            source.enabled = request.enabled
        if config is not None:
            source.filter_config = config
        session.flush()
        detail = _source_detail(source)
        session.commit()
        return detail

    return router


def _source_detail(source: Source) -> SourceDetailResponse:
    return SourceDetailResponse(
        id=source.id,
        name=source.name,
        url=source.url,
        platform=source.platform,
        board_name=source.board_name,
        company_name=source.company_name,
        enabled=source.enabled,
        filter_config=source.filter_config,
        platform_config=source.platform_config,
        last_successful_sync_at=source.last_successful_sync_at,
        last_sync_status=source.last_sync_status,
    )
