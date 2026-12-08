"""Streamlit demo page:  streamlit run app.py

No logic lives here: it only displays what Assistant.answer() returns.
"""

import streamlit as st

from src.assistant import make_assistant

st.set_page_config(page_title="PSR 2021 Assistant", page_icon="📘")
st.title("Public Service Rules 2021 Assistant")
st.caption(
    "Answers only from the appointments, discipline, leave and medical (sick leave) chapters, by quoting the rule. "
    "It is an assisted tool, not an authority: your Establishments officer has the final word."
)


@st.cache_resource
def get_assistant(name: str):
    return make_assistant(name)


retriever = st.sidebar.radio("Retriever", ["tfidf", "tfidf2", "embed"], help="TF-IDF is the core; embeddings are the comparison.")
show_debug = st.sidebar.checkbox("Show scores", value=True)

question = st.text_input("Your question")
if question:
    result = get_assistant(retriever).answer(question)
    status = result["status"]

    if status == "answer":
        st.success(f"**Rule {result['rule_no']}**: {result['chapter']} / {result['section']}")
        st.markdown(f"> {result['quote']}")
    elif status == "confirm":
        st.warning("Not confident: please confirm with your Establishments officer.")
        st.markdown(f"Closest rule: **{result['rule_no']}**: {result['chapter']} / {result['section']}")
        st.markdown(f"> {result['quote']}")
    elif status == "idk":
        st.info(result["message"])
    else:
        st.error(result["message"])

    if show_debug and result["top_score"] is not None:
        st.sidebar.metric("Top score", f"{result['top_score']:.3f}")
        st.sidebar.metric("Gap to 2nd", f"{result['gap']:.3f}")
        st.sidebar.table({"rule": [c for c, _ in result["candidates"]],
                          "score": [s for _, s in result["candidates"]]})
