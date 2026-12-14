def run_grader_agent(user_input: str, current_q: dict) -> dict:
    """Reflex Agent: Validates option letters and evaluates the student's answer."""
    valid_options = set(k.upper() for k in current_q.get("options", {}).keys()) or {"A", "B", "C", "D"}

    cleaned = [c.strip().upper() for c in user_input.replace(",", " ").split() if c.strip()]
    if len(cleaned) == 1 and len(cleaned[0]) > 1 and all(ch in valid_options for ch in cleaned[0]):
        cleaned = list(cleaned[0])

    user_ans = sorted(set(cleaned))
    if not user_ans or not all(c in valid_options for c in user_ans):
        allowed = ", ".join(sorted(valid_options))
        return {
            "valid": False,
            "is_correct": False,
            "feedback": f"⚠️ Please reply using only option letter(s) ({allowed}), or type *Exit*.",
            "topic": current_q.get("topic", "General")
        }

    raw_correct = (
        current_q.get("correct_answers")
        or current_q.get("correct_answer")
        or current_q.get("answer")
        or []
    )
    if isinstance(raw_correct, str):
        raw_correct = [c.strip() for c in raw_correct.replace(",", " ").split() if c.strip()]

    correct_ans = sorted(set(str(c).strip().upper() for c in raw_correct))
    is_correct = (user_ans == correct_ans)
    explanation = current_q.get("explanation", "Review this concept in the chapter summary.")

    if is_correct:
        feedback = f"✅ *Correct!*\n💡 {explanation}"
    else:
        feedback = (
            f"❌ *Incorrect.*\n"
            f"✔ *Correct Answer:* {', '.join(correct_ans)}\n"
            f"💡 {explanation}"
        )

    return {
        "valid": True,
        "is_correct": is_correct,
        "feedback": feedback,
        "topic": current_q.get("topic", "General")
    }
