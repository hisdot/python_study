"""
주식 초보자를 위한 투자 교육 챗봇 앱 (Streamlit)

- prompts.py 의 SYSTEM_PROMPT 를 두뇌로 사용한다.
- Claude API + 웹 검색 도구로 실시간 뉴스/주가/실적을 조사해 답한다.
- 초보자 친화적인 한국어 UI 를 제공한다.

실행 방법:
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY="sk-ant-..."   # (Windows: set ANTHROPIC_API_KEY=...)
    streamlit run app.py
"""

import os
from datetime import datetime

import streamlit as st

from prompts import SYSTEM_PROMPT, QUICK_PROMPTS

try:
    import anthropic
except ImportError:  # 친절한 안내를 위해 import 실패를 잡아둔다
    anthropic = None


# ---------------------------------------------------------------------------
# 기본 설정
# ---------------------------------------------------------------------------
APP_TITLE = "📈 주식 초보 길잡이"
APP_SUBTITLE = "근거 중심으로 주식과 경제를 쉽게 배우는 AI 투자 교육 도우미"

# 선택 가능한 모델 (가장 똑똑한 순). 기본값은 속도·비용 균형이 좋은 Sonnet.
MODEL_OPTIONS = {
    "Claude Sonnet 4.6 (균형·추천)": "claude-sonnet-4-6",
    "Claude Opus 4.8 (가장 똑똑함·느림)": "claude-opus-4-8",
    "Claude Haiku 4.5 (가장 빠름)": "claude-haiku-4-5-20251001",
}
DEFAULT_MODEL_LABEL = "Claude Sonnet 4.6 (균형·추천)"

# 실시간 정보 조사를 위한 웹 검색 도구 (Anthropic 서버 측 도구)
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 6,
}

st.set_page_config(
    page_title="주식 초보 길잡이",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# API 키 / 클라이언트
# ---------------------------------------------------------------------------
def get_api_key() -> str | None:
    """환경변수 또는 Streamlit secrets 또는 세션 입력에서 API 키를 찾는다."""
    if st.session_state.get("user_api_key"):
        return st.session_state["user_api_key"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        return st.secrets["ANTHROPIC_API_KEY"]  # type: ignore[index]
    except Exception:
        return None


def get_client(api_key: str):
    return anthropic.Anthropic(api_key=api_key)


# ---------------------------------------------------------------------------
# Claude 호출
# ---------------------------------------------------------------------------
def ask_claude(client, model: str, history: list[dict], use_web_search: bool) -> str:
    """
    대화 기록을 받아 Claude 의 답변 텍스트를 돌려준다.
    웹 검색 도구는 서버 측에서 자동으로 실행되므로, 최종 텍스트 블록만 모은다.
    """
    # 오늘 날짜를 알려줘 '오늘/현재' 표현 대신 정확한 날짜를 쓰게 한다.
    today = datetime.now().strftime("%Y년 %m월 %d일")
    system = (
        f"{SYSTEM_PROMPT}\n\n[참고] 시스템상 오늘 날짜는 {today} 이다. "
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

    # 응답에서 텍스트 블록만 이어붙인다 (web_search 결과 블록 등은 건너뜀)
    parts = [block.text for block in response.content if getattr(block, "type", "") == "text"]
    return "\n".join(parts).strip() or "(답변을 생성하지 못했어요. 잠시 후 다시 시도해 주세요.)"


# ---------------------------------------------------------------------------
# 사이드바
# ---------------------------------------------------------------------------
def render_sidebar() -> tuple[str, bool]:
    with st.sidebar:
        st.header("⚙️ 설정")

        model_label = st.selectbox(
            "AI 모델",
            options=list(MODEL_OPTIONS.keys()),
            index=list(MODEL_OPTIONS.keys()).index(DEFAULT_MODEL_LABEL),
            help="더 똑똑한 모델일수록 분석이 깊지만 느리고 비용이 큽니다.",
        )
        model = MODEL_OPTIONS[model_label]

        use_web_search = st.toggle(
            "🌐 실시간 웹 검색",
            value=True,
            help="켜면 최신 주가·뉴스·실적을 웹에서 조사해 답합니다. 끄면 더 빠릅니다.",
        )

        st.divider()

        # API 키가 없을 때만 직접 입력 받기
        if not get_api_key():
            st.warning("Anthropic API 키가 필요합니다.")
            key_input = st.text_input(
                "API 키 입력",
                type="password",
                placeholder="sk-ant-...",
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
            "⚠️ 본 앱은 **투자 교육·정보 제공** 목적입니다. "
            "투자 권유가 아니며, 최종 판단과 책임은 투자자 본인에게 있습니다. "
            "AI가 제공하는 수치·뉴스는 오류가 있을 수 있으니 반드시 원문 출처를 직접 확인하세요."
        )

    return model, use_web_search


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------
def render_welcome():
    st.markdown(
        """
        안녕하세요! 저는 **주식과 경제를 처음부터 쉽게** 알려주는 AI 투자 교육 도우미예요. 🌱

        이렇게 활용해 보세요:
        - **종목 분석** — "삼성전자 분석해줘", "엔비디아 어때?"
        - **뉴스 브리핑** — "오늘 시장 브리핑 해줘"
        - **개념 학습** — "PER이 뭐야? 쉽게 알려줘"
        - **보유 종목 상담** — "카카오 5만원에 100주 샀는데 어떻게 볼까?"

        왼쪽 **⚡ 빠른 시작** 버튼으로 바로 시작할 수도 있어요.

        > 저는 *무조건 오른다 / 지금 사라* 같은 단정을 하지 않아요. 대신 **상승 근거와 하락 위험을
        > 같은 비중으로**, 그리고 **근거와 출처 중심**으로 설명합니다.
        """
    )


def main():
    st.title(APP_TITLE)
    st.caption(APP_SUBTITLE)

    if anthropic is None:
        st.error(
            "`anthropic` 패키지가 설치되어 있지 않습니다.\n\n"
            "터미널에서 `pip install -r requirements.txt` 를 실행해 주세요."
        )
        st.stop()

    model, use_web_search = render_sidebar()

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    # 지난 대화 출력
    if not st.session_state["messages"]:
        render_welcome()
    for msg in st.session_state["messages"]:
        avatar = "🧑‍💻" if msg["role"] == "user" else "📈"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    # 빠른 시작 버튼으로 들어온 프롬프트 또는 입력창
    user_input = st.chat_input("종목·뉴스·개념 무엇이든 물어보세요 (예: 삼성전자 분석해줘)")
    pending = st.session_state.pop("pending_prompt", None)
    prompt = user_input or pending

    if not prompt:
        return

    api_key = get_api_key()
    if not api_key:
        st.error("먼저 왼쪽 사이드바에서 Anthropic API 키를 입력해 주세요.")
        st.stop()

    # 사용자 메시지 표시 및 저장
    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(prompt)

    # AI 답변
    with st.chat_message("assistant", avatar="📈"):
        spinner_msg = (
            "🔎 웹에서 최신 정보를 조사하며 분석 중이에요..."
            if use_web_search
            else "🤔 분석 중이에요..."
        )
        with st.spinner(spinner_msg):
            try:
                client = get_client(api_key)
                answer = ask_claude(
                    client,
                    model=model,
                    history=st.session_state["messages"],
                    use_web_search=use_web_search,
                )
            except anthropic.AuthenticationError:
                answer = "❌ API 키가 올바르지 않은 것 같아요. 사이드바에서 키를 다시 확인해 주세요."
            except anthropic.RateLimitError:
                answer = "❌ 요청이 많아 잠시 제한됐어요. 잠시 후 다시 시도해 주세요."
            except Exception as e:  # noqa: BLE001 - 사용자에게 친절히 노출
                answer = f"❌ 오류가 발생했어요: {e}"

        st.markdown(answer)

    st.session_state["messages"].append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
