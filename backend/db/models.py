"""数据库模型 - SQLAlchemy ORM"""
from sqlalchemy import (
    Column, String, Integer, BigInteger, DECIMAL, DATE, TIME, TEXT,
    TIMESTAMP, ForeignKey, UniqueConstraint, Index, Boolean,
    Enum, Numeric
)
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime

Base = declarative_base()


class League(Base):
    """联赛表"""
    __tablename__ = 'leagues'

    id = Column(String(20), primary_key=True)
    name = Column(String(100), nullable=False)
    icon = Column(String(50))
    logo = Column(String(255))
    region = Column(String(50))
    category = Column(String(20), default='international')
    country = Column(String(50))
    flag = Column(String(50))
    level = Column(Integer, default=1)
    parent_id = Column(String(20), ForeignKey('leagues.id'), nullable=True)
    avg_goals = Column(DECIMAL(4, 2), default=2.70)
    is_active = Column(Boolean, default=True)
    source_url = Column(String(255))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    parent = relationship('League', remote_side=[id], backref='children')
    teams = relationship('Team', back_populates='league')
    matches = relationship('Match', back_populates='league')


class Team(Base):
    """球队表"""
    __tablename__ = 'teams'

    id = Column(String(20), primary_key=True)
    name = Column(String(100), nullable=False)
    short_name = Column(String(20), nullable=False)
    logo = Column(String(255))
    league_id = Column(String(20), ForeignKey('leagues.id'))
    country = Column(String(50))
    elo_rating = Column(Integer, default=1500)
    attack_strength = Column(DECIMAL(4, 3), default=1.000)
    defense_strength = Column(DECIMAL(4, 3), default=1.000)
    xg_for = Column(DECIMAL(5, 3), default=1.350)
    xg_against = Column(DECIMAL(5, 3), default=1.350)
    home_ground = Column(String(100))
    founded_year = Column(Integer)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    league = relationship('League', back_populates='teams')
    home_matches = relationship('Match', foreign_keys='Match.home_team_id', back_populates='home_team')
    away_matches = relationship('Match', foreign_keys='Match.away_team_id', back_populates='away_team')
    players = relationship('Player', back_populates='team')
    aliases = relationship('TeamAlias', back_populates='team')


class TeamAlias(Base):
    """队名别名（DB 可维护，优先于硬编码 TEAM_ALIASES 的人工补丁）"""
    __tablename__ = 'team_aliases'

    id = Column(Integer, primary_key=True, autoincrement=True)
    alias = Column(String(120), nullable=False)
    team_id = Column(String(20), ForeignKey('teams.id'), nullable=False)
    league_id = Column(String(20), ForeignKey('leagues.id'), nullable=True)
    espn_abbr = Column(String(20))
    status = Column(Enum('pending', 'confirmed', 'rejected'), default='pending', nullable=False)
    source = Column(String(20), default='manual')
    note = Column(String(255))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    team = relationship('Team', back_populates='aliases')
    league = relationship('League')

    __table_args__ = (
        UniqueConstraint('alias', name='uk_team_alias'),
        Index('idx_team_alias_team', 'team_id'),
        Index('idx_team_alias_status', 'status'),
    )


class Player(Base):
    """球员表"""
    __tablename__ = 'players'

    id = Column(String(30), primary_key=True)
    name = Column(String(100), nullable=False)
    short_name = Column(String(20))
    jersey_number = Column(Integer)
    position = Column(Enum('GK', 'CB', 'RB', 'LB', 'DM', 'CM', 'AM', 'RM', 'LM', 'RW', 'LW', 'ST'))
    team_id = Column(String(20), ForeignKey('teams.id'))
    nationality = Column(String(50))
    birth_date = Column(DATE)
    height = Column(Integer)
    weight = Column(Integer)
    foot = Column(Enum('left', 'right', 'both'))
    market_value = Column(DECIMAL(15, 2))
    goals = Column(Integer, default=0)
    assists = Column(Integer, default=0)
    appearances = Column(Integer, default=0)
    yellow_cards = Column(Integer, default=0)
    red_cards = Column(Integer, default=0)
    photo = Column(String(255))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    team = relationship('Team', back_populates='players')

    __table_args__ = (
        Index('idx_players_team', 'team_id'),
        Index('idx_players_position', 'position'),
    )


class Match(Base):
    """赛事表"""
    __tablename__ = 'matches'

    id = Column(String(50), primary_key=True)
    league_id = Column(String(20), ForeignKey('leagues.id'))
    home_team_id = Column(String(20), ForeignKey('teams.id'), nullable=False)
    away_team_id = Column(String(20), ForeignKey('teams.id'), nullable=False)
    match_date = Column(DATE, nullable=False)
    match_time = Column(TIME)
    venue = Column(String(100))
    weather = Column(String(50))
    temperature = Column(String(20))
    pitch_condition = Column(String(20))
    status = Column(Enum('upcoming', 'live', 'finished'), default='upcoming')
    home_goals = Column(Integer, default=0)
    away_goals = Column(Integer, default=0)
    result = Column(Enum('H', 'A', 'D'))
    # 竞彩扩展字段（对标 500.com 列表）
    fixture_id = Column(String(30))
    process_id = Column(String(30))
    handicap = Column(Integer)
    odds_nspf_win = Column(DECIMAL(6, 2))
    odds_nspf_draw = Column(DECIMAL(6, 2))
    odds_nspf_lose = Column(DECIMAL(6, 2))
    odds_spf_win = Column(DECIMAL(6, 2))
    odds_spf_draw = Column(DECIMAL(6, 2))
    odds_spf_lose = Column(DECIMAL(6, 2))
    # 竞彩比分玩法 SP：JSON 映射 比分→赔率（含胜/平/负其它）
    odds_bf_json = Column(TEXT)
    # 半场胜平负三选一 SP（由半全场 9 项真实 SP 边际推导，来源标记 hh_derived，非官方直采）
    odds_hspf_win = Column(DECIMAL(6, 2))
    odds_hspf_draw = Column(DECIMAL(6, 2))
    odds_hspf_lose = Column(DECIMAL(6, 2))
    # 半全场 9 项原始真实 SP（胜胜/胜平/胜负/平胜/平平/平负/负胜/负平/负负），JSON
    odds_hh_json = Column(TEXT)
    is_single = Column(Boolean, default=False)
    buy_end_time = Column(String(30))
    # 竞彩比分列表（live.500.com/jczq.php）：半场比分 / 场次编号 / 采集来源
    half_score = Column(String(10))
    match_no = Column(String(20))
    source = Column(String(20))
    # 比分列中间亚盘盘口文案（平手/球半/受一球等，非竞彩整数让球）
    handicap_line = Column(String(30))
    stage = Column(
        Enum(
            'group', 'round_of_16', 'quarter_final', 'semi_final',
            'third_place', 'final', 'league', 'qualifying', 'knockout',
            'playoff', 'play_in',
        ),
        default='league',
    )
    group_name = Column(String(10))
    round_name = Column(String(20))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    league = relationship('League', back_populates='matches')
    home_team = relationship('Team', foreign_keys=[home_team_id], back_populates='home_matches')
    away_team = relationship('Team', foreign_keys=[away_team_id], back_populates='away_matches')
    predictions = relationship('MatchPrediction', back_populates='match')
    risk_alerts = relationship('RiskAlert', back_populates='match')
    player_stats = relationship('MatchPlayerStat', back_populates='match')
    team_stats = relationship('MatchTeamStat', back_populates='match')


class MatchPlayerStat(Base):
    """赛事球员统计表"""
    __tablename__ = 'match_player_stats'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False)
    player_id = Column(String(30), ForeignKey('players.id'), nullable=False)
    team_id = Column(String(20), ForeignKey('teams.id'))
    is_home = Column(Boolean, nullable=False)
    position = Column(Enum('GK', 'CB', 'RB', 'LB', 'DM', 'CM', 'AM', 'RM', 'LM', 'RW', 'LW', 'ST'))
    goals = Column(Integer, default=0)
    assists = Column(Integer, default=0)
    shots = Column(Integer, default=0)
    shots_on_target = Column(Integer, default=0)
    passes = Column(Integer, default=0)
    pass_accuracy = Column(DECIMAL(5, 2))
    tackles = Column(Integer, default=0)
    interceptions = Column(Integer, default=0)
    clearances = Column(Integer, default=0)
    dribbles = Column(Integer, default=0)
    dribble_success = Column(Integer, default=0)
    fouls_committed = Column(Integer, default=0)
    fouls_suffered = Column(Integer, default=0)
    yellow_cards = Column(Integer, default=0)
    red_cards = Column(Integer, default=0)
    minutes_played = Column(Integer, default=0)
    rating = Column(DECIMAL(3, 1))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    match = relationship('Match', back_populates='player_stats')
    player = relationship('Player')
    team = relationship('Team')

    __table_args__ = (
        Index('idx_match_player_match', 'match_id'),
        Index('idx_match_player_player', 'player_id'),
        Index('idx_match_player_team', 'team_id'),
        UniqueConstraint('match_id', 'player_id', name='uq_match_player'),
    )


class MatchTeamStat(Base):
    """赛事球队技术统计（射门/射正等；供 xG 与 ESPN 缺球员行时兜底）"""
    __tablename__ = 'match_team_stats'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False)
    team_id = Column(String(20), ForeignKey('teams.id'), nullable=False)
    is_home = Column(Boolean, nullable=False)
    shots = Column(Integer, default=0)
    shots_on_target = Column(Integer, default=0)
    possession = Column(DECIMAL(5, 2))
    corners = Column(Integer)
    # 真实 xG（Understat datesData 写入；None=无真实 xG，调用方回退平坦先验）
    xg = Column(DECIMAL(5, 3))
    source = Column(String(20), default='unknown')
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    match = relationship('Match', back_populates='team_stats')
    team = relationship('Team')

    __table_args__ = (
        Index('idx_match_team_match', 'match_id'),
        Index('idx_match_team_team', 'team_id'),
        # 含 source：ESPN 与 500 双源行同场同队并存，供交叉校验（见迁移 003）
        UniqueConstraint('match_id', 'team_id', 'source', name='uq_match_team_stat'),
    )


class OddsSnapshot(Base):
    """赔率时序快照（分析用，非投注建议）"""
    __tablename__ = 'odds_snapshots'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False)
    fixture_id = Column(String(30))
    source = Column(String(20), default='500_trade')
    captured_at = Column(TIMESTAMP, default=datetime.now, nullable=False)
    handicap = Column(Integer)
    odds_nspf_win = Column(DECIMAL(6, 2))
    odds_nspf_draw = Column(DECIMAL(6, 2))
    odds_nspf_lose = Column(DECIMAL(6, 2))
    odds_spf_win = Column(DECIMAL(6, 2))
    odds_spf_draw = Column(DECIMAL(6, 2))
    odds_spf_lose = Column(DECIMAL(6, 2))
    # 竞彩比分 SP。只在采集当时写入；赛果回写会覆盖 matches.odds_bf_json，不能倒推成赛前价
    odds_bf_json = Column(TEXT)
    # 半场胜平负三选一 SP（半全场边际推导，快照只记采集当时值）
    odds_hspf_win = Column(DECIMAL(6, 2))
    odds_hspf_draw = Column(DECIMAL(6, 2))
    odds_hspf_lose = Column(DECIMAL(6, 2))
    # 半全场 9 项原始真实 SP
    odds_hh_json = Column(TEXT)
    created_at = Column(TIMESTAMP, default=datetime.now)

    match = relationship('Match', backref='odds_snapshots')

    __table_args__ = (
        Index('idx_odds_snap_match_time', 'match_id', 'captured_at'),
        Index('idx_odds_snap_fixture', 'fixture_id'),
    )


class JingcaiMatchOdds(Base):
    """竞彩足球当前在售玩法的赔率视图（500 trade.500.com/jczq 采集）。

    与 odds_snapshots 分工：本表保存「某一销售日的当前在售玩法完整数据」，
    以 500 侧主键 process_id + process_date 唯一；只保留最近 N 个销售日。
    各玩法 SP 存 JSON（键为 500 data-value，如 bf "1:0" / bqc "3-3" / jqs "7"）。
    仅供学习研究，不构成投注建议。
    """
    __tablename__ = 'jingcai_match_odds'

    id = Column(Integer, primary_key=True, autoincrement=True)
    # 500 侧主键
    process_id = Column(String(20), nullable=False)
    process_date = Column(String(10), nullable=False)
    # 场次信息
    match_num = Column(String(20))          # 周二001
    fixture_id = Column(String(30))
    match_id_500 = Column(String(30))       # 500 的 matchid
    home_team_id = Column(String(20))
    away_team_id = Column(String(20))
    league_name = Column(String(100))
    league_rank = Column(String(30))
    home_name = Column(String(100), nullable=False)
    away_name = Column(String(100), nullable=False)
    match_date = Column(DATE)
    match_time = Column(String(10))
    buy_end_time = Column(String(30))
    is_end = Column(Boolean, default=False)
    handicap = Column(Integer)              # 让球盘口（主队让球数）
    kdg = Column(Boolean, default=False)    # 是否可单关
    # 各玩法单关/过关开关：{"spf":{"dg":true,"gg":true}, ...}
    subactive_json = Column(TEXT)
    # 各玩法 SP：{"spf":{"3":2.1,"1":3.2,"0":3.5}, ...}
    odds_json = Column(TEXT)
    # 赛果（历史对照用）
    home_goals = Column(Integer)
    away_goals = Column(Integer)
    result = Column(String(1))              # H/D/A
    source = Column(String(20), default='500_trade_mix')
    captured_at = Column(TIMESTAMP, default=datetime.now, nullable=False)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('process_id', 'process_date', name='uq_jingcai_process'),
        Index('idx_jingcai_date', 'process_date'),
        Index('idx_jingcai_fixture', 'fixture_id'),
    )


class JingcaiSpChange(Base):
    """竞彩 SP 异动记录（轮询时对比前后 odds_json 生成）。

    记录单场某玩法某选项的赔率变化：old_sp → new_sp，供异动监测与告警。
    仅供学习研究，不构成投注建议。
    """
    __tablename__ = 'jingcai_sp_change'

    id = Column(Integer, primary_key=True, autoincrement=True)
    process_id = Column(String(20), nullable=False)
    process_date = Column(String(10), nullable=False)
    match_num = Column(String(20))
    home_name = Column(String(100))
    away_name = Column(String(100))
    league_name = Column(String(100))
    play = Column(String(10), nullable=False)      # spf/nspf/bf/jqs/bqc
    option = Column(String(10), nullable=False)    # 选项值，如 3/1/0、1:0、7
    old_sp = Column(DECIMAL(10, 3))
    new_sp = Column(DECIMAL(10, 3))
    change_pct = Column(DECIMAL(10, 4))            # (new-old)/old
    change_type = Column(String(10), default='normal')  # normal | spike
    alert = Column(Boolean, default=False)         # 是否触发阈值告警
    threshold = Column(DECIMAL(10, 4))             # 触发时的阈值
    detected_at = Column(TIMESTAMP, default=datetime.now, nullable=False)

    __table_args__ = (
        Index('idx_sp_change_process', 'process_id', 'process_date'),
        Index('idx_sp_change_detected', 'detected_at'),
        Index('idx_sp_change_alert', 'alert'),
    )


class JclqMatchOdds(Base):
    """竞彩篮球当前在售玩法的赔率视图（500 trade.500.com/jclq 采集）。

    与竞彩足球 jingcai_match_odds 平行：以 process_id + process_date 唯一，
    各玩法 SP 存 JSON（键为 500 data-value，胜分差为 "01"-"06"/"11"-"16"）。
    篮球让分与预设总分可带小数，用 Numeric 保存。仅供学习研究，不构成投注建议。
    """
    __tablename__ = 'jclq_match_odds'

    id = Column(Integer, primary_key=True, autoincrement=True)
    # 500 侧主键
    process_id = Column(String(20), nullable=False)
    process_date = Column(String(10), nullable=False)
    # 场次信息
    match_num = Column(String(20))          # 周五306
    fixture_id = Column(String(30))
    match_id_500 = Column(String(30))       # 500 的 matchid
    home_team_id = Column(String(20))
    away_team_id = Column(String(20))
    league_name = Column(String(100))
    league_rank = Column(String(30))
    home_name = Column(String(100), nullable=False)
    away_name = Column(String(100), nullable=False)
    match_date = Column(DATE)
    match_time = Column(String(10))
    buy_end_time = Column(String(30))
    is_end = Column(Boolean, default=False)
    handicap = Column(Numeric(6, 1))        # 让分盘口（可带小数，负=主让）
    preset_total = Column(Numeric(6, 1))    # 大小分预设总分（可带小数）
    kdg = Column(Boolean, default=False)    # 是否可单关
    # 各玩法单关/过关开关：{"sf":{"dg":true,"gg":true}, ...}
    subactive_json = Column(TEXT)
    # 各玩法 SP：{"sf":{"2":1.8,"1":2.1}, ...}；胜分差键 "01"-"06"/"11"-"16"
    odds_json = Column(TEXT)
    # 赛果（历史对照用）
    home_goals = Column(Integer)
    away_goals = Column(Integer)
    result = Column(String(1))              # H/A
    source = Column(String(20), default='500_trade_jclq')
    captured_at = Column(TIMESTAMP, default=datetime.now, nullable=False)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('process_id', 'process_date', name='uq_jclq_process'),
        Index('idx_jclq_date', 'process_date'),
        Index('idx_jclq_fixture', 'fixture_id'),
    )


class JclqSpChange(Base):
    """竞篮 SP 异动记录（轮询时对比前后 odds_json 生成）。

    记录单场某玩法某选项的赔率变化：old_sp → new_sp，供异动监测与告警。
    仅供学习研究，不构成投注建议。
    """
    __tablename__ = 'jclq_sp_change'

    id = Column(Integer, primary_key=True, autoincrement=True)
    process_id = Column(String(20), nullable=False)
    process_date = Column(String(10), nullable=False)
    match_num = Column(String(20))
    home_name = Column(String(100))
    away_name = Column(String(100))
    league_name = Column(String(100))
    play = Column(String(10), nullable=False)      # sf/rfsf/dxf/sfc
    option = Column(String(10), nullable=False)    # 选项值，如 sf "1"/"2"、sfc "01"-"16"
    old_sp = Column(DECIMAL(10, 3))
    new_sp = Column(DECIMAL(10, 3))
    change_pct = Column(DECIMAL(10, 4))            # (new-old)/old
    change_type = Column(String(10), default='normal')  # normal | spike
    alert = Column(Boolean, default=False)         # 是否触发阈值告警
    threshold = Column(DECIMAL(10, 4))             # 触发时的阈值
    detected_at = Column(TIMESTAMP, default=datetime.now, nullable=False)

    __table_args__ = (
        Index('idx_jclq_sp_change_process', 'process_id', 'process_date'),
        Index('idx_jclq_sp_change_detected', 'detected_at'),
        Index('idx_jclq_sp_change_alert', 'alert'),
    )


class JclqPrediction(Base):
    """竞彩篮球预测结果（市场赔率反推 + 历史赛果校准）。

    与足球 match_predictions 平行：以 process_id + process_date 唯一关联竞篮场次。
    输出全玩法（胜负/让分胜负/大小分/胜分差）概率与建议方向（概率取最大项）。
    仅存概率，不构成投注建议，不提供投注金额/期望值。仅供学习研究。
    """
    __tablename__ = 'jclq_predictions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    process_id = Column(String(20), nullable=False)
    process_date = Column(String(10), nullable=False)
    # 场次冗余（便于列表展示，避免每次 join jclq_match_odds）
    match_num = Column(String(20))
    league_name = Column(String(100))
    home_name = Column(String(100))
    away_name = Column(String(100))
    match_date = Column(DATE)
    match_time = Column(String(10))
    handicap = Column(Numeric(6, 1))
    preset_total = Column(Numeric(6, 1))
    is_end = Column(Boolean, default=False)

    # 建模方法说明与模型标识
    model_version = Column(String(20), default='lq_v1.0.0')
    method = Column(String(30), default='market_calibrated')  # market_calibrated

    # 胜负（无平）：主胜/客胜
    home_win_prob = Column(DECIMAL(6, 4))
    away_win_prob = Column(DECIMAL(6, 4))
    # 让分胜负：让分主胜/让分客胜
    handicap_home_prob = Column(DECIMAL(6, 4))
    handicap_away_prob = Column(DECIMAL(6, 4))
    # 大小分：大/小
    over_prob = Column(DECIMAL(6, 4))
    under_prob = Column(DECIMAL(6, 4))
    # 胜分差：主胜各档（01-06）与客胜各档（11-16）概率，JSON 数组（按档位顺序）
    score_diff_json = Column(TEXT)
    # 各玩法建议方向（取概率最大项；纯展示方向）
    pick_sf = Column(String(1))         # H/A
    pick_rfsf = Column(String(1))       # H/A
    pick_dxf = Column(String(1))        # O/U
    pick_sfc = Column(String(2))        # 01-06 / 11-16
    # 校准统计
    sample_size = Column(Integer)       # 历史赛果校准样本量
    calibration_note = Column(String(200))
    meta_json = Column(TEXT)            # 去水方法/权重等扩展
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('process_id', 'process_date', name='uq_jclq_prediction'),
        Index('idx_jclq_prediction_date', 'process_date'),
        Index('idx_jclq_prediction_ended', 'is_end'),
    )


class JclqTeamStat(Base):
    """竞彩篮球队攻防统计（P2 第二统计源，500 fenxi 页面）。

    与足球 match_team_stats 平行：以 (match_id_500, team_id, source) 唯一，
    source 区分数据源（如 '500_fenxi'），支持双源对照。
    字段为篮球技术统计：主客得失分/投篮/三分/罚球/篮板/助攻/失误。
    仅用于攻防强度校准（后端计算），不构成投注建议。仅供学习研究。
    """
    __tablename__ = 'jclq_team_stats'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id_500 = Column(String(20), nullable=False)   # 500 场次标识（fixture_id）
    team_id = Column(String(20), nullable=False)        # 球队标识（500 队 ID）
    is_home = Column(Boolean, nullable=False)
    # 得分/失分（主客视角：该队得分与失分）
    points_for = Column(Integer, default=0)
    points_against = Column(Integer, default=0)
    # 投篮
    fg_made = Column(Integer)
    fg_attempted = Column(Integer)
    fg_pct = Column(DECIMAL(5, 3))
    # 三分
    tp_made = Column(Integer)
    tp_attempted = Column(Integer)
    tp_pct = Column(DECIMAL(5, 3))
    # 罚球
    ft_made = Column(Integer)
    ft_attempted = Column(Integer)
    ft_pct = Column(DECIMAL(5, 3))
    # 篮板 / 助攻 / 失误
    rebounds = Column(Integer)
    assists = Column(Integer)
    turnovers = Column(Integer)
    source = Column(String(20), default='500_fenxi')
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('match_id_500', 'team_id', 'source', name='uq_jclq_team_stat'),
        Index('idx_jclq_team_stat_team', 'team_id'),
        Index('idx_jclq_team_stat_match', 'match_id_500'),
    )


class MatchPrediction(Base):
    """赛事预测表"""
    __tablename__ = 'match_predictions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False)
    model_version = Column(String(20), default='v5.0.0')
    lambda_home = Column(DECIMAL(4, 2))
    lambda_away = Column(DECIMAL(4, 2))
    home_win_prob = Column(DECIMAL(6, 4))
    draw_prob = Column(DECIMAL(6, 4))
    away_win_prob = Column(DECIMAL(6, 4))
    main_score = Column(String(10))
    alt_scores = Column(TEXT)
    total_goals = Column(String(20))
    tendency = Column(String(200))
    confidence = Column(Enum('high', 'mid', 'low'))
    risk_level = Column(Enum('high', 'mid', 'low'))
    key_variables = Column(TEXT)
    analysis = Column(TEXT)
    score_matrix = Column(TEXT)
    meta_json = Column(TEXT)  # xG / 权重来源等扩展字段
    # 数据场景自适应（Phase A 影子模式）：场景标签与影子对比权重，只记录不生效
    scenario = Column(String(10))
    shadow_weights = Column(TEXT)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    match = relationship('Match', back_populates='predictions')


class MatchModelOdds(Base):
    """模型隐含赔率（公平赔率 = 1/概率，去水）。

    由融合预测概率与比分矩阵换算，与市场赔率做研究对照用，
    仅供学习/研究/数据分析，不构成投注建议。每场一行（重算覆盖）。
    """
    __tablename__ = 'match_model_odds'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False, unique=True)
    model_version = Column(String(20))
    # 胜平负公平赔率 JSON：{"home": {"prob": 0.55, "odds": 1.82}, ...}
    wdl_json = Column(TEXT)
    # 大小球公平赔率 JSON：{"over_2.5": {...}, "under_2.5": {...}, ...}
    totals_json = Column(TEXT)
    # 常见比分公平赔率 JSON：[{"score": "2-1", "prob": 0.08, "odds": 12.5}, ...]
    scores_json = Column(TEXT)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)


class SimulationHistory(Base):
    """模拟预测历史（参数 + 结果摘要）。仅回看用，非正式预测记录。"""
    __tablename__ = 'simulation_history'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), nullable=False)
    match_name = Column(String(200))
    simulations = Column(Integer)
    seed = Column(BigInteger)
    params_json = Column(TEXT)
    summary_json = Column(TEXT)
    elapsed_ms = Column(Integer)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        Index('idx_sim_history_created', 'created_at'),
        Index('idx_sim_history_match', 'match_id'),
    )


class SimulationBet(Base):
    """模拟投注单（一行一选项）。

    仅供学习/研究/数据分析，不构成投注建议、不接入真实资金。
    结算以 sp_at_create（下单时刻 SP）为准，避免赛时 SP 变动歧义。
    单关：combination_id IS NULL，独立结算。
    串关：同 combination_id 多行共享，组合整体结算（任一未中→整组 lost，
    全部命中→各腿 SP 乘积 × 2 × 倍数，封顶 PAYOUT_CAP_PARLAY）。
    """
    __tablename__ = 'simulation_bets'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    match_id = Column(String(50), nullable=False)
    match_no = Column(String(20))
    match_name = Column(String(200))
    play_type = Column(Enum('spf', 'nspf', 'bf', 'tg', 'hspf'), nullable=False)
    selection = Column(String(30), nullable=False)
    sp_at_create = Column(DECIMAL(8, 2), nullable=False)
    sp_source_at_create = Column(Enum('snapshot', 'real', 'synthetic', 'manual'), nullable=False)
    stake = Column(DECIMAL(8, 2), nullable=False, default=2.00)
    multiple = Column(Integer, nullable=False, default=1)
    status = Column(
        Enum('pending', 'won', 'lost', 'void'),
        default='pending', nullable=False,
    )
    payout = Column(DECIMAL(10, 2), nullable=False, default=0)
    settle_note = Column(String(100))
    # 结算连续失败计数（赛果缺失等），达到阈值置 void
    settle_fail_count = Column(Integer, nullable=False, default=0)
    # 结算时使用的赛果快照（"hg:ag"），用于赛果改判竞态对比
    settle_score_snapshot = Column(String(10))
    settled_at = Column(TIMESTAMP)
    created_at = Column(TIMESTAMP, default=datetime.now)
    # 串关组合 ID：同组合多行共享；NULL = 单关（兼容既有行）
    combination_id = Column(String(40), index=True)
    is_parlay = Column(Boolean, default=False)

    user = relationship('User')

    __table_args__ = (
        Index('idx_sim_bet_user_created', 'user_id', 'created_at'),
        Index('idx_sim_bet_status', 'status'),
        Index('idx_sim_bet_match', 'match_id'),
        Index('idx_sim_bet_combination', 'user_id', 'combination_id'),
    )


class User(Base):
    """用户表"""
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    avatar = Column(String(255))
    level = Column(String(20), default='free')
    favorite_team_id = Column(String(20), ForeignKey('teams.id'))
    join_date = Column(DATE)
    total_analysis = Column(Integer, default=0)
    subscription_plan = Column(String(30), default='free')
    subscription_expire = Column(DATE)
    subscription_status = Column(Enum('active', 'expired', 'cancelled'), default='expired')
    is_active = Column(Boolean, default=True)
    # 首次登录必须改密码：生产初始化时用默认弱口令创建的账号置 1，
    # 改密成功后清零。NULL（未迁移的旧库）按 False 处理。
    must_change_password = Column(Boolean, default=False)
    last_login_at = Column(TIMESTAMP)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    favorite_team = relationship('Team')
    favorites = relationship('UserFavorite', back_populates='user')
    followed_leagues = relationship('UserFollowedLeague', back_populates='user', cascade='all, delete-orphan')
    history = relationship('UserHistory', back_populates='user')
    preferences = relationship('UserPreference', back_populates='user', uselist=False)
    roles = relationship('Role', secondary='user_roles', back_populates='users')


class SubscriptionPlan(Base):
    """订阅套餐定义（时长由套餐决定，features_json 为权益码列表）"""
    __tablename__ = 'subscription_plans'

    code = Column(String(30), primary_key=True)
    name = Column(String(50), nullable=False)
    tier = Column(String(20), nullable=False, default='free')  # free / pro / flagship
    duration_days = Column(Integer, default=0)  # 0 = 不限时长（免费版）
    price = Column(DECIMAL(10, 2), default=0)
    features_json = Column(TEXT)
    description = Column(String(255))
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)


class SubscriptionRecord(Base):
    """订阅流水（开通/续费/取消），任一时刻每用户至多一条 active"""
    __tablename__ = 'subscription_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    plan_code = Column(String(30), ForeignKey('subscription_plans.code'), nullable=False)
    start_date = Column(DATE, nullable=False)
    end_date = Column(DATE)  # free 套餐为 NULL
    status = Column(Enum('active', 'expired', 'cancelled'), default='active', nullable=False)
    source = Column(String(20), default='admin_grant')
    operator_id = Column(Integer, ForeignKey('users.id'))
    note = Column(String(255))
    created_at = Column(TIMESTAMP, default=datetime.now)

    user = relationship('User', foreign_keys=[user_id])
    operator = relationship('User', foreign_keys=[operator_id])
    plan = relationship('SubscriptionPlan')

    __table_args__ = (
        Index('idx_sub_records_user', 'user_id'),
        Index('idx_sub_records_status', 'status'),
    )


class UserFavorite(Base):
    """用户收藏表"""
    __tablename__ = 'user_favorites'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    match_id = Column(String(50), ForeignKey('matches.id'))
    team_id = Column(String(20), ForeignKey('teams.id'))
    type = Column(Enum('match', 'team'), nullable=False)
    created_at = Column(TIMESTAMP, default=datetime.now)

    user = relationship('User', back_populates='favorites')
    match = relationship('Match')
    team = relationship('Team')

    __table_args__ = (
        UniqueConstraint('user_id', 'match_id', name='uk_fav_user_match'),
        UniqueConstraint('user_id', 'team_id', name='uk_fav_user_team'),
    )


class UserHistory(Base):
    """用户历史分析记录"""
    __tablename__ = 'user_history'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=False)
    match_name = Column(String(200))
    prediction = Column(String(20))
    actual = Column(String(20))
    result = Column(Enum('correct', 'partial', 'wrong'))
    created_at = Column(TIMESTAMP, default=datetime.now)

    user = relationship('User', back_populates='history')
    match = relationship('Match')


class UserFollowedLeague(Base):
    """用户关注的联赛（与收藏赛事/球队、默认联赛偏好分开）"""
    __tablename__ = 'user_followed_leagues'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    league_id = Column(String(20), ForeignKey('leagues.id'), nullable=False)
    sort_order = Column(Integer, default=0)
    created_at = Column(TIMESTAMP, default=datetime.now)

    user = relationship('User', back_populates='followed_leagues')
    league = relationship('League')

    __table_args__ = (
        UniqueConstraint('user_id', 'league_id', name='uk_user_followed_league'),
        Index('idx_followed_user', 'user_id'),
    )


class UserPreference(Base):
    """用户偏好设置"""
    __tablename__ = 'user_preferences'

    user_id = Column(Integer, ForeignKey('users.id'), primary_key=True)
    push_notification = Column(Boolean, default=True)
    refresh_interval = Column(Integer, default=5)
    default_league_id = Column(String(20), ForeignKey('leagues.id'))
    follow_include_children = Column(Boolean, default=False)
    theme = Column(String(20), default='dark')
    language = Column(String(20), default='zh-CN')
    quiet_hours_start = Column(String(5), nullable=True)   # "HH:MM" 免打扰开始
    quiet_hours_end = Column(String(5), nullable=True)     # "HH:MM" 免打扰结束
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    user = relationship('User', back_populates='preferences')
    default_league = relationship('League')


class ModelVersion(Base):
    """模型版本表"""
    __tablename__ = 'model_versions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    version = Column(String(20), unique=True, nullable=False)
    description = Column(TEXT)
    accuracy = Column(DECIMAL(5, 2))
    status = Column(Enum('current', 'archived'), default='current')
    training_data_start = Column(DATE)
    training_data_end = Column(DATE)
    weights_json = Column(TEXT)
    created_at = Column(TIMESTAMP, default=datetime.now)


class TrainingRecord(Base):
    """模型训练记录"""
    __tablename__ = 'training_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    status = Column(Enum('running', 'success', 'failed'), default='running')
    message = Column(String(255))
    model_version = Column(String(20))
    total_matches = Column(Integer, default=0)
    data_start = Column(DATE)
    data_end = Column(DATE)
    accuracy = Column(DECIMAL(6, 4))
    duration_ms = Column(Integer, default=0)
    results_json = Column(TEXT)
    suggestions_json = Column(TEXT)
    snapshot_json = Column(TEXT)
    started_at = Column(TIMESTAMP, default=datetime.now)
    finished_at = Column(TIMESTAMP)

    __table_args__ = (
        Index('idx_training_records_started', 'started_at'),
    )


class RiskAlert(Base):
    """风险预警表"""
    __tablename__ = 'risk_alerts'

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey('matches.id'))
    match_name = Column(String(200))
    type = Column(Enum('data_abnormal', 'high_risk', 'weather', 'pitch', 'injury'), nullable=False)
    level = Column(Enum('high', 'mid', 'low'), nullable=False)
    description = Column(TEXT)
    recommended_action = Column(TEXT)
    is_processed = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, default=datetime.now)

    match = relationship('Match', back_populates='risk_alerts')


class Standing(Base):
    """积分榜"""
    __tablename__ = 'standings'

    id = Column(Integer, primary_key=True, autoincrement=True)
    league_id = Column(String(20), ForeignKey('leagues.id'), nullable=False)
    team_id = Column(String(20), ForeignKey('teams.id'), nullable=False)
    season = Column(String(20), nullable=False)
    rank = Column(Integer, default=0)
    played = Column(Integer, default=0)
    won = Column(Integer, default=0)
    drawn = Column(Integer, default=0)
    lost = Column(Integer, default=0)
    goals_for = Column(Integer, default=0)
    goals_against = Column(Integer, default=0)
    goal_diff = Column(Integer, default=0)
    points = Column(Integer, default=0)
    update_date = Column(DATE)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('league_id', 'team_id', 'season', name='uk_standings_league_team_season'),
    )


class TopScorer(Base):
    """射手榜"""
    __tablename__ = 'top_scorers'

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_name = Column(String(100), nullable=False)
    team_id = Column(String(20), ForeignKey('teams.id'))
    league_id = Column(String(20), ForeignKey('leagues.id'), nullable=False)
    season = Column(String(20), nullable=False)
    goals = Column(Integer, default=0)
    assists = Column(Integer, default=0)
    games_played = Column(Integer, default=0)
    rank = Column(Integer, default=0)
    update_date = Column(DATE)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    team = relationship('Team')
    league = relationship('League')


class AccuracyTrend(Base):
    """模型准确率趋势"""
    __tablename__ = 'accuracy_trend'

    id = Column(Integer, primary_key=True, autoincrement=True)
    model_version = Column(String(20), ForeignKey('model_versions.version'), nullable=False)
    date = Column(DATE, nullable=False)
    accuracy = Column(DECIMAL(5, 2))
    total_matches = Column(Integer, default=0)
    correct_matches = Column(Integer, default=0)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        UniqueConstraint('date', 'model_version', name='uk_trend_date_version'),
    )


class OperationLog(Base):
    """操作日志"""
    __tablename__ = 'operation_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50))
    resource_id = Column(String(100))
    detail = Column(TEXT)
    ip_address = Column(String(50))
    created_at = Column(TIMESTAMP, default=datetime.now)

    user = relationship('User')


class AppSetting(Base):
    """运行时配置。页面可改的项写在这里，缺省时回退 config.yaml。"""
    __tablename__ = 'app_settings'

    key = Column(String(64), primary_key=True)
    value = Column(String(255), nullable=False)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)


class ScheduledTaskStatus(Base):
    """定时任务状态表 - 持久化任务启用/停止状态，重启后据此恢复"""
    __tablename__ = 'scheduled_task_status'

    task_id = Column(String(50), primary_key=True)
    is_enabled = Column(Boolean, default=False, nullable=False)
    interval_minutes = Column(Integer, default=60)
    last_run_at = Column(TIMESTAMP)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)


class CrawlLog(Base):
    """采集日志"""
    __tablename__ = 'crawl_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    crawl_type = Column(String(20), default='manual', nullable=False)
    crawl_category = Column(String(20), default='match', nullable=False)
    league_id = Column(String(20))
    league_name = Column(String(100))
    found_count = Column(Integer, default=0)
    saved_count = Column(Integer, default=0)
    updated_count = Column(Integer, default=0)
    status = Column(Enum('success', 'failed'), nullable=False)
    error_message = Column(TEXT)
    crawled_data = Column(TEXT)
    log_file = Column(String(500))
    started_at = Column(TIMESTAMP, nullable=False)
    finished_at = Column(TIMESTAMP)
    duration_ms = Column(Integer)

    __table_args__ = (
        Index('idx_crawl_logs_type', 'crawl_type'),
        Index('idx_crawl_logs_category', 'crawl_category'),
        Index('idx_crawl_logs_league', 'league_id'),
        Index('idx_crawl_logs_status', 'status'),
        Index('idx_crawl_logs_started_at', 'started_at'),
    )


class Role(Base):
    """角色表"""
    __tablename__ = 'roles'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    description = Column(String(255))
    is_system = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    permissions = relationship('Permission', secondary='role_permissions', back_populates='roles')
    users = relationship('User', secondary='user_roles', back_populates='roles')


class Permission(Base):
    """权限表"""
    __tablename__ = 'permissions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    code = Column(String(100), unique=True, nullable=False)
    type = Column(String(20), default='menu')
    parent_id = Column(Integer, default=0)
    path = Column(String(255))
    icon = Column(String(50))
    sort_order = Column(Integer, default=0)
    description = Column(String(255))
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    roles = relationship('Role', secondary='role_permissions', back_populates='permissions')


class RolePermission(Base):
    """角色权限关联表"""
    __tablename__ = 'role_permissions'

    role_id = Column(Integer, ForeignKey('roles.id'), primary_key=True)
    permission_id = Column(Integer, ForeignKey('permissions.id'), primary_key=True)
    created_at = Column(TIMESTAMP, default=datetime.now)


class UserRole(Base):
    """用户角色关联表"""
    __tablename__ = 'user_roles'

    user_id = Column(Integer, ForeignKey('users.id'), primary_key=True)
    role_id = Column(Integer, ForeignKey('roles.id'), primary_key=True)
    created_at = Column(TIMESTAMP, default=datetime.now)


class PushDevice(Base):
    """推送设备注册表"""
    __tablename__ = 'push_devices'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    fcm_token = Column(String(255), nullable=False)
    platform = Column(String(20), nullable=False)          # android / ios / web
    app_version = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True)
    last_seen_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        UniqueConstraint('user_id', 'fcm_token', name='uq_push_device_user_token'),
        Index('idx_push_device_user', 'user_id'),
    )


class PushSubscription(Base):
    """推送订阅表（用户订阅哪些类型的推送）"""
    __tablename__ = 'push_subscriptions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    sub_type = Column(String(30), nullable=False)           # kickoff_reminder / score_update / match_finish / data_refresh
    league_id = Column(String(20), ForeignKey('leagues.id'), nullable=True)  # None=全部关注联赛
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=True)   # 单场订阅（优先级高于 league_id）
    advance_minutes = Column(Integer, default=30)           # 赛前提醒提前分钟数
    is_active = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        UniqueConstraint('user_id', 'sub_type', 'league_id', name='uq_push_sub_user_type_league'),
        Index('idx_push_sub_user', 'user_id'),
    )


class PushHistory(Base):
    """推送发送历史表"""
    __tablename__ = 'push_histories'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    device_id = Column(Integer, ForeignKey('push_devices.id'), nullable=True)
    sub_type = Column(String(30), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(TEXT, nullable=True)
    match_id = Column(String(50), ForeignKey('matches.id'), nullable=True)
    status = Column(String(20), default='pending')          # pending / sent / failed / skipped
    error_msg = Column(TEXT, nullable=True)
    sent_at = Column(TIMESTAMP, nullable=True)
    read_at = Column(TIMESTAMP, nullable=True)              # 客户端点击通知后上报
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        Index('idx_push_history_user', 'user_id'),
        Index('idx_push_history_match', 'match_id'),
        Index('idx_push_history_created', 'created_at'),
    )


class Expert(Base):
    """专家（推荐/连中榜）——内容模块，仅供学习研究展示，不构成投注建议。"""
    __tablename__ = 'experts'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    nickname = Column(String(100), nullable=True)
    avatar = Column(String(500), nullable=True)          # 头像 URL/emoji
    specialty = Column(String(30), default='football')    # football / basketball
    description = Column(TEXT, nullable=True)
    streak = Column(Integer, default=0)                   # 连中数
    total_picks = Column(Integer, default=0)
    hit_rate = Column(DECIMAL(6, 4), nullable=True)       # 历史命中率
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        Index('idx_expert_specialty', 'specialty'),
        Index('idx_expert_active', 'is_active'),
    )


class ExpertRecommendation(Base):
    """专家推荐单——关联场次（冗余描述，不强依赖 matches 外键），仅供学习研究。"""
    __tablename__ = 'expert_recommendations'

    id = Column(Integer, primary_key=True, autoincrement=True)
    expert_id = Column(Integer, ForeignKey('experts.id'), nullable=False)
    match_id = Column(String(50), nullable=True)          # 关联赛事 id（足球 matches / 竞篮场次）
    sport = Column(String(30), default='football')        # football / basketball
    match_desc = Column(String(200), nullable=True)       # 场次描述（如「主队 vs 客队」）
    league_name = Column(String(100), nullable=True)
    home_team = Column(String(100), nullable=True)
    away_team = Column(String(100), nullable=True)
    match_time = Column(String(30), nullable=True)
    pick = Column(String(30), nullable=True)              # 推荐方向（纯展示，不引导投注）
    confidence = Column(DECIMAL(6, 4), nullable=True)
    analysis = Column(TEXT, nullable=True)
    status = Column(String(20), default='pending')        # pending / hit / miss / void
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index('idx_expert_rec_expert', 'expert_id'),
        Index('idx_expert_rec_sport', 'sport'),
        Index('idx_expert_rec_created', 'created_at'),
    )


class NewsArticle(Base):
    """资讯文章（CMS 式）——仅展示官方信息/分析，不构成投注建议。"""
    __tablename__ = 'news_articles'

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    summary = Column(String(500), nullable=True)
    content = Column(TEXT, nullable=True)
    category = Column(String(30), default='资讯')          # 资讯 / 分析 / 数据 / 公告
    cover_image = Column(String(500), nullable=True)
    author = Column(String(100), nullable=True)
    source = Column(String(100), nullable=True)
    tags = Column(String(200), nullable=True)              # 逗号分隔标签
    view_count = Column(Integer, default=0)
    is_published = Column(Boolean, default=True)
    published_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index('idx_news_category', 'category'),
        Index('idx_news_published', 'is_published', 'published_at'),
    )


class Coupon(Base):
    """优惠券模板——用户可领取，仅供营销展示，不涉及投注金额。"""
    __tablename__ = 'coupons'

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(100), nullable=False)
    description = Column(String(500), nullable=True)
    discount_type = Column(String(20), default='amount')   # amount / percent
    discount_value = Column(DECIMAL(10, 2), nullable=False)
    min_amount = Column(DECIMAL(10, 2), default=0)         # 满减门槛
    valid_days = Column(Integer, default=30)
    total_quantity = Column(Integer, default=0)
    claimed_quantity = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    expires_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        Index('idx_coupon_active', 'is_active'),
    )


class UserCoupon(Base):
    """用户已领券——领取记录与核销状态。"""
    __tablename__ = 'user_coupons'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    coupon_id = Column(Integer, ForeignKey('coupons.id'), nullable=False)
    status = Column(String(20), default='unused')          # unused / used / expired
    claimed_at = Column(TIMESTAMP, default=datetime.now)
    used_at = Column(TIMESTAMP, nullable=True)
    expires_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        UniqueConstraint('user_id', 'coupon_id', name='uq_user_coupon'),
        Index('idx_user_coupon_user', 'user_id'),
        Index('idx_user_coupon_status', 'status'),
    )


class SimulationPick(Base):
    """用户模拟选号单——复用模拟预测结果，只落此表，绝不写 predictions 表。"""
    __tablename__ = 'simulation_picks'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    match_id = Column(String(50), nullable=True)
    sport = Column(String(30), default='football')         # football / basketball
    match_desc = Column(String(200), nullable=True)
    league_name = Column(String(100), nullable=True)
    home_team = Column(String(100), nullable=True)
    away_team = Column(String(100), nullable=True)
    match_time = Column(String(30), nullable=True)
    pick = Column(String(30), nullable=True)               # 用户所选方向
    confidence = Column(DECIMAL(6, 4), nullable=True)      # 模拟预测置信度
    odds = Column(DECIMAL(10, 3), nullable=True)           # 参考赔率（展示）
    status = Column(String(20), default='pending')         # pending / hit / miss / void
    note = Column(String(200), nullable=True)              # 仅供分析研究，不构成投注建议
    created_at = Column(TIMESTAMP, default=datetime.now)
    updated_at = Column(TIMESTAMP, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index('idx_sim_pick_user', 'user_id'),
        Index('idx_sim_pick_created', 'created_at'),
    )


class AppRelease(Base):
    """App 发布版本记录——每次发版打包后登记，App 内可查历史版本。"""
    __tablename__ = 'app_releases'

    id = Column(Integer, primary_key=True, autoincrement=True)
    version = Column(String(30), nullable=False)             # 完整版本号，如 1.0.0+2
    version_name = Column(String(30), nullable=False)        # 语义版本，如 1.0.0
    build_number = Column(Integer, default=0)                # 构建号，如 2
    platform = Column(String(20), default='android')         # android / ios
    apk_filename = Column(String(200), nullable=True)        # 归档文件名，如 traesolo-1.0.0+2_....apk
    changelog = Column(TEXT, nullable=True)                  # 变更说明
    released_at = Column(TIMESTAMP, default=datetime.now)    # 发版时间
    created_at = Column(TIMESTAMP, default=datetime.now)

    __table_args__ = (
        UniqueConstraint('version', 'platform', name='uq_app_release_version_platform'),
        Index('idx_app_release_platform', 'platform'),
        Index('idx_app_release_released', 'released_at'),
    )
