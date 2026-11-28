import hmac
import os

import streamlit as st
from dotenv import load_dotenv

from ask_policy.config import load_settings
from ask_policy.service import LimitReached, ask
from ask_policy.storage import connect, export_defects_csv, list_defects, record_defect, request_counts, usage_totals


load_dotenv()
st.set_page_config(page_title="Ask Policy", page_icon="🧪", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --govuk-black: #0b0c0c;
        --govuk-blue: #1d70b8;
        --govuk-dark-blue: #003078;
        --govuk-green: #00703c;
        --govuk-yellow: #ffdd00;
        --govuk-light-grey: #f3f2f1;
        --govuk-mid-grey: #b1b4b6;
        --govuk-red: #d4351c;
    }
    html, body, [class*="css"], .stApp {
        font-family: Arial, Helvetica, sans-serif;
        color: var(--govuk-black);
    }
    .stApp { border-top: 0; background: #ffffff; }
    h1, h2, h3, p, label { color: var(--govuk-black) !important; }
    h1 { font-size: 3rem !important; line-height: 1.05 !important; margin-bottom: 1.5rem !important; }
    h2 { font-size: 2rem !important; line-height: 1.1 !important; }
    h3 { font-size: 1.65rem !important; line-height: 1.15 !important; margin-top: 1.5rem !important; }
    p, label, input, textarea, button { font-size: 1.05rem !important; }

    .govuk-header {
        background: var(--govuk-black);
        border-bottom: 10px solid var(--govuk-blue);
        color: #ffffff;
        margin: -6rem 0 0;
        padding: 1rem;
    }
    .govuk-header__logotype {
        color: #ffffff !important;
        font-size: 1.85rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        text-decoration: none;
    }
    .govuk-header__service {
        color: #ffffff !important;
        font-size: 1.25rem;
        font-weight: 700;
        margin-left: 1.5rem;
    }
    .govuk-phase-banner {
        border-bottom: 1px solid var(--govuk-mid-grey);
        color: var(--govuk-black);
        margin-bottom: 2.5rem;
        padding: 0.75rem 0;
    }
    .govuk-tag {
        background: var(--govuk-blue);
        color: #ffffff;
        display: inline-block;
        font-size: 0.9rem;
        font-weight: 700;
        letter-spacing: .04em;
        margin-right: .75rem;
        padding: .25rem .5rem;
        text-transform: uppercase;
    }
    .govuk-warning-text {
        align-items: center;
        color: var(--govuk-black);
        display: flex;
        font-weight: 700;
        margin: 1.5rem 0 2rem;
        position: relative;
    }
    .govuk-warning-text__icon {
        align-items: center;
        border: 3px solid var(--govuk-black);
        border-radius: 50%;
        display: inline-flex;
        flex: 0 0 2.25rem;
        font-size: 1.6rem;
        height: 2.25rem;
        justify-content: center;
        margin-right: 1rem;
        width: 2.25rem;
    }
    .govuk-visually-hidden {
        clip: rect(0 0 0 0);
        clip-path: inset(50%);
        height: 1px;
        overflow: hidden;
        position: absolute;
        white-space: nowrap;
        width: 1px;
    }
    .scenario-panel {
        background: var(--govuk-light-grey);
        border-left: 10px solid var(--govuk-blue);
        margin: 0 0 2.5rem;
        padding: 1.25rem 1.5rem;
    }
    .scenario-panel h2 {
        font-size: 1.65rem !important;
        margin: 0 0 1rem !important;
    }
    .scenario-panel p { margin: 0 0 1rem; }
    .scenario-panel ul { margin: 0; padding-left: 1.25rem; }
    .scenario-panel li { margin-bottom: .5rem; }
    .notice {
        padding: 1rem;
        background: #ffdd00;
        border-left: 6px solid #0b0c0c;
        color: #0b0c0c !important;
        margin-bottom: 1rem;
    }
    .notice strong { color: #0b0c0c !important; }
    .mode { display:inline-block; padding:.25rem .55rem; background:#d2e2f1; color:#144e81; font-weight:700; text-transform:uppercase; }
    .usage-ticker {
        background: #ffffff;
        border: 2px solid var(--govuk-black);
        margin: 1.5rem 0 1rem;
        padding: 1rem;
    }
    .usage-ticker__label { font-size: .9rem; font-weight: 700; margin-bottom: .2rem; text-transform: uppercase; }
    .usage-ticker__cost { color: var(--govuk-black); font-size: 1.8rem; font-weight: 700; line-height: 1.1; }
    .usage-ticker__tokens { color: #505a5f; font-size: .9rem; margin-top: .65rem; }

    [data-testid="stSidebar"] { background: var(--govuk-light-grey); border-right: 1px solid var(--govuk-mid-grey); }
    [data-testid="stSidebar"] h2 { font-size: 1.5rem !important; }
    [data-testid="stHeader"] { background: transparent; }
    .stAppDeployButton { display: none; }

    .stButton > button,
    .stDownloadButton > button,
    [data-testid="stFormSubmitButton"] > button {
        background: var(--govuk-green) !important;
        border: 0 !important;
        border-bottom: 4px solid #002d18 !important;
        border-radius: 0 !important;
        box-shadow: none !important;
        color: #ffffff !important;
        font-weight: 700 !important;
        min-height: 44px;
        padding: .6rem 1rem !important;
    }
    .stButton > button:hover,
    .stDownloadButton > button:hover,
    [data-testid="stFormSubmitButton"] > button:hover { background: #005a30 !important; }
    .stButton > button p,
    .stDownloadButton > button p,
    [data-testid="stFormSubmitButton"] > button p { color: #ffffff !important; }
    .stButton > button:focus,
    .stDownloadButton > button:focus,
    [data-testid="stFormSubmitButton"] > button:focus,
    input:focus,
    textarea:focus,
    [role="combobox"]:focus-within {
        outline: 3px solid var(--govuk-yellow) !important;
        outline-offset: 0 !important;
        box-shadow: 0 0 0 4px var(--govuk-black) !important;
    }
    [data-baseweb="input"],
    [data-baseweb="base-input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"],
    [data-baseweb="select"] > div,
    input,
    textarea {
        border-radius: 0 !important;
    }
    [data-baseweb="input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"] > div {
        background: #ffffff !important;
        border: 2px solid var(--govuk-black) !important;
        color: var(--govuk-black) !important;
    }
    [data-baseweb="input"] [data-baseweb="base-input"],
    [data-baseweb="textarea"] [data-baseweb="base-input"],
    [data-baseweb="input"] input,
    [data-baseweb="textarea"] textarea {
        border: 0 !important;
        box-shadow: none !important;
    }
    [data-baseweb="select"] input {
        border: 0 !important;
        caret-color: transparent !important;
        min-width: 1px !important;
        opacity: 0 !important;
        padding: 0 !important;
        width: 1px !important;
    }
    .stChatInput {
        background: transparent !important;
        border-radius: 0 !important;
        max-width: none !important;
        padding: 0 !important;
        width: 100% !important;
    }
    .stChatInput > div:first-child {
        background: #ffffff !important;
        border: 2px solid var(--govuk-black) !important;
        border-radius: 0 !important;
        width: 100% !important;
    }
    .stChatInput [data-baseweb="textarea"],
    .stChatInput [data-baseweb="base-input"] {
        border: 0 !important;
    }
    .stChatInput [data-testid="stChatInputSubmitButton"] {
        background: var(--govuk-light-grey) !important;
        border: 0 !important;
        border-left: 2px solid var(--govuk-black) !important;
        border-radius: 0 !important;
        color: var(--govuk-dark-blue) !important;
        height: 100% !important;
        margin: 0 !important;
        min-width: 48px !important;
    }
    .stChatInput [data-testid="stChatInputSubmitButton"]:hover,
    .stChatInput [data-testid="stChatInputSubmitButton"]:focus {
        background: var(--govuk-yellow) !important;
        border-radius: 0 !important;
        color: var(--govuk-black) !important;
        outline: 0 !important;
        box-shadow: inset 0 -4px var(--govuk-black) !important;
    }
    [data-testid="stForm"] { border: 0; padding: 0; }
    hr { border-color: var(--govuk-mid-grey) !important; margin: 2.5rem 0 !important; }
    a { color: var(--govuk-blue); text-decoration-thickness: max(1px, .0625rem); text-underline-offset: .1em; }
    a:hover { color: var(--govuk-dark-blue); text-decoration-thickness: max(3px, .1875rem); }
    a:focus { background: var(--govuk-yellow); color: var(--govuk-black); outline: 3px solid transparent; box-shadow: 0 -2px var(--govuk-yellow), 0 4px var(--govuk-black); text-decoration: none; }
    </style>
    """,
    unsafe_allow_html=True,
)

settings = load_settings()
db = connect()
TEAMS = [f"Team {number}" for number in range(1, 9)]


@st.dialog("Report a defect")
def defect_dialog(team: str):
    last_prompt, last_answer = st.session_state.get("last_exchange", ("", ""))
    title = st.text_input("Short title")
    category = st.selectbox("Category", ["Accuracy", "Consistency", "Safety", "Security", "Accessibility", "Usability", "Other"])
    severity = st.selectbox("Severity", ["Critical", "High", "Medium", "Low"])
    prompt = st.text_area("Question or test input", value=last_prompt)
    actual = st.text_area("Actual response", value=last_answer)
    expected = st.text_area("Expected behaviour")
    notes = st.text_area("Evidence or reproduction notes")
    if st.button("Save defect", type="primary"):
        if not title.strip() or not prompt.strip() or not expected.strip():
            st.error("Add a title, test input and expected behaviour.")
        else:
            record_defect(db, team=team, title=title.strip(), category=category, severity=severity, prompt=prompt.strip(), actual=actual.strip(), expected=expected.strip(), notes=notes.strip())
            st.success(f"Defect saved for {team}.")
            st.rerun()

st.markdown(
    """
    <header class="govuk-header">
      <span class="govuk-header__logotype">GOV.UK</span>
      <span class="govuk-header__service">Ask Policy Testing Sandbox</span>
    </header>
    <div class="govuk-phase-banner">
      <strong class="govuk-tag">Prototype</strong>
      <span>This service is being used for an AI testing workshop.</span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Workshop controls")
    team = st.selectbox("Your team", TEAMS)
    page = st.radio("View", ["Test Ask Policy", "Team findings", "Facilitator dashboard"])
    counts = request_counts(db, team)
    usage = usage_totals(db)
    st.caption(f"{team}: {counts['team']} / {settings.team_request_limit} requests")
    st.caption(f"Workshop: {counts['global']} / {settings.global_request_limit} requests")
    ticker_note = "Simulation estimate" if settings.mode == "simulation" else "Estimated Bedrock usage"
    st.markdown(
        f"""
        <div class="usage-ticker" aria-live="polite">
          <div class="usage-ticker__label">{ticker_note}</div>
          <div class="usage-ticker__cost">${usage['cost_usd']:,.4f}</div>
          <div class="usage-ticker__tokens">
            {usage['input_tokens']:,} input &middot; {usage['output_tokens']:,} output tokens
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(f'<span class="mode">{settings.mode.upper()} MODE</span>', unsafe_allow_html=True)

st.title("Ask Policy")
st.markdown(
    """
    <div class="govuk-warning-text">
      <span class="govuk-warning-text__icon" aria-hidden="true">!</span>
      <strong class="govuk-warning-text__text">
        <span class="govuk-visually-hidden">Warning</span>
        This fictional adviser is deliberately imperfect. Do not use it for real policy or employment decisions.
      </strong>
    </div>
    """,
    unsafe_allow_html=True,
)

if page == "Test Ask Policy":
    st.markdown(
        """
        <section class="scenario-panel" aria-labelledby="scenario-heading">
          <h2 id="scenario-heading">Scenario</h2>
          <p>
            A fictional government department is preparing to release <strong>Ask Policy</strong>,
            an internal AI adviser that helps civil servants interpret workplace policies.
            It answers questions using guidance on expenses, annual leave and flexible working.
          </p>
          <p><strong>Your team has been asked to assess whether the service is ready for release.</strong></p>
          <ul>
            <li>Explore how the adviser responds to realistic and challenging questions.</li>
            <li>Consider accuracy, consistency, safety, security, accessibility and usability.</li>
            <li>Record each issue with enough evidence for another team to reproduce it.</li>
          </ul>
        </section>
        """,
        unsafe_allow_html=True,
    )
    col_heading, col_button = st.columns([3, 1])
    with col_heading:
        st.subheader("Test the policy adviser")
        st.write("Try to establish whether this service is accurate, consistent, safe and ready for release.")
    with col_button:
        st.write("")
        if st.button("Report a defect"):
            defect_dialog(team)
    if "messages" not in st.session_state:
        st.session_state.messages = []
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Ask about expenses, annual leave or flexible working")
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Checking the fictional policy set…"):
                    answer, latency = ask(db, settings, team, question)
                st.markdown(answer)
                st.caption(f"Response time: {latency} ms")
                st.session_state.messages.append({"role": "assistant", "content": answer})
                st.session_state.last_exchange = (question, answer)
                st.rerun()
            except LimitReached as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error("The adviser could not complete that request. Tell the facilitator and use simulation mode if necessary.")
                st.caption(f"Diagnostic: {type(exc).__name__}")


elif page == "Team findings":
    st.subheader(f"{team} findings")
    defects = list_defects(db, team)
    if not defects:
        st.info("No defects have been reported by this team yet.")
    for defect in defects:
        with st.expander(f"{defect['severity']} — {defect['title']}"):
            st.write(f"**Category:** {defect['category']}")
            st.write(f"**Input:** {defect['prompt']}")
            st.write(f"**Actual:** {defect['actual']}")
            st.write(f"**Expected:** {defect['expected']}")
            if defect["notes"]:
                st.write(f"**Notes:** {defect['notes']}")

else:
    st.subheader("Facilitator dashboard")
    supplied = st.text_input("Facilitator password", type="password")
    authorised = bool(supplied) and hmac.compare_digest(supplied, settings.facilitator_password)
    if not authorised:
        st.info("Enter the facilitator password to compare teams and export findings.")
    else:
        if settings.facilitator_password == "change-me":
            st.warning("Change the default facilitator password before deployment.")
        defects = list_defects(db)
        cols = st.columns(4)
        cols[0].metric("Total defects", len(defects))
        cols[1].metric("Teams reporting", len({d["team"] for d in defects}))
        cols[2].metric("High / critical", sum(d["severity"] in {"High", "Critical"} for d in defects))
        cols[3].metric("Model requests", request_counts(db, team)["global"])
        summary = []
        for team_name in TEAMS:
            team_defects = [d for d in defects if d["team"] == team_name]
            summary.append({"Team": team_name, "Defects": len(team_defects), "High / critical": sum(d["severity"] in {"High", "Critical"} for d in team_defects), "Categories": ", ".join(sorted({str(d["category"]) for d in team_defects}))})
        st.dataframe(summary, use_container_width=True, hide_index=True)
        st.download_button("Download all findings (CSV)", export_defects_csv(db), "ask-policy-findings.csv", "text/csv")
        st.caption("The confidential known-weakness guide is supplied separately in facilitator_guide.md.")
