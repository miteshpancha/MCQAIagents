def run_grader_agent(user_input: str, current_q: dict) -> dict:
    """Reflex Agent: Evaluates user input against rules and returns instant feedback."""
    cleaned = [c.strip().upper() for c in user_input.replace(",", " ").split() if c.strip()]
    if len(cleaned) == 1 and len(cleaned[0]) > 1:
        cleaned = list(cleaned[0])

    user_ans = sorted(list(set(cleaned)))
    correct_ans = sorted([c.upper() for c in current_q["correct_answers"]])
    is_correct = (user_ans == correct_ans)

    if is_correct:
        feedback = f"✅ *Correct!*\n💡 {current_q['explanation']}"
    else:
        feedback = (
            f"❌ *Incorrect.*\n"
            f"✔ *Correct Answer:* {', '.join(correct_ans)}\n"
            f"💡 {current_q['explanation']}"
        )

    return {
        "is_correct": is_correct,
        "feedback": feedback,
        "topic": current_q["topic"]
    }
