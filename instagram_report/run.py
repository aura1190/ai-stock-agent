"""CLI: python -m instagram_report.run --date YYYY-MM-DD [--set kr|us|all] [--dry-run | --post]

Two strictly market-separated card sets per date, each 3 cards (1080x1350):
- kr (한국 주식 세트, 한국 기준): ONLY Korean content — KOSPI, KOSDAQ,
  Korean stocks, USD/KRW. Basis: the Korean close on the report date
  (15:30 KST).
- us (미국 주식 세트, 미국 기준): ONLY US content — S&P 500, NASDAQ,
  Dow Jones, US stocks, VIX, US 10Y Treasury Yield, US news.
  Basis: yesterday's US close — the last completed US session before
  the report date (16:00 EST). Generatable any time; it never waits
  for today's US close and never uses an intraday bar.

Layout: cards/<date>/variant-<a|b>/<kr|us>/card1-<date>.jpg ... card3-<date>.jpg,
runs/<date>/variant-<a|b>/<kr|us>/validation.json (+ caption.txt, snapshot),
runs/<date>/variant-<a|b>/validation.json (combined summary).

Variants (--variant a|b, default a):
- a (쉬운 설명): RSI / MACD histogram content stays, each indicator
  followed by one short plain-Korean sentence saying what it means.
- b (제거): ALL RSI / MACD histogram content removed; the freed space
  is filled with remaining already-collected data only. Card 2 (both
  sets) shows no 1-day figures next to the indices (no 1-day bar row;
  the 5-day bar shows its number next to it, just like the 20-day
  bar). Every card carries a small "@stock.sum" watermark at the
  bottom left. Card 4 was deleted entirely 2026-12-11.
Both variants have no gold underline bar under the card 1 headline.

--dry-run (default): collect -> render -> validate -> write cards + logs, no post.
--post: same, then duplicate-check (per set) and publish via instagram-cli, then verify.
INSTAGRAM_DRY_RUN=1 also forces dry-run.
--reel: also render a short vertical reel video (1080x1920, 30fps,
<60s) + JPEG cover from the same collected data, validate it, and
(with --post) publish it as a reel with the same caption; reels are
recorded in posted_log.json with kind="reel" so a posted carousel
never blocks its reel (and vice versa).
--data reuses one collected snapshot JSON (single-set runs only);
--data-kr / --data-us reuse one snapshot per set with --set all.

Korean market holidays: when the KR set is requested (--set kr or
--set all) and KOSPI's last close (as_of) is 1..10 calendar days before
the report date (e.g. report date 2026-12-31, KOSPI last close
2026-12-30), the report date is treated as a Korean market holiday and
the KR set is skipped gracefully (status SKIPPED_HOLIDAY, no cards /
caption / post, exit code 0) while the US set still runs normally.
A missing KOSPI as_of or a gap of more than 10 days stays a hard data
error (FAILED), never a silent skip. Direct validate() calls keep the
strict KR rule (as_of == report date).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from instagram_report import ACCOUNT_FBID, ACCOUNT_USERNAME  # noqa: E402
from instagram_report.caption import build_caption  # noqa: E402
from instagram_report.cards import render_all  # noqa: E402
from instagram_report.collect import (  # noqa: E402
    BASES, SET_LABELS, USCloseNotAvailableError, collect_daily, save_snapshot)
from instagram_report.dedup import (already_posted, already_posted_basis,
                                    content_hash, record_post)  # noqa: E402
from instagram_report.publish import (  # noqa: E402
    extract_post_url, publish_carousel, publish_reel, verify_posted)
from instagram_report.validate import (  # noqa: E402
    ValidationError, validate, validate_reel)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BASE = Path(__file__).resolve().parent
CARDS_DIR = BASE / "cards"
RUNS_DIR = BASE / "runs"
REELS_DIR = BASE / "reels"

# A Korean market holiday/weekend gap between the report date and KOSPI's
# last close is at most this many calendar days (the longest Korean
# holiday stretch, e.g. Chuseok/Seollal + weekends, stays under 10).
# Anything older is a real stale-data failure, never a holiday skip.
KR_HOLIDAY_SKIP_MAX_DAYS = 10


def _load_snapshot(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def kr_holiday_check(data: dict, report_date: str) -> tuple[str, str]:
    """Classify the KR set against the Korean market calendar.

    Uses the collected KOSPI index reference date (``as_of``) — the last
    completed Korean trading day on or before the report date. Returns
    ``(state, detail)``:

    - ``("holiday", as_of)``: the report date appears to be a Korean
      market holiday/weekend — KOSPI last closed 1..10 calendar days
      before the report date. Caller skips the KR set gracefully.
    - ``("ok", as_of)``: KOSPI closed on the report date (normal day).
      Caller proceeds with rendering and validation as usual.
    - ``("stale", detail)``: KOSPI's reference date is missing/unusable
      or the gap is outside the holiday range (a different day, a
      future date, or more than 10 days old). Real data error — caller
      fails loudly instead of skipping.
    """
    report = date.fromisoformat(report_date)
    kospi = (data.get("indices") or {}).get("KOSPI") or {}
    as_of_str = kospi.get("as_of") if kospi.get("success") else None
    if not as_of_str:
        return "stale", "KOSPI 기준일(as_of)이 없어 휴장일 여부를 판단할 수 없음"
    try:
        as_of = date.fromisoformat(str(as_of_str))
    except ValueError:
        return "stale", f"KOSPI 기준일 형식 오류: {as_of_str!r}"
    gap = (report - as_of).days
    if gap == 0:
        return "ok", str(as_of_str)
    if 0 < gap <= KR_HOLIDAY_SKIP_MAX_DAYS:
        return "holiday", str(as_of_str)
    return "stale", (
        f"KOSPI 최근 종가 {as_of_str} — 보고일 {report_date}와 {gap}일 차이"
        f"(휴장일 건너뛰기 범위 {KR_HOLIDAY_SKIP_MAX_DAYS}일 초과 또는 보고일 이후)")


def _run_one_set(date_str: str, basis: str, dry_run: bool, post: bool,
                 data_path: str | None, variant: str = "a",
                 reel: bool = False) -> dict:
    """Collect, render, validate (and optionally post) one set.

    With ``reel`` also renders + validates the reel video (and, when
    posting, publishes it as a reel with the same caption after the
    carousel). Returns the per-set log dict. Raises SystemExit-style via
    return status in the dict; never raises for a US-close-not-ready situation.
    """
    label = SET_LABELS[basis]
    out_dir = CARDS_DIR / date_str / f"variant-{variant}" / basis
    runs_dir = RUNS_DIR / date_str / f"variant-{variant}" / basis
    runs_dir.mkdir(parents=True, exist_ok=True)

    if data_path:
        data = _load_snapshot(data_path)
        if data.get("basis_set") not in (None, basis):
            raise ValueError(
                f"snapshot {data_path} is basis {data.get('basis_set')!r}, "
                f"not {basis!r}")
        data["basis_set"] = basis
        data.setdefault("set_label", label)
    else:
        logger.info("collecting %s market data for %s ...", label, date_str)
        try:
            data = collect_daily(date_str, basis=basis)
        except USCloseNotAvailableError as exc:
            # No longer raised by the current collection (the US set uses
            # yesterday's close); kept as a defensive catch.
            log = {"date": date_str, "basis_set": basis, "set_label": label,
                   "variant": variant,
                   "status": "FAILED", "error": str(exc),
                   "hint": "미국 세트는 어제 종가 기준이므로 다시 실행하세요."}
            (runs_dir / "validation.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.error("US set not ready: %s", exc)
            return log

    # Korean market holiday (weekend / KRX closed): skip the KR set
    # gracefully instead of failing validation on yesterday's close.
    # Missing/unusable KOSPI as_of or a gap > KR_HOLIDAY_SKIP_MAX_DAYS
    # stays a hard data failure (fails loudly, exit code 2).
    if basis == "kr":
        state, detail = kr_holiday_check(data, date_str)
        if state == "holiday":
            message = (f"휴장일로 건너뜀 (보고일 {date_str}, "
                       f"KOSPI 최근 종가 {detail})")
            log = {"date": date_str, "basis_set": basis, "set_label": label,
                   "variant": variant, "status": "SKIPPED_HOLIDAY",
                   "reason": "korean_market_holiday",
                   "kospi_last_close": detail, "message": message,
                   "dry_run": dry_run,
                   "collected_at_utc": data.get("collected_at_utc"),
                   "data_basis": data.get("data_basis")}
            (runs_dir / "validation.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info("[%s] %s", label, message)
            return log
        if state == "stale":
            error = f"{detail} — 한국 휴장일 여부로 건너뛸 수 없는 데이터 오류"
            log = {"date": date_str, "basis_set": basis, "set_label": label,
                   "variant": variant, "status": "FAILED", "error": error,
                   "collected_at_utc": data.get("collected_at_utc"),
                   "data_basis": data.get("data_basis")}
            (runs_dir / "validation.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.error("VALIDATION FAILED [%s]: %s — post aborted", label, error)
            return log

    if not data_path:
        save_snapshot(data, runs_dir)

    paths, rendered = render_all(data, out_dir, variant=variant)
    caption = build_caption(data)
    (runs_dir / "caption.txt").write_text(caption, encoding="utf-8")
    try:
        checks = validate(data, rendered, caption, basis=basis, variant=variant)
    except ValidationError as exc:
        log = {"date": date_str, "basis_set": basis, "set_label": label,
               "variant": variant,
               "status": "FAILED", "error": str(exc),
               "collected_at_utc": data.get("collected_at_utc"),
               "data_basis": data.get("data_basis")}
        (runs_dir / "validation.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.error("VALIDATION FAILED [%s]: %s — post aborted", label, exc)
        return log
    digest = content_hash(caption, paths)
    _basis_dates = [d for d in ((data.get("data_basis") or {}).get("indices") or {}).values() if d]
    basis_date = max(_basis_dates) if _basis_dates else None
    log = {"date": date_str, "basis_set": basis, "set_label": label,
           "variant": variant,
           "status": "VALIDATED", "dry_run": dry_run,
           "content_hash": digest, "checks": checks,
           "account": ACCOUNT_USERNAME, "account_id": ACCOUNT_FBID,
           "cards": [str(p) for p in paths], "caption": caption,
           "collected_at_utc": data.get("collected_at_utc"),
           "data_basis": data.get("data_basis")}
    (runs_dir / "validation.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("validation passed [%s]: %s", label, checks)

    # --- Reel (same collected data, same caption) -------------------
    reel_log: dict = {}
    if reel:
        reel_dir = REELS_DIR / date_str / f"variant-{variant}" / basis
        try:
            # The reel renderer (instagram_report/reels.py) is optional and
            # was never committed to this repository — import it lazily so
            # card generation (the CI workflow) works without it, and fail
            # the reel step with a clear message when --reel is requested.
            try:
                from instagram_report.reels import render_reel
            except ImportError as exc:
                raise RuntimeError(
                    "릴스 렌더러(instagram_report/reels.py)가 저장소에 없어 "
                    "--reel 을 사용할 수 없습니다. 카드만 생성하려면 --reel 없이 실행하세요."
                ) from exc
            video_path, cover_path, slide_lines, meta = render_reel(data, reel_dir)
            reel_checks = validate_reel(data, slide_lines, caption, basis=basis)
        except (RuntimeError, ValidationError) as exc:
            reel_log = {"status": "FAILED", "error": str(exc),
                        "date": date_str, "basis_set": basis,
                        "variant": variant}
            (runs_dir / "reel-validation.json").write_text(
                json.dumps(reel_log, ensure_ascii=False, indent=2), encoding="utf-8")
            log["reel"] = reel_log
            (runs_dir / "validation.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.error("REEL FAILED [%s]: %s — reel aborted", label, exc)
            return log
        reel_caption = caption + "\n\n🎵 Music: Carefree by Kevin MacLeod (CC BY 4.0)"
        reel_digest = content_hash(reel_caption, [video_path])
        reel_log = {"date": date_str, "basis_set": basis, "set_label": label,
                    "variant": variant, "status": "VALIDATED", "dry_run": dry_run,
                    "content_hash": reel_digest, "checks": reel_checks,
                    "video": str(video_path), "cover": str(cover_path),
                    "meta": meta, "caption": reel_caption,
                    "collected_at_utc": data.get("collected_at_utc"),
                    "data_basis": data.get("data_basis")}
        (runs_dir / "reel-validation.json").write_text(
            json.dumps(reel_log, ensure_ascii=False, indent=2), encoding="utf-8")
        log["reel"] = reel_log
        logger.info("reel validation passed [%s]: %s", label, reel_checks)

    if dry_run:
        logger.info("dry-run [%s]: cards written to %s (no post)", label, out_dir)
        return log

    if (already_posted(date_str, digest, set_name=basis, kind="carousel")
            or already_posted_basis(basis_date, set_name=basis, kind="carousel")):
        log["status"] = "DUPLICATE"
        logger.error("duplicate: %s %s with this content hash was already posted",
                     date_str, label)
    else:
        result = publish_carousel(paths, caption)
        post_url = extract_post_url(result)
        logger.info("publish result [%s]: %s", label, json.dumps(result, ensure_ascii=False)[:1000])
        verification = verify_posted()
        posts = verification.get("posts") or []
        verified_url = None
        if posts:
            first = posts[0] if isinstance(posts[0], dict) else {}
            verified_url = first.get("permalink") or first.get("url") or first.get("link")
        final_url = verified_url or post_url
        record_post(date_str, digest, caption, final_url, paths, set_name=basis,
                    kind="carousel", basis_date=basis_date)
        log.update({"status": "POSTED", "post_url": final_url,
                    "publish_result": result, "verified_posts_count": verification.get("count")})
        print(f"POSTED [{label}]: {final_url or '(URL not returned — see validation.json)'}")
        print(f"CAPTION [{label}]:\n{caption}")

    # --- Reel post (after the carousel) ------------------------------
    if reel and reel_log.get("status") == "VALIDATED":
        if (already_posted(date_str, reel_log["content_hash"], set_name=basis,
                           kind="reel")
                or already_posted_basis(basis_date, set_name=basis, kind="reel")):
            reel_log["status"] = "DUPLICATE"
            logger.error("duplicate reel: %s %s already posted", date_str, label)
        else:
            reel_result = publish_reel(Path(reel_log["video"]), Path(reel_log["cover"]),
                                       reel_log["caption"])
            reel_url = extract_post_url(reel_result)
            logger.info("reel publish result [%s]: %s", label,
                        json.dumps(reel_result, ensure_ascii=False)[:1000])
            verification = verify_posted()
            posts = verification.get("posts") or []
            verified_url = None
            if posts:
                first = posts[0] if isinstance(posts[0], dict) else {}
                verified_url = first.get("permalink") or first.get("url") or first.get("link")
            final_reel_url = verified_url or reel_url
            record_post(date_str, reel_log["content_hash"], reel_log["caption"], final_reel_url,
                        [Path(reel_log["video"])], set_name=basis, kind="reel",
                        basis_date=basis_date)
            reel_log.update({"status": "POSTED", "post_url": final_reel_url,
                             "publish_result": reel_result,
                             "verified_posts_count": verification.get("count")})
            print(f"POSTED REEL [{label}]: {final_reel_url or '(URL not returned — see reel-validation.json)'}")
        (runs_dir / "reel-validation.json").write_text(
            json.dumps(reel_log, ensure_ascii=False, indent=2), encoding="utf-8")
        log["reel"] = reel_log

    (runs_dir / "validation.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def main() -> int:
    ap = argparse.ArgumentParser(description="Instagram daily stock report (KR + US basis sets)")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--set", dest="sets", default="all",
                    choices=["kr", "us", "all"],
                    help="which set(s) to generate: kr (한국 기준), us (미국 기준), all")
    ap.add_argument("--variant", default="a", choices=["a", "b"],
                    help="card variant: a = RSI/MACD kept with plain-Korean "
                         "explanations, b = RSI/MACD removed entirely "
                         "(default: a)")
    ap.add_argument("--post", action="store_true", help="publish for real via instagram-cli")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--reel", action="store_true",
                    help="also render (and with --post, publish) the vertical "
                         "reel video for each set, with the same caption")
    ap.add_argument("--data", help="reuse a collected snapshot JSON (single-set runs only)")
    ap.add_argument("--data-kr", help="reuse a collected snapshot JSON for the KR set")
    ap.add_argument("--data-us", help="reuse a collected snapshot JSON for the US set")
    args = ap.parse_args()
    dry_run = args.dry_run or os.environ.get("INSTAGRAM_DRY_RUN") == "1" or not args.post

    bases = list(BASES) if args.sets == "all" else [args.sets]
    if args.data and len(bases) > 1:
        ap.error("--data works with a single --set only; use --data-kr/--data-us with --set all")
    data_paths = {}
    if args.data:
        data_paths[bases[0]] = args.data
    if args.data_kr:
        data_paths["kr"] = args.data_kr
    if args.data_us:
        data_paths["us"] = args.data_us

    runs_dir = RUNS_DIR / args.date / f"variant-{args.variant}"
    runs_dir.mkdir(parents=True, exist_ok=True)

    logs: dict[str, dict] = {}
    for basis in bases:
        logs[basis] = _run_one_set(args.date, basis, dry_run, args.post,
                                   data_paths.get(basis), variant=args.variant,
                                   reel=args.reel)

    summary = {"date": args.date, "dry_run": dry_run, "variant": args.variant,
               "reel": args.reel,
               "sets": {b: {"status": logs[b]["status"],
                            "set_label": SET_LABELS[b],
                            "cards": logs[b].get("cards"),
                            "reel": (logs[b].get("reel") or {}).get("status"),
                            "reel_video": (logs[b].get("reel") or {}).get("video"),
                            "data_basis": logs[b].get("data_basis"),
                            "message": logs[b].get("message"),
                            "error": logs[b].get("error")}
                        for b in bases}}
    (runs_dir / "validation.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    failed = [b for b in bases
              if logs[b]["status"] not in ("VALIDATED", "POSTED", "DUPLICATE",
                                           "SKIPPED_HOLIDAY")
              or (args.reel and logs[b]["status"] != "SKIPPED_HOLIDAY"
                  and (logs[b].get("reel") or {}).get("status")
                  not in ("VALIDATED", "POSTED", "DUPLICATE"))]
    for basis in bases:
        log = logs[basis]
        if log["status"] in ("VALIDATED", "POSTED"):
            print(f"{log['status']} [{SET_LABELS[basis]}] — cards: "
                  f"{CARDS_DIR / args.date / f'variant-{args.variant}' / basis}  "
                  f"hash: {(log.get('content_hash') or '')[:12]}")
        elif log["status"] == "SKIPPED_HOLIDAY":
            print(f"SKIPPED_HOLIDAY [{SET_LABELS[basis]}]: {log.get('message')}")
        else:
            print(f"{log['status']} [{SET_LABELS[basis]}]: {log.get('error')}")
        if args.reel and log["status"] != "SKIPPED_HOLIDAY":
            rlog = log.get("reel") or {}
            print(f"REEL {rlog.get('status')} [{SET_LABELS[basis]}] — "
                  f"{rlog.get('video') or rlog.get('error') or ''}")
    if failed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
