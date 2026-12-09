
from modules.export_manager import (
    generate_pdf,
    generate_mcq_csv,
    generate_short_answers_txt
)
from modules.study_materials import generate_study_pack
from modules.quiz import display_quiz
import streamlit as st
from modules.pdf_extractor import extract_pdf_text

# Page configuration
st.set_page_config(
    page_title="AI Study Guide Generator",
    page_icon="📚",
    layout="wide"
)

# Application title
st.title("📚 AI Study Guide Generator")

st.write(
    "Upload your lecture PDF or paste your syllabus "
    "to generate a complete AI-powered study guide."
)

st.divider()

# Input section
st.header("1. Provide Your Study Material")

input_method = st.radio(
    "Choose your input method:",
    ["Upload PDF", "Paste Syllabus"],
    horizontal=True
)

extracted_text = None

if input_method == "Upload PDF":

    uploaded_file = st.file_uploader(
        "Upload your lecture PDF (maximum 15 pages)",
        type=["pdf"]
    )

    if uploaded_file is not None:

        if st.button("Extract PDF Text"):

            with st.spinner("Extracting PDF text..."):

                extracted_text, error = extract_pdf_text(
                    uploaded_file.getvalue()
                )

                if error:
                    st.error(error)

                else:
                    st.session_state["extracted_text"] = extracted_text
                    st.success("PDF text extracted successfully!")

        if st.session_state.get("extracted_text"):
            extracted_text = st.session_state["extracted_text"]

            st.info("PDF content extracted successfully.")

            with st.expander("View Extracted PDF Text"):
                st.text_area(
                    "Extracted Content",
                    value=extracted_text,
                    height=300
                )

else:

    syllabus_text = st.text_area(
        "Paste your syllabus or lecture content here:",
        height=200,
        placeholder="Enter your study material..."
    )

    if syllabus_text.strip():
        extracted_text = syllabus_text

st.divider()

# Difficulty selection
st.header("2. Select Difficulty Level")

difficulty = st.selectbox(
    "Choose your learning level:",
    ["Beginner", "Intermediate", "Advanced"]
)

st.divider()

# Generate button

# Generate button
st.header("3. Generate Your Study Guide")

if st.button("✨ Generate Study Guide", width="stretch"):

    if not extracted_text:
        st.warning("Please upload a PDF or paste syllabus content first.")

    else:
        with st.spinner("Generating your complete study pack..."):

            study_pack, error, provider = generate_study_pack(
                extracted_text,
                difficulty
            )

        if error:
            st.error(error)

        else:
            st.session_state["study_pack"] = study_pack
            st.session_state["quiz_submitted"] = False

            # Clear previous quiz answers
            for key in list(st.session_state.keys()):
                if key.startswith("quiz_answer_"):
                    del st.session_state[key]

            st.success(f"Study pack generated successfully using {provider}!")


if "study_pack" in st.session_state:

    study_pack = st.session_state["study_pack"]

    st.divider()
    st.header("📘 Your Complete Study Pack")

    # 1. Summary Notes
    st.subheader("1. Summary Notes")
    for item in study_pack["summary"]:
        st.write(f"• {item}")

    # 2. Interactive MCQ Quiz
    st.subheader("2. Interactive MCQ Quiz")
    display_quiz(study_pack["mcqs"])

    # 3. Short-Answer Questions
    st.subheader("3. Short-Answer Questions")
    for index, item in enumerate(study_pack["short_questions"], 1):
        st.write(f"**Q{index}. {item['question']}**")
        st.write(f"**Answer:** {item['answer']}")

    # 4. Key Terms Glossary
    st.subheader("4. Key Terms Glossary")
    for item in study_pack["glossary"]:
        st.write(f"**{item['term']}**: {item['definition']}")

    # 5. Suggested Study Order
    st.subheader("5. Suggested Study Order")
    for index, item in enumerate(study_pack["study_order"], 1):
        st.write(f"{index}. {item}")

    # 6. Download Study Materials
    st.divider()
    st.header("6. Download Your Study Materials")

    pdf_file = generate_pdf(study_pack)
    csv_file = generate_mcq_csv(study_pack)
    txt_file = generate_short_answers_txt(study_pack)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.download_button(
            label="Download Study Guide (PDF)",
            data=pdf_file,
            file_name="edugenius_study_guide.pdf",
            mime="application/pdf"
        )

    with col2:
        st.download_button(
            label="Download MCQs (CSV)",
            data=csv_file,
            file_name="edugenius_mcqs.csv",
            mime="text/csv"
        )

    with col3:
        st.download_button(
            label="Download Short Answers (TXT)",
            data=txt_file,
            file_name="edugenius_short_answers.txt",
            mime="text/plain"
        )

# Footer
st.divider()
st.caption("AI Study Guide Generator | Gemini, Groq, and Mistral fallback")
