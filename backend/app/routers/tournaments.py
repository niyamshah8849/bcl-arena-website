from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import Tournament, TournamentTeam, Team, Admin
from ..schemas import TournamentCreate, TournamentOut, PointsRow
from ..auth import get_current_admin

router = APIRouter(prefix="/api/admin/tournaments", tags=["tournaments"])


@router.get("", response_model=list[TournamentOut])
def list_tournaments(db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    return db.execute(select(Tournament).order_by(Tournament.id.desc())).scalars().all()


@router.post("", response_model=TournamentOut)
def create_tournament(payload: TournamentCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    data = payload.model_dump()
    team_ids = data.pop("team_ids", [])
    t = Tournament(**data)
    db.add(t)
    db.flush()
    for tid in team_ids:
        if db.get(Team, tid):
            db.add(TournamentTeam(tournament_id=t.id, team_id=tid))
    db.commit()
    db.refresh(t)
    return t


@router.put("/{tournament_id}", response_model=TournamentOut)
def update_tournament(tournament_id: int, payload: TournamentCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    t = db.get(Tournament, tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    data = payload.model_dump()
    team_ids = data.pop("team_ids", None)
    for k, v in data.items():
        setattr(t, k, v)
    if team_ids is not None:
        # sync teams (simple approach: add missing, keep existing rows/points)
        existing = {row.team_id for row in db.execute(select(TournamentTeam).where(TournamentTeam.tournament_id == t.id)).scalars().all()}
        for tid in team_ids:
            if tid not in existing and db.get(Team, tid):
                db.add(TournamentTeam(tournament_id=t.id, team_id=tid))
        # remove teams not in list that have no points/play? keep simple: remove if not in list
        for row in db.execute(select(TournamentTeam).where(TournamentTeam.tournament_id == t.id)).scalars().all():
            if row.team_id not in team_ids:
                db.delete(row)
    db.commit()
    db.refresh(t)
    return t


@router.get("/{tournament_id}/points", response_model=list[PointsRow])
def get_points(tournament_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    rows = db.execute(select(TournamentTeam).where(TournamentTeam.tournament_id == tournament_id)).scalars().all()
    out = []
    for r in rows:
        team = db.get(Team, r.team_id)
        if not team:
            continue
        out.append(PointsRow(
            team_id=team.id, team_name=team.name, short_name=team.short_name,
            played=r.played, won=r.won, lost=r.lost, tied=r.tied, no_result=r.no_result,
            points=r.points, net_run_rate=r.net_run_rate, runs_for=r.runs_for, runs_against=r.runs_against
        ))
    out.sort(key=lambda x: (-x.points, -x.net_run_rate, -x.runs_for))
    return out
