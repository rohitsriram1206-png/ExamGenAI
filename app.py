import json
import re
import html
import fitz  # PyMuPDF
import streamlit as st
from google import genai


st.set_page_config(
    page_title="ExamGen AI | Board Exam Studio",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded",
)

MODEL_NAME = "gemini-3.8-flash"
MAX_TEXT_CHARS = 30000


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background:
      radial-gradient(circle at 8% 0%, rgba(92,126,255,.10), transparent 25rem),
      radial-gradient(circle at 95% 12%, rgba(151,112,255,.09), transparent 24rem),
      #f6f8fc;
    color: #17243b;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #111d38, #182b50);
}

[data-testid="stSidebar"] * {
    color: #eef3ff !important;
}

.brand {
    display: flex;
    align-items: center;
    gap: 13px;
    padding: 4px 0 20px;
}

.brand-mark {
    width: 48px;
    height: 48px;
    border-radius: 15px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 25px;
    color: white;
    background: linear-gradient(135deg,#6487ff,#8c62e8);
}

.brand-name {
    font-weight: 800;
    font-size: 21px;
    color: white;
}

.brand-sub {
    font-size: 11px;
    color: #b9c7e4;
}

.hero {
    padding: 30px 32px;
    border-radius: 25px;
    color: white;
    background: linear-gradient(115deg,#172b52,#294d9c,#7659d7);
    margin-bottom: 22px;
}

.hero-kicker {
    color: #cbd8ff;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.7px;
}

.hero h1 {
    font-size: 35px;
    color: white;
    margin: 9px 0;
}

.hero p {
    color: #e0e8ff;
    font-size: 14px;
}

.hero-chip {
    display: inline-block;
    margin-top: 17px;
    padding: 6px 11px;
    border-radius: 99px;
    font-size: 11px;
    background: rgba(255,255,255,.14);
}

.section-title {
    font-size: 19px;
    font-weight: 800;
    margin: 8px 0 3px;
}

.section-sub {
    color: #748098;
    font-size: 12px;
    margin-bottom: 13px;
}

.metric-card, .soft-card, .question-card {
    background: white;
    border: 1px solid #e7ebf3;
    border-radius: 17px;
    padding: 18px;
    margin-bottom: 13px;
}

.metric-label {
    color: #77839a;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}

.metric-value {
    font-size: 23px;
    font-weight: 800;
    margin-top: 4px;
}

.q-meta {
    color: #6f7d96;
    font-size: 11px;
    font-weight: 700;
}

.q-text {
    color: #1b2942;
    font-size: 15px;
    line-height: 1.65;
    font-weight: 600;
    margin: 10px 0;
}

.passage {
    background: #f4f6fc;
    border-left: 3px solid #7c68df;
    padding: 12px;
    border-radius: 8px;
    margin: 10px 0;
}

.option {
    padding: 9px 11px;
    margin: 6px 0;
    border-radius: 9px;
    background: #f7f9fd;
    border: 1px solid #edf0f6;
}

.answer-box {
    background: #eef8f2;
    border: 1px solid #d4eddd;
    border-radius: 11px;
    padding: 12px;
    margin-top: 12px;
    color: #205b3a;
}

div.stButton > button[kind="primary"] {
    background: linear-gradient(100deg,#315bd7,#7659d9);
    border: 0;
    color: white;
    border-radius: 12px;
    font-weight: 700;
    min-height: 46px;
}

.stDownloadButton > button {
    border-radius: 11px;
    border: 1px solid #dce3f0;
    color: #29457f;
    font-weight: 700;
    background: white;
}

div[data-testid="stFileUploader"] {
    background: white;
    border: 1px dashed #aebce0;
    border-radius: 15px;
    padding: 8px;
}

.footer-note {
    color: #8792a6;
    font-size: 11px;
    text-align: center;
    padding: 24px 0;
}
</style>
""", unsafe_allow_html=True)


# PDF EXTRACTION

def extract_pdf_text(pdf_bytes):
    """Extract selectable text from each PDF page using PyMuPDF."""
    pages = []

    with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
        page_count = len(document)

        for page_number, page in enumerate(document, start=1):
            page_text = (page.get_text("text") or "").strip()

            if page_text:
                pages.append(
                    f"[PAGE {page_number}]\n{page_text}"
                )

    return "\n\n".join(pages), page_count


# JSON RESPONSE PROCESSING

def parse_json_response(raw_text):

    if not raw_text:
        raise ValueError(
            "Gemini returned an empty response."
        )

    cleaned = raw_text.strip()

    cleaned = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE
    )

    cleaned = re.sub(
        r"\s*```$",
        "",
        cleaned
    )

    try:
        data = json.loads(cleaned)

    except json.JSONDecodeError:

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start < 0 or end <= start:
            raise ValueError(
                "Invalid JSON response."
            )

        data = json.loads(
            cleaned[start:end + 1]
        )

    if isinstance(data, list):
        data = {"questions": data}

    if not isinstance(data, dict):
        raise ValueError("Invalid response format.")

    if not isinstance(data.get("questions"), list):
        raise ValueError("Questions list missing.")

    return data["questions"]

def build_prompt(
    source_text,
    grade,
    subject,
    chapter,
    question_types,
    difficulty,
    count,
    extra
):
    type_text = ", ".join(question_types)

    return f"""
You are ExamGen AI, an educational question-generation assistant for NCERT/CBSE.
Create exactly {count} original practice questions using only the supplied PDF.

CLASS: {grade}
SUBJECT: {subject}
CHAPTER: {chapter or "Not specified"}
CURRICULUM: NCERT / CBSE
DIFFICULTY: {difficulty}
QUESTION TYPES: {type_text}
ADDITIONAL INSTRUCTIONS: {extra or "None"}

Rules:
- Questions and answers must be supported by the PDF. Do not invent facts.
- Each question must have exactly four options labelled A, B, C and D.
- For MCQs, provide one correct option.
- For Assertion–Reasoning, use the standard four statements:
  A. Both are true and Reason correctly explains Assertion.
  B. Both are true but Reason does not correctly explain Assertion.
  C. Assertion is true and Reason is false.
  D. Assertion is false and Reason is true.
- For Case-based questions, include a short passage drawn from the PDF.
- Avoid duplicate questions. Give a clear explanation and PDF page reference where possible.
- Do not call these official CBSE board questions.
- Keep each question and explanation concise so the complete JSON fits in the response.

Return ONLY valid JSON in this exact structure:
{{
  "questions": [
    {{
      "number": 1,
      "type": "MCQ",
      "question": "Question text",
      "passage": "",
      "assertion": "",
      "reason": "",
      "options": [
        {{"label": "A", "text": "Option 1"}},
        {{"label": "B", "text": "Option 2"}},
        {{"label": "C", "text": "Option 3"}},
        {{"label": "D", "text": "Option 4"}}
      ],
      "correct_answer": "C",
      "explanation": "Short explanation",
      "difficulty": "{difficulty}",
      "source_pages": "Page 2"
    }}
  ]
}}

For Assertion–Reasoning, fill assertion and reason. For Case-based, fill passage.
For MCQ, leave passage, assertion and reason empty.

PDF CONTENT:
{source_text}
"""


def generate_questions(api_key, prompt):
    """Call the Gemini GenerateContent API and parse its JSON response."""
    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=genai.types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )

        output = getattr(response, "text", None)

        if not output:
            raise ValueError(
                "Gemini returned an empty response. Try fewer questions or a shorter PDF."
            )

        return parse_json_response(output)

    finally:
        client.close()


def normalise_question(question, index):

    if not isinstance(question, dict):
        question = {}

    options = question.get("options", [])

    if not isinstance(options, list):
        options = []

    return {
        "number": question.get("number", index),
        "type": str(question.get("type", "MCQ")),
        "question": str(
            question.get("question", "")
        ),
        "passage": str(
            question.get("passage", "")
        ),
        "assertion": str(
            question.get("assertion", "")
        ),
        "reason": str(
            question.get("reason", "")
        ),
        "options": options,
        "correct_answer": str(
            question.get("correct_answer", "")
        ).strip().upper(),
        "explanation": str(
            question.get("explanation", "")
        ),
        "difficulty": str(
            question.get("difficulty", "")
        ),
        "source_pages": str(
            question.get("source_pages", "")
        )
    }


def export_as_text(questions, details):

    lines = [
        "EXAMGEN AI - PRACTICE QUESTION PAPER",
        f"Class: {details['grade']}",
        f"Subject: {details['subject']}",
        f"Chapter: {details['chapter']}",
        f"Difficulty: {details['difficulty']}",
        "=" * 60,
        ""
    ]

    for i, q in enumerate(questions, start=1):

        lines.append(
            f"Q{i}. [{q['type']}] {q['question']}"
        )

        if q["passage"]:
            lines.append(
                "Case passage: " + q["passage"]
            )

        if q["assertion"]:
            lines.append(
                "Assertion: " + q["assertion"]
            )

        if q["reason"]:
            lines.append(
                "Reason: " + q["reason"]
            )

        for option in q["options"]:

            if isinstance(option, dict):

                lines.append(
                    f"{option.get('label', '')}. "
                    f"{option.get('text', '')}"
                )

        lines.append("")

    lines.append("ANSWER KEY AND EXPLANATIONS")
    lines.append("=" * 60)

    for i, q in enumerate(questions, start=1):

        lines.append(
            f"Q{i}. Answer: {q['correct_answer']}"
        )

        lines.append(
            "Explanation: " + q["explanation"]
        )

        lines.append(
            "Source: " + q["source_pages"]
        )

        lines.append("")

    return "\n".join(lines)

    # SIDEBAR

with st.sidebar:

    st.markdown("""
    <div class="brand">
        <div class="brand-mark">✦</div>
        <div>
            <div class="brand-name">ExamGen AI</div>
            <div class="brand-sub">BOARD EXAM STUDIO</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### Workspace")

    st.caption("NCERT • CBSE • Classes 9 & 10")

    page = st.radio(
        "Navigate",
        [
            "Question Generator",
            "How it works"
        ],
        label_visibility="collapsed"
    )

    st.markdown("---")

    st.markdown("### Gemini connection")

    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        api_key = ""

    if not api_key:
        api_key = st.text_input(
        "Gemini API key",
        type="password",
        placeholder="Paste your Google AI Studio key"
        )

    st.caption(
        "Get your API key from Google AI Studio."
    )

    st.markdown("---")

    st.markdown("### Supported formats")

    st.markdown("""
    - MCQ
    - Assertion–Reasoning
    - Case-based questions
    """)


# MAIN HEADER

st.html("""
<div class="hero">

    <div class="hero-kicker">
        NCERT / CBSE • CLASS 9 & 10
    </div>

    <h1>
        Turn your textbook into
        exam-ready practice.
    </h1>

    <p>
        Upload a chapter PDF, choose your question
        pattern and let ExamGen AI create a focused
        practice set with answers and explanations.
    </p>

    <span class="hero-chip">
        ✦ Powered by Google Gemini
    </span>

</div>
""")


# HOW IT WORKS PAGE

if page == "How it works":

    st.markdown(
        '<div class="section-title">A simple study workflow</div>',
        unsafe_allow_html=True
    )

    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("""
        <div class="soft-card">
            <h2>📄</h2>
            <b>01 · Upload</b>
            <p>Upload your NCERT or CBSE chapter PDF.</p>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        st.markdown("""
        <div class="soft-card">
            <h2>⚙️</h2>
            <b>02 · Configure</b>
            <p>Choose class, subject and question formats.</p>
        </div>
        """, unsafe_allow_html=True)

    with c3:
        st.markdown("""
        <div class="soft-card">
            <h2>🎯</h2>
            <b>03 · Practise</b>
            <p>Review questions and download your paper.</p>
        </div>
        """, unsafe_allow_html=True)

    st.info(
        "PDF text is extracted locally and sent to "
        "Gemini for question generation."
    )

    st.warning(
        "Scanned PDFs without selectable text "
        "are not supported in this version."
    )

    st.stop()


# DASHBOARD METRICS

m1, m2, m3 = st.columns(3)

with m1:

    st.markdown("""
    <div class="metric-card">
        <div class="metric-label">Target classes</div>
        <div class="metric-value">09 · 10</div>
    </div>
    """, unsafe_allow_html=True)

with m2:

    st.markdown("""
    <div class="metric-card">
        <div class="metric-label">Question formats</div>
        <div class="metric-value">03</div>
    </div>
    """, unsafe_allow_html=True)

with m3:

    st.markdown("""
    <div class="metric-card">
        <div class="metric-label">AI engine</div>
        <div class="metric-value">Gemini</div>
    </div>
    """, unsafe_allow_html=True)


# QUESTION GENERATOR

st.markdown(
    '<div class="section-title">Create a question set</div>',
    unsafe_allow_html=True
)

left, right = st.columns(
    [1.05, 0.95],
    gap="large"
)


with left:

    st.markdown(
        '<div class="soft-card">',
        unsafe_allow_html=True
    )

    st.markdown("#### ① Upload study material")

    uploaded_pdf = st.file_uploader(
        "Choose a chapter PDF",
        type=["pdf"],
        help="Upload a text-based PDF."
    )

    if uploaded_pdf:

        st.success(
            f"Ready: {uploaded_pdf.name}"
        )

    st.markdown(
        "</div>",
        unsafe_allow_html=True
    )


with right:

    st.markdown(
        '<div class="soft-card">',
        unsafe_allow_html=True
    )

    st.markdown("#### ② Academic details")

    grade = st.selectbox(
        "Class",
        ["Class 9", "Class 10"]
    )

    subject = st.selectbox(
        "Subject",
        [
            "Science",
            "Mathematics",
            "English",
            "Social Science",
            "History",
            "Geography",
            "Civics",
            "Economics",
            "Computer Applications",
            "Other"
        ]
    )

    chapter = st.text_input(
        "Chapter / topic (optional)",
        placeholder="e.g. Matter in Our Surrounding"
    )

    st.markdown(
        "</div>",
        unsafe_allow_html=True
    )


# EXAM CONFIGURATION

st.markdown(
    '<div class="soft-card">',
    unsafe_allow_html=True
)

st.markdown("#### ③ Configure your exam pattern")

col_a, col_b, col_c = st.columns(3)

with col_a:

    question_types = st.multiselect(
        "Question formats",
        [
            "MCQ",
            "Assertion–Reasoning",
            "Case-based"
        ],
        default=[
            "MCQ",
            "Assertion–Reasoning",
            "Case-based"
        ]
    )

with col_b:

    difficulty = st.selectbox(
        "Difficulty",
        [
            "Easy",
            "Moderate",
            "Difficult",
            "Mixed"
        ],
        index=3
    )

with col_c:

    question_count = st.number_input(
        "Number of questions",
        min_value=3,
        max_value=30,
        value=12
    )

extra_instructions = st.text_area(
    "Additional instructions (optional)",
    placeholder="Focus on important concepts and application-based questions.",
    height=80
)

st.markdown(
    "</div>",
    unsafe_allow_html=True
)

st.info(
    "Generated questions are CBSE-style practice "
    "questions, not official board questions."
)


# GENERATE BUTTON

generate_clicked = st.button(
    "✦ Generate my question paper",
    type="primary",
    use_container_width=True
)


if generate_clicked:

    if not api_key.strip():

        st.error(
            "Please enter your Gemini API key."
        )

    elif not uploaded_pdf:

        st.error(
            "Please upload a chapter PDF."
        )

    elif not question_types:

        st.error(
            "Select at least one question format."
        )

    else:

        try:

            with st.spinner(
                "Reading your PDF..."
            ):

                pdf_bytes = uploaded_pdf.getvalue()

                extracted_text, page_count = (
                    extract_pdf_text(pdf_bytes)
                )

            if not extracted_text.strip():

                st.error(
                    "No selectable text found. "
                    "Please upload a text-based PDF."
                )

            else:

                if len(extracted_text) > MAX_TEXT_CHARS:

                    extracted_text = extracted_text[
                        :MAX_TEXT_CHARS
                    ]

                    st.warning(
                        "PDF is long. Only the first "
                        "30,000 characters will be used."
                    )

                prompt = build_prompt(
                    extracted_text,
                    grade,
                    subject,
                    chapter,
                    question_types,
                    difficulty,
                    int(question_count),
                    extra_instructions
                )

                with st.spinner(
                    "Gemini is generating questions..."
                ):

                    raw_questions = generate_questions(
                        api_key.strip(),
                        prompt
                    )

                questions = [
                    normalise_question(q, i)
                    for i, q in enumerate(
                        raw_questions[:int(question_count)],
                        start=1
                    )
                ]

                if not questions:

                    st.error(
                        "No questions generated. Try again."
                    )

                else:

                    st.session_state[
                        "examgen_questions"
                    ] = questions

                    st.session_state[
                        "examgen_details"
                    ] = {
                        "grade": grade,
                        "subject": subject,
                        "chapter": chapter,
                        "difficulty": difficulty,
                        "filename": uploaded_pdf.name,
                        "page_count": page_count
                    }

                    st.success(
                        f"Generated {len(questions)} questions!"
                    )

        except Exception as exc:

            st.error(
                f"Generation failed: {exc}"
            )

            st.caption(
                "Check your API key, internet connection "
                "and Gemini API access."
            )

            # DISPLAY GENERATED QUESTIONS

if "examgen_questions" in st.session_state:

    questions = st.session_state[
        "examgen_questions"
    ]

    details = st.session_state[
        "examgen_details"
    ]

    st.markdown("---")

    st.markdown(
        '<div class="section-title">Your practice paper</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        f'<div class="section-sub">'
        f'{html.escape(details["grade"])} · '
        f'{html.escape(details["subject"])} · '
        f'{html.escape(details["filename"])}'
        f'</div>',
        unsafe_allow_html=True
    )

    r1, r2, r3 = st.columns(3)

    with r1:

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Questions generated
                </div>
                <div class="metric-value">
                    {len(questions)}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with r2:

        types_count = len(
            set(q["type"] for q in questions)
        )

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Formats included
                </div>
                <div class="metric-value">
                    {types_count}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with r3:

        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">
                    Source pages
                </div>
                <div class="metric-value">
                    {details["page_count"]}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )


    reveal_answers = st.toggle(
        "Show answer key and explanations",
        value=False
    )


        # INTERACTIVE QUIZ

    for index, q in enumerate(questions, start=1):

        st.markdown(f"### Question {index}")

        st.write(q["question"])

        if q["passage"]:
            st.info("Case passage: " + q["passage"])

        if q["assertion"]:
            st.write("**Assertion:** " + q["assertion"])

        if q["reason"]:
            st.write("**Reason:** " + q["reason"])

        option_map = {}

        for option in q["options"]:
            if isinstance(option, dict):
                label = str(option.get("label", "")).strip().upper()
                option_text = str(option.get("text", ""))
                option_map[label] = option_text

        if not option_map:
            st.warning("No answer options available.")
            continue

        selected = st.radio(
            "Choose your answer:",
            options=list(option_map.keys()),
            format_func=lambda label, choices=option_map:
                f"{label}. {choices[label]}",
            index=None,
            key=f"quiz_answer_{index}_{q['question'][:30]}"
        )

        if selected is not None:

            correct = q["correct_answer"].strip().upper()

            if selected == correct:

                st.success("🎉 Correct answer! Well done!")

            else:

                st.error("❌ Incorrect answer!")

                st.info(
                    f"Correct answer: {correct}. "
                    f"{option_map.get(correct, '')}"
                )

            st.markdown("**Explanation:**")
            st.write(q["explanation"])

        st.divider()


    # DOWNLOAD QUESTION PAPER

    export_text = export_as_text(
        questions,
        details
    )

    dcol1, dcol2 = st.columns(2)

    with dcol1:

        st.download_button(
            "⬇ Download question paper + answer key",
            data=export_text,
            file_name="ExamGenAI_Practice_Paper.txt",
            mime="text/plain",
            use_container_width=True
        )


    with dcol2:

        if st.button(
            "✧ Clear generated paper",
            use_container_width=True
        ):

            st.session_state.pop(
                "examgen_questions",
                None
            )

            st.session_state.pop(
                "examgen_details",
                None
            )

            st.rerun()


    st.warning(
        "AI-generated questions and answers can contain "
        "mistakes. Review them against your textbook."
    )


# FOOTER

st.markdown(
    """
    <div class="footer-note">
        ExamGen AI · NCERT / CBSE Practice · Powered by Gemini
    </div>
    """,
    unsafe_allow_html=True
)
