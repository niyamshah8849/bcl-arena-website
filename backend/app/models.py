import enum
from datetime import datetime, date
from sqlalchemy import (
    String, Integer, Boolean, DateTime, Date, ForeignKey, Text, Float, Enum, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


class MatchStatus(str, enum.Enum):
    scheduled = "scheduled"
    live = "live"
    completed = "completed"
    abandoned = "abandoned"


class TossDecision(str, enum.Enum):
    bat = "bat"
    bowl = "bowl"


class ExtraType(str, enum.Enum):
    none = "none"
    wide = "wide"
    noball = "noball"
    bye = "bye"
    legbye = "legbye"
    deadball = "deadball"


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_owner: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    short_name: Mapped[str] = mapped_column(String(20))
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    players: Mapped[list["Player"]] = relationship(back_populates="team", cascade="all, delete-orphan")


class Player(Base):
    __tablename__ = "players"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    role: Mapped[str | None] = mapped_column(String(50), nullable=True)  # batsman, bowler, all-rounder, wicket-keeper
    batting_style: Mapped[str | None] = mapped_column(String(80), nullable=True)
    bowling_style: Mapped[str | None] = mapped_column(String(80), nullable=True)
    jersey_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    team: Mapped["Team"] = relationship(back_populates="players")


class Tournament(Base):
    __tablename__ = "tournaments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    season: Mapped[str | None] = mapped_column(String(50), nullable=True)
    format: Mapped[str | None] = mapped_column(String(50), nullable=True)  # T20, ODI, T10, Test, Custom
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="upcoming")  # upcoming, ongoing, completed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tournament_teams: Mapped[list["TournamentTeam"]] = relationship(back_populates="tournament", cascade="all, delete-orphan")
    matches: Mapped[list["Match"]] = relationship(back_populates="tournament")


class TournamentTeam(Base):
    __tablename__ = "tournament_teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)
    played: Mapped[int] = mapped_column(Integer, default=0)
    won: Mapped[int] = mapped_column(Integer, default=0)
    lost: Mapped[int] = mapped_column(Integer, default=0)
    tied: Mapped[int] = mapped_column(Integer, default=0)
    no_result: Mapped[int] = mapped_column(Integer, default=0)
    runs_for: Mapped[int] = mapped_column(Integer, default=0)
    overs_faced_balls: Mapped[int] = mapped_column(Integer, default=0)  # legal balls faced
    runs_against: Mapped[int] = mapped_column(Integer, default=0)
    overs_bowled_balls: Mapped[int] = mapped_column(Integer, default=0)  # legal balls bowled
    net_run_rate: Mapped[float] = mapped_column(Float, default=0.0)

    tournament: Mapped["Tournament"] = relationship(back_populates="tournament_teams")
    team: Mapped["Team"] = relationship()

    __table_args__ = (UniqueConstraint("tournament_id", "team_id", name="uq_tournament_team"),)


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int | None] = mapped_column(ForeignKey("tournaments.id", ondelete="SET NULL"), nullable=True, index=True)
    team_a_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    team_b_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    venue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    start_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    overs_limit: Mapped[int] = mapped_column(Integer, default=20)
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus), default=MatchStatus.scheduled, index=True)
    toss_winner_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    toss_decision: Mapped[TossDecision | None] = mapped_column(Enum(TossDecision), nullable=True)
    batting_first_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    current_innings_no: Mapped[int] = mapped_column(Integer, default=1)
    result_text: Mapped[str | None] = mapped_column(String(300), nullable=True)
    winner_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    manual_score_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_over_mode: Mapped[str] = mapped_column(String(20), default="normal")  # normal, power, magic, target
    current_over_target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tournament: Mapped["Tournament | None"] = relationship(back_populates="matches")
    team_a: Mapped["Team"] = relationship(foreign_keys=[team_a_id])
    team_b: Mapped["Team"] = relationship(foreign_keys=[team_b_id])
    toss_winner: Mapped["Team | None"] = relationship(foreign_keys=[toss_winner_team_id])
    batting_first_team: Mapped["Team | None"] = relationship(foreign_keys=[batting_first_team_id])
    winner_team: Mapped["Team | None"] = relationship(foreign_keys=[winner_team_id])
    innings: Mapped[list["Innings"]] = relationship(back_populates="match", cascade="all, delete-orphan", order_by="Innings.innings_no")


class Innings(Base):
    __tablename__ = "innings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    innings_no: Mapped[int] = mapped_column(Integer)  # 1 or 2
    batting_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    bowling_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    runs: Mapped[int] = mapped_column(Integer, default=0)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    overs_balls: Mapped[int] = mapped_column(Integer, default=0)  # legal balls bowled
    extras_wides: Mapped[int] = mapped_column(Integer, default=0)
    extras_noballs: Mapped[int] = mapped_column(Integer, default=0)
    extras_byes: Mapped[int] = mapped_column(Integer, default=0)
    extras_legbyes: Mapped[int] = mapped_column(Integer, default=0)
    extras_total: Mapped[int] = mapped_column(Integer, default=0)
    target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)

    match: Mapped["Match"] = relationship(back_populates="innings")
    batting_team: Mapped["Team"] = relationship(foreign_keys=[batting_team_id])
    bowling_team: Mapped["Team"] = relationship(foreign_keys=[bowling_team_id])
    deliveries: Mapped[list["Delivery"]] = relationship(back_populates="innings", cascade="all, delete-orphan", order_by="Delivery.seq")
    batting_scores: Mapped[list["BattingScore"]] = relationship(back_populates="innings", cascade="all, delete-orphan")
    bowling_scores: Mapped[list["BowlingScore"]] = relationship(back_populates="innings", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("match_id", "innings_no", name="uq_match_innings"),)


class Delivery(Base):
    __tablename__ = "deliveries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    innings_id: Mapped[int] = mapped_column(ForeignKey("innings.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, index=True)  # 1-based sequence within innings
    over_no: Mapped[int] = mapped_column(Integer)  # 0-based over number
    ball_in_over: Mapped[int] = mapped_column(Integer)  # 1-based legal ball in over at time of record
    batsman_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"), nullable=True)
    non_striker_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"), nullable=True)
    bowler_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"), nullable=True)
    runs_off_bat: Mapped[int] = mapped_column(Integer, default=0)
    extra_type: Mapped[ExtraType] = mapped_column(Enum(ExtraType), default=ExtraType.none)
    extra_runs: Mapped[int] = mapped_column(Integer, default=0)
    is_wicket: Mapped[bool] = mapped_column(Boolean, default=False)
    wicket_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    dismissed_player_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"), nullable=True)
    fielder_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commentary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_free_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    over_mode: Mapped[str] = mapped_column(String(20), default="normal")  # normal,power,magic,target
    over_target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    innings: Mapped["Innings"] = relationship(back_populates="deliveries")
    batsman: Mapped["Player | None"] = relationship(foreign_keys=[batsman_id])
    non_striker: Mapped["Player | None"] = relationship(foreign_keys=[non_striker_id])
    bowler: Mapped["Player | None"] = relationship(foreign_keys=[bowler_id])
    dismissed_player: Mapped["Player | None"] = relationship(foreign_keys=[dismissed_player_id])

    __table_args__ = (UniqueConstraint("innings_id", "seq", name="uq_innings_seq"),)


class BattingScore(Base):
    __tablename__ = "batting_scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    innings_id: Mapped[int] = mapped_column(ForeignKey("innings.id", ondelete="CASCADE"), index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), index=True)
    batting_position: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    balls: Mapped[int] = mapped_column(Integer, default=0)
    fours: Mapped[int] = mapped_column(Integer, default=0)
    sixes: Mapped[int] = mapped_column(Integer, default=0)
    is_out: Mapped[bool] = mapped_column(Boolean, default=False)
    dismissal_text: Mapped[str | None] = mapped_column(String(200), nullable=True)

    innings: Mapped["Innings"] = relationship(back_populates="batting_scores")
    player: Mapped["Player"] = relationship()

    __table_args__ = (UniqueConstraint("innings_id", "player_id", name="uq_batting_innings_player"),)


class BowlingScore(Base):
    __tablename__ = "bowling_scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    innings_id: Mapped[int] = mapped_column(ForeignKey("innings.id", ondelete="CASCADE"), index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), index=True)
    balls_bowled: Mapped[int] = mapped_column(Integer, default=0)  # legal balls
    runs_conceded: Mapped[int] = mapped_column(Integer, default=0)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    wides: Mapped[int] = mapped_column(Integer, default=0)
    noballs: Mapped[int] = mapped_column(Integer, default=0)

    innings: Mapped["Innings"] = relationship(back_populates="bowling_scores")
    player: Mapped["Player"] = relationship()

    __table_args__ = (UniqueConstraint("innings_id", "player_id", name="uq_bowling_innings_player"),)
