from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import Team, Admin
from ..schemas import TeamCreate, TeamOut
from ..auth import get_current_admin

router = APIRouter(prefix="/api/admin/teams", tags=["teams"])


@router.get("", response_model=list[TeamOut])
def list_teams(db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    return db.execute(select(Team).order_by(Team.name)).scalars().all()


@router.post("", response_model=TeamOut)
def create_team(payload: TeamCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    exists = db.execute(select(Team).where(Team.name == payload.name)).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=400, detail="Team name already exists")
    team = Team(**payload.model_dump())
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


@router.put("/{team_id}", response_model=TeamOut)
def update_team(team_id: int, payload: TeamCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    for k, v in payload.model_dump().items():
        setattr(team, k, v)
    db.commit()
    db.refresh(team)
    return team


@router.delete("/{team_id}")
def delete_team(team_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    db.delete(team)
    db.commit()
    return {"ok": True}
