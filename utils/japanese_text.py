import re
import unicodedata

import jaconv

from config import PREFECTURES, TITLE_PATTERNS


def normalize_address(address: str) -> str:
    """住所を正規化して比較可能にする。

    1. 全角数字・ハイフンを半角に変換
    2. 空白除去
    3. 丁目/番地/号の表記揺れを統一
    4. 郵便番号を除去
    """
    if not address:
        return ""

    text = address.strip()

    # 郵便番号を除去 (〒XXX-XXXX)
    text = re.sub(r"[〒〶]?\s*\d{3}[-ー−]\d{4}\s*", "", text)

    # 全角→半角変換（数字・ASCII）
    text = jaconv.z2h(text, kana=False, digit=True, ascii=True)

    # 全角ハイフン類を半角に統一
    text = re.sub(r"[ー−—–‐‑]", "-", text)

    # 空白をすべて除去
    text = re.sub(r"[\s\u3000]+", "", text)

    # 丁目/番地/号 → ハイフン形式に統一
    text = re.sub(r"(\d+)丁目(\d+)番地?(\d+)号?", r"\1-\2-\3", text)
    text = re.sub(r"(\d+)丁目(\d+)番地?", r"\1-\2", text)
    text = re.sub(r"(\d+)丁目", r"\1-", text)
    text = re.sub(r"(\d+)番地?(\d+)号?", r"\1-\2", text)
    text = re.sub(r"(\d+)番地?", r"\1", text)
    text = re.sub(r"(\d+)号", r"\1", text)

    return text


def normalize_name(name: str) -> str:
    """人名を正規化して比較可能にする。

    1. 空白除去
    2. 敬称除去
    3. 全角→半角変換
    """
    if not name:
        return ""

    text = name.strip()

    # 役職名を除去（名前のみ残す）
    for title in TITLE_PATTERNS:
        text = text.replace(title, "")

    # 敬称を除去
    text = re.sub(r"[様氏さん殿]$", "", text)

    # 空白をすべて除去
    text = re.sub(r"[\s\u3000]+", "", text)

    # 全角英数字を半角に変換
    text = jaconv.z2h(text, kana=False, digit=True, ascii=True)

    return text


def extract_prefecture(address: str) -> str | None:
    """住所から都道府県名を抽出する。"""
    if not address:
        return None

    for pref in PREFECTURES:
        if pref in address:
            return pref
    return None


def normalize_postal_code(code: str) -> str:
    """郵便番号を正規化する（XXX-XXXX形式）。"""
    if not code:
        return ""

    # 〒記号除去
    code = code.replace("〒", "").replace("〶", "").strip()

    # 全角→半角
    code = jaconv.z2h(code, kana=False, digit=True, ascii=True)

    # ハイフン統一
    code = re.sub(r"[ー−—–‐‑]", "-", code)

    # ハイフンなしの場合、挿入
    if re.match(r"^\d{7}$", code):
        code = f"{code[:3]}-{code[3:]}"

    return code


def strip_building_info(address: str) -> str:
    """住所からビル名・階数情報を除去する（比較用）。

    最後の数字列以降を除去する（ビル名と判断）。
    """
    if not address:
        return ""

    # 正規化済みの住所を想定（ハイフン形式の番地）
    # パターン: 都道府県...X-Y-Z ビル名 → X-Y-Zまでを残す
    match = re.search(r"(\d+[-]\d+[-]\d+|\d+[-]\d+|\d+)", address)
    if match:
        end_pos = match.end()
        return address[:end_pos]

    return address


def split_title_and_name(text: str) -> tuple[str, str]:
    """役職名+氏名のテキストから役職と氏名を分離する。

    例: "代表取締役社長 田中太郎" → ("代表取締役社長", "田中太郎")
    """
    if not text:
        return ("", "")

    text = text.strip()

    # TITLE_PATTERNSは長い順にソート済み → 最長一致で分離
    for title in TITLE_PATTERNS:
        if text.startswith(title):
            name = text[len(title):].strip()
            # 空白やスペースが残っていたら除去
            name = re.sub(r"^[\s\u3000]+", "", name)
            return (title, name)

    # 役職が見つからない場合、全体を名前として返す
    return ("", text)
