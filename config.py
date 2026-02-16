import os
from dotenv import load_dotenv

load_dotenv()

# Google Sheets
SPREADSHEET_ID = os.getenv(
    "SPREADSHEET_ID", "1Bgyu2sXXuRFP7Qa3ibkH0-7QP9HhnuP8o2ImUKrHps8"
)
SHEET_GID = int(os.getenv("SHEET_GID", "107250045"))
SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_SA_FILE", "credentials/service_account.json")

# Column headers (Japanese) matching the spreadsheet
COL_EXCLUDE = "送付対象外"
COL_REP_CHANGED = "代表変更（該当=1）"
COL_SOLD = "売却済（該当=1）"
COL_ADDRESS_WRITTEN = "宛名記入（済=1）"
COL_SEND_DATE = "送付日(MM/DD)"
COL_SURVEY_DATE = "調査年月日"
COL_COMPANY_KANA = "商号カナ"
COL_COMPANY_NAME = "商号*"
COL_POSTAL_CODE = "郵便番号"
COL_ADDRESS = "住所*"
COL_PHONE = "電話番号*"
COL_BUSINESS_TYPE = "営業種目*"
COL_LISTED = "上場"
COL_REP_TITLE = "代表者役職*"
COL_REP_KANA = "代表者カナ*"
COL_REP_NAME = "代表者*"

# Rate limiting
GOOGLE_SEARCH_DELAY_SEC = float(os.getenv("GOOGLE_SEARCH_DELAY_SEC", "5"))
WEB_REQUEST_DELAY_SEC = float(os.getenv("WEB_REQUEST_DELAY_SEC", "2"))
MAX_RETRIES = 3

# Scraper settings
REQUEST_TIMEOUT_SEC = 15
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Japanese prefectures for address extraction
PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

# Address extraction keywords
ADDRESS_KEYWORDS = [
    "本社所在地", "本店所在地", "本社住所", "所在地", "住所", "本社", "本店",
]

# Representative extraction keywords
REPRESENTATIVE_KEYWORDS = [
    "代表取締役社長", "代表取締役会長", "代表取締役副社長",
    "代表取締役", "代表者", "代表社員", "代表理事", "代表",
]

# Title patterns (longest first for greedy matching)
TITLE_PATTERNS = [
    "代表取締役社長兼CEO", "代表取締役兼CEO", "代表取締役副社長",
    "代表取締役社長", "代表取締役会長", "代表執行役社長",
    "取締役社長", "代表取締役", "代表執行役", "代表社員",
    "代表理事", "代表パートナー", "理事長", "CEO", "社長",
]

# M&A detection keywords
MA_KEYWORDS = [
    "吸収合併", "経営統合", "事業譲渡", "株式譲渡", "子会社化",
    "完全子会社", "買収", "事業統合", "グループ入り",
    "グループ会社になりました", "子会社になりました",
    "吸収分割", "会社分割", "合併のお知らせ",
]

# Domains to exclude from Google search results
EXCLUDED_DOMAINS = [
    "linkedin.com", "facebook.com", "twitter.com", "x.com",
    "instagram.com", "youtube.com", "tabelog.com", "gnavi.co.jp",
    "hotpepper.jp", "recruit.co.jp", "en-japan.com", "doda.jp",
    "rikunabi.com", "mynavi.jp", "wikipedia.org", "wantedly.com",
    "baseconnect.in", "tdb.co.jp", "nikkei.com", "prtimes.jp",
]
