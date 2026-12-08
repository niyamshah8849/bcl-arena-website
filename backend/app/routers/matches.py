from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select
from ..database import get_db
from ..models import Match, Team, Tournament, Admin, Innings, Delivery, MatchStatus
from ..schemas import MatchCreate, MatchOut, TossUpdate, MatchManualUpdate
from ..auth import get_current_admin
from ..scoring_engine import ensure_innings, update_points_for_match
from ..websocket_manager import manager
from .public import build_match_centre

router = APIRouter(prefix="/api/admin/matches", tags=["matches"])


async def _broadcast(match_id: int, db: Session):
    payload = build_match_centre(db, match_id)
    def serialize(obj):
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")
        if isinstance(obj, list):
            return [serialize(x) for x in obj]
        if isinstance(obj, dict):
            return {k: serialize(v) for k, v in obj.items()}
        return obj
    await manager.broadcast(match_id, {"type": "match_update", "data": serialize(payload)})


def _match_query():
    return select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).order_by(Match.id.desc())


@router.get("", response_model=list[MatchOut])
def list_matches(db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    return db.execute(_match_query()).scalars().unique().all()


@router.post("", response_model=MatchOut)
def create_match(payload: MatchCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    if payload.team_a_id == payload.team_b_id:
        raise HTTPException(status_code=400, detail="Teams must be different")
    if not db.get(Team, payload.team_a_id) or not db.get(Team, payload.team_b_id):
        raise HTTPException(status_code=400, detail="Invalid team")
    if payload.tournament_id and not db.get(Tournament, payload.tournament_id):
        raise HTTPException(status_code=400, detail="Invalid tournament")
    m = Match(**payload.model_dump())
    db.add(m)
    db.commit()
    m = db.execute(select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).where(Match.id == m.id)).scalar_one()
    return m


@router.get("/{match_id}", response_model=MatchOut)
def get_match(match_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    m = db.execute(select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).where(Match.id == match_id)).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    return m


@router.post("/{match_id}/toss", response_model=MatchOut)
async def set_toss(match_id: int, payload: TossUpdate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    m = db.get(Match, match_id)
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    if payload.batting_first_team_id not in (m.team_a_id, m.team_b_id):
        raise HTTPException(status_code=400, detail="Batting team must be one of the match teams")
    if payload.toss_winner_team_id not in (m.team_a_id, m.team_b_id):
        raise HTTPException(status_code=400, detail="Toss winner must be one of the match teams")
    m.toss_winner_team_id = payload.toss_winner_team_id
    m.toss_decision = payload.toss_decision
    m.batting_first_team_id = payload.batting_first_team_id
    if m.status == MatchStatus.scheduled:
        m.status = MatchStatus.live
    ensure_innings(db, m)
    # optionally seed opening players as scorecard rows (no balls yet) - handled when deliveries come in
    db.commit()
    await _broadcast(match_id, db)
    m = db.execute(select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).where(Match.id == match_id)).scalar_one()
    return m


@router.patch("/{match_id}", response_model=MatchOut)
async def manual_update(match_id: int, payload: MatchManualUpdate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    m = db.get(Match, match_id)
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(m, k, v)
    # If admin declares a result/winner but doesn't specify status, close the match.
    result_text = (data.get("result_text") or "").strip() if "result_text" in data else (m.result_text or "").strip()
    if "status" not in data:
        if ("winner_team_id" in data and data.get("winner_team_id")) or ("result_text" in data and result_text):
            m.status = MatchStatus.completed
    # If status is set to completed and no result text given, keep existing/default.
    if "status" in data or "winner_team_id" in data or "result_text" in data:
        m.is_manual_override = True
    db.commit()
    if m.tournament_id:
        update_points_for_match(db, m)
        db.commit()
    await _broadcast(match_id, db)
    m = db.execute(select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).where(Match.id == match_id)).scalar_one()
    return m


@router.post("/{match_id}/reopen")
async def reopen_match(match_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    m = db.get(Match, match_id)
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    m.status = MatchStatus.live
    m.winner_team_id = None
    m.result_text = None
    # mark last innings incomplete if needed
    inn = db.execute(select(Innings).where(Innings.match_id == m.id).order_by(Innings.innings_no.desc())).scalar_one_or_none()
    if inn:
        inn.is_completed = False
        m.current_innings_no = inn.innings_no
    db.commit()
    if m.tournament_id:
        update_points_for_match(db, m)
        db.commit()
    await _broadcast(match_id, db)
    return {"ok": True}
