
import streamlit as st


def display_quiz(mcqs):
    st.header("Practice MCQ Quiz")

    if not mcqs:
        st.warning("No MCQs available.")
        return

    if "quiz_submitted" not in st.session_state:
        st.session_state.quiz_submitted = False

    with st.form("mcq_quiz"):
        answers = {}

        for index, question in enumerate(mcqs):
            st.subheader(f"Question {index + 1}")
            st.write(question["question"])

            options = question["options"]

            selected = st.radio(
                "Choose your answer:",
                options=list(options.keys()),
                format_func=lambda key: f"{key}. {options[key]}",
                key=f"quiz_answer_{index}",
                index=None
            )

            answers[index] = selected

        submitted = st.form_submit_button("Submit Quiz")

    if submitted:
        st.session_state.quiz_submitted = True

        score = 0

        for index, question in enumerate(mcqs):
            selected = answers[index]

            if selected == question["answer"]:
                score += 1

        st.session_state.quiz_score = score
        st.session_state.quiz_answers = answers

    if st.session_state.quiz_submitted:
        score = st.session_state.quiz_score
        percentage = (score / len(mcqs)) * 100

        st.success(
            f"Your Score: {score}/{len(mcqs)} ({percentage:.1f}%)"
        )

        for index, question in enumerate(mcqs):
            selected = st.session_state.quiz_answers[index]
            correct = question["answer"]

            st.divider()
            st.write(f"**Question {index + 1}:** {question['question']}")

            if selected == correct:
                st.success("Correct answer!")
            else:
                st.error(f"Incorrect. Correct answer: {correct}")

            st.write(
                f"**Explanation:** {question['explanation']}"
            )

        if st.button("Try Again"):
            for key in list(st.session_state.keys()):
                if key.startswith("quiz_answer_"):
                    del st.session_state[key]

            st.session_state.quiz_submitted = False
            st.rerun()
