from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select, desc
from ..database import get_db, SessionLocal
from ..models import Match, Innings, Delivery, BattingScore, BowlingScore, Player, Team, Tournament, TournamentTeam, MatchStatus
from ..schemas import MatchOut, MatchCentre, InningsOut, ScorecardBatting, ScorecardBowling, PointsRow, TournamentOut, TeamOut, PlayerOut
from ..scoring_engine import overs_str, compute_live_metrics, recent_balls
from ..websocket_manager import manager

router = APIRouter(prefix="/api/public", tags=["public"])


def _match_out(m: Match) -> MatchOut:
    return MatchOut.model_validate(m)


def build_match_centre(db: Session, match_id: int) -> MatchCentre:
    m = db.execute(
        select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).where(Match.id == match_id)
    ).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")

    innings_rows = db.execute(select(Innings).where(Innings.match_id == match_id).order_by(Innings.innings_no.asc())).scalars().all()
    innings_out = []
    for inn in innings_rows:
        bat_team = db.get(Team, inn.batting_team_id)
        bowl_team = db.get(Team, inn.bowling_team_id)
        batting_rows = db.execute(select(BattingScore).where(BattingScore.innings_id == inn.id).order_by(BattingScore.batting_position.asc())).scalars().all()
        bowling_rows = db.execute(select(BowlingScore).where(BowlingScore.innings_id == inn.id)).scalars().all()
        batting = []
        for b in batting_rows:
            p = db.get(Player, b.player_id)
            sr = round((b.runs / b.balls * 100), 2) if b.balls else 0.0
            batting.append(ScorecardBatting(
                player_id=b.player_id, player_name=p.name if p else "Unknown",
                runs=b.runs, balls=b.balls, fours=b.fours, sixes=b.sixes,
                is_out=b.is_out, dismissal_text=b.dismissal_text, strike_rate=sr
            ))
        bowling = []
        for bw in bowling_rows:
            p = db.get(Player, bw.player_id)
            overs = overs_str(bw.balls_bowled)
            overs_f = bw.balls_bowled / 6 if bw.balls_bowled else 0
            econ = round((bw.runs_conceded / overs_f), 2) if overs_f else 0.0
            bowling.append(ScorecardBowling(
                player_id=bw.player_id, player_name=p.name if p else "Unknown",
                overs=overs, balls_bowled=bw.balls_bowled, runs_conceded=bw.runs_conceded,
                wickets=bw.wickets, economy=econ
            ))
        innings_out.append(InningsOut(
            id=inn.id, innings_no=inn.innings_no, batting_team_id=inn.batting_team_id, bowling_team_id=inn.bowling_team_id,
            batting_team_name=bat_team.name if bat_team else "", bowling_team_name=bowl_team.name if bowl_team else "",
            runs=inn.runs, wickets=inn.wickets, overs=overs_str(inn.overs_balls), overs_balls=inn.overs_balls,
            extras_total=inn.extras_total, extras_wides=inn.extras_wides, extras_noballs=inn.extras_noballs,
            extras_byes=inn.extras_byes, extras_legbyes=inn.extras_legbyes, target=inn.target, is_completed=inn.is_completed,
            batting=batting, bowling=bowling
        ))

    metrics = compute_live_metrics(db, m)
    current_inn = next((i for i in innings_rows if i.innings_no == m.current_innings_no), None)
    recents = recent_balls(db, current_inn) if current_inn else []
    return MatchCentre(
        match=_match_out(m),
        innings=innings_out,
        current_run_rate=metrics["crr"],
        required_run_rate=metrics["rrr"],
        target=metrics["target"],
        recent_balls=recents,
        active_over_rule=metrics.get("active_over_rule"),
    )


@router.get("/matches")
def list_matches(status: str | None = None, limit: int = 30, db: Session = Depends(get_db)):
    stmt = select(Match).options(joinedload(Match.team_a), joinedload(Match.team_b)).order_by(desc(Match.start_time), desc(Match.id))
    if status:
        stmt = stmt.where(Match.status == MatchStatus(status))
    rows = db.execute(stmt.limit(limit)).scalars().unique().all()
    out = []
    for m in rows:
        inn = db.execute(select(Innings).where(Innings.match_id == m.id).order_by(Innings.innings_no.desc(), Innings.id.desc())).scalars().first()
        out.append({
            "id": m.id,
            "status": m.status,
            "tournament_id": m.tournament_id,
            "venue": m.venue,
            "start_time": m.start_time.isoformat() if m.start_time else None,
            "overs_limit": m.overs_limit,
            "result_text": m.result_text,
            "team_a": {"id": m.team_a.id, "name": m.team_a.name, "short_name": m.team_a.short_name, "logo_url": m.team_a.logo_url},
            "team_b": {"id": m.team_b.id, "name": m.team_b.name, "short_name": m.team_b.short_name, "logo_url": m.team_b.logo_url},
            "score_summary": f"{inn.runs}/{inn.wickets} ({overs_str(inn.overs_balls)})" if inn else None,
            "current_innings_no": m.current_innings_no,
        })
    return out


@router.get("/live")
def live_matches(db: Session = Depends(get_db)):
    return list_matches(status="live", db=db)


@router.get("/matches/{match_id}")
def get_match(match_id: int, db: Session = Depends(get_db)):
    return build_match_centre(db, match_id).model_dump(mode="json")


@router.get("/tournaments")
def list_tournaments(db: Session = Depends(get_db)):
    rows = db.execute(select(Tournament).order_by(Tournament.id.desc())).scalars().all()
    return [TournamentOut.model_validate(t).model_dump() for t in rows]


@router.get("/tournaments/{tournament_id}")
def get_tournament(tournament_id: int, db: Session = Depends(get_db)):
    t = db.get(Tournament, tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    teams = []
    for tt in db.execute(select(TournamentTeam).where(TournamentTeam.tournament_id == t.id)).scalars().all():
        team = db.get(Team, tt.team_id)
        if team:
            teams.append({"id": team.id, "name": team.name, "short_name": team.short_name, "logo_url": team.logo_url})
    matches = list_matches(db=db)
    matches = [m for m in matches if m["tournament_id"] == t.id]
    return {"tournament": TournamentOut.model_validate(t).model_dump(), "teams": teams, "matches": matches}


@router.get("/tournaments/{tournament_id}/points")
def tournament_points(tournament_id: int, db: Session = Depends(get_db)):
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
        ).model_dump())
    out.sort(key=lambda x: (-x["points"], -x["net_run_rate"], -x["runs_for"]))
    return out


@router.get("/teams")
def list_teams(db: Session = Depends(get_db)):
    rows = db.execute(select(Team).order_by(Team.name)).scalars().all()
    return [TeamOut.model_validate(t).model_dump() for t in rows]


@router.get("/teams/{team_id}")
def get_team(team_id: int, db: Session = Depends(get_db)):
    t = db.get(Team, team_id)
    if not t:
        raise HTTPException(status_code=404, detail="Team not found")
    players = db.execute(select(Player).where(Player.team_id == team_id, Player.is_active == True).order_by(Player.name)).scalars().all()  # noqa: E712
    return {
        "team": TeamOut.model_validate(t).model_dump(),
        "players": [PlayerOut.model_validate(p).model_dump() for p in players]
    }


@router.websocket("/ws/matches/{match_id}")
async def ws_match(websocket: WebSocket, match_id: int):
    await manager.connect(match_id, websocket)
    try:
        # send initial snapshot
        db = SessionLocal()
        try:
            data = build_match_centre(db, match_id).model_dump(mode="json")
            await websocket.send_json({"type": "match_update", "data": data})
        finally:
            db.close()
        while True:
            # keep alive; client may send pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(match_id, websocket)
    except Exception:
        manager.disconnect(match_id, websocket)
