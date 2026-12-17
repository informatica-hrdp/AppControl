from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.engine.state_machine import build_host_context
from app.models import Host, User
from app.probes.docker_probe import discover_docker_containers, test_docker_connection
from app.probes.http_probe import run_http_probe
from app.probes.linux_probe import discover_linux_services, test_linux_connection
from app.probes.network_probe import run_ping_probe
from app.probes.windows_probe import discover_windows_services, test_windows_connection
from app.schemas import DiscoveredItem, HostCreate, HostOut, HostUpdate
from app.security import encrypt_secret

router = APIRouter(prefix="/api/hosts", tags=["hosts"])


def _to_host_out(h: Host) -> HostOut:
    return HostOut(
        id=h.id,
        name=h.name,
        host_type=h.host_type,
        address=h.address,
        port=h.port,
        username=h.username,
        auth_type=h.auth_type,
        has_secret=bool(h.encrypted_secret),
        winrm_use_ssl=h.winrm_use_ssl,
        winrm_transport=h.winrm_transport,
        verify_ssl=h.verify_ssl,
        description=h.description,
        status=h.status,
        created_at=h.created_at,
    )


@router.get("", response_model=list[HostOut])
async def list_hosts(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Host).order_by(Host.id.asc()))
    return [_to_host_out(h) for h in result.scalars().all()]


@router.post("", response_model=HostOut, status_code=status.HTTP_201_CREATED)
async def create_host(
    body: HostCreate,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(Host).where(Host.name == body.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ya existe un nodo con ese nombre")

    host = Host(
        name=body.name,
        host_type=body.host_type,
        address=body.address,
        port=body.port,
        username=body.username,
        auth_type=body.auth_type,
        encrypted_secret=encrypt_secret(body.secret),
        winrm_use_ssl=body.winrm_use_ssl,
        winrm_transport=body.winrm_transport,
        verify_ssl=body.verify_ssl,
        description=body.description,
    )
    db.add(host)
    await db.commit()
    await db.refresh(host)
    return _to_host_out(host)


@router.patch("/{host_id}", response_model=HostOut)
async def update_host(
    host_id: int,
    body: HostUpdate,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    host = await db.get(Host, host_id)
    if not host:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nodo no encontrado")

    for field in (
        "name",
        "host_type",
        "address",
        "port",
        "username",
        "auth_type",
        "winrm_use_ssl",
        "winrm_transport",
        "verify_ssl",
        "description",
    ):
        if field in body.model_fields_set:
            val = getattr(body, field)
            if val is not None or field in ("port", "username", "description"):
                setattr(host, field, val)

    if body.secret:
        host.encrypted_secret = encrypt_secret(body.secret)

    await db.commit()
    await db.refresh(host)
    return _to_host_out(host)


@router.delete("/{host_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_host(
    host_id: int,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    host = await db.get(Host, host_id)
    if not host:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nodo no encontrado")
    await db.delete(host)
    await db.commit()


@router.post("/{host_id}/test")
async def test_host(
    host_id: int,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    host = await db.get(Host, host_id)
    if not host:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nodo no encontrado")

    ctx = build_host_context(host)
    assert ctx is not None

    if host.host_type == "windows":
        res = await test_windows_connection(ctx)
    elif host.host_type == "linux":
        res = await test_linux_connection(ctx)
    elif host.host_type == "docker_local":
        res = await test_docker_connection(ctx)
    elif host.host_type == "web":
        res = await run_http_probe({"url": host.address}, 10, ctx)
    else:
        res = await run_ping_probe({"target": host.address}, 5, ctx)

    host.status = "up" if res.status in ("up", "degraded") else "down"
    await db.commit()
    return {"status": res.status, "latency_ms": res.latency_ms, "message": res.message}


@router.get("/{host_id}/discover", response_model=list[DiscoveredItem])
async def discover_host_resources(
    host_id: int,
    kind: str | None = None,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    """Discover containers or OS services on a host for simple onboarding."""
    host = await db.get(Host, host_id)
    if not host:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nodo no encontrado")

    ctx = build_host_context(host)
    assert ctx is not None

    try:
        if host.host_type == "docker_local" or (host.host_type == "linux" and kind == "docker"):
            items = await discover_docker_containers(ctx)
        elif host.host_type == "linux":
            items = await discover_linux_services(ctx)
        elif host.host_type == "windows":
            items = await discover_windows_services(ctx)
        else:
            return []
        return [DiscoveredItem(**item) for item in items]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo descubrir recursos en {host.name}: {exc}",
        )
