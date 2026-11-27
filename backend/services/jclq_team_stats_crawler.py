"""竞彩篮球 P2 球队攻防统计采集（500 fenxi lq 数据页）。

对标足球 Five00FenxiCrawler，但篮球源站页面结构不同：

- 竞彩足球 P2 源：``odds.500.com/fenxi/stat-{fixture_id}.shtml``（技术统计页，11 项）。
- **竞彩篮球无等价技术统计页**：实测 ``odds.500.com/lq/fenxi/stat-{fid}.shtml`` 与
  ``odds.500.com/fenxi/stat-{fid}.shtml`` 均返回足球模板或全 0，无篮球攻防数据。
  可用的篮球 P2 源是 **``odds.500.com/lq/shuju.php?id={fixture_id}``** 的
  「近期战绩」表（``div.record`` → ``tbody#away_num_target``/``tbody#home_num_target``），
  每行 ``div.lq_toolTips`` 含 ``awayscore``/``homescore``/``awayteamname``/``hometeamname``
  及单节分 ``awayscore1..4``/``homescore1..4``，可提取主客双方近 N 场得失分。

- 该页「技术统计」区（投篮/三分/罚球/篮板/助攻/失误）为受限 JS 动态，不可稳定解析，
  故本爬虫只落 **得分/失分（points_for/points_against）**，其余细分字段置空待后续补充。

- 行方向判定：近期战绩表每行是「该队过往一场比赛」，其主客身份与本场不同。
  以页面 ``<title>`` 的 ``{home}VS{away}`` 提取本场对阵双方队名，逐行按
  ``awayteamname``/``hometeamname`` 匹配判断该队得分列，保证 points_for/against 方向正确。

写入目标为 ``jclq_team_stats``（``(match_id_500, team_id, source)`` 唯一），
``source='500_fenxi'``，不造假细分字段。仅供学习研究，不构成投注建议。
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# 篮球 P2 数据页（lq 近期战绩）
LQ_SHuju_BASE = "https://odds.500.com/lq/shuju.php?id={fixture_id}"

# 近期战绩表容器 id（当前主队 / 当前客队 各自的近期战绩）
RECORD_TBODIES = ("home_num_target", "away_num_target")

# title 形如 "东南墨尔本VS墨尔本联(NBL) 数据分析 - ..."
TITLE_MATCH_RE = re.compile(r"^(?P<home>.+?)[Vv][Ss](?P<away>.+?)\((?P<league>[^)]*)\)")


def _to_int(value: Any) -> Optional[int]:
    """把 '120' / '120 ' / 120 安全转 int，无效返回 None。"""
    if value is None:
        return None
    s = str(value).strip()
    if not s or not re.fullmatch(r"-?\d+", s):
        return None
    try:
        return int(s)
    except ValueError:
        return None


class JclqTeamStatsCrawler:
    """竞彩篮球 P2 球队攻防统计采集器（500 lq shuju 近期战绩）。"""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://odds.500.com/",
        })

    # ---- 对外入口 ----

    def crawl_for_match(
        self,
        fixture_id: str,
        home_team_id: str,
        away_team_id: str,
        home_name: str = "",
        away_name: str = "",
    ) -> List[Dict[str, Any]]:
        """抓取单场近期战绩，返回两条主客 JclqTeamStat 字典（source='500_fenxi'）。

        仅当能从页面可靠判定双方且至少一方有近期战绩行时返回；否则返回 []。
        每条：{match_id_500, team_id, is_home, points_for, points_against,
               fg_made/tp_made/ft_made/...=None（细分置空）, source='500_fenxi'}。
        """
        fid = str(fixture_id or "").strip()
        if not fid:
            return []
        try:
            text = self._fetch(fid)
        except Exception as e:  # noqa: BLE001
            logger.warning("Jclq team stat fetch %s failed: %s", fid, e)
            return []
        if not text:
            return []

        soup = BeautifulSoup(text, "html.parser")
        title_text = self._page_title(soup)
        home_name, away_name = self._resolve_matchup(title_text, home_name, away_name)
        if not home_name or not away_name:
            logger.debug("lq shuju %s: 无法确定对阵双方（title=%r）", fid, title_text)
            return []

        rows: List[Dict[str, Any]] = []
        # 当前主队近期战绩（#home_num_target）→ 主队视角
        home_form = self._parse_form_rows(soup, "home_num_target", home_name, away_name)
        # 当前客队近期战绩（#away_num_target）→ 客队视角
        away_form = self._parse_form_rows(soup, "away_num_target", away_name, home_name)

        if home_form:
            rows.append({
                "match_id_500": fid,
                "team_id": home_team_id,
                "is_home": True,
                **self._agg_form(home_form),
                "source": "500_fenxi",
            })
        if away_form:
            rows.append({
                "match_id_500": fid,
                "team_id": away_team_id,
                "is_home": False,
                **self._agg_form(away_form),
                "source": "500_fenxi",
            })
        if not rows:
            logger.debug("lq shuju %s: 近期战绩表无可用行（home=%s away=%s）",
                         fid, home_name, away_name)
        return rows

    # ---- 页面抓取 ----

    def _fetch(self, fixture_id: str) -> Optional[str]:
        url = LQ_SHuju_BASE.format(fixture_id=fixture_id)
        try:
            r = self.session.get(url, timeout=30)
            r.raise_for_status()
            for enc in ("gbk", "utf-8"):
                try:
                    return r.content.decode(enc, errors="replace")
                except Exception:  # noqa: BLE001
                    continue
            return r.text
        except Exception as e:  # noqa: BLE001
            logger.warning("Jclq team stat fetch failed (%s): %s", url, e)
            return None

    @staticmethod
    def _page_title(soup: BeautifulSoup) -> str:
        return soup.title.get_text(" ", strip=True) if soup.title else ""

    @classmethod
    def _resolve_matchup(
        cls, title_text: str, fallback_home: str, fallback_away: str,
    ) -> Tuple[str, str]:
        """优先从 title 解析 {home}VS{away}；否则用传入队名。"""
        m = TITLE_MATCH_RE.match(title_text.strip())
        if m:
            home = m.group("home").strip()
            away = m.group("away").strip()
            if home and away:
                return home, away
        return (fallback_home or "").strip(), (fallback_away or "").strip()

    @classmethod
    def _parse_form_rows(
        cls, soup: BeautifulSoup, tbody_id: str,
        self_name: str, opp_name: str,
    ) -> List[Dict[str, int]]:
        """解析某 tbody（近 N 场）中「self_name 球队」的每场得失分。

        返回 [{"points_for": x, "points_against": y, "result": "H"/"A"}, ...]。
        每行主客方向按 awayteamname/hometeamname 匹配 self_name 判定：
        该队得分 = 其所在侧的 score，失分 = 对手侧 score。
        """
        tbody = soup.find("tbody", id=tbody_id)
        if tbody is None:
            return []
        rows: List[Dict[str, int]] = []
        for tr in tbody.find_all("tr"):
            for div in tr.find_all("div", class_="lq_toolTips"):
                away_score = _to_int(div.get("awayscore"))
                home_score = _to_int(div.get("homescore"))
                away_team = (div.get("awayteamname") or "").strip()
                home_team = (div.get("hometeamname") or "").strip()
                if away_score is None or home_score is None:
                    continue
                if away_team == self_name:
                    pf, pa, res = away_score, home_score, "H"  # 该队为客队视角，得分在 awayscore
                elif home_team == self_name:
                    pf, pa, res = home_score, away_score, "A"
                elif away_team == opp_name:
                    pf, pa, res = home_score, away_score, "A"
                elif home_team == opp_name:
                    pf, pa, res = away_score, home_score, "H"
                else:
                    continue  # 双方队名均不匹配（可能含队名变体），跳过该行
                rows.append({"points_for": pf, "points_against": pa, "result": res})
        return rows

    @staticmethod
    def _agg_form(rows: List[Dict[str, int]]) -> Dict[str, Optional[int]]:
        """聚合近 N 场得失分与胜负计数（当前 P2 仅落得分/失分均值字段）。

        细分投篮/三分/罚球/篮板/助攻/失误置空（源站受限，待后续补充）。
        """
        n = len(rows)
        if n == 0:
            return {
                "points_for": None, "points_against": None,
                "fg_made": None, "fg_attempted": None, "fg_pct": None,
                "tp_made": None, "tp_attempted": None, "tp_pct": None,
                "ft_made": None, "ft_attempted": None, "ft_pct": None,
                "rebounds": None, "assists": None, "turnovers": None,
            }
        # 该队视角：points_for = 该队得分均值，points_against = 该队失分均值
        return {
            "points_for": round(sum(r["points_for"] for r in rows) / n),
            "points_against": round(sum(r["points_against"] for r in rows) / n),
            "fg_made": None, "fg_attempted": None, "fg_pct": None,
            "tp_made": None, "tp_attempted": None, "tp_pct": None,
            "ft_made": None, "ft_attempted": None, "ft_pct": None,
            "rebounds": None, "assists": None, "turnovers": None,
        }


jclq_team_stats_crawler = JclqTeamStatsCrawler()
