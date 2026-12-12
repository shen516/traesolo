"""Phase C 分场景 walk-forward 回测选优：默认权重 vs 场景调制权重。

用法：
  python scripts/evaluate_scenario_weights.py              # dry-run：只打印评估报告，不改配置
  python scripts/evaluate_scenario_weights.py --apply      # 备份 config 后把决策为 enable 的场景置 effective: true
  python scripts/evaluate_scenario_weights.py --rollback   # 恢复最近一次 config 备份并打印备份文件名

可选参数：--config PATH（默认 backend/config.yaml，测试用临时文件）
          --min-samples N（闸门1，默认 200）  --min-improvement X（闸门2，默认 0.01）
          --max-shift X（闸门3 权重变动截断，默认 0.30）  --limit N（评估最多取最近 N 场）
          --report-out PATH（可选，落盘 JSON 报告）

说明：--apply 只把决策为 enable 的场景置 effective: true；keep_shadow / insufficient
一律不改动（保守：不自动关闭已生效场景）。--rollback 恢复后请人工核对 config。
"""
import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.scenario_eval import (  # noqa: E402
    MAX_WEIGHT_SHIFT,
    MIN_RPS_IMPROVEMENT,
    MIN_SCENARIO_SAMPLES,
    evaluate_scenario_weights,
    select_strategies,
)

BACKUP_GLOB = "config.yaml.bak-*"


def backup_config(config_path: Path) -> Path:
    """写前备份：config.yaml.bak-<时间戳>，返回备份路径。"""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = config_path.with_name(f"{config_path.name}.bak-{ts}")
    shutil.copy2(config_path, backup)
    return backup


def _set_effective(lines: list, scenario: str, value: bool) -> bool:
    """文本级替换 `      Sx:` 块内的 effective 行，保留其余格式与注释。"""
    header = re.compile(rf"^      {re.escape(scenario)}:\s*$")
    eff = re.compile(r"^(\s*effective:\s*)(true|false)\s*$")
    in_block = False
    for i, line in enumerate(lines):
        if not in_block:
            if header.match(line):
                in_block = True
            continue
        # 块结束：遇到同级（6 空格）新键或更低缩进的非空非注释行
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            indent = len(line) - len(line.lstrip(" "))
            if indent <= 6 and not header.match(line):
                break
        m = eff.match(line)
        if m:
            lines[i] = f"{m.group(1)}{str(value).lower()}"
            return True
    return False


def apply_decisions(config_path: Path, decisions: dict) -> Path:
    """把决策为 enable 的场景写回 config（effective: true）；先备份，返回备份路径。

    采用最小文本级替换以保留 YAML 注释（项目 config.yaml 注释密集，
    ruamel/pyyaml 往返会丢注释或重排，代价过高）。
    """
    backup = backup_config(config_path)
    text = config_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    changed = []
    for tag, d in decisions.items():
        if d.get("action") != "enable":
            continue
        if _set_effective(lines, tag, True):
            changed.append(tag)
    if changed:
        config_path.write_text("\n".join(lines) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    print(f"[apply] 备份：{backup.name}；置 effective: true 的场景：{changed or '无'}")
    return backup


def rollback_config(config_path: Path) -> Path:
    """恢复最近一次 config.yaml.bak-* 备份，返回备份路径；无备份返回 None。"""
    backups = sorted(config_path.parent.glob(f"{config_path.name}.bak-*"))
    if not backups:
        print("[rollback] 未找到备份文件（config.yaml.bak-*）")
        return None
    latest = backups[-1]
    shutil.copy2(latest, config_path)
    print(f"[rollback] 已恢复备份：{latest.name}")
    return latest


def _print_report(eval_result: dict, decisions: dict) -> None:
    print("\n场景 | 样本 | RPS(默认) | RPS(场景) | 相对改善 | 决策 | 理由")
    for tag in sorted(eval_result):
        d = decisions[tag]
        print(
            f"{tag} | {d['samples']} | {d['rps_default']:.4f} | {d['rps_scenario']:.4f} "
            f"| {d['delta']:+.2%} | {d['action']} | {d['reason']}"
        )
    missing = {"S0", "S1", "S2", "S3", "S4", "S5"} - set(eval_result)
    if missing:
        print(f"未命中场景（无样本或离线不可得，如 S5 降级告警）：{sorted(missing)}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="分场景 walk-forward 回测选优")
    parser.add_argument("--apply", action="store_true", help="把 enable 决策写回 config（先备份）")
    parser.add_argument("--rollback", action="store_true", help="恢复最近一次 config 备份")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent.parent / "config.yaml"))
    parser.add_argument("--min-samples", type=int, default=MIN_SCENARIO_SAMPLES)
    parser.add_argument("--min-improvement", type=float, default=MIN_RPS_IMPROVEMENT)
    parser.add_argument("--max-shift", type=float, default=MAX_WEIGHT_SHIFT)
    parser.add_argument("--limit", type=int, default=0, help="最多取最近 N 场完赛（0=全部）")
    parser.add_argument("--report-out", default="", help="可选：JSON 报告落盘路径")
    args = parser.parse_args(argv)

    config_path = Path(args.config)
    if args.rollback:
        return 0 if rollback_config(config_path) else 1

    from db.database import SessionLocal
    from db.models import Match
    from services.ensemble_registry import get_ensemble
    from services.prediction_scenario import load_scenario_cfg, scenario_enabled
    from services.train.hyperparam import precompute_components

    sc_cfg = load_scenario_cfg()
    if not scenario_enabled(sc_cfg):
        print("ensemble.scenarios.enabled=false，无场景策略可评估")
        return 0

    db = SessionLocal()
    try:
        q = (
            db.query(Match)
            .filter(Match.status == "finished", Match.home_goals.isnot(None), Match.away_goals.isnot(None))
            .order_by(Match.match_date)
        )
        matches = q.all()
        if args.limit and len(matches) > args.limit:
            matches = matches[-args.limit:]
        ensemble = get_ensemble()
        cache = precompute_components(matches, ensemble)
    finally:
        db.close()

    if not cache:
        print("insufficient：无可用完赛样本，不写 config")
        return 0

    eval_result = evaluate_scenario_weights(
        cache, ensemble.weights, cfg=sc_cfg, max_shift=args.max_shift,
        folds=int((ensemble.evaluation or {}).get("walk_forward_folds") or 3),
        calibration_bins=int((ensemble.evaluation or {}).get("calibration_bins") or 5),
    )
    decisions = select_strategies(
        eval_result, min_samples=args.min_samples, min_improvement=args.min_improvement
    )
    _print_report(eval_result, decisions)

    if args.report_out:
        out = Path(args.report_out)
        out.write_text(
            json.dumps({"eval": eval_result, "decisions": decisions}, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"[report] 已落盘：{out}")

    if args.apply:
        if any(d.get("action") == "enable" for d in decisions.values()):
            apply_decisions(config_path, decisions)
        else:
            print("[apply] 无 enable 决策，不写 config")
    else:
        print("dry-run：未改配置（--apply 写回，--rollback 回滚）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
