"""Rollen-API-Routen: Selektor-Lesezugriff (role_loader) + Editor-CRUD (role_store)"""

import logging

from fastapi import APIRouter, HTTPException, status

from api.models.role_request import RoleCreateRequest, RoleWritePayload
from api.models.role_response import RoleConfig, RoleDetail, RolesMeta, RolesResponse
from api.services import role_store
from api.services.role_store import (
    RoleConflictError,
    RoleNotFoundError,
    RoleStoreError,
)
from copilot.role_loader import list_configured_roles

logger = logging.getLogger(__name__)

router = APIRouter()


def _raise_for_store_error(error: RoleStoreError) -> None:
    """Role-Store-Fehler in HTTPException (404/409/422)"""
    if isinstance(error, RoleNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, RoleConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
    )


@router.get("/roles", response_model=RolesResponse)
async def get_roles():
    """Voll konfigurierte Rollen aus roles.json (nicht-leere prompt.md + context.md)"""
    configured = list_configured_roles()
    roles = [RoleConfig.model_validate(r) for r in configured]

    return RolesResponse(
        roles=roles,
        meta=RolesMeta(totalCount=len(roles)),
    )


@router.get("/roles/{key}", response_model=RoleDetail)
async def get_role(key: str):
    """Editierbares Rollen-Detail für den Editor; 404 fehlt, 422 fehlerhafter Key"""
    try:
        return RoleDetail.model_validate(role_store.get_role_detail(key))
    except RoleStoreError as e:
        _raise_for_store_error(e)


@router.post(
    "/roles",
    response_model=RoleDetail,
    status_code=status.HTTP_201_CREATED,
)
async def create_role(request: RoleCreateRequest):
    """Legt eine neue Rolle an; 409 Key existiert, 422 ungültiger Key/Payload"""
    try:
        return RoleDetail.model_validate(role_store.create_role(request))
    except RoleStoreError as e:
        _raise_for_store_error(e)


@router.put("/roles/{key}", response_model=RoleDetail)
async def update_role(key: str, payload: RoleWritePayload):
    """Aktualisiert Dateien und Metadaten; Key + deletable bleiben fix; 404 fehlt, 422 ungültig"""
    try:
        return RoleDetail.model_validate(role_store.update_role(key, payload))
    except RoleStoreError as e:
        _raise_for_store_error(e)


@router.delete("/roles/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(key: str):
    """Löscht eine Rolle nur bei deletable: true; 404 fehlt, 409 geschützt, 422 fehlerhafter Key"""
    try:
        role_store.delete_role(key)
    except RoleStoreError as e:
        _raise_for_store_error(e)
