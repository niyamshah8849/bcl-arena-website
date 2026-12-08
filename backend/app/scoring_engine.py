from __future__ import annotations
from dataclasses import dataclass
from sqlalchemy.orm import Session
from sqlalchemy import select, delete
from fastapi import HTTPException
import json
from .models import (
    Match, Innings, Delivery, BattingScore, BowlingScore, Player, Team,
    MatchStatus, ExtraType, TournamentTeam
)


def overs_str(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def legal_ball(extra_type: ExtraType) -> bool:
    # Wide/no-ball/dead-ball are not counted as legal balls in the over.
    return extra_type not in (ExtraType.wide, ExtraType.noball, ExtraType.deadball)


def delivery_total_runs(d: Delivery) -> int:
    return (d.runs_off_bat or 0) + (d.extra_runs or 0)


def _delivery_team_runs(d: Delivery) -> int:
    """Legacy helper (not used by current rule-marker engine)."""
    return (d.runs_off_bat or 0) + (d.extra_runs or 0)


def _get_match_or_404(db: Session, match_id: int) -> Match:
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    return match


def _get_innings(db: Session, match_id: int, innings_no: int) -> Innings:
    inn = db.execute(
        select(Innings).where(Innings.match_id == match_id, Innings.innings_no == innings_no)
    ).scalar_one_or_none()
    if not inn:
        raise HTTPException(status_code=404, detail=f"Innings {innings_no} not found")
    return inn


def ensure_innings(db: Session, match: Match) -> Innings:
    """Ensure current innings exists. Assumes match has batting_first_team_id set."""
    if not match.batting_first_team_id:
        raise HTTPException(status_code=400, detail="Set toss/batting first before scoring.")
    inn = db.execute(
        select(Innings).where(Innings.match_id == match.id, Innings.innings_no == match.current_innings_no)
    ).scalar_one_or_none()
    if inn:
        return inn

    if match.current_innings_no == 1:
        batting_team_id = match.batting_first_team_id
        bowling_team_id = match.team_b_id if match.team_a_id == batting_team_id else match.team_a_id
        target = None
    else:
        first = _get_innings(db, match.id, 1)
        batting_team_id = first.bowling_team_id
        bowling_team_id = first.batting_team_id
        target = first.runs + 1

    inn = Innings(
        match_id=match.id,
        innings_no=match.current_innings_no,
        batting_team_id=batting_team_id,
        bowling_team_id=bowling_team_id,
        target=target,
    )
    db.add(inn)
    db.flush()
    return inn


def _get_or_create_batting(db: Session, innings_id: int, player_id: int) -> BattingScore:
    row = db.execute(
        select(BattingScore).where(BattingScore.innings_id == innings_id, BattingScore.player_id == player_id)
    ).scalar_one_or_none()
    if row:
        return row
    # batting position = current count + 1
    count = len(db.execute(select(BattingScore).where(BattingScore.innings_id == innings_id)).scalars().all())
    row = BattingScore(innings_id=innings_id, player_id=player_id, batting_position=count + 1)
    db.add(row)
    db.flush()
    return row


def _get_or_create_bowling(db: Session, innings_id: int, player_id: int) -> BowlingScore:
    row = db.execute(
        select(BowlingScore).where(BowlingScore.innings_id == innings_id, BowlingScore.player_id == player_id)
    ).scalar_one_or_none()
    if row:
        return row
    row = BowlingScore(innings_id=innings_id, player_id=player_id)
    db.add(row)
    db.flush()
    return row


def rebuild_innings(db: Session, match: Match, innings: Innings) -> None:
    """Recalculate innings totals and scorecards from deliveries (source of truth)."""
    # clear scorecards
    db.execute(delete(BattingScore).where(BattingScore.innings_id == innings.id))
    db.execute(delete(BowlingScore).where(BowlingScore.innings_id == innings.id))
    db.flush()

    deliveries = db.execute(
        select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.asc())
    ).scalars().all()

    runs = wickets = legal_balls = 0
    wides = noballs = byes = legbyes = 0
    batters: dict[int, BattingScore] = {}
    bowlers: dict[int, BowlingScore] = {}
    active_over_rule: str | None = None
    active_over_start_balls: int | None = None
    active_over_runs = 0
    active_over_wickets = 0
    active_over_wicket_penalty = 0
    target_hour_start_balls: int | None = None
    target_hour_target_runs: int | None = None
    target_hour_runs = 0

    def bat(pid: int) -> BattingScore:
        if pid not in batters:
            row = BattingScore(innings_id=innings.id, player_id=pid, batting_position=len(batters) + 1)
            db.add(row)
            db.flush()
            batters[pid] = row
        return batters[pid]

    def bowl(pid: int) -> BowlingScore:
        if pid not in bowlers:
            row = BowlingScore(innings_id=innings.id, player_id=pid)
            db.add(row)
            db.flush()
            bowlers[pid] = row
        return bowlers[pid]

    def parse_rule(text: str | None):
        if not text:
            return None
        raw = text.strip()
        if raw.upper().startswith("BCL_RULE:"):
            try:
                return json.loads(raw[len("BCL_RULE:"):])
            except Exception:
                return None
        return None

    def close_active_over():
        nonlocal active_over_rule, active_over_start_balls, active_over_runs, active_over_wickets, runs, target_hour_runs
        if active_over_rule == "MAGIC_OVER":
            # Magic over runs are applied immediately (doubled per ball). Nothing to settle here.
            pass
        if active_over_rule == "TARGET_HOUR":
            # Base runs were NOT added during target over.
            target = target_hour_target_runs or 0
            if target > 0 and target_hour_runs >= target:
                runs += (target_hour_runs * 2)  # achieved => double
            # not achieved => add nothing (no runs counted), and no minus runs in this over
        active_over_rule = None
        active_over_start_balls = None
        active_over_runs = 0
        active_over_wickets = 0
        target_hour_runs = 0

    for d in deliveries:
        rule = parse_rule(d.commentary)
        if rule and rule.get("type") == "OVER_RULE_START":
            # close previous active rule (if any) before starting a new one
            close_active_over()
            active_over_rule = str(rule.get("mode") or "").upper()
            active_over_start_balls = legal_balls
            active_over_runs = 0
            active_over_wickets = 0
            if active_over_rule == "TARGET_HOUR":
                target_hour_start_balls = legal_balls
                try:
                    target_hour_target_runs = int(rule.get("target_runs") or 0)
                except Exception:
                    target_hour_target_runs = 0
                target_hour_runs = 0
            continue

        is_legal = legal_ball(d.extra_type)
        base_total = (d.runs_off_bat or 0) + (d.extra_runs or 0)

        # determine whether this delivery belongs to the active 6-legal-ball window
        belongs_to_active = False
        if active_over_rule in ("POWER_OVER", "MAGIC_OVER", "TARGET_HOUR") and active_over_start_balls is not None:
            legal_after = (legal_balls + 1) if is_legal else legal_balls
            belongs_to_active = legal_after <= (active_over_start_balls + 6)

        # Apply run effects
        if active_over_rule == "MAGIC_OVER" and belongs_to_active:
            # Double runs in this over immediately.
            runs += base_total * 2
        elif active_over_rule == "TARGET_HOUR" and belongs_to_active:
            # Defer base runs; counted at close_active_over() based on target.
            pass
        else:
            runs += base_total

        if is_legal:
            legal_balls += 1

        if belongs_to_active:
            active_over_runs += base_total
            if active_over_rule == "TARGET_HOUR":
                target_hour_runs += base_total

        if d.extra_type == ExtraType.wide:
            wides += d.extra_runs or 0
        elif d.extra_type == ExtraType.noball:
            noballs += d.extra_runs or 0
        elif d.extra_type == ExtraType.bye:
            byes += d.extra_runs or 0
        elif d.extra_type == ExtraType.legbye:
            legbyes += d.extra_runs or 0
        elif d.extra_type == ExtraType.deadball:
            # Dead ball: not counted as legal delivery; no runs/extras added to total by default.
            pass

        if d.batsman_id:
            b = bat(d.batsman_id)
            # balls faced: legal deliveries + noballs count as faced, wides/dead balls do not
            if d.extra_type not in (ExtraType.wide, ExtraType.deadball):
                b.balls += 1
            # runs off bat count for none and noball
            if d.extra_type in (ExtraType.none, ExtraType.noball):
                bat_runs = d.runs_off_bat or 0
                if active_over_rule == "MAGIC_OVER" and belongs_to_active:
                    bat_runs *= 2
                elif active_over_rule == "TARGET_HOUR" and belongs_to_active:
                    # Target over: do not credit batsman until over result is settled (simple local rule)
                    bat_runs = 0
                b.runs += bat_runs
                if (d.runs_off_bat or 0) == 4:
                    b.fours += 1
                if (d.runs_off_bat or 0) == 6:
                    b.sixes += 1
        if d.non_striker_id:
            bat(d.non_striker_id)  # ensure exists

        if d.bowler_id:
            bw = bowl(d.bowler_id)
            if is_legal:
                bw.balls_bowled += 1
            # bowler concedes wides/noballs + runs off bat on noball? standard: wides+noball extras+bat runs off noball; byes/legbyes don't count against bowler
            conceded = 0
            if d.extra_type == ExtraType.wide:
                conceded = d.extra_runs or 0
                bw.wides += d.extra_runs or 0
            elif d.extra_type == ExtraType.noball:
                conceded = (d.extra_runs or 0) + (d.runs_off_bat or 0)
                bw.noballs += d.extra_runs or 0
            elif d.extra_type in (ExtraType.bye, ExtraType.legbye):
                conceded = 0
            else:
                conceded = d.runs_off_bat or 0

            if active_over_rule == "MAGIC_OVER" and belongs_to_active:
                conceded *= 2
            elif active_over_rule == "TARGET_HOUR" and belongs_to_active:
                conceded = 0  # settled at over close (and only if target achieved)
            bw.runs_conceded += conceded
            if d.is_wicket and d.wicket_type not in ("run out", "retired hurt", "obstructing the field"):
                # run out is usually not credited to bowler; keep simple
                bw.wickets += 1

        if d.is_wicket:
            wickets += 1
            dismissed_id = d.dismissed_player_id or d.batsman_id
            if dismissed_id:
                db_row = bat(dismissed_id)
                db_row.is_out = True
                db_row.dismissal_text = _dismissal_text(db, d)
            # Wicket penalty: in Magic over -5 from total when striker/non-striker gets out.
            # In Target hour: no minus run in this over (per local rule).
            if active_over_rule == "MAGIC_OVER" and belongs_to_active:
                runs -= 5

        # close active over when 6 legal balls completed
        if active_over_rule and active_over_start_balls is not None and legal_balls >= (active_over_start_balls + 6) and is_legal:
            close_active_over()

    # If innings ended mid-over (all out / innings complete) close any active rule window
    if active_over_rule and active_over_start_balls is not None:
        close_active_over()

    innings.runs = runs
    innings.wickets = wickets
    innings.overs_balls = legal_balls
    innings.extras_wides = wides
    innings.extras_noballs = noballs
    innings.extras_byes = byes
    innings.extras_legbyes = legbyes
    innings.extras_total = wides + noballs + byes + legbyes

    # completion/target logic
    overs_limit_balls = match.overs_limit * 6
    innings_complete = False
    if wickets >= 10 or legal_balls >= overs_limit_balls:
        innings_complete = True
    if innings.innings_no == 2 and innings.target is not None and runs >= innings.target:
        innings_complete = True
    innings.is_completed = innings_complete

    # set target for second innings when first completes
    if innings.innings_no == 1 and innings.is_completed:
        second = db.execute(
            select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 2)
        ).scalar_one_or_none()
        if second and second.target is None:
            second.target = runs + 1

    db.flush()


def _dismissal_text(db: Session, d: Delivery) -> str:
    wt = (d.wicket_type or "out").strip().lower()
    bowler_name = db.get(Player, d.bowler_id).name if d.bowler_id and db.get(Player, d.bowler_id) else None
    fielder = d.fielder_name
    if wt == "bowled":
        return f"b {bowler_name}" if bowler_name else "bowled"
    if wt == "lbw":
        return f"lbw b {bowler_name}" if bowler_name else "lbw"
    if wt == "caught":
        if fielder and bowler_name:
            return f"c {fielder} b {bowler_name}"
        if bowler_name:
            return f"c & b {bowler_name}"
        return "caught"
    if wt == "run out":
        return f"run out ({fielder})" if fielder else "run out"
    if wt == "stumped":
        if fielder and bowler_name:
            return f"st {fielder} b {bowler_name}"
        return "stumped"
    if wt == "hit wicket":
        return f"hit wicket b {bowler_name}" if bowler_name else "hit wicket"
    return wt


def _recalc_match_status(db: Session, match: Match) -> None:
    inn1 = db.execute(select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 1)).scalar_one_or_none()
    inn2 = db.execute(select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 2)).scalar_one_or_none()

    # mark live if any deliveries and not completed/abandoned
    has_balls = False
    if inn1:
        has_balls = has_balls or (db.query(Delivery).filter(Delivery.innings_id == inn1.id).count() > 0)
    if inn2:
        has_balls = has_balls or (db.query(Delivery).filter(Delivery.innings_id == inn2.id).count() > 0)
    if has_balls and match.status == MatchStatus.scheduled:
        match.status = MatchStatus.live

    if inn1 and inn1.is_completed and match.current_innings_no == 1:
        # move to innings 2
        match.current_innings_no = 2
        ensure_innings(db, match)
        inn2 = db.execute(select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 2)).scalar_one_or_none()
        if inn2 and inn2.target is None:
            inn2.target = inn1.runs + 1

    # determine result
    if inn2 and inn2.is_completed:
        match.status = MatchStatus.completed
        batting2 = inn2.batting_team_id
        batting1 = inn1.batting_team_id if inn1 else None
        if inn2.runs >= (inn2.target or 0):
            match.winner_team_id = batting2
            wickets_left = 10 - inn2.wickets
            team = db.get(Team, batting2)
            match.result_text = f"{team.name} won by {wickets_left} wicket{'s' if wickets_left != 1 else ''}"
        elif inn1 and inn2.runs < inn1.runs:
            match.winner_team_id = batting1
            runs_margin = inn1.runs - inn2.runs
            team = db.get(Team, batting1)
            match.result_text = f"{team.name} won by {runs_margin} run{'s' if runs_margin != 1 else ''}"
        else:
            match.winner_team_id = None
            match.result_text = "Match tied"
        update_points_for_match(db, match)
    elif inn1 and inn1.is_completed and inn2 is None:
        # first innings just completed; stay live awaiting 2nd
        match.status = MatchStatus.live

    db.flush()


def update_points_for_match(db: Session, match: Match) -> None:
    """Rebuild tournament standings from completed matches (win=2, tie/no result=1)."""
    if not match.tournament_id:
        return
    t_id = match.tournament_id
    rows = db.execute(select(TournamentTeam).where(TournamentTeam.tournament_id == t_id)).scalars().all()
    by_team = {r.team_id: r for r in rows}

    for r in rows:
        r.played = r.won = r.lost = r.tied = r.no_result = r.points = 0
        r.runs_for = r.runs_against = r.overs_faced_balls = r.overs_bowled_balls = 0
        r.net_run_rate = 0.0

    matches = db.execute(
        select(Match).where(Match.tournament_id == t_id, Match.status == MatchStatus.completed)
    ).scalars().all()

    for m in matches:
        inn1 = db.execute(select(Innings).where(Innings.match_id == m.id, Innings.innings_no == 1)).scalar_one_or_none()
        inn2 = db.execute(select(Innings).where(Innings.match_id == m.id, Innings.innings_no == 2)).scalar_one_or_none()
        if not inn1 or not inn2:
            continue
        a = by_team.get(inn1.batting_team_id)
        b = by_team.get(inn2.batting_team_id)
        if not a or not b:
            continue
        a.played += 1
        b.played += 1
        # NRR: if all out before overs limit, use full allotted overs
        limit_balls = m.overs_limit * 6
        a_balls = limit_balls if inn1.wickets >= 10 and inn1.overs_balls < limit_balls else max(inn1.overs_balls, 1)
        b_balls = limit_balls if inn2.wickets >= 10 and inn2.overs_balls < limit_balls else max(inn2.overs_balls, 1)
        a.runs_for += inn1.runs
        a.overs_faced_balls += a_balls
        a.runs_against += inn2.runs
        a.overs_bowled_balls += b_balls
        b.runs_for += inn2.runs
        b.overs_faced_balls += b_balls
        b.runs_against += inn1.runs
        b.overs_bowled_balls += a_balls
        if m.winner_team_id == a.team_id:
            a.won += 1
            a.points += 2
            b.lost += 1
        elif m.winner_team_id == b.team_id:
            b.won += 1
            b.points += 2
            a.lost += 1
        else:
            a.tied += 1
            b.tied += 1
            a.points += 1
            b.points += 1

    for r in rows:
        overs_for = r.overs_faced_balls / 6 if r.overs_faced_balls else 0
        overs_against = r.overs_bowled_balls / 6 if r.overs_bowled_balls else 0
        rr_for = (r.runs_for / overs_for) if overs_for else 0
        rr_against = (r.runs_against / overs_against) if overs_against else 0
        r.net_run_rate = round(rr_for - rr_against, 3)
    db.flush()


def record_delivery(db: Session, match_id: int, payload) -> Match:
    match = _get_match_or_404(db, match_id)
    if match.status == MatchStatus.completed:
        raise HTTPException(status_code=400, detail="Match is already completed. Use manual correction/reopen if needed.")
    if match.status == MatchStatus.abandoned:
        raise HTTPException(status_code=400, detail="Match is abandoned.")
    if not match.batting_first_team_id:
        raise HTTPException(status_code=400, detail="Set toss and batting order before scoring.")

    match.status = MatchStatus.live
    innings = ensure_innings(db, match)
    if payload.innings_no != innings.innings_no:
        raise HTTPException(status_code=400, detail=f"Current innings is {innings.innings_no}.")

    # determine next seq and over/ball position based on existing deliveries
    existing = db.execute(select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.asc())).scalars().all()
    seq = len(existing) + 1
    legal_balls = sum(1 for d in existing if legal_ball(d.extra_type))
    over_no = legal_balls // 6
    ball_in_over = (legal_balls % 6) + 1  # the legal-ball count this ball will be (for legal) / current within over display

    # normalize extra runs
    extra_runs = payload.extra_runs
    if payload.extra_type in (ExtraType.wide, ExtraType.noball) and extra_runs == 0:
        extra_runs = 1
    if payload.extra_type == ExtraType.none:
        extra_runs = 0
    if payload.extra_type in (ExtraType.bye, ExtraType.legbye) and extra_runs == 0:
        extra_runs = 0
    if payload.extra_type == ExtraType.deadball:
        # Dead ball is not counted as a legal ball and does not add runs in this local scoring flow.
        extra_runs = 0

    # Free-hit rule (basic local): after a no-ball, next ball is a free hit.
    prev = existing[-1] if existing else None
    was_free_hit = bool(getattr(prev, "is_free_hit", False)) if prev else False
    is_free_hit_delivery = bool(payload.is_free_hit) or (prev.extra_type == ExtraType.noball if prev else False)

    # On a free hit delivery, only run out is allowed (basic enforcement)
    is_wicket = payload.is_wicket
    wicket_type = payload.wicket_type
    dismissed_player_id = payload.dismissed_player_id
    fielder_name = payload.fielder_name
    if is_free_hit_delivery and is_wicket:
        wt = (wicket_type or "").strip().lower()
        if wt != "run out":
            is_wicket = False
            wicket_type = None
            dismissed_player_id = None
            fielder_name = None

    d = Delivery(
        innings_id=innings.id,
        seq=seq,
        over_no=over_no,
        ball_in_over=ball_in_over if legal_ball(payload.extra_type) else (legal_balls % 6) + 1,
        batsman_id=payload.batsman_id,
        non_striker_id=payload.non_striker_id,
        bowler_id=payload.bowler_id,
        runs_off_bat=payload.runs_off_bat if payload.extra_type in (ExtraType.none, ExtraType.noball) else 0,
        extra_type=payload.extra_type,
        extra_runs=extra_runs,
        is_wicket=is_wicket,
        wicket_type=wicket_type,
        dismissed_player_id=dismissed_player_id,
        fielder_name=fielder_name,
        commentary=payload.commentary,
        is_free_hit=is_free_hit_delivery,
    )
    db.add(d)
    db.flush()

    rebuild_innings(db, match, innings)
    _recalc_match_status(db, match)
    return match


def undo_last_delivery(db: Session, match_id: int) -> Match:
    match = _get_match_or_404(db, match_id)
    innings = db.execute(
        select(Innings).where(Innings.match_id == match.id, Innings.innings_no == match.current_innings_no)
    ).scalar_one_or_none()
    if not innings:
        # try last innings
        innings = db.execute(select(Innings).where(Innings.match_id == match.id).order_by(Innings.innings_no.desc())).scalar_one_or_none()
    if not innings:
        raise HTTPException(status_code=400, detail="No innings to undo.")
    last = db.execute(
        select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.desc())
    ).scalars().first()
    if not last:
        # if current innings empty but is 2, switch back to 1
        if match.current_innings_no == 2:
            db.delete(innings)
            match.current_innings_no = 1
            match.status = MatchStatus.live
            inn1 = _get_innings(db, match.id, 1)
            inn1.is_completed = False
            rebuild_innings(db, match, inn1)
            _recalc_match_status(db, match)
            return match
        raise HTTPException(status_code=400, detail="No deliveries to undo.")
    db.delete(last)
    db.flush()
    # resequence
    remaining = db.execute(select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.asc())).scalars().all()
    for i, row in enumerate(remaining, start=1):
        row.seq = i
    db.flush()
    rebuild_innings(db, match, innings)
    # if innings 2 was reset, keep status sensible
    if match.status == MatchStatus.completed:
        # rebuild may recompute; but if we undid from completed, re-evaluate
        pass
    match.winner_team_id = None
    match.result_text = None
    if match.status == MatchStatus.completed:
        match.status = MatchStatus.live
    # recompute match status from scratch
    # reset innings 2 completion/target if needed
    inn2 = db.execute(select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 2)).scalar_one_or_none()
    inn1 = db.execute(select(Innings).where(Innings.match_id == match.id, Innings.innings_no == 1)).scalar_one_or_none()
    if inn2:
        rebuild_innings(db, match, inn2)
    if inn1:
        rebuild_innings(db, match, inn1)
    # if innings1 no longer completed, remove innings2 if empty and move back
    if inn1 and not inn1.is_completed:
        if inn2:
            has2 = db.query(Delivery).filter(Delivery.innings_id == inn2.id).count() > 0
            if not has2:
                db.delete(inn2)
                db.flush()
        match.current_innings_no = 1
        match.status = MatchStatus.live
        match.winner_team_id = None
        match.result_text = None
    _recalc_match_status(db, match)
    # if points were affected, recompute
    if match.tournament_id:
        # also clear winner if not completed
        if match.status != MatchStatus.completed:
            match.winner_team_id = None
            match.result_text = None
        update_points_for_match(db, match)
    return match


def compute_live_metrics(db: Session, match: Match) -> dict:
    inn = db.execute(
        select(Innings).where(Innings.match_id == match.id, Innings.innings_no == match.current_innings_no)
    ).scalar_one_or_none()
    if not inn:
        return {"crr": None, "rrr": None, "target": None, "active_over_rule": None}
    overs_f = inn.overs_balls / 6 if inn.overs_balls else 0
    crr = round(inn.runs / overs_f, 2) if overs_f > 0 else None
    rrr = None
    target = inn.target
    if inn.innings_no == 2 and target is not None and not inn.is_completed:
        balls_remaining = (match.overs_limit * 6) - inn.overs_balls
        runs_needed = target - inn.runs
        if balls_remaining > 0:
            rrr = round(runs_needed / (balls_remaining / 6), 2)
        else:
            rrr = None

    # Active over rule (current over window), derived from markers
    active_over_rule = None
    deliveries = db.execute(select(Delivery).where(Delivery.innings_id == inn.id).order_by(Delivery.seq.asc())).scalars().all()
    legal_balls = 0
    current_rule = None
    current_rule_start = None
    for d in deliveries:
        if (d.commentary or "").startswith("BCL_RULE:"):
            try:
                payload = json.loads((d.commentary or "")[len("BCL_RULE:"):])
                if payload.get("type") == "OVER_RULE_START":
                    current_rule = payload
                    current_rule_start = legal_balls
            except Exception:
                pass
            continue
        if legal_ball(d.extra_type):
            legal_balls += 1
            if current_rule_start is not None and legal_balls >= current_rule_start + 6:
                current_rule = None
                current_rule_start = None
    if current_rule and current_rule_start is not None:
        # active only if we are still inside that 6-ball window
        if legal_balls < current_rule_start + 6:
            active_over_rule = {
                "mode": current_rule.get("mode"),
                "target_runs": current_rule.get("target_runs"),
                "over_no": (current_rule_start // 6) + 1,
            }
    return {"crr": crr, "rrr": rrr, "target": target, "active_over_rule": active_over_rule}


def recent_balls(db: Session, innings: Innings, limit: int = 12) -> list[str]:
    rows = db.execute(
        select(Delivery).where(Delivery.innings_id == innings.id).order_by(Delivery.seq.desc()).limit(limit * 2)
    ).scalars().all()
    out = []
    for d in reversed(rows):
        if (d.commentary or "").startswith("BCL_RULE:"):
            continue
        if d.is_wicket:
            out.append("W")
        elif d.extra_type == ExtraType.wide:
            out.append(f"Wd{d.extra_runs}" if d.extra_runs != 1 else "Wd")
        elif d.extra_type == ExtraType.noball:
            out.append(f"Nb+{d.runs_off_bat}")
        elif d.extra_type == ExtraType.bye:
            out.append(f"B{d.extra_runs}")
        elif d.extra_type == ExtraType.legbye:
            out.append(f"Lb{d.extra_runs}")
        elif d.extra_type == ExtraType.deadball:
            out.append("Db")
        else:
            out.append(str(d.runs_off_bat))
    # keep only last `limit`
    return out[-limit:]
