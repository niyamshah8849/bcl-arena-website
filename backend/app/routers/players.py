from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import Player, Team, Admin
from ..schemas import PlayerCreate, PlayerOut
from ..auth import get_current_admin

router = APIRouter(prefix="/api/admin/players", tags=["players"])


@router.get("", response_model=list[PlayerOut])
def list_players(team_id: int | None = Query(default=None), db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    stmt = select(Player).order_by(Player.name)
    if team_id:
        stmt = stmt.where(Player.team_id == team_id)
    return db.execute(stmt).scalars().all()


@router.post("", response_model=PlayerOut)
def create_player(payload: PlayerCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    if not db.get(Team, payload.team_id):
        raise HTTPException(status_code=400, detail="Team not found")
    player = Player(**payload.model_dump())
    db.add(player)
    db.commit()
    db.refresh(player)
    return player


@router.put("/{player_id}", response_model=PlayerOut)
def update_player(player_id: int, payload: PlayerCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    player = db.get(Player, player_id)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if not db.get(Team, payload.team_id):
        raise HTTPException(status_code=400, detail="Team not found")
    for k, v in payload.model_dump().items():
        setattr(player, k, v)
    db.commit()
    db.refresh(player)
    return player


@router.delete("/{player_id}")
def delete_player(player_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    player = db.get(Player, player_id)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    db.delete(player)
    db.commit()
    return {"ok": True}
