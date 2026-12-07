import re

def run_onboarding_agent(session: dict, message: str, group_link: str) -> tuple[str, dict, dict | None]:
    """
    Model-Based Reflex Agent: Collects Name -> Phone -> Email,
    completes registration, and shares the WhatsApp Group link.
    Returns: (reply_text, updated_session, completed_user_profile_or_None)
    """
    step = session.get("onboard_step", "WELCOME")

    if step == "WELCOME" or message.lower() in ["hi", "hello", "start"]:
        session["onboard_step"] = "ASK_NAME"
        return (
            "Welcome to *Knowledge Hunt*! 🔍📚\n"
            "Join our learning community for daily news, GK tests, and tuition support.\n\n"
            "1️⃣ Please enter your *Full Name* to begin:"
        ), session, None

    elif step == "ASK_NAME":
        session["temp_name"] = message.strip().title()
        session["onboard_step"] = "ASK_PHONE"
        return (
            f"Nice to meet you, *{session['temp_name']}*! 👋\n\n"
            "2️⃣ Please enter your *WhatsApp Phone Number* (with country code, e.g., +919876543210):"
        ), session, None

    elif step == "ASK_PHONE":
        digits = re.sub(r"\D", "", message)
        if len(digits) < 10:
            return "❌ Please enter a valid 10-digit phone number (e.g., +919876543210):", session, None
        session["temp_phone"] = message.strip()
        session["onboard_step"] = "ASK_EMAIL"
        return "3️⃣ Lastly, please enter your *Email Address*:", session, None

    elif step == "ASK_EMAIL":
        if "@" not in message or "." not in message:
            return "❌ Please enter a valid email address (e.g., student@example.com):", session, None

        completed_profile = {
            "name": session.get("temp_name"),
            "phone": session.get("temp_phone"),
            "email": message.strip().lower(),
            "registered": True
        }
        session["onboard_step"] = None
        session["active_agent"] = None

        reply = (
            f"🎉 *Registration Complete!*\n\n"
            f"👉 *Click here to join the Knowledge Hunt WhatsApp Group:*\n{group_link}\n"
        )
        return reply, session, completed_profile

    return "Type *Hi* to start registration.", session, None
