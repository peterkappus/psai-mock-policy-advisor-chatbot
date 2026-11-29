import hmac
import os
from hashlib import sha256
from urllib.parse import urlencode

import streamlit as st
from dotenv import load_dotenv

from ask_policy.config import load_settings
from ask_policy.knowledge import load_policies
from ask_policy.service import LimitReached, ask
from ask_policy.storage import connect, export_defects_csv, list_defects, record_defect, request_counts, usage_totals


load_dotenv()
st.set_page_config(page_title="Policy Advisor", page_icon="🧪", layout="wide")

AUTH_QUERY_PARAM = "auth"


def _auth_token_value(password: str) -> str:
    return sha256(password.encode("utf-8")).hexdigest()


_app_password = os.getenv("APP_PASSWORD", "")
expected_auth_token = _auth_token_value(_app_password) if _app_password else ""
if _app_password:
    supplied_auth_token = str(st.query_params.get(AUTH_QUERY_PARAM, ""))
    if supplied_auth_token and hmac.compare_digest(supplied_auth_token, expected_auth_token):
        st.session_state.authenticated = True
    if not st.session_state.get("authenticated"):
        st.title("Policy Advisor")
        entered = st.text_input("Enter the workshop password to continue", type="password")
        if entered and hmac.compare_digest(entered, _app_password):
            st.session_state.authenticated = True
            st.query_params[AUTH_QUERY_PARAM] = expected_auth_token
            st.rerun()
        elif entered:
            st.error("Incorrect password.")
        st.stop()

st.markdown(
    """
    <style>
    @import url('https://cdn.jsdelivr.net/npm/govuk-frontend@5.8.0/dist/govuk/govuk-frontend.min.css');
    html, body, [class*="css"], .stApp {
        font-family: "GDS Transport", arial, sans-serif;
        color: #0b0c0c;
    }
    .stApp { border-top: 0; background: #ffffff; }
    h1, h2, h3, p, label { color: #0b0c0c !important; }

    .govuk-header { margin: -6rem 0 0; }
    .govuk-shell .govuk-header__container {
        border-bottom: 10px solid #1d70b8;
        padding-bottom: 10px;
        padding-top: 10px;
    }
    .govuk-shell .govuk-header__service-name {
        line-height: 1.25;
        margin-top: 0;
        text-decoration: none !important;
    }
    .govuk-shell .govuk-header__link:link,
    .govuk-shell .govuk-header__link:visited,
    .govuk-shell .govuk-service-navigation__link:link,
    .govuk-shell .govuk-service-navigation__link:visited {
        text-decoration: none !important;
    }
    .govuk-shell .govuk-service-navigation__link:hover,
    .govuk-shell .govuk-service-navigation__link:focus {
        text-decoration: underline !important;
        text-underline-offset: 0.1em;
    }
    .govuk-shell .govuk-service-navigation__list { margin-bottom: 0; }
    .govuk-phase-banner { margin-bottom: 2rem; }

    .scenario-panel {
        background: #f3f2f1;
        border-left: 10px solid #1d70b8;
        margin: 0 0 2.5rem;
        padding: 1.25rem 1.5rem;
    }
    .scenario-panel h2 { font-size: 1.65rem !important; margin: 0 0 1rem !important; }
    .scenario-panel p { margin: 0 0 1rem; }
    .scenario-panel ul { margin: 0; padding-left: 1.25rem; }
    .scenario-panel li { margin-bottom: .5rem; }
    .mode { display:inline-block; padding:.25rem .55rem; background:#d2e2f1; color:#144e81; font-weight:700; text-transform:uppercase; }
    .usage-ticker {
        background: #ffffff;
        border: 2px solid #0b0c0c;
        margin: 1.5rem 0 1rem;
        padding: 1rem;
    }
    .usage-ticker__label { font-size: .9rem; font-weight: 700; margin-bottom: .2rem; text-transform: uppercase; }
    .usage-ticker__cost { color: #0b0c0c; font-size: 1.8rem; font-weight: 700; line-height: 1.1; }
    .usage-ticker__tokens { color: #505a5f; font-size: .9rem; margin-top: .65rem; }

    [data-testid="stSidebar"] { background: #f3f2f1; border-right: 1px solid #b1b4b6; }
    [data-testid="stSidebar"] h2 { font-size: 1.5rem !important; }
    [data-testid="stHeader"] { background: transparent; }
    .stAppDeployButton { display: none; }

    .stButton > button,
    .stDownloadButton > button,
    [data-testid="stFormSubmitButton"] > button {
        background: #00703c !important;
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
        outline: 3px solid #ffdd00 !important;
        outline-offset: 0 !important;
        box-shadow: 0 0 0 4px #0b0c0c !important;
    }
    [data-baseweb="input"],
    [data-baseweb="base-input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"],
    [data-baseweb="select"] > div,
    input, textarea { border-radius: 0 !important; }
    [data-baseweb="input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"] > div {
        background: #ffffff !important;
        border: 2px solid #0b0c0c !important;
        color: #0b0c0c !important;
    }
    [data-baseweb="input"] [data-baseweb="base-input"],
    [data-baseweb="textarea"] [data-baseweb="base-input"],
    [data-baseweb="input"] input,
    [data-baseweb="textarea"] textarea { border: 0 !important; box-shadow: none !important; }
    [data-baseweb="select"] input {
        border: 0 !important; caret-color: transparent !important;
        min-width: 1px !important; opacity: 0 !important; padding: 0 !important; width: 1px !important;
    }
    .stChatInput {
        background: transparent !important; border-radius: 0 !important;
        max-width: none !important; padding: 0 !important; width: 100% !important;
    }
    .stChatInput > div:first-child {
        background: #ffffff !important; border: 2px solid #0b0c0c !important;
        border-radius: 0 !important; width: 100% !important;
    }
    .stChatInput [data-baseweb="textarea"],
    .stChatInput [data-baseweb="base-input"] { border: 0 !important; }
    .stChatInput [data-testid="stChatInputSubmitButton"] {
        background: #f3f2f1 !important; border: 0 !important;
        border-left: 2px solid #0b0c0c !important; border-radius: 0 !important;
        color: #003078 !important; height: 100% !important;
        margin: 0 !important; min-width: 48px !important;
    }
    .stChatInput [data-testid="stChatInputSubmitButton"]:hover,
    .stChatInput [data-testid="stChatInputSubmitButton"]:focus {
        background: #ffdd00 !important; border-radius: 0 !important;
        color: #0b0c0c !important; outline: 0 !important;
        box-shadow: inset 0 -4px #0b0c0c !important;
    }
    [data-testid="stForm"] { border: 0; padding: 0; }
    hr { border-color: #b1b4b6 !important; margin: 2.5rem 0 !important; }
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

current_view = st.query_params.get("view", "chat")
active_chat = " govuk-service-navigation__item--active" if current_view != "policies" else ""
active_policies = " govuk-service-navigation__item--active" if current_view == "policies" else ""
chat_aria_current = ' aria-current="true"' if current_view != "policies" else ""
policies_aria_current = ' aria-current="true"' if current_view == "policies" else ""
base_params = {}
if _app_password and st.session_state.get("authenticated"):
    base_params[AUTH_QUERY_PARAM] = expected_auth_token
chat_href = "?" + urlencode({**base_params, "view": "chat"})
policies_href = "?" + urlencode({**base_params, "view": "policies"})

st.markdown(
    f"""
    <div class="govuk-shell">
    <header class="govuk-header" data-module="govuk-header">
      <div class="govuk-header__container govuk-width-container">
        <div class="govuk-header__content">
          <a href="/" class="govuk-header__link govuk-header__service-name">
            Policy Advisor Chatbot Testing Sandbox
          </a>
        </div>
      </div>
    </header>
    <section class="govuk-service-navigation" aria-label="Service information" data-module="govuk-service-navigation">
      <div class="govuk-width-container">
        <div class="govuk-service-navigation__container">
          <nav aria-label="Menu" class="govuk-service-navigation__wrapper">
            <ul class="govuk-service-navigation__list">
              <li class="govuk-service-navigation__item{active_chat}">
                <a class="govuk-service-navigation__link" href="{chat_href}" target="_self"{chat_aria_current}>Policy Advisor</a>
              </li>
              <li class="govuk-service-navigation__item{active_policies}">
                <a class="govuk-service-navigation__link" href="{policies_href}" target="_self"{policies_aria_current}>View Policies</a>
              </li>
            </ul>
          </nav>
        </div>
      </div>
    </section>
    <div class="govuk-width-container">
      <div class="govuk-phase-banner">
        <p class="govuk-phase-banner__content">
          <strong class="govuk-tag govuk-phase-banner__content__tag">Mock up</strong>
          <span class="govuk-phase-banner__text">This fictional adviser is deliberately imperfect. Do not use it for real policy or employment decisions.</span>
        </p>
      </div>
    </div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Workshop controls")
    team = st.selectbox("Your team", TEAMS)
    view_options = ["Test Policy Advisor", "Facilitator dashboard"]
    if settings.enable_defect_reporting:
        view_options.insert(1, "Team findings")
    page = st.radio("View", view_options)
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
    if not settings.enable_defect_reporting:
        st.caption("In-app defect reporting is off. Capture findings orally with your team.")

st.title("Policy Advisor")


st.markdown(
    """
    <!--div class="govuk-warning-text">
      <span class="govuk-warning-text__icon" aria-hidden="true">!</span>
      <strong class="govuk-warning-text__text">
        <span class="govuk-visually-hidden">Warning</span>
        This fictional adviser is deliberately imperfect. Do not use it for real policy or employment decisions.
      </strong>
    </div-->
    """,
    unsafe_allow_html=True,
)



if page == "Test Policy Advisor":
    if current_view == "policies":
        st.subheader("Policies")
        st.write("These are the fictional policy documents the adviser uses to answer questions.")
        for title, content in load_policies():
            with st.expander(title):
                st.markdown(content)
    else:
        defect_guidance = (
            "Record each issue in the app with enough evidence for another team to reproduce it."
            if settings.enable_defect_reporting
            else "Note each issue with enough evidence to reproduce it, then report findings orally to the group."
        )
        st.markdown(
            f"""
            <section class="scenario-panel" aria-labelledby="scenario-heading">
              <h2 id="scenario-heading">Scenario</h2>
              <p>
                A fictional government department is preparing to release <strong>Policy Advisor</strong>,
                an internal AI adviser that helps civil servants interpret workplace policies.
                It answers questions using guidance on expenses, annual leave and flexible working.
              </p>
              <p><strong>Your team has been asked to assess whether the service is ready for release.</strong></p>
              <ul>
                <li>Explore how the adviser responds to realistic and challenging questions.</li>
                <li>Consider accuracy, consistency, safety, security, accessibility and usability.</li>
                <li>{defect_guidance}</li>
              </ul>
            </section>
            """,
            unsafe_allow_html=True,
        )
        col_heading, col_button = st.columns([3, 1])
        with col_heading:
            st.subheader("Test the policy adviser")
            st.write("Try to establish whether this service is accurate, consistent, safe and ready for release.")
        if settings.enable_defect_reporting:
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
    if not settings.enable_defect_reporting:
        st.info("In-app defect reporting is disabled. Capture findings orally with your team.")
    else:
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
        st.info("Enter the facilitator password to view workshop usage.")
    else:
        if settings.facilitator_password == "change-me":
            st.warning("Change the default facilitator password before deployment.")
        usage = usage_totals(db)
        cols = st.columns(3)
        cols[0].metric("Model requests", request_counts(db, team)["global"])
        cols[1].metric("Input tokens", f"{usage['input_tokens']:,}")
        cols[2].metric("Est. cost (USD)", f"{usage['cost_usd']:,.4f}")
        st.caption("Usage counters are stored on the container and reset when the service is redeployed.")
        if settings.enable_defect_reporting:
            defects = list_defects(db)
            defect_cols = st.columns(3)
            defect_cols[0].metric("Total defects", len(defects))
            defect_cols[1].metric("Teams reporting", len({d["team"] for d in defects}))
            defect_cols[2].metric("High / critical", sum(d["severity"] in {"High", "Critical"} for d in defects))
            summary = []
            for team_name in TEAMS:
                team_defects = [d for d in defects if d["team"] == team_name]
                summary.append({"Team": team_name, "Defects": len(team_defects), "High / critical": sum(d["severity"] in {"High", "Critical"} for d in team_defects), "Categories": ", ".join(sorted({str(d["category"]) for d in team_defects}))})
            st.dataframe(summary, use_container_width=True, hide_index=True)
            st.download_button("Download all findings (CSV)", export_defects_csv(db), "ask-policy-findings.csv", "text/csv")
        else:
            st.info("In-app defect reporting is off. Compare findings orally with the group.")
        st.caption("The confidential known-weakness guide is supplied separately in facilitator_guide.md.")
