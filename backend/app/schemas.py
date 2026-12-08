from datetime import datetime, date
from typing import Optional, List, Literal
from pydantic import BaseModel, Field
from .models import MatchStatus, TossDecision, ExtraType


# ---------- Auth ----------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin_name: str
    email: str


class LoginRequest(BaseModel):
    email: str
    password: str


class AdminOut(BaseModel):
    id: int
    name: str
    email: str
    is_owner: bool

    class Config:
        from_attributes = True


# ---------- Teams / Players ----------
class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    short_name: str = Field(min_length=2, max_length=20)
    logo_url: Optional[str] = None
    city: Optional[str] = None


class TeamOut(BaseModel):
    id: int
    name: str
    short_name: str
    logo_url: Optional[str] = None
    city: Optional[str] = None

    class Config:
        from_attributes = True


class PlayerCreate(BaseModel):
    team_id: int
    name: str = Field(min_length=2, max_length=120)
    role: Optional[str] = None
    batting_style: Optional[str] = None
    bowling_style: Optional[str] = None
    jersey_number: Optional[int] = None
    photo_url: Optional[str] = None


class PlayerOut(BaseModel):
    id: int
    team_id: int
    name: str
    role: Optional[str] = None
    batting_style: Optional[str] = None
    bowling_style: Optional[str] = None
    jersey_number: Optional[int] = None
    photo_url: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True


# ---------- Tournaments ----------
class TournamentCreate(BaseModel):
    name: str
    season: Optional[str] = None
    format: Optional[str] = "T20"
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    venue: Optional[str] = None
    logo_url: Optional[str] = None
    status: str = "upcoming"
    team_ids: List[int] = []


class TournamentOut(BaseModel):
    id: int
    name: str
    season: Optional[str] = None
    format: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    venue: Optional[str] = None
    logo_url: Optional[str] = None
    status: str

    class Config:
        from_attributes = True


class PointsRow(BaseModel):
    team_id: int
    team_name: str
    short_name: str
    played: int
    won: int
    lost: int
    tied: int
    no_result: int
    points: int
    net_run_rate: float
    runs_for: int
    runs_against: int


# ---------- Matches ----------
class MatchCreate(BaseModel):
    tournament_id: Optional[int] = None
    team_a_id: int
    team_b_id: int
    venue: Optional[str] = None
    start_time: Optional[datetime] = None
    overs_limit: int = 20


class TossUpdate(BaseModel):
    toss_winner_team_id: int
    toss_decision: TossDecision
    batting_first_team_id: int
    striker_id: Optional[int] = None
    non_striker_id: Optional[int] = None
    opening_bowler_id: Optional[int] = None


class MatchOut(BaseModel):
    id: int
    tournament_id: Optional[int] = None
    team_a_id: int
    team_b_id: int
    venue: Optional[str] = None
    start_time: Optional[datetime] = None
    overs_limit: int
    status: MatchStatus
    toss_winner_team_id: Optional[int] = None
    toss_decision: Optional[TossDecision] = None
    batting_first_team_id: Optional[int] = None
    current_innings_no: int
    result_text: Optional[str] = None
    winner_team_id: Optional[int] = None
    team_a: TeamOut
    team_b: TeamOut

    class Config:
        from_attributes = True


class MatchManualUpdate(BaseModel):
    status: Optional[MatchStatus] = None
    result_text: Optional[str] = None
    winner_team_id: Optional[int] = None
    manual_score_note: Optional[str] = None
    overs_limit: Optional[int] = Field(default=None, ge=1, le=90)
    current_over_mode: Optional[Literal['normal','power','magic','target']] = None
    current_over_target: Optional[int] = Field(default=None, ge=1, le=100)


# ---------- Scoring ----------
class DeliveryCreate(BaseModel):
    innings_no: int = Field(ge=1, le=2)
    batsman_id: Optional[int] = None
    non_striker_id: Optional[int] = None
    bowler_id: Optional[int] = None
    runs_off_bat: int = Field(default=0, ge=0, le=10)
    extra_type: ExtraType = ExtraType.none
    extra_runs: int = Field(default=0, ge=0, le=7)
    is_wicket: bool = False
    wicket_type: Optional[str] = None
    dismissed_player_id: Optional[int] = None
    fielder_name: Optional[str] = None
    commentary: Optional[str] = None
    new_batsman_id: Optional[int] = None  # for next ball after wicket (convenience)
    is_free_hit: bool = False
    over_mode: Literal['normal','power','magic','target'] = 'normal'
    over_target: Optional[int] = Field(default=None, ge=1, le=100)


class DeliveryOut(BaseModel):
    id: int
    seq: int
    over_no: int
    ball_in_over: int
    batsman_id: Optional[int]
    non_striker_id: Optional[int]
    bowler_id: Optional[int]
    runs_off_bat: int
    extra_type: ExtraType
    extra_runs: int
    is_wicket: bool
    wicket_type: Optional[str]
    dismissed_player_id: Optional[int]
    commentary: Optional[str]

    class Config:
        from_attributes = True


class ScorecardBatting(BaseModel):
    player_id: int
    player_name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    is_out: bool
    dismissal_text: Optional[str] = None
    strike_rate: float


class ScorecardBowling(BaseModel):
    player_id: int
    player_name: str
    overs: str
    balls_bowled: int
    runs_conceded: int
    wickets: int
    economy: float


class InningsOut(BaseModel):
    id: int
    innings_no: int
    batting_team_id: int
    bowling_team_id: int
    batting_team_name: str
    bowling_team_name: str
    runs: int
    wickets: int
    overs: str
    overs_balls: int
    extras_total: int
    extras_wides: int
    extras_noballs: int
    extras_byes: int
    extras_legbyes: int
    target: Optional[int] = None
    is_completed: bool
    batting: List[ScorecardBatting] = []
    bowling: List[ScorecardBowling] = []


class MatchCentre(BaseModel):
    match: MatchOut
    innings: List[InningsOut]
    current_run_rate: Optional[float] = None
    required_run_rate: Optional[float] = None
    target: Optional[int] = None
    recent_balls: List[str] = []
    active_over_rule: Optional[dict] = None
