"""
주식 투자 교육 챗봇 앱 (Streamlit)

- prompts.py 의 SYSTEM_PROMPTS(초보/전문 모드)를 두뇌로 사용한다.
- OpenRouter(OpenAI 호환 API) 로 다양한 모델을 호출하고, 웹 검색(:online)으로
  실시간 뉴스/주가/실적을 조사한다.
- market_data.py 로 국내·해외 시세·차트와 시장 현황(환율·금리·지수) 위젯을 보여준다.
- curriculum.py 로 입문→전문가 학습 코스를 제공한다.

실행:
    pip install -r requirements.txt
    export OPENROUTER_API_KEY="sk-or-..."   # (Windows: set OPENROUTER_API_KEY=...)
    streamlit run app.py

참고: 시세·차트·위젯은 API 키 없이 무료 공개 데이터로 동작한다. 키는 AI 채팅에만 필요하다.
"""

import os
from datetime import datetime

import streamlit as st

from prompts import SYSTEM_PROMPTS, MODE_HELP, QUICK_PROMPTS
import market_data as md
import curriculum as cur

try:
    from openai import OpenAI
    import openai as openai_pkg
except ImportError:
    OpenAI = None
    openai_pkg = None

try:
    import plotly.graph_objects as go
except ImportError:
    go = None


# ---------------------------------------------------------------------------
# 기본 설정
# ---------------------------------------------------------------------------
APP_TITLE = "📈 주식 길잡이"
APP_SUBTITLE = "근거 중심으로 주식·경제를 배우는 AI 분석 도우미 · 초보/전문 모드 · 학습 코스"

OPENROUTER_BASE = "https://openrouter.ai/api/v1"

# OpenRouter 모델 슬러그 (변경될 수 있음 → 아래 '직접 입력'으로 언제든 교체 가능)
MODEL_OPTIONS = {
    "Claude Sonnet 4.5 (균형·추천)": "anthropic/claude-sonnet-4.5",
    "Claude Opus 4.1 (깊은 분석)": "anthropic/claude-opus-4.1",
    "GPT-4o (OpenAI)": "openai/gpt-4o",
    "Gemini 2.5 Pro (Google)": "google/gemini-2.5-pro",
    "DeepSeek V3 (저렴)": "deepseek/deepseek-chat",
}
DEFAULT_MODEL_LABEL = "Claude Sonnet 4.5 (균형·추천)"

st.set_page_config(
    page_title="주식 길잡이", page_icon="📈",
    layout="centered", initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# API 키 / AI 호출 (OpenRouter)
# ---------------------------------------------------------------------------
def get_api_key() -> str | None:
    if st.session_state.get("user_api_key"):
        return st.session_state["user_api_key"]
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    try:
        return st.secrets["OPENROUTER_API_KEY"]  # type: ignore[index]
    except Exception:
        return None


def ask_ai(api_key, model, system_prompt, history, use_web_search) -> str:
    """OpenRouter 로 답변 텍스트를 받는다. 웹 검색은 모델 슬러그에 :online 을 붙여 켠다."""
    client = OpenAI(base_url=OPENROUTER_BASE, api_key=api_key)
    today = datetime.now().strftime("%Y년 %m월 %d일")
    system = (
        f"{system_prompt}\n\n[참고] 시스템상 오늘 날짜는 {today} 이다. "
        "최신 정보가 필요하면 웹 검색 결과를 활용하고, 확인한 날짜와 출처를 명시하라."
    )
    model_id = f"{model}:online" if use_web_search else model
    messages = [{"role": "system", "content": system}] + history

    resp = client.chat.completions.create(
        model=model_id,
        messages=messages,
        max_tokens=4096,
        extra_headers={
            "HTTP-Referer": "https://github.com/hisdot/python_study",
            "X-Title": "주식 길잡이",
        },
    )
    content = resp.choices[0].message.content
    return (content or "").strip() or "(답변을 생성하지 못했어요. 잠시 후 다시 시도해 주세요.)"


# ---------------------------------------------------------------------------
# 시장 현황 위젯 (환율·금리·지수) — API 키 불필요
# ---------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def _cached_dashboard():
    return md.get_dashboard()


def render_dashboard():
    with st.expander("🌍 오늘의 시장 현황 (지수·환율·금리·유가)", expanded=False):
        st.caption("무료 공개 데이터(FinanceDataReader) · API 키 불필요 · 10분 캐시 · 지연 시세")
        try:
            data = _cached_dashboard()
        except Exception as e:  # noqa: BLE001
            st.info(f"시장 데이터를 불러오지 못했어요(인터넷 연결 필요): {e}")
            return
        if not data:
            st.info("시장 데이터를 불러오지 못했어요. 인터넷 연결이 필요하며, 일부 환경에서는 "
                    "금융 사이트 접근이 차단될 수 있어요.")
            return
        cols = st.columns(4)
        for i, item in enumerate(data):
            cols[i % 4].metric(item["label"], item["value_str"], f"{item['pct']:+.2f}%")
        st.caption(f"기준일: {data[0]['asof']}")


# ---------------------------------------------------------------------------
# 종목 시세·차트 위젯 — API 키 불필요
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
            st.caption("종목명이나 코드를 입력하면 시세와 차트를 보여드려요. (API 키 불필요, 인터넷 필요)")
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
                f"'{query}'(으)로 데이터를 찾지 못했어요. 국내는 6자리 코드(예: 005930), "
                "해외는 티커(예: NVDA)를 쓰면 정확해요."
            )
            return

        info = md.summarize(df, symbol, name)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("최근 종가", info["last_str"], f"{info['day_pct']:+.2f}%")
        m2.metric(f"{period_label} 수익률", f"{info['period_pct']:+.1f}%")
        m3.metric(f"{period_label} 고가", info["period_high"])
        m4.metric(f"{period_label} 저가", info["period_low"])

        if go is not None and {"Open", "High", "Low", "Close"}.issubset(df.columns):
            fig = go.Figure(data=[go.Candlestick(
                x=df.index, open=df["Open"], high=df["High"],
                low=df["Low"], close=df["Close"],
                increasing_line_color="#D32F2F", decreasing_line_color="#1565C0",
            )])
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
        if st.button(f"🤖 '{name}' AI로 분석하기", use_container_width=True):
            st.session_state["pending_prompt"] = (
                f"{name}({symbol}) 종목을 정해진 종목 분석 형식대로 분석해줘. "
                f"참고로 {info['asof']} 기준 종가는 {info['last_str']}이야. "
                "최신 뉴스·실적·밸류에이션은 웹 검색으로 확인해줘."
            )
            st.rerun()


# ---------------------------------------------------------------------------
# 학습 코스 위젯 — 입문 → 전문가
# ---------------------------------------------------------------------------
def render_curriculum():
    with st.expander("📚 학습 코스 — 입문부터 전문가까지", expanded=False):
        st.caption("궁금한 주제를 누르면 AI가 현재 모드(초보/전문) 스타일로 가르쳐줘요. "
                   "✅ 체크로 진행 상황을 표시할 수 있어요.")

        done = st.session_state.setdefault("learned", set())
        total = sum(len(v) for v in cur.TOPICS.values())
        st.progress(len(done) / total if total else 0,
                    text=f"학습 진행: {len(done)} / {total} 주제")

        level = st.radio("단계 선택", list(cur.LEVELS.keys()), index=0)
        st.caption(cur.LEVELS[level])

        for i, (title, desc) in enumerate(cur.TOPICS[level]):
            key = f"{level}::{title}"
            col_chk, col_btn = st.columns([1, 6])
            with col_chk:
                checked = st.checkbox(
                    "완료", value=key in done, key=f"chk_{key}", label_visibility="collapsed"
                )
                if checked:
                    done.add(key)
                else:
                    done.discard(key)
            with col_btn:
                mark = "✅ " if key in done else ""
                if st.button(f"{mark}{title}  ·  {desc}", key=f"btn_{key}",
                             use_container_width=True):
                    st.session_state["pending_prompt"] = cur.teach_prompt(level, title, desc)
                    st.session_state["learn_target"] = key
                    st.rerun()


# ---------------------------------------------------------------------------
# 사이드바
# ---------------------------------------------------------------------------
def render_sidebar():
    with st.sidebar:
        st.header("⚙️ 설정")

        mode = st.radio("모드 선택", list(SYSTEM_PROMPTS.keys()), index=0,
                        help="초보 모드는 쉽게 가르치고, 전문 모드는 간결·전문적으로 분석해요.")
        st.caption(MODE_HELP[mode])

        st.divider()
        model_label = st.selectbox(
            "AI 모델 (OpenRouter)", list(MODEL_OPTIONS.keys()),
            index=list(MODEL_OPTIONS.keys()).index(DEFAULT_MODEL_LABEL),
            help="OpenRouter에서 제공하는 모델입니다.",
        )
        model = MODEL_OPTIONS[model_label]
        custom = st.text_input(
            "또는 모델 슬러그 직접 입력", placeholder="예: anthropic/claude-sonnet-4.5",
            help="openrouter.ai/models 에서 슬러그를 복사해 넣으면 어떤 모델이든 쓸 수 있어요.",
        )
        if custom.strip():
            model = custom.strip()

        use_web_search = st.toggle(
            "🌐 실시간 웹 검색", value=True,
            help="켜면 모델 뒤에 ':online'을 붙여 최신 뉴스·주가를 검색합니다(소액 추가 비용).",
        )

        st.divider()
        if not get_api_key():
            st.warning("OpenRouter API 키가 필요합니다.")
            key_input = st.text_input(
                "OpenRouter API 키", type="password", placeholder="sk-or-...",
                help="https://openrouter.ai/keys 에서 발급받을 수 있어요.",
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
            "책임은 투자자 본인에게 있습니다. AI 수치·뉴스는 오류가 있을 수 있으니 원문 출처를 "
            "직접 확인하세요. (시세·차트·위젯은 API 키 없이 동작합니다.)"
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

        - **🌍 시장 현황** · **📊 시세·차트** · **📚 학습 코스** 는 위 패널에서 바로 열 수 있어요
          (이 세 가지는 **API 키 없이** 동작합니다).
        - **종목 분석** — "삼성전자 분석해줘", "엔비디아 어때?"
        - **뉴스 브리핑** — "오늘 시장 브리핑 해줘"
        - **개념/심화 질문** — "PER이 뭐야?" / "엔비디아 선행 PER 적정한가?"

        왼쪽 사이드바에서 **모드(초보/전문)** 와 **AI 모델**을 고르고, AI 채팅에는
        **OpenRouter API 키**를 넣어주세요.

        > 저는 *무조건 오른다 / 지금 사라* 같은 단정을 하지 않아요. **상승 근거와 하락 위험을
        > 같은 비중으로**, **근거·출처 중심**으로 설명합니다.
        """
    )


def main():
    st.title(APP_TITLE)
    st.caption(APP_SUBTITLE)

    if OpenAI is None:
        st.error("`openai` 패키지가 없습니다. `pip install -r requirements.txt` 를 실행하세요.")
        st.stop()

    mode, model, use_web_search = render_sidebar()
    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    render_dashboard()
    render_chart_tool()
    render_curriculum()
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
        st.error("먼저 왼쪽 사이드바에서 OpenRouter API 키를 입력해 주세요.")
        st.stop()

    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar="📈"):
        spinner = ("🔎 웹에서 최신 정보를 조사하며 분석 중이에요..."
                   if use_web_search else "🤔 분석 중이에요...")
        with st.spinner(spinner):
            try:
                answer = ask_ai(api_key, model, SYSTEM_PROMPTS[mode],
                                st.session_state["messages"], use_web_search)
            except openai_pkg.AuthenticationError:
                answer = "❌ API 키가 올바르지 않은 것 같아요. 사이드바에서 OpenRouter 키를 다시 확인해 주세요."
            except openai_pkg.RateLimitError:
                answer = "❌ 요청이 많거나 크레딧이 부족해요. OpenRouter 잔액을 확인하고 잠시 후 다시 시도해 주세요."
            except openai_pkg.NotFoundError:
                answer = ("❌ 모델을 찾지 못했어요. 사이드바에서 모델을 바꾸거나, "
                          "openrouter.ai/models 의 올바른 슬러그를 직접 입력해 주세요.")
            except Exception as e:  # noqa: BLE001
                answer = f"❌ 오류가 발생했어요: {e}"
        st.markdown(answer)

    st.session_state["messages"].append({"role": "assistant", "content": answer})

    # 학습 코스에서 시작한 경우, 학습 완료로 자동 체크
    target = st.session_state.pop("learn_target", None)
    if target and not answer.startswith("❌"):
        st.session_state.setdefault("learned", set()).add(target)


if __name__ == "__main__":
    main()
