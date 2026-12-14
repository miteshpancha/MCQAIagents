import os
import sys
import json
from typing import Dict, Any, Optional
from fastapi import FastAPI, Form
from fastapi.responses import Response, HTMLResponse
from pydantic import BaseModel
from agents.mcq_orchestrator_agent import run_mcq_orchestrator


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Import New Knowledge Hunt Agents
from agents.onboarding_agent import run_onboarding_agent
from agents.news_agent import run_news_agent
from agents.tuition_agent import run_tuition_agent

# Existing MCQ & Analyst Agents (Ready to plug into Menu Option 2 later)
from agents.question_agent import run_question_agent
from agents.grader_agent import run_grader_agent
from agents.analyst_agent import run_analyst_agent

# Upstash Redis Setup
REDIS_AVAILABLE = False
redis = None
try:
    from upstash_redis import Redis
    if os.environ.get("UPSTASH_REDIS_REST_URL") and os.environ.get("UPSTASH_REDIS_REST_TOKEN"):
        redis = Redis.from_env()
        REDIS_AVAILABLE = True
except Exception:
    REDIS_AVAILABLE = False

app = FastAPI(title="Knowledge Hunt Multi-Agent Bot")
WHATSAPP_GROUP_LINK = os.environ.get("WHATSAPP_GROUP_LINK", "https://whatsapp.com")

LOCAL_USERS: Dict[str, Dict[str, Any]] = {}
LOCAL_SESSIONS: Dict[str, Dict[str, Any]] = {}

class UserMessage(BaseModel):
    user_id: str
    message: str

# --- REDIS / MEMORY HELPERS ---
def get_user(uid: str) -> Optional[Dict[str, Any]]:
    if REDIS_AVAILABLE and redis:
        data = redis.get(f"kh_user:{uid}")
        return json.loads(data) if data else None
    return LOCAL_USERS.get(uid)

def save_user(uid: str, profile: Dict[str, Any]):
    if REDIS_AVAILABLE and redis:
        redis.set(f"kh_user:{uid}", json.dumps(profile))
    else:
        LOCAL_USERS[uid] = profile

def delete_user(uid: str):
    if REDIS_AVAILABLE and redis:
        redis.delete(f"kh_user:{uid}")
        redis.delete(f"kh_session:{uid}")
    else:
        LOCAL_USERS.pop(uid, None)
        LOCAL_SESSIONS.pop(uid, None)

def get_session(uid: str) -> Dict[str, Any]:
    if REDIS_AVAILABLE and redis:
        data = redis.get(f"kh_session:{uid}")
        return json.loads(data) if data else {}
    return LOCAL_SESSIONS.get(uid, {})

def save_session(uid: str, session: Dict[str, Any]):
    if REDIS_AVAILABLE and redis:
        redis.set(f"kh_session:{uid}", json.dumps(session), ex=7200)
    else:
        LOCAL_SESSIONS[uid] = session

# --- EXPANDABLE MENU REGISTRY (Add more menu options here anytime!) ---
MENU_ITEMS = {
    "1": "📰 Daily News Digest",
    "2": "🧠 General Knowledge MCQ & Self-Analysis",
    "3": "🎓 Tuition Enrollment",
    "4": "🚪 Unsubscribe / Leave Group"
}

def render_main_menu(name: str = "") -> str:
    greeting = f"Welcome back, *{name}*! 👋\n\n" if name else ""
    menu_lines = "\n".join([f"*{k})* {v}" for k, v in MENU_ITEMS.items()])
    return (
        f"{greeting}🔍 *KNOWLEDGE HUNT — MAIN MENU*\n"
        f"Reply with a number to select an option:\n\n"
        f"{menu_lines}"
    )

# --- WEB & API ROUTES ---
@app.get("/", response_class=HTMLResponse)
def chat_ui():
    html_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h3>Knowledge Hunt is Live!</h3>"

@app.get("/status")
def status():
    return {
        "system": "Knowledge Hunt Multi-Agent Orchestrator",
        "redis_connected": REDIS_AVAILABLE,
        "menu_options": MENU_ITEMS
    }

@app.post("/chat")
def master_orchestrator(payload: UserMessage):
    try:
        uid = payload.user_id
        msg = payload.message.strip()
        user = get_user(uid)
        session = get_session(uid)

        # 1. DELEGATE TO ONBOARDING AGENT (If user is not registered yet)
        if not user or not user.get("registered"):
            reply, updated_session, new_profile = run_onboarding_agent(session, msg, WHATSAPP_GROUP_LINK)
            save_session(uid, updated_session)
            if new_profile:
                new_profile["user_id"] = uid
                save_user(uid, new_profile)
                return {"reply": f"{reply}\n---\n{render_main_menu(new_profile['name'])}"}
            return {"reply": reply}

        # 2. GLOBAL RETURN TO MENU
        if msg.lower() in ["menu", "hi", "hello", "home"]:
            session["active_agent"] = None
            session["tuition_step"] = None
            session["confirm_exit"] = False
            save_session(uid, session)
            return {"reply": render_main_menu(user.get("name", ""))}

        # 3. HANDLE UNSUBSCRIBE / EXIT GROUP CONFIRMATION
        if session.get("confirm_exit"):
            if msg.lower() in ["yes", "confirm", "1"]:
                delete_user(uid)
                return {
                    "reply": (
                        "👋 You have been *unsubscribed* from Knowledge Hunt and your profile data has been deleted.\n\n"
                        "To leave the WhatsApp group on your phone, open the group → tap Group Name → *Exit Group*.\n"
                        "Type *Hi* anytime if you wish to rejoin!"
                    )
                }
            else:
                session["confirm_exit"] = False
                save_session(uid, session)
                return {"reply": f"Unsubscribe cancelled.\n\n{render_main_menu(user.get('name', ''))}"}

        # 4. ROUTE TO ACTIVE SUB-AGENT (If user is inside a multi-step flow)
        active_agent = session.get("active_agent")

        if active_agent == "TUITION_AGENT":
            reply, updated_session, updated_user = run_tuition_agent(user, session, msg)
            save_user(uid, updated_user)
            save_session(uid, updated_session)
            return {"reply": reply}
        elif active_agent == "MCQ_AGENT":
            reply, updated_session = run_mcq_orchestrator(session, msg)
            save_session(uid, updated_session)
            return {"reply": reply}


        # 5. MAIN MENU DISPATCHER
        if msg == "1":
            news_digest = run_news_agent()
            return {"reply": news_digest}

        elif msg == "2":
            session["active_agent"] = "MCQ_AGENT"
            reply, updated_session = run_mcq_orchestrator(session, "START_MCQ")
            save_session(uid, updated_session)
            return {"reply": reply}

        elif msg == "3":
            session["active_agent"] = "TUITION_AGENT"
            session["tuition_step"] = "START"
            reply, updated_session, updated_user = run_tuition_agent(user, session, "START")
            save_session(uid, updated_session)
            return {"reply": reply}

        elif msg == "4":
            session["confirm_exit"] = True
            save_session(uid, session)
            return {
                "reply": (
                    "⚠️ *Confirm Unsubscribe*\n\n"
                    "Are you sure you want to unsubscribe from *Knowledge Hunt* and remove your details?\n"
                    "Reply *YES* to confirm or *NO* to return to the menu."
                )
            }

        else:
            return {"reply": f"❌ Invalid option.\n\n{render_main_menu()}"}

    except Exception as e:
        return {"reply": f"⚠️ Error: {str(e)}"}

@app.post("/whatsapp")
def whatsapp_webhook(From: str = Form(...), Body: str = Form(...)):
    reply_text = master_orchestrator(UserMessage(user_id=From, message=Body))["reply"]
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response><Message>{reply_text}</Message></Response>"""
    return Response(content=twiml, media_type="application/xml")

