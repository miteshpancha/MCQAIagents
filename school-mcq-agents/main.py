import os
import json
from typing import Dict, Any, Optional, List
from fastapi import FastAPI, Form
from fastapi.responses import Response
from pydantic import BaseModel

from agents.question_agent import run_question_agent
from agents.grader_agent import run_grader_agent
from agents.analyst_agent import run_analyst_agent
from fastapi.responses import Response, HTMLResponse


# Upstash Redis for Vercel persistence (falls back to RAM locally)
try:
    from upstash_redis import Redis
    REDIS_AVAILABLE = bool(os.environ.get("UPSTASH_REDIS_REST_URL") and os.environ.get("UPSTASH_REDIS_REST_TOKEN"))
    redis = Redis.from_env() if REDIS_AVAILABLE else None
except Exception:
    REDIS_AVAILABLE = False
    redis = None

app = FastAPI(title="Multi-Agent School MCQ Bot")
LOCAL_SESSIONS: Dict[str, Dict[str, Any]] = {}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PDF_ROOT = os.path.join(BASE_DIR, "pdfs")


class UserMessage(BaseModel):
    user_id: str
    message: str


def get_session(uid: str) -> Optional[Dict[str, Any]]:
    if REDIS_AVAILABLE and redis:
        data = redis.get(f"mas_mcq:{uid}")
        return json.loads(data) if data else None
    return LOCAL_SESSIONS.get(uid)


def save_session(uid: str, data: Dict[str, Any]):
    if REDIS_AVAILABLE and redis:
        redis.set(f"mas_mcq:{uid}", json.dumps(data), ex=7200)
    else:
        LOCAL_SESSIONS[uid] = data


def delete_session(uid: str):
    if REDIS_AVAILABLE and redis:
        redis.delete(f"mas_mcq:{uid}")
    else:
        LOCAL_SESSIONS.pop(uid, None)


def list_options(subpath: str = "") -> List[str]:
    target = os.path.join(PDF_ROOT, subpath) if subpath else PDF_ROOT
    if not os.path.exists(target):
        return []
    return [
        entry.replace(".pdf", "").replace("class_", "").replace("_", " ").title()
        for entry in sorted(os.listdir(target)) if not entry.startswith(".")
    ]


def get_pdf_path(c: str, s: str, ch: str) -> Optional[str]:
    path = os.path.join(
        PDF_ROOT,
        f"class_{c.lower().replace('class', '').strip()}",
        s.lower().strip().replace(" ", "_"),
        f"{ch.lower().strip().replace(' ', '_')}.pdf"
    )
    return path if os.path.exists(path) else None


def format_q(num: int, q: dict) -> str:
    opts = "\n".join([f"*{k})* {v}" for k, v in q["options"].items()])
    return f"*Q{num} ({q['type']})*\n{q['question']}\n\n{opts}\n\n_(Reply with option letter(s) like A or A, C — or type Exit)_"


@app.get("/", response_class=HTMLResponse)
def chat_ui():
    html_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h3>index.html not found</h3>"
    
@app.get("/status")
def status():
    return {
        "system": "Multi-Agent MCQ Bot (4 Agents Active)",
        "redis_connected": REDIS_AVAILABLE,
        "available_classes": list_options()
    }


@app.post("/chat")
def orchestrator_agent(payload: UserMessage):
    """Agent 1: Hierarchical Orchestrator managing state and sub-agents."""
    uid = payload.user_id
    msg = payload.message.strip()
    session = get_session(uid)

    if not session or msg.lower() in ["start", "hi", "hello", "restart"]:
        classes = list_options()
        new_session = {
            "state": "ASK_CLASS",
            "class": None, "subject": None, "chapter": None,
            "limit": None, "current_q": None,
            "asked_questions": [],
            "score": {"total": 0, "correct": 0},
            "history": []
        }
        save_session(uid, new_session)
        return {"reply": f"Welcome to School MCQ Practice Bot! 📚\nWhich *Class* are you in? (Available: {', '.join(classes)})"}

    state = session["state"]

    if state == "ASK_CLASS":
        c_clean = msg.lower().replace("class", "").strip()
        subjects = list_options(f"class_{c_clean}")
        if not subjects:
            return {"reply": f"❌ Class '{msg}' not found. Available: {', '.join(list_options())}"}
        session["class"] = c_clean
        session["state"] = "ASK_SUBJECT"
        save_session(uid, session)
        return {"reply": f"Class {c_clean} selected. Which *Subject*?\nAvailable: {', '.join(subjects)}"}

    elif state == "ASK_SUBJECT":
        s_clean = msg.lower().strip().replace(" ", "_")
        chapters = list_options(os.path.join(f"class_{session['class']}", s_clean))
        if not chapters:
            return {"reply": f"❌ Subject '{msg}' not found. Available: {', '.join(list_options(f'class_{session['class']}'))}"}
        session["subject"] = msg.strip()
        session["state"] = "ASK_CHAPTER"
        save_session(uid, session)
        return {"reply": f"Which *Chapter* from {msg.title()}?\nAvailable: {', '.join(chapters)}"}

    elif state == "ASK_CHAPTER":
        if not get_pdf_path(session["class"], session["subject"], msg):
            s_clean = session["subject"].lower().strip().replace(" ", "_")
            avail = list_options(os.path.join(f"class_{session['class']}", s_clean))
            return {"reply": f"❌ Chapter '{msg}' not found. Available: {', '.join(avail)}"}
        session["chapter"] = msg.strip().title()
        session["state"] = "ASK_COUNT"
        save_session(uid, session)
        return {"reply": "How many questions do you want to practice?\nEnter a *number* (e.g., 5) or type *Unlimited* (type *Exit* anytime to stop)."}

    elif state == "ASK_COUNT":
        if msg.lower() == "unlimited":
            session["limit"] = None
        elif msg.isdigit() and int(msg) > 0:
            session["limit"] = int(msg)
        else:
            return {"reply": "Please enter a valid number (like 5) or type *Unlimited*."}

        pdf_path = get_pdf_path(session["class"], session["subject"], session["chapter"])
        q_data = run_question_agent(pdf_path, session["asked_questions"])

        session["state"] = "QUIZ_ACTIVE"
        session["current_q"] = q_data
        session["asked_questions"].append(q_data["question"])
        save_session(uid, session)
        return {"reply": format_q(1, q_data)}

    elif state == "QUIZ_ACTIVE":
        if msg.lower() == "exit":
            if session["score"]["total"] == 0:
                delete_session(uid)
                return {"reply": "Quiz exited. Type *Hi* whenever you want to start again!"}
            report = run_analyst_agent(session)
            delete_session(uid)
            return {"reply": f"🛑 *Quiz Ended!*\n\n{report}"}

        grade = run_grader_agent(msg, session["current_q"])
        session["score"]["total"] += 1
        if grade["is_correct"]:
            session["score"]["correct"] += 1

        session["history"].append({
            "topic": grade["topic"],
            "result": "Correct" if grade["is_correct"] else "Wrong"
        })

        if session["limit"] and session["score"]["total"] >= session["limit"]:
            report = run_analyst_agent(session)
            delete_session(uid)
            return {"reply": f"{grade['feedback']}\n\n---\n🎉 *Practice Complete!*\n\n{report}"}

        next_num = session["score"]["total"] + 1
        pdf_path = get_pdf_path(session["class"], session["subject"], session["chapter"])
        next_q = run_question_agent(pdf_path, session["asked_questions"])

        session["current_q"] = next_q
        session["asked_questions"].append(next_q["question"])
        save_session(uid, session)
        return {"reply": f"{grade['feedback']}\n\n---\n{format_q(next_num, next_q)}"}


@app.post("/whatsapp")
def whatsapp_webhook(From: str = Form(...), Body: str = Form(...)):
    reply_text = orchestrator_agent(UserMessage(user_id=From, message=Body))["reply"]
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response><Message>{reply_text}</Message></Response>"""
    return Response(content=twiml, media_type="application/xml")
