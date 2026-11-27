"""竞彩篮球全玩法 SP 采集（trade.500.com/jclq）。

与竞彩足球 jingcai_trade_crawler 完全平行：
- 以 500 侧主键 ``process_id + process_date`` 为唯一键，直接落 ``jclq_match_odds`` 表，
  不做 team/league 名映射强约束，保证列表页不缺场次。
- 混合过关页（playid=313&g=2）单页含全部数据：主行胜负/让分胜负/大小分三组 SP，
  胜分差在 ``tr.bet-more-wrap`` 展开区（sbetbtn）。
- 胜分差专页（playid=276&g=2）每场一个 tr.bet-tb-tr，单 td 内两组 p.betbtn
  （data-type="sfc"），用于补齐混合过关页展开区可能解析不全的胜分差。
- 单关页（默认 ?date=...）只有让分胜负/大小分/胜分差，数据被混合过关页完全覆盖，不采集。

页面差异（相对足球）：
- 行属性无 data-fixtureid / data-simpleleagueid；指数侧 ID 只能从 td.td-data 内
  ``https://odds.500.com/lq/shuju.php?id=xxx`` 链接正则提取。
- data-rangfen（让分）/ data-yszf（预设总分）可带小数（如 -9.5 / 219.5）。
- 胜分差 data-value 为零填充字符串：主胜六档 "01"-"06"，客胜六档 "11"-"16"。
- subactive 键：sfdg/sfgg, rfsfdg/rfsfgg, sfcdg/sfcgg, dxfdg/dxfgg, hcdg/hcgg。
仅供学习研究，不构成投注建议。
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# 主域名（数据行由页面内嵌 HTML 渲染，无需额外 ajax）
TRADE_BASE = "https://trade.500.com/jclq/"

# 玩法页 playid
PLAY_SFC = 276       # 胜分差
PLAY_HHGG = 313      # 混合过关（单页含全部玩法）

# 数据行投注按钮 data-type 映射到玩法 key
BTN_TYPE_MAP = {
    "sf": "sf",
    "rfsf": "rfsf",
    "dxf": "dxf",
    "sfc": "sfc",
}

# subactive 键 → 玩法 key + 单关/过关
# 实际源站键：sf=胜负, rfsf=让分胜负, sfc=胜分差, dxf=大小分, hc=混合过关
SUBACTIVE_KEYS = {
    "sfdg": ("sf", "dg"), "sfgg": ("sf", "gg"),
    "rfsfdg": ("rfsf", "dg"), "rfsfgg": ("rfsf", "gg"),
    "sfcdg": ("sfc", "dg"), "sfcgg": ("sfc", "gg"),
    "dxfdg": ("dxf", "dg"), "dxfgg": ("dxf", "gg"),
    "hcdg": ("hc", "dg"), "hcgg": ("hc", "gg"),
}

# 各玩法选项顺序（前端展示 & 后端排序用）
# 说明：500 页面 data-value 格式：
#   sf/rfsf -> "1"=主胜 / "2"=主负（页面主负列在前）
#   dxf     -> "1"=大 / "2"=小
#   sfc     -> 客胜六档 "11".."16"（1-5 分 ... 26+），主胜六档 "01".."06"（零填充）
PLAY_OPTION_ORDER = {
    "sf": ["2", "1"],
    "rfsf": ["2", "1"],
    "dxf": ["1", "2"],
    "sfc": ["11", "12", "13", "14", "15", "16", "01", "02", "03", "04", "05", "06"],
}

# td-data 内指数链接 → fixture_id（篮球行无 data-fixtureid）
FIXTURE_LINK_RE = re.compile(r"odds\.500\.com/lq/shuju\.php\?id=(\d+)")


def _num(value: Any) -> Optional[float]:
    """把 '3.45' / '3.45↑' / '-' 安全转 float。"""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in ("-", "未开售", "—", ""):
        return None
    s = re.sub(r"[^\d.]", "", s)
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_bool_attr(value: Any) -> bool:
    return str(value or "").strip() == "1"


class JclqTradeCrawler:
    """竞彩篮球全玩法 SP 采集器。"""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
            ),
            "Referer": TRADE_BASE,
            "Accept": "text/html,application/xhtml+xml",
        })

    # ---- 对外入口 ----

    def crawl(self, days_ahead: int = 7, days_back: int = 0) -> List[Dict[str, Any]]:
        """抓取在售 + 可选历史销售日的全玩法数据。

        days_back>0 且 days_ahead==0 时按历史日期回补（赛果对照用）。
        """
        buckets: List[Dict[str, Any]] = []
        # 混合过关页：主行胜负/让分胜负/大小分 + 展开区胜分差
        buckets.extend(self._crawl_mix_page(days_ahead=days_ahead))
        # 胜分差专页补齐展开区可能解析不全的 sfc
        buckets.extend(self._crawl_single_play(PLAY_SFC, days_ahead=days_ahead, play_key="sfc"))
        # 历史销售日回补（篮球源站仅约 7 天回溯）
        if int(days_back or 0) > 0 and int(days_ahead or 0) == 0:
            for offset in range(1, int(days_back) + 1):
                d = date.today() - timedelta(days=offset)
                ds = d.strftime("%Y-%m-%d")
                buckets.extend(self._crawl_mix_page(date_str=ds))
                buckets.extend(self._crawl_single_play(PLAY_SFC, date_str=ds, play_key="sfc"))
        return self._merge_rows(buckets)

    # ---- 页面抓取 ----

    def _fetch(self, url: str) -> Optional[str]:
        try:
            r = self.session.get(url, timeout=30)
            r.raise_for_status()
            for enc in ("gbk", "utf-8"):
                try:
                    return r.content.decode(enc, errors="replace")
                except Exception:
                    continue
            return r.text
        except Exception as e:  # noqa: BLE001
            logger.warning("Jclq trade fetch failed (%s): %s", url, e)
            return None

    def _crawl_mix_page(self, days_ahead: int = 7, date_str: Optional[str] = None) -> List[Dict[str, Any]]:
        """混合过关页（playid=313&g=2）抓全，返回按 process 主键去重的比赛列表。"""
        url = f"{TRADE_BASE}?playid={PLAY_HHGG}&g=2"
        if date_str:
            url += f"&date={date_str}"
        html = self._fetch(url)
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        rows = self._parse_rows(soup, url, date_str=date_str)
        logger.info("Jclq mix crawled %s rows from %s", len(rows), url)
        return rows

    def _crawl_single_play(
        self, play_id: int, days_ahead: int = 7, play_key: str = "", date_str: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """单玩法页（如胜分差 276）抓取，用于补齐混过关页缺失的玩法。"""
        url = f"{TRADE_BASE}?playid={play_id}&g=2"
        if date_str:
            url += f"&date={date_str}"
        html = self._fetch(url)
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        rows = self._parse_rows(soup, url, date_str=date_str, force_play=play_key)
        logger.info("Jclq play%d crawled %s rows from %s", play_id, len(rows), url)
        return rows

    # ---- 行解析 ----

    def _merge_rows(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """跨页合并相同 process_key 的行：保留完整 odds 与标量。"""
        merged: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            key = row["process_key"]
            existing = merged.get(key)
            if not existing:
                merged[key] = row
                continue
            # 合并玩法 SP（保留非空值）
            for play_key, play_odds in (row.get("odds") or {}).items():
                existing.setdefault("odds", {}).setdefault(play_key, {})
                for opt, sp in play_odds.items():
                    if sp is not None:
                        existing["odds"][play_key][opt] = sp
            # 补齐缺失标量
            for k in ("subactive", "kdg", "is_end", "handicap", "preset_total",
                      "home_goals", "away_goals", "result"):
                if row.get(k) not in (None, "", {}, []) and existing.get(k) in (None, "", {}, []):
                    existing[k] = row[k]
        return list(merged.values())

    def _parse_rows(
        self, soup: BeautifulSoup, url: str,
        date_str: Optional[str] = None, force_play: str = "",
    ) -> List[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        seen: Dict[str, Dict[str, Any]] = {}
        for tr in soup.select("table.bet-tb tr.bet-tb-tr"):
            item = self._parse_row(tr, date_str, force_play=force_play)
            if not item:
                continue
            key = item["process_key"]
            existing = seen.get(key)
            if existing:
                # 合并：单玩法页仅补齐对应玩法 SP，不覆盖混过关完整数据
                for play_key, play_odds in (item.get("odds") or {}).items():
                    existing.setdefault("odds", {}).setdefault(play_key, {})
                    for opt, sp in play_odds.items():
                        if sp is not None:
                            existing["odds"][play_key][opt] = sp
                # 补齐其他标量字段（仅当缺失）
                for k in ("subactive", "kdg", "is_end", "handicap", "preset_total"):
                    if item.get(k) not in (None, "", {}, []) and existing.get(k) in (None, "", {}, []):
                        existing[k] = item[k]
                continue
            seen[key] = item
            matches.append(item)
        return matches

    def _parse_row(
        self, tr, date_str: Optional[str] = None, force_play: str = "",
    ) -> Optional[Dict[str, Any]]:
        try:
            process_id = (tr.get("data-processid") or "").strip()
            process_date = (tr.get("data-processdate") or date_str or "").strip()
            if not process_id or not process_date:
                return None

            # 基础信息
            home_name = (tr.get("data-homesxname") or "").strip()
            away_name = (tr.get("data-awaysxname") or "").strip()
            if not home_name or not away_name:
                # 兜底从 td[3] 的 VS 文本解析
                tds = tr.find_all("td", recursive=False)
                if len(tds) >= 4:
                    vs = tds[3].get_text(" ", strip=True)
                    m = re.match(r"(.+?)\s+[Vv][Ss]\s+(.+)", vs)
                    if m:
                        home_name, away_name = m.group(1).strip(), m.group(2).strip()
            if not home_name or not away_name:
                return None

            process_key = f"{process_id}|{process_date}"
            is_end = _parse_bool_attr(tr.get("data-isend"))

            odds: Dict[str, Dict[str, Optional[float]]] = {}
            subactive: Dict[str, bool] = self._parse_subactive(tr)

            # 主行胜负/让分胜负/大小分（胜分差专页的主行按钮为 sfc，一并收集）
            odds.update(self._extract_main_sp(tr))
            # 扩展行：胜分差
            odds.update(self._extract_extra_sp(tr))

            # 让分盘口 + 大小分预设总分（均可带小数）
            handicap = self._parse_handicap(tr)
            preset_total = self._parse_preset_total(tr)

            # 单关可用性：data-kdg 或 subactive 中任一玩法 dg=1
            kdg = _parse_bool_attr(tr.get("data-kdg"))
            if not kdg:
                kdg = any(
                    subactive.get(p, {}).get("dg", False)
                    for p in ("sf", "rfsf", "dxf", "sfc", "hc")
                )

            # 赛果（历史对照）
            home_goals, away_goals, result = self._parse_result(tr, is_end)

            match_date, match_time = self._parse_match_time(tr, process_date)

            return {
                "process_key": process_key,
                "process_id": process_id,
                "process_date": process_date,
                "match_num": (tr.get("data-matchnum") or "").strip(),
                "fixture_id": self._parse_fixture_id(tr),
                "match_id": (tr.get("data-matchid") or "").strip() or None,
                "home_team_id": (tr.get("data-homeid") or "").strip() or None,
                "away_team_id": (tr.get("data-awayid") or "").strip() or None,
                "league_name": (tr.get("data-simpleleague") or "").strip(),
                # 篮球行无 data-simpleleagueid
                "league_rank": None,
                "home_name": home_name,
                "away_name": away_name,
                "match_date": match_date,
                "match_time": match_time,
                "buy_end_time": (tr.get("data-buyendtime") or "").strip() or None,
                "is_end": is_end,
                "handicap": handicap,
                "preset_total": preset_total,
                "kdg": kdg,
                "subactive": subactive,
                "odds": odds,
                "home_goals": home_goals,
                "away_goals": away_goals,
                "result": result,
                "source": "500_trade_jclq",
            }
        except Exception as e:  # noqa: BLE001
            logger.debug("Jclq row parse failed: %s", e)
            return None

    def _parse_subactive(self, tr) -> Dict[str, Dict[str, bool]]:
        """解析 subactive 为嵌套结构：{"sf": {"dg": true, "gg": true}, ...}。"""
        out: Dict[str, Dict[str, bool]] = {}
        raw = (tr.get("data-subactive") or "").strip()
        for pair in raw.split(","):
            if ":" not in pair:
                continue
            k, v = pair.split(":", 1)
            play, mode = SUBACTIVE_KEYS.get(k.strip(), (None, None))
            if play:
                out.setdefault(play, {})[mode] = v.strip() == "1"
        return out

    def _extract_main_sp(self, tr) -> Dict[str, Dict[str, Optional[float]]]:
        """主行胜负/让分胜负/大小分：data-type in (sf, rfsf, dxf) 的按钮。

        胜分差专页（276）的按钮也在主行，data-type 为 sfc，
        一并收集，便于独立页作为混过关的补齐源。
        """
        out: Dict[str, Dict[str, Optional[float]]] = {}
        for btn in tr.select("p.betbtn"):
            btype = (btn.get("data-type") or "").strip()
            if btype not in BTN_TYPE_MAP:
                continue
            value = (btn.get("data-value") or "").strip()
            sp = _num(btn.get("data-sp"))
            out.setdefault(btype, {})[value] = sp
        return out

    def _extract_extra_sp(self, tr) -> Dict[str, Dict[str, Optional[float]]]:
        """扩展行胜分差：bet-more-wrap 内 sbetbtn。"""
        out: Dict[str, Dict[str, Optional[float]]] = {}
        wrap = self._find_extra_wrap(tr)
        if not wrap:
            return out
        for btn in wrap.select("p.sbetbtn"):
            btype = (btn.get("data-type") or "").strip()
            if btype not in BTN_TYPE_MAP:
                continue
            value = (btn.get("data-value") or "").strip()
            sp = _num(btn.get("data-sp"))
            out.setdefault(btype, {})[value] = sp
        return out

    def _find_extra_wrap(self, tr):
        """定位本场扩展行（胜分差），兼容源站缺失 </tr> 的畸形结构。"""
        for child in tr.children:
            if getattr(child, "name", None) != "tr":
                continue
            classes = child.get("class") or []
            if "bet-more-wrap" in classes:
                return child
            if "bet-tb-tr" in classes:
                return None
        nxt = tr.find_next_sibling("tr")
        if nxt and "bet-more-wrap" in (nxt.get("class") or []):
            return nxt
        return None

    def _parse_fixture_id(self, tr) -> Optional[str]:
        """篮球行无 data-fixtureid：从 td.td-data 内指数链接提取。"""
        for a in tr.select("td.td-data a"):
            href = a.get("href") or ""
            m = FIXTURE_LINK_RE.search(href)
            if m:
                return m.group(1)
        return None

    def _parse_handicap(self, tr) -> Optional[float]:
        raw = (tr.get("data-rangfen") or "").strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    def _parse_preset_total(self, tr) -> Optional[float]:
        raw = (tr.get("data-yszf") or "").strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    def _parse_result(self, tr, is_end: bool):
        """从行内 .team-bf / a.team-bf 机会性提取赛果（篮球无平局）。"""
        home_goals = away_goals = result = None
        score_el = tr.select_one(".team-bf, a.team-bf")
        if not score_el:
            return home_goals, away_goals, result
        txt = score_el.get_text(strip=True)
        if ":" not in txt:
            return home_goals, away_goals, result
        parts = txt.split(":")
        try:
            home_goals = int(parts[0])
            away_goals = int(parts[1])
            if home_goals > away_goals:
                result = "H"
            elif home_goals < away_goals:
                result = "A"
        except ValueError:
            pass
        return home_goals, away_goals, result

    def _parse_match_time(self, tr, process_date: str):
        """解析开赛时间；无明确日期时用销售日。"""
        match_date_attr = (tr.get("data-matchdate") or "").strip()
        match_time_attr = (tr.get("data-matchtime") or "").strip()
        mdate = match_date_attr or process_date
        if match_time_attr and ":" in match_time_attr and "-" not in match_time_attr:
            try:
                dt = datetime.strptime(f"{mdate} {match_time_attr}", "%Y-%m-%d %H:%M")
                return dt.date(), dt.strftime("%H:%M")
            except ValueError:
                pass
        try:
            d = datetime.strptime(mdate, "%Y-%m-%d").date()
            return d, match_time_attr
        except ValueError:
            return None, match_time_attr


# 便于外部复用：按玩法取选项顺序
def option_order(play: str) -> List[str]:
    return PLAY_OPTION_ORDER.get(play, [])


# 供 crawler_service 复用：把采集结果落库前的归一化（可选）
def normalize_odds_for_play(row: Dict[str, Any], play: str) -> Dict[str, Optional[float]]:
    """从采集行中取出某玩法的 {option: sp}。"""
    return (row.get("odds") or {}).get(play) or {}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    crawler = JclqTradeCrawler()
    rows = crawler.crawl(days_ahead=1)
    print(f"crawled {len(rows)} rows")
    for r in rows[:3]:
        print(r["process_key"], r["home_name"], "vs", r["away_name"], r["odds"])
