"""営業リスト自動チェックツール

各会社のHPにアクセスし、住所・代表者・M&A情報を確認して
Google Sheetsの営業リストを自動更新する。

Usage:
    python main.py                          # 全行処理
    python main.py --dry-run                # 変更を適用せず確認のみ
    python main.py --start-row 5 --end-row 10   # 5〜10行目のみ処理
    python main.py --company "株式会社テスト"     # 特定の会社のみ処理
    python main.py --verbose                # デバッグログ有効化
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

import config
from modules.sheets_client import SheetsClient
from modules.google_searcher import GoogleSearcher
from modules.web_scraper import WebScraper
from modules.extractor import CompanyInfoExtractor
from modules.comparator import Comparator, CompanyAction
from modules.updater import SheetUpdater

console = Console()


def setup_logging(verbose: bool = False):
    """ロギングを設定する。"""
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"run_{timestamp}.log"

    level = logging.DEBUG if verbose else logging.INFO

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

    # 外部ライブラリのログレベルを抑制
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("google").setLevel(logging.WARNING)
    logging.getLogger("gspread").setLevel(logging.WARNING)

    return logging.getLogger(__name__)


def parse_args():
    """コマンドライン引数をパースする。"""
    parser = argparse.ArgumentParser(
        description="営業リスト自動チェックツール - 各会社HPから住所・代表者・M&A情報を確認"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="変更を適用せず、確認のみ行う",
    )
    parser.add_argument(
        "--start-row",
        type=int,
        default=None,
        help="処理開始行（1始まり、ヘッダー除く）",
    )
    parser.add_argument(
        "--end-row",
        type=int,
        default=None,
        help="処理終了行（1始まり、ヘッダー除く）",
    )
    parser.add_argument(
        "--company",
        type=str,
        default=None,
        help="特定の会社名のみ処理する",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="デバッグログを有効化する",
    )
    return parser.parse_args()


def filter_rows(
    rows: list[dict],
    start_row: int | None,
    end_row: int | None,
    company_name: str | None,
) -> list[tuple[int, dict]]:
    """処理対象の行をフィルタリングする。

    Returns:
        [(row_index, row_dict), ...] row_indexは2始まり（シートの行番号）
    """
    filtered = []

    for i, row in enumerate(rows):
        row_index = i + 2  # ヘッダーが1行目なのでデータは2行目から

        # 行範囲フィルタ
        data_row_num = i + 1  # データ行としての番号（1始まり）
        if start_row and data_row_num < start_row:
            continue
        if end_row and data_row_num > end_row:
            continue

        # 会社名フィルタ
        if company_name:
            name = str(row.get(config.COL_COMPANY_NAME, ""))
            if company_name not in name:
                continue

        # 送付対象外=1の行はスキップ
        exclude_val = str(row.get(config.COL_EXCLUDE, "")).strip()
        if exclude_val == "1":
            continue

        # 会社名が空の行はスキップ
        name = str(row.get(config.COL_COMPANY_NAME, "")).strip()
        if not name:
            continue

        filtered.append((row_index, row))

    return filtered


def process_company(
    row_index: int,
    row: dict,
    searcher: GoogleSearcher,
    scraper: WebScraper,
    extractor: CompanyInfoExtractor,
    comparator: Comparator,
) -> CompanyAction:
    """1社を処理してアクションを返す。"""
    company_name = str(row.get(config.COL_COMPANY_NAME, ""))
    address = str(row.get(config.COL_ADDRESS, ""))

    action = CompanyAction(row_index=row_index, company_name=company_name)

    # 1. 会社HPを検索
    website_url = searcher.find_company_website(company_name, address)
    if not website_url:
        action.skipped = True
        action.skip_reason = "Website not found"
        action.needs_review = True
        action.review_reason = "Could not find company website via Google search"
        return action

    action.website_url = website_url

    # 2. 会社概要ページを探す
    overview_url = scraper.find_company_overview_page(website_url)
    target_url = overview_url or website_url

    # 3. ページを取得
    page = scraper.fetch_page(target_url)
    if page is None:
        action.skipped = True
        action.skip_reason = f"Failed to fetch {target_url}"
        action.needs_review = True
        action.review_reason = f"Could not access website: {target_url}"
        return action

    # 4. 情報を抽出
    web_info = extractor.extract_all(page.soup, company_name, source_url=website_url)
    web_info.overview_url = overview_url

    # 5. 比較してアクションを決定
    action = comparator.compare(row, web_info, row_index)

    # レート制限のための待機
    time.sleep(config.WEB_REQUEST_DELAY_SEC)

    return action


def generate_report(actions: list[CompanyAction], dry_run: bool):
    """レポートを生成する。"""
    report_dir = Path("reports")
    report_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 集計
    stats = {
        "total": len(actions),
        "address_updated": sum(1 for a in actions if a.address_changed),
        "rep_changed": sum(1 for a in actions if a.rep_changed),
        "ma_detected": sum(1 for a in actions if a.ma_detected),
        "title_found": sum(1 for a in actions if a.rep_title),
        "skipped": sum(1 for a in actions if a.skipped),
        "needs_review": sum(1 for a in actions if a.needs_review),
        "no_changes": sum(
            1 for a in actions
            if not a.skipped and not a.address_changed and not a.rep_changed
            and not a.ma_detected and not a.rep_title
        ),
    }

    # JSONレポート
    report_data = {
        "run_timestamp": datetime.now().isoformat(),
        "dry_run": dry_run,
        "stats": stats,
        "companies": [],
    }

    review_items = []

    for a in actions:
        company_data = {
            "row": a.row_index,
            "company_name": a.company_name,
            "website_url": a.website_url,
            "address_changed": a.address_changed,
            "rep_changed": a.rep_changed,
            "ma_detected": a.ma_detected,
            "rep_title": a.rep_title,
            "skipped": a.skipped,
            "skip_reason": a.skip_reason,
            "errors": a.errors,
        }

        if a.address_changed:
            company_data["old_address"] = a.old_address
            company_data["new_address"] = a.new_address

        if a.rep_changed:
            company_data["sheet_rep"] = a.sheet_rep
            company_data["web_rep"] = a.web_rep

        if a.ma_detected:
            company_data["ma_evidence"] = a.ma_evidence

        report_data["companies"].append(company_data)

        if a.needs_review:
            review_items.append({
                "row": a.row_index,
                "company_name": a.company_name,
                "reason": a.review_reason,
            })

    # JSONレポートを保存
    report_file = report_dir / f"report_{timestamp}.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)

    # 手動レビューリストを保存
    if review_items:
        review_file = report_dir / f"manual_review_{timestamp}.json"
        with open(review_file, "w", encoding="utf-8") as f:
            json.dump(review_items, f, ensure_ascii=False, indent=2)

    return stats, report_file


def print_summary(stats: dict, report_file: Path, dry_run: bool):
    """結果のサマリーをコンソールに表示する。"""
    prefix = "[DRY RUN] " if dry_run else ""

    table = Table(title=f"{prefix}実行結果サマリー")
    table.add_column("項目", style="bold")
    table.add_column("件数", justify="right")

    table.add_row("処理対象", str(stats["total"]))
    table.add_row("住所更新", str(stats["address_updated"]))
    table.add_row("代表者変更", str(stats["rep_changed"]))
    table.add_row("M&A検出", str(stats["ma_detected"]))
    table.add_row("役職取得", str(stats["title_found"]))
    table.add_row("スキップ", str(stats["skipped"]))
    table.add_row("要手動レビュー", str(stats["needs_review"]))
    table.add_row("変更なし", str(stats["no_changes"]))

    console.print()
    console.print(table)
    console.print(f"\nレポート: {report_file}")


def main():
    args = parse_args()
    logger = setup_logging(verbose=args.verbose)

    if args.dry_run:
        console.print("[bold yellow]DRY RUN モード: 変更は適用されません[/]")

    # モジュール初期化
    console.print("初期化中...")
    try:
        sheets = SheetsClient()
    except Exception as e:
        console.print(f"[bold red]Google Sheets接続エラー: {e}[/]")
        console.print(
            "credentials/service_account.json が正しく配置されているか確認してください。"
        )
        sys.exit(1)

    searcher = GoogleSearcher()
    scraper = WebScraper()
    extractor = CompanyInfoExtractor()
    comparator = Comparator()
    updater = SheetUpdater(sheets)

    # データ読み込み
    console.print("スプレッドシートからデータを読み込み中...")
    try:
        all_rows = sheets.read_all_rows()
    except Exception as e:
        console.print(f"[bold red]データ読み込みエラー: {e}[/]")
        sys.exit(1)

    # フィルタリング
    target_rows = filter_rows(all_rows, args.start_row, args.end_row, args.company)
    console.print(f"処理対象: {len(target_rows)} 社 / 全 {len(all_rows)} 社")

    if not target_rows:
        console.print("[yellow]処理対象がありません。[/]")
        sys.exit(0)

    # メイン処理ループ
    actions: list[CompanyAction] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("処理中...", total=len(target_rows))

        for row_index, row in target_rows:
            company_name = str(row.get(config.COL_COMPANY_NAME, ""))
            progress.update(task, description=f"処理中: {company_name}")

            try:
                action = process_company(
                    row_index, row, searcher, scraper, extractor, comparator
                )
                actions.append(action)

                # 結果をリアルタイム表示
                if action.ma_detected:
                    console.print(f"  [red]M&A検出: {company_name}[/]")
                elif action.rep_changed:
                    console.print(f"  [yellow]代表者変更: {company_name}[/]")
                elif action.address_changed:
                    console.print(f"  [blue]住所更新: {company_name}[/]")
                elif action.skipped:
                    console.print(f"  [dim]スキップ: {company_name} ({action.skip_reason})[/]")

            except Exception as e:
                logger.error(f"Error processing {company_name}: {e}", exc_info=True)
                error_action = CompanyAction(
                    row_index=row_index,
                    company_name=company_name,
                    skipped=True,
                    skip_reason=f"Unexpected error: {e}",
                    needs_review=True,
                    review_reason=f"Processing error: {e}",
                )
                actions.append(error_action)

            progress.advance(task)

    # シート更新
    if actions:
        console.print("\nスプレッドシートを更新中...")
        updater.apply_actions(actions, dry_run=args.dry_run)

    # レポート生成
    stats, report_file = generate_report(actions, args.dry_run)
    print_summary(stats, report_file, args.dry_run)

    # クリーンアップ
    scraper.close()

    console.print("\n[bold green]完了[/]")


if __name__ == "__main__":
    main()
