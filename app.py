"""
주식 투자 교육 챗봇 앱 (Streamlit)

- prompts.py 의 SYSTEM_PROMPTS(초보/전문 모드)를 두뇌로 사용한다.
- Claude API + 웹 검색 도구로 실시간 뉴스/주가/실적을 조사해 답한다.
- market_data.py 로 국내·해외 종목의 시세·차트를 보여준다.
- 초보자/전문가 모두를 위한 한국어 UI 를 제공한다.

실행 방법:
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY="sk-ant-..."   # (Windows: set ANTHROPIC_API_KEY=...)
    streamlit run app.py
"""

import os
from datetime import datetime

import streamlit as st

from prompts import SYSTEM_PROMPTS, MODE_HELP, QUICK_PROMPTS
import market_data as md

try:
    import anthropic
except ImportError:
    anthropic = None

try:
    import plotly.graph_objects as go
except ImportError:
    go = None


# ---------------------------------------------------------------------------
# 기본 설정
# ---------------------------------------------------------------------------
APP_TITLE = "📈 주식 길잡이"
APP_SUBTITLE = "근거 중심으로 주식과 경제를 배우는 AI 투자 분석 도우미 · 초보/전문 모드"

MODEL_OPTIONS = {
    "Claude Sonnet 4.6 (균형·추천)": "claude-sonnet-4-6",
    "Claude Opus 4.8 (가장 똑똑함·느림)": "claude-opus-4-8",
    "Claude Haiku 4.5 (가장 빠름)": "claude-haiku-4-5-20251001",
}
DEFAULT_MODEL_LABEL = "Claude Sonnet 4.6 (균형·추천)"

WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search", "max_uses": 6}

st.set_page_config(
    page_title="주식 길잡이",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# API 키 / 클라이언트
# ---------------------------------------------------------------------------
def get_api_key() -> str | None:
    if st.session_state.get("user_api_key"):
        return st.session_state["user_api_key"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        return st.secrets["ANTHROPIC_API_KEY"]  # type: ignore[index]
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Claude 호출
# ---------------------------------------------------------------------------
def ask_claude(api_key, model, system_prompt, history, use_web_search) -> str:
    client = anthropic.Anthropic(api_key=api_key)
    today = datetime.now().strftime("%Y년 %m월 %d일")
    system = (
        f"{system_prompt}\n\n[참고] 시스템상 오늘 날짜는 {today} 이다. "
        "최신 정보가 필요하면 웹 검색을 적극 사용하고, 검색으로 확인한 날짜를 명시하라."
    )
    kwargs = {
        "model": model,
        "max_tokens": 4096,
        "system": system,
        "messages": history,
    }
    if use_web_search:
        kwargs["tools"] = [WEB_SEARCH_TOOL]

    response = client.messages.create(**kwargs)
    parts = [b.text for b in response.content if getattr(b, "type", "") == "text"]
    return "\n".join(parts).strip() or "(답변을 생성하지 못했어요. 잠시 후 다시 시도해 주세요.)"


# ---------------------------------------------------------------------------
# 시세·차트 (market_data.py 사용)
# ---------------------------------------------------------------------------
def render_chart_tool():
    with st.expander("📊 종목 시세·차트 보기 (국내·해외)", expanded=False):
        c1, c2 = st.columns([2, 1])
        with c1:
            query = st.text_input(
                "종목명 또는 코드",
                placeholder="예: 삼성전자 / 005930 / 엔비디아 / NVDA",
                label_visibility="collapsed",
            )
        with c2:
            period_label = st.selectbox(
                "기간", list(md.PERIODS.keys()), index=2, label_visibility="collapsed"
            )

        if not query:
            st.caption("종목명이나 코드를 입력하면 시세와 차트를 보여드려요. (인터넷 연결 필요)")
            return

        symbol, name = md.resolve_symbol(query)
        try:
            with st.spinner(f"{name} 시세를 불러오는 중..."):
                df = md.fetch_history(symbol, md.PERIODS[period_label])
        except Exception as e:  # noqa: BLE001
            st.error(f"시세를 불러오지 못했어요: {e}")
            return

        if df.empty:
            st.warning(
                f"'{query}'(으)로 데이터를 찾지 못했어요. 종목명 철자나 코드를 확인해 주세요.\n\n"
                "국내는 6자리 코드(예: 005930), 해외는 티커(예: NVDA)를 쓰면 정확해요."
            )
            return

        info = md.summarize(df, symbol, name)

        # 핵심 지표
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("최근 종가", info["last_str"], f"{info['day_pct']:+.2f}%")
        m2.metric(f"{period_label} 수익률", f"{info['period_pct']:+.1f}%")
        m3.metric(f"{period_label} 고가", info["period_high"])
        m4.metric(f"{period_label} 저가", info["period_low"])

        # 차트
        if go is not None and {"Open", "High", "Low", "Close"}.issubset(df.columns):
            fig = go.Figure(
                data=[go.Candlestick(
                    x=df.index, open=df["Open"], high=df["High"],
                    low=df["Low"], close=df["Close"],
                    increasing_line_color="#D32F2F", decreasing_line_color="#1565C0",
                    name="가격",
                )]
            )
            fig.update_layout(
                height=380, margin=dict(l=10, r=10, t=10, b=10),
                xaxis_rangeslider_visible=False, showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.line_chart(df["Close"])

        st.caption(
            f"기준일: {info['asof']} · 출처: 네이버 금융/Stooq(FinanceDataReader). "
            "데이터는 지연될 수 있으며 실제 호가와 다를 수 있어요."
        )

        # 차트에서 바로 AI 분석으로 연결
        if st.button(f"🤖 '{name}' AI로 분석하기", use_container_width=True):
            st.session_state["pending_prompt"] = (
                f"{name}({symbol}) 종목을 정해진 종목 분석 형식대로 분석해줘. "
                f"참고로 {info['asof']} 기준 종가는 {info['last_str']}이야. "
                "최신 뉴스·실적·밸류에이션은 웹 검색으로 확인해줘."
            )
            st.rerun()


# ---------------------------------------------------------------------------
# 사이드바
# ---------------------------------------------------------------------------
def render_sidebar():
    with st.sidebar:
        st.header("⚙️ 설정")

        mode = st.radio(
            "모드 선택",
            list(SYSTEM_PROMPTS.keys()),
            index=0,
            help="초보 모드는 쉽게 가르치고, 전문 모드는 간결·전문적으로 분석해요.",
        )
        st.caption(MODE_HELP[mode])

        st.divider()

        model_label = st.selectbox(
            "AI 모델",
            list(MODEL_OPTIONS.keys()),
            index=list(MODEL_OPTIONS.keys()).index(DEFAULT_MODEL_LABEL),
            help="더 똑똑한 모델일수록 분석이 깊지만 느리고 비용이 큽니다.",
        )
        model = MODEL_OPTIONS[model_label]

        use_web_search = st.toggle(
            "🌐 실시간 웹 검색",
            value=True,
            help="켜면 최신 주가·뉴스·실적을 웹에서 조사합니다. 끄면 더 빠릅니다.",
        )

        st.divider()

        if not get_api_key():
            st.warning("Anthropic API 키가 필요합니다.")
            key_input = st.text_input(
                "API 키 입력", type="password", placeholder="sk-ant-...",
                help="https://console.anthropic.com 에서 발급받을 수 있어요.",
            )
            if key_input:
                st.session_state["user_api_key"] = key_input.strip()
                st.rerun()
        else:
            st.success("API 키 연결됨 ✅")

        st.divider()
        st.subheader("⚡ 빠른 시작")
        for label, prompt_text in QUICK_PROMPTS.items():
            if st.button(label, use_container_width=True):
                st.session_state["pending_prompt"] = prompt_text
                st.rerun()

        st.divider()
        if st.button("🗑️ 대화 초기화", use_container_width=True):
            st.session_state["messages"] = []
            st.rerun()

        st.divider()
        st.caption(
            "⚠️ 본 앱은 **투자 교육·정보 제공** 목적입니다. 투자 권유가 아니며, 최종 판단과 "
            "책임은 투자자 본인에게 있습니다. AI가 제공하는 수치·뉴스는 오류가 있을 수 있으니 "
            "반드시 원문 출처를 직접 확인하세요."
        )

    return mode, model, use_web_search


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------
def render_welcome(mode: str):
    tone = "쉽게 차근차근" if mode == "🌱 초보 모드" else "핵심만 간결하게"
    st.markdown(
        f"""
        안녕하세요! 저는 **주식과 경제를 {tone}** 알려주는 AI 투자 분석 도우미예요. 🌱

        - **종목 분석** — "삼성전자 분석해줘", "엔비디아 어때?"
        - **뉴스 브리핑** — "오늘 시장 브리핑 해줘"
        - **개념/심화 질문** — "PER이 뭐야?" / "엔비디아 선행 PER 적정한가?"
        - **보유 종목 상담** — "카카오 5만원에 100주 샀는데 어떻게 볼까?"

        위쪽 **📊 종목 시세·차트 보기**로 가격·차트를 먼저 보고 바로 AI 분석으로 넘어갈 수 있어요.
        왼쪽 사이드바에서 **모드(초보/전문)** 와 **빠른 시작** 버튼도 사용해 보세요.

        > 저는 *무조건 오른다 / 지금 사라* 같은 단정을 하지 않아요. **상승 근거와 하락 위험을
        > 같은 비중으로**, **근거·출처 중심**으로 설명합니다.
        """
    )


def main():
    st.title(APP_TITLE)
    st.caption(APP_SUBTITLE)

    if anthropic is None:
        st.error("`anthropic` 패키지가 없습니다. `pip install -r requirements.txt` 를 실행하세요.")
        st.stop()

    mode, model, use_web_search = render_sidebar()

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    render_chart_tool()
    st.divider()

    if not st.session_state["messages"]:
        render_welcome(mode)
    for msg in st.session_state["messages"]:
        avatar = "🧑‍💻" if msg["role"] == "user" else "📈"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    user_input = st.chat_input("종목·뉴스·개념 무엇이든 물어보세요 (예: 삼성전자 분석해줘)")
    pending = st.session_state.pop("pending_prompt", None)
    prompt = user_input or pending
    if not prompt:
        return

    api_key = get_api_key()
    if not api_key:
        st.error("먼저 왼쪽 사이드바에서 Anthropic API 키를 입력해 주세요.")
        st.stop()

    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar="📈"):
        spinner = (
            "🔎 웹에서 최신 정보를 조사하며 분석 중이에요..."
            if use_web_search else "🤔 분석 중이에요..."
        )
        with st.spinner(spinner):
            try:
                answer = ask_claude(
                    api_key, model, SYSTEM_PROMPTS[mode],
                    st.session_state["messages"], use_web_search,
                )
            except anthropic.AuthenticationError:
                answer = "❌ API 키가 올바르지 않은 것 같아요. 사이드바에서 키를 다시 확인해 주세요."
            except anthropic.RateLimitError:
                answer = "❌ 요청이 많아 잠시 제한됐어요. 잠시 후 다시 시도해 주세요."
            except Exception as e:  # noqa: BLE001
                answer = f"❌ 오류가 발생했어요: {e}"
        st.markdown(answer)

    st.session_state["messages"].append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
