from fastapi import APIRouter, Depends, HTTPException
import json
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import Admin, Match, Innings, Delivery, ExtraType
from ..schemas import DeliveryCreate
from ..auth import get_current_admin
from ..scoring_engine import record_delivery, undo_last_delivery, rebuild_innings, _recalc_match_status, update_points_for_match
from ..websocket_manager import manager
from .public import build_match_centre

router = APIRouter(prefix="/api/admin/matches", tags=["scoring"])


async def _broadcast(match_id: int, db: Session):
    payload = build_match_centre(db, match_id)
    # convert pydantic models to dict
    def serialize(obj):
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")
        if isinstance(obj, list):
            return [serialize(x) for x in obj]
        if isinstance(obj, dict):
            return {k: serialize(v) for k, v in obj.items()}
        return obj
    await manager.broadcast(match_id, {"type": "match_update", "data": serialize(payload)})


@router.post("/{match_id}/deliveries")
async def add_delivery(match_id: int, payload: DeliveryCreate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    # capture over state before recording so we can detect over completion
    match_before = db.get(Match, match_id)
    if not match_before:
        raise HTTPException(status_code=404, detail="Match not found")
    inn_before = db.query(Innings).filter(Innings.match_id == match_id, Innings.innings_no == match_before.current_innings_no).first()
    balls_before = inn_before.overs_balls if inn_before else 0

    match = record_delivery(db, match_id, payload)
    db.commit()
    db.refresh(match)
    await _broadcast(match_id, db)

    inn_after = db.query(Innings).filter(Innings.match_id == match_id, Innings.innings_no == match.current_innings_no).first()
    balls_after = inn_after.overs_balls if inn_after else balls_before
    legal_delivery = payload.extra_type in ("none", "bye", "legbye")  # wides/noballs don't complete an over
    over_completed = bool(legal_delivery and balls_after > balls_before and balls_after % 6 == 0)

    return {
        "ok": True,
        "status": match.status,
        "current_innings_no": match.current_innings_no,
        "result_text": match.result_text,
        "over_completed": over_completed,
        "innings_balls": balls_after,
        "current_over": (balls_after // 6),
    }


@router.post("/{match_id}/undo-last")
async def undo_delivery(match_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    match = undo_last_delivery(db, match_id)
    db.commit()
    await _broadcast(match_id, db)
    return {"ok": True, "status": match.status, "current_innings_no": match.current_innings_no}


@router.post("/{match_id}/rebuild")
async def rebuild_match(match_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    innings = db.query(Innings).filter(Innings.match_id == match_id).order_by(Innings.innings_no.asc()).all()
    for inn in innings:
        rebuild_innings(db, match, inn)
    _recalc_match_status(db, match)
    if match.tournament_id:
        update_points_for_match(db, match)
    db.commit()
    await _broadcast(match_id, db)
    return {"ok": True}


@router.post("/{match_id}/over-rule")
async def set_over_rule(match_id: int, payload: dict, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    mode = str(payload.get("mode") or "").upper().strip()
    if mode not in {"POWER_OVER", "MAGIC_OVER", "TARGET_HOUR", "CLEAR"}:
        raise HTTPException(status_code=400, detail="Invalid mode")

    innings = db.execute(select(Innings).where(Innings.match_id == match_id, Innings.innings_no == match.current_innings_no)).scalar_one_or_none()
    if not innings:
        raise HTTPException(status_code=400, detail="No active innings")
    # only allow at start of an over (or before first ball)
    if innings.overs_balls % 6 != 0:
        raise HTTPException(status_code=400, detail="Start power/magic/target over only at the beginning of an over")

    # Remove any existing rule marker for this same over start (so re-select works)
    existing = db.execute(select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.asc())).scalars().all()
    for d in existing:
        if (d.commentary or "").startswith("BCL_RULE:") and d.over_no == ((innings.overs_balls // 6) + 1):
            db.delete(d)
    db.flush()

    if mode == "CLEAR":
        # also clear match-level mode fields if present
        try:
            match.current_over_mode = "normal"
            match.current_over_target = None
        except Exception:
            pass
        db.commit()
        rebuild_innings(db, match, innings)
        _recalc_match_status(db, match)
        if match.tournament_id:
            update_points_for_match(db, match)
        db.commit()
        await _broadcast(match_id, db)
        return {"ok": True, "cleared": True}

    rule = {"type": "OVER_RULE_START", "mode": mode}
    if mode == "TARGET_HOUR":
        try:
            target_runs = int(payload.get("target_runs") or 0)
        except Exception:
            target_runs = 0
        if target_runs <= 0:
            raise HTTPException(status_code=400, detail="Target runs required for Target Hour")
        rule["target_runs"] = target_runs

    seq = (db.execute(select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.desc())).scalars().first().seq + 1) if db.execute(select(Delivery.id).where(Delivery.innings_id == innings.id)).first() else 1
    marker = Delivery(
        innings_id=innings.id,
        seq=seq,
        over_no=(innings.overs_balls // 6) + 1,
        ball_in_over=(innings.overs_balls % 6) + 1,
        batsman_id=None,
        non_striker_id=None,
        bowler_id=None,
        runs_off_bat=0,
        extra_type=ExtraType.deadball,  # marker must not count as legal ball
        extra_runs=0,
        is_wicket=False,
        commentary="BCL_RULE:" + json.dumps(rule, separators=(",", ":")),
    )
    db.add(marker)
    # keep match-level fields in sync (informational)
    try:
        match.current_over_mode = mode.lower()
        match.current_over_target = rule.get("target_runs")
    except Exception:
        pass
    db.commit()
    # Rebuild to make rule effects deterministic (esp. when editing later/undo)
    innings = db.execute(select(Innings).where(Innings.id == innings.id)).scalar_one()
    rebuild_innings(db, match, innings)
    _recalc_match_status(db, match)
    if match.tournament_id:
        update_points_for_match(db, match)
    db.commit()
    await _broadcast(match_id, db)
    return {"ok": True, "mode": mode, "target_runs": rule.get("target_runs")}
