import os
from google import genai

def get_client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found in environment variables.")
    return genai.Client(api_key=api_key)

def run_analyst_agent(session: dict) -> str:
    """Analyst Agent: Evaluates topic mastery and builds personalized study advice."""
    client = get_client()
    total = session["score"]["total"]
    correct = session["score"]["correct"]
    wrong = total - correct
    accuracy = round((correct / total) * 100, 1) if total > 0 else 0

    prompt = f"""
    You are the Student Performance Analyst Agent.
    Analyze this completed quiz session and write a concise, encouraging report for WhatsApp:
    - Class: {session['class']} | Subject: {session['subject']} | Chapter: {session['chapter']}
    - Score: {correct}/{total} ({accuracy}% Accuracy) | Wrong: {wrong}
    - Question-by-Question History: {session['history']}

    Structure your response with:
    1. 📊 *Performance Summary* (Score & Accuracy)
    2. 🎯 *Topic Breakdown* (Highlight Strong topics vs. Weak topics)
    3. 💡 *Actionable Study Suggestions* (2-3 specific concepts/examples from the chapter to revise)
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return response.text
