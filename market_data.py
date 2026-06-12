"""
주가 시세·차트 데이터 모듈.

FinanceDataReader 를 사용해 국내(KRX)·해외(미국 등) 종목의 일별 시세를 가져온다.
- 국내 데이터: 네이버 금융
- 해외 데이터: Stooq / Yahoo
무료이고 API 키가 필요 없다. 단, 실행 환경에 인터넷 연결이 있어야 한다.
(데이터는 보통 실시간이 아니라 약간 지연된 종가 기준이다.)
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

try:
    import FinanceDataReader as fdr
except ImportError:  # 친절한 안내를 위해 잡아둔다
    fdr = None


# 자주 찾는 종목 이름 → 코드/티커 (입력 편의용)
POPULAR: dict[str, str] = {
    # 국내
    "삼성전자": "005930", "SK하이닉스": "000660", "LG에너지솔루션": "373220",
    "삼성바이오로직스": "207940", "현대차": "005380", "기아": "000270",
    "셀트리온": "068270", "NAVER": "035420", "네이버": "035420", "카카오": "035720",
    "POSCO홀딩스": "005490", "포스코홀딩스": "005490", "LG화학": "051910",
    "삼성SDI": "006400", "KB금융": "105560", "신한지주": "055550",
    "현대모비스": "012330", "한화에어로스페이스": "012450", "두산에너빌리티": "034020",
    # 해외
    "애플": "AAPL", "엔비디아": "NVDA", "테슬라": "TSLA", "마이크로소프트": "MSFT",
    "구글": "GOOGL", "알파벳": "GOOGL", "아마존": "AMZN", "메타": "META",
    "넷플릭스": "NFLX", "팔란티어": "PLTR", "AMD": "AMD", "브로드컴": "AVGO",
    "TSMC": "TSM", "코카콜라": "KO",
}

# 차트 기간 선택지 (라벨 → 일수)
PERIODS: dict[str, int] = {
    "1개월": 30, "3개월": 90, "6개월": 180, "1년": 365, "3년": 365 * 3,
}

# 시장 현황 위젯에 표시할 지표들 (라벨, FDR 심볼, 표시형식)
#   fmt: "index"=소수1자리, "fx"=정수, "rate"=퍼센트, "price"=정수
DASHBOARD: list[tuple[str, str, str]] = [
    ("코스피", "KS11", "index"),
    ("코스닥", "KQ11", "index"),
    ("S&P 500", "S&P500", "index"),
    ("나스닥", "IXIC", "index"),
    ("원/달러 환율", "USD/KRW", "fx"),
    ("미국채 10년", "US10YT=X", "rate"),
    ("WTI 유가", "CL=F", "price"),
    ("비트코인(USD)", "BTC/USD", "price"),
]


def _fmt_value(value: float, fmt: str) -> str:
    if fmt == "index":
        return f"{value:,.2f}"
    if fmt == "fx":
        return f"{value:,.1f}원"
    if fmt == "rate":
        return f"{value:.2f}%"
    return f"{value:,.2f}"


def get_dashboard() -> list[dict]:
    """
    주요 지수·환율·금리·원자재의 최신값과 등락률을 가져온다.
    개별 심볼이 실패해도 건너뛰고 가능한 것만 반환한다(부분 표시).
    """
    out: list[dict] = []
    for label, symbol, fmt in DASHBOARD:
        try:
            df = fetch_history(symbol, 10)
            close = df["Close"].dropna()
            if len(close) == 0:
                continue
            last = float(close.iloc[-1])
            prev = float(close.iloc[-2]) if len(close) > 1 else last
            pct = (last - prev) / prev * 100 if prev else 0.0
            out.append({
                "label": label,
                "value_str": _fmt_value(last, fmt),
                "pct": pct,
                "asof": df.index[-1].date().isoformat(),
            })
        except Exception:  # noqa: BLE001 - 한 지표 실패가 전체를 막지 않게
            continue
    return out


def is_korean(symbol: str) -> bool:
    """6자리 숫자면 국내(KRX) 종목으로 본다."""
    return symbol.isdigit() and len(symbol) == 6


def resolve_symbol(query: str) -> tuple[str, str]:
    """
    사용자 입력을 (조회용 심볼, 표시용 이름)으로 변환한다.
    - 인기 종목 이름 → 코드
    - 6자리 숫자 → 그대로 국내 코드
    - 그 외 → 대문자 해외 티커로 간주
    """
    q = query.strip()
    if q in POPULAR:
        return POPULAR[q], q
    # 대소문자 구분 없이 인기 목록 검색
    for name, code in POPULAR.items():
        if name.lower() == q.lower():
            return code, name
    if is_korean(q):
        return q, q
    return q.upper(), q.upper()


def fetch_history(symbol: str, days: int) -> pd.DataFrame:
    """일별 OHLCV 시세를 DataFrame 으로 반환한다. 데이터가 없으면 빈 DataFrame."""
    if fdr is None:
        raise RuntimeError("FinanceDataReader 가 설치되지 않았습니다. requirements.txt 를 설치하세요.")
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    df = fdr.DataReader(symbol, start)
    if df is None or df.empty:
        return pd.DataFrame()
    # 컬럼 표기를 표준화 (소스에 따라 일부 컬럼이 없을 수 있음)
    df = df.rename(columns=str.title)
    return df


def summarize(df: pd.DataFrame, symbol: str, display_name: str) -> dict:
    """차트 데이터에서 핵심 지표를 뽑는다."""
    close = df["Close"].dropna()
    last = float(close.iloc[-1])
    prev = float(close.iloc[-2]) if len(close) > 1 else last
    day_chg = last - prev
    day_pct = (day_chg / prev * 100) if prev else 0.0
    first = float(close.iloc[0])
    period_pct = (last / first - 1) * 100 if first else 0.0

    won = is_korean(symbol)
    unit = "원" if won else "$"

    def fmt_price(v: float) -> str:
        return f"{v:,.0f}{unit}" if won else f"{unit}{v:,.2f}"

    vol = None
    if "Volume" in df.columns and not df["Volume"].dropna().empty:
        vol = int(df["Volume"].dropna().iloc[-1])

    return {
        "name": display_name,
        "symbol": symbol,
        "is_korean": won,
        "last": last,
        "last_str": fmt_price(last),
        "day_change": day_chg,
        "day_pct": day_pct,
        "period_pct": period_pct,
        "period_high": fmt_price(float(df["High"].max()) if "High" in df else close.max()),
        "period_low": fmt_price(float(df["Low"].min()) if "Low" in df else close.min()),
        "volume": vol,
        "asof": df.index[-1].date().isoformat(),
    }
