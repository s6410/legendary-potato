"""Övriga tillgångar (bostad, fordon m.m.): CRUD och värdesnapshots."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Asset, AssetValueSnapshot
from ..deps import get_db
from ..services import net_worth as net_worth_service

router = APIRouter(prefix="/assets", tags=["assets"])

ASSET_TYPES = ("home", "vehicle", "other")


def _validate_date(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, "Ogiltigt datum (använd ÅÅÅÅ-MM-DD)")
    return value


def _dict(db: Session, asset: Asset) -> dict:
    today = date.today().isoformat()
    value = net_worth_service.asset_value_at(db, asset.id, today)
    return {
        "id": asset.id,
        "name": asset.name,
        "asset_type": asset.asset_type,
        "note": asset.note,
        "is_active": bool(asset.is_active),
        "value_ore": value,
    }


@router.get("")
def list_assets(db: Session = Depends(get_db)) -> list[dict]:
    return [_dict(db, a) for a in db.scalars(select(Asset).order_by(Asset.id))]


class AssetIn(BaseModel):
    name: str
    asset_type: str = "home"
    note: str | None = None
    initial_value_ore: int | None = None
    value_date: str | None = None


@router.post("", status_code=201)
def create_asset(body: AssetIn, db: Session = Depends(get_db)) -> dict:
    if not body.name.strip():
        raise HTTPException(422, "Ange ett namn")
    if body.asset_type not in ASSET_TYPES:
        raise HTTPException(422, "Ogiltig tillgångstyp")
    asset = Asset(name=body.name.strip(), asset_type=body.asset_type, note=body.note)
    db.add(asset)
    db.flush()
    if body.initial_value_ore is not None:
        if body.initial_value_ore < 0:
            raise HTTPException(422, "Värdet kan inte vara negativt")
        db.add(
            AssetValueSnapshot(
                asset_id=asset.id,
                value_date=_validate_date(body.value_date or date.today().isoformat()),
                value_ore=body.initial_value_ore,
            )
        )
        db.flush()
    return _dict(db, asset)


class AssetPatch(BaseModel):
    name: str | None = None
    asset_type: str | None = None
    note: str | None = None
    is_active: bool | None = None


@router.patch("/{asset_id}")
def update_asset(asset_id: int, body: AssetPatch, db: Session = Depends(get_db)) -> dict:
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Tillgången finns inte")
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(422, "Ange ett namn")
        asset.name = body.name.strip()
    if body.asset_type is not None:
        if body.asset_type not in ASSET_TYPES:
            raise HTTPException(422, "Ogiltig tillgångstyp")
        asset.asset_type = body.asset_type
    if body.note is not None:
        asset.note = body.note or None
    if body.is_active is not None:
        asset.is_active = int(body.is_active)
    db.flush()
    return _dict(db, asset)


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: int, db: Session = Depends(get_db)) -> None:
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Tillgången finns inte")
    db.query(AssetValueSnapshot).filter(AssetValueSnapshot.asset_id == asset_id).delete(
        synchronize_session=False
    )
    db.delete(asset)


@router.get("/{asset_id}/values")
def list_values(asset_id: int, db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(Asset, asset_id):
        raise HTTPException(404, "Tillgången finns inte")
    return [
        {"id": v.id, "value_date": v.value_date, "value_ore": v.value_ore}
        for v in db.scalars(
            select(AssetValueSnapshot)
            .where(AssetValueSnapshot.asset_id == asset_id)
            .order_by(AssetValueSnapshot.value_date.desc())
        )
    ]


class ValueIn(BaseModel):
    value_date: str
    value_ore: int


@router.post("/{asset_id}/values", status_code=201)
def add_value(asset_id: int, body: ValueIn, db: Session = Depends(get_db)) -> dict:
    if not db.get(Asset, asset_id):
        raise HTTPException(404, "Tillgången finns inte")
    _validate_date(body.value_date)
    if body.value_ore < 0:
        raise HTTPException(422, "Värdet kan inte vara negativt")
    existing = db.scalar(
        select(AssetValueSnapshot).where(
            AssetValueSnapshot.asset_id == asset_id,
            AssetValueSnapshot.value_date == body.value_date,
        )
    )
    if existing:
        existing.value_ore = body.value_ore
        db.flush()
        return {"id": existing.id}
    snapshot = AssetValueSnapshot(
        asset_id=asset_id, value_date=body.value_date, value_ore=body.value_ore
    )
    db.add(snapshot)
    db.flush()
    return {"id": snapshot.id}


@router.delete("/values/{value_id}", status_code=204)
def delete_value(value_id: int, db: Session = Depends(get_db)) -> None:
    v = db.get(AssetValueSnapshot, value_id)
    if not v:
        raise HTTPException(404, "Värderingen finns inte")
    db.delete(v)
