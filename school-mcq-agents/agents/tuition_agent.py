def run_tuition_agent(user_profile: dict, session: dict, message: str) -> tuple[str, dict, dict]:
    """Goal-Based Agent: Captures student class and subject requirements for tuition."""
    step = session.get("tuition_step", "START")

    if step == "START":
        session["tuition_step"] = "ASK_DETAILS"
        return (
            "🎓 *Knowledge Hunt — Tuition Enrollment*\n\n"
            "Please enter your *Class* and *Subjects* you need tuition for "
            "(e.g., _Class 10 - Maths & Science_):\n\n"
            "_(Or reply *Menu* to go back)_"
        ), session, user_profile

    elif step == "ASK_DETAILS":
        user_profile["tuition_interest"] = message.strip()
        session["active_agent"] = None
        session["tuition_step"] = None
        reply = (
            f"✅ *Tuition Registration Confirmed!*\n\n"
            f"• *Student:* {user_profile.get('name')}\n"
            f"• *Phone:* {user_profile.get('phone')}\n"
            f"• *Email:* {user_profile.get('email')}\n"
            f"• *Requirement:* {message.strip()}\n\n"
            f"Our team will reach out to you shortly.\n\n"
            f"_(Reply *Menu* to return to the Main Menu)_"
        )
        return reply, session, user_profile

    session["active_agent"] = None
    return "Reply *Menu* to see options.", session, user_profile
