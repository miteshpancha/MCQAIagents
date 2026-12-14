import os
from typing import List, Optional

from agents.question_agent import run_question_agent, call_gemini_json
from agents.grader_agent import run_grader_agent
from agents.analyst_agent import run_analyst_agent

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_ROOT = os.path.join(BASE_DIR, "pdfs")


def list_options(subpath: str = "") -> List[str]:
    target = os.path.join(PDF_ROOT, subpath) if subpath else PDF_ROOT
    if not os.path.exists(target):
        return []
    return [
        entry.replace(".pdf", "").replace("class_", "").replace("_", " ").title()
        for entry in sorted(os.listdir(target))
        if not entry.startswith(".")
    ]


def get_pdf_path(c: str, s: str, ch: str) -> Optional[str]:
    path = os.path.join(
        PDF_ROOT,
        f"class_{c.lower().replace('class', '').strip()}",
        s.lower().strip().replace(" ", "_"),
        f"{ch.lower().strip().replace(' ', '_')}.pdf",
    )
    return path if os.path.exists(path) else None


def generate_gk_question(topic: str, asked_questions: list) -> dict:
    """Generates a General Knowledge MCQ with retry and normalized JSON."""
    prompt = f"""
    You are the General Knowledge Question Generator Agent for 'Knowledge Hunt'.
    Goal: Create 1 accurate, interesting General Knowledge MCQ on the topic: '{topic}'.
    Constraint: Do NOT repeat any of these previously asked questions: {asked_questions}
    Mix between 'Single Choice' and 'Multiple Choice (Select all that apply)'.

    Return ONLY a single JSON object (not a list) with these exact keys:
    {{
        "question": "Question text here",
        "type": "Single Choice" or "Multiple Choice (Select all that apply)",
        "options": {{
            "A": "Option A",
            "B": "Option B",
            "C": "Option C",
            "D": "Option D"
        }},
        "correct_answers": ["A"],
        "topic": "{topic}",
        "explanation": "Clear, educational explanation"
    }}
    """
    return call_gemini_json(prompt)


def build_ui_question(num: int, limit: Optional[int], q: dict) -> dict:
    q_type = q.get("type", "Single Choice")
    is_multi = "multiple" in q_type.lower() or len(q.get("correct_answers", [])) > 1
    return {
        "number": num,
        "total": limit,
        "type": "Multiple Choice (Select all that apply)" if is_multi else "Single Choice",
        "is_multi": is_multi,
        "question": q["question"],
        "options": q["options"],
        "topic": q.get("topic", ""),
    }


def format_q(num: int, q: dict) -> str:
    opts = "\n".join([f"*{k})* {v}" for k, v in q["options"].items()])
    return (
        f"*Q{num} ({q['type']})*\n{q['question']}\n\n{opts}\n\n"
        f"_(Reply with option letter(s) like A or A, C — or type *Exit* to see your Self-Analysis)_"
    )


def run_mcq_orchestrator(session: dict, msg: str) -> tuple[str, dict]:
    """Sub-Orchestrator managing the MCQ & Self-Analysis lifecycle."""
    mcq = session.get("mcq_data")
    session["ui_question"] = None

    if not mcq or msg == "START_MCQ":
        classes = list_options()
        class_hint = f" (Available: {', '.join(classes)})" if classes else ""
        session["mcq_data"] = {
            "step": "ASK_MODE",
            "mode": None,
            "class": None,
            "subject": None,
            "chapter": None,
            "limit": None,
            "current_q": None,
            "asked_questions": [],
            "score": {"total": 0, "correct": 0},
            "history": [],
        }
        return (
            f"🧠 *Knowledge Hunt — MCQ & Self-Analysis*\n\n"
            f"Choose your practice mode:\n"
            f"• Type *GK* for General Knowledge Quiz\n"
            f"• Or enter your *Class*{class_hint} for Textbook PDF Quiz\n\n"
            f"_(Reply *Menu* anytime to go back)_"
        ), session

    step = mcq["step"]

    if step == "ASK_MODE":
        if msg.lower() in ["gk", "general knowledge"]:
            mcq["mode"] = "GK"
            mcq["class"] = "GK"
            mcq["subject"] = "General Knowledge"
            mcq["step"] = "ASK_GK_TOPIC"
            return (
                "🌍 *General Knowledge Mode Selected!*\n"
                "Which GK topic would you like to practice? "
                "(e.g., *India History*, *Science & Tech*, *Current Affairs*, *Sports*, or *Mixed*):"
            ), session
        else:
            c_clean = msg.lower().replace("class", "").strip()
            subjects = list_options(f"class_{c_clean}")
            if not subjects:
                return (
                    f"❌ Class '{msg}' not found. Type *GK* or choose from: {', '.join(list_options())}",
                    session,
                )
            mcq["mode"] = "PDF"
            mcq["class"] = c_clean
            mcq["step"] = "ASK_SUBJECT"
            return f"Class {c_clean} selected. Which *Subject*?\nAvailable: {', '.join(subjects)}", session

    elif step == "ASK_GK_TOPIC":
        mcq["chapter"] = msg.strip().title()
        mcq["step"] = "ASK_COUNT"
        return (
            "How many questions do you want to practice?\n"
            "Enter a *number* (e.g., 5) or type *Unlimited*:",
            session,
        )

    elif step == "ASK_SUBJECT":
        s_clean = msg.lower().strip().replace(" ", "_")
        chapters = list_options(os.path.join(f"class_{mcq['class']}", s_clean))
        if not chapters:
            avail_subjects = ", ".join(list_options(f"class_{mcq['class']}"))
            return f"❌ Subject '{msg}' not found. Available: {avail_subjects}", session
        mcq["subject"] = msg.strip().title()
        mcq["step"] = "ASK_CHAPTER"
        return f"Which *Chapter* from {mcq['subject']}?\nAvailable: {', '.join(chapters)}", session

    elif step == "ASK_CHAPTER":
        if not get_pdf_path(mcq["class"], mcq["subject"], msg):
            s_clean = mcq["subject"].lower().strip().replace(" ", "_")
            avail = list_options(os.path.join(f"class_{mcq['class']}", s_clean))
            return f"❌ Chapter '{msg}' not found. Available: {avail}", session
        mcq["chapter"] = msg.strip().title()
        mcq["step"] = "ASK_COUNT"
        return (
            "How many questions do you want to practice?\n"
            "Enter a *number* (e.g., 5) or type *Unlimited*:",
            session,
        )

    elif step == "ASK_COUNT":
        if msg.lower() == "unlimited":
            mcq["limit"] = None
        elif msg.isdigit() and int(msg) > 0:
            mcq["limit"] = int(msg)
        else:
            return "Please enter a valid number (like 5) or type *Unlimited*.", session

        if mcq["mode"] == "GK":
            q_data = generate_gk_question(mcq["chapter"], mcq["asked_questions"])
        else:
            pdf_path = get_pdf_path(mcq["class"], mcq["subject"], mcq["chapter"])
            q_data = run_question_agent(pdf_path, mcq["asked_questions"])

        mcq["step"] = "QUIZ_ACTIVE"
        mcq["current_q"] = q_data
        mcq["asked_questions"].append(q_data["question"])
        session["ui_question"] = build_ui_question(1, mcq["limit"], q_data)
        return format_q(1, q_data), session

    elif step == "QUIZ_ACTIVE":
        if msg.lower() == "exit":
            total = mcq["score"]["total"]
            session["active_agent"] = None
            session["mcq_data"] = None
            session["ui_question"] = None
            if total == 0:
                return "Quiz exited.\n\n_(Reply *Menu* to see all Knowledge Hunt options)_", session
            report = run_analyst_agent(mcq)
            return (
                f"🛑 *Quiz Ended — Self-Analysis Report*\n\n{report}\n\n"
                f"_(Reply *Menu* to return to the Main Menu)_",
                session,
            )

        grade = run_grader_agent(msg, mcq["current_q"])
        if not grade.get("valid", True):
            asked_num = mcq["score"]["total"] + 1
            session["ui_question"] = build_ui_question(asked_num, mcq["limit"], mcq["current_q"])
            return grade["feedback"], session

        mcq["score"]["total"] += 1
        if grade["is_correct"]:
            mcq["score"]["correct"] += 1

        mcq["history"].append(
            {
                "topic": grade["topic"],
                "result": "Correct" if grade["is_correct"] else "Wrong",
            }
        )

        if mcq["limit"] and mcq["score"]["total"] >= mcq["limit"]:
            report = run_analyst_agent(mcq)
            session["active_agent"] = None
            session["mcq_data"] = None
            session["ui_question"] = None
            return (
                f"{grade['feedback']}\n\n---\n"
                f"🎉 *Practice Complete — Self-Analysis Report*\n\n{report}\n\n"
                f"_(Reply *Menu* to return to the Main Menu)_",
                session,
            )

        next_num = mcq["score"]["total"] + 1
        if mcq["mode"] == "GK":
            next_q = generate_gk_question(mcq["chapter"], mcq["asked_questions"])
        else:
            pdf_path = get_pdf_path(mcq["class"], mcq["subject"], mcq["chapter"])
            next_q = run_question_agent(pdf_path, mcq["asked_questions"])

        mcq["current_q"] = next_q
        mcq["asked_questions"].append(next_q["question"])
        session["ui_question"] = build_ui_question(next_num, mcq["limit"], next_q)
        return f"{grade['feedback']}\n\n---\n{format_q(next_num, next_q)}", session

    return "Reply *Menu* to return.", session
