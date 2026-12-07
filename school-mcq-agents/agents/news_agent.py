import os
from datetime import date
from google import genai

def get_client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found in environment variables.")
    return genai.Client(api_key=api_key)

def run_news_agent() -> str:
    """Goal-Based Agent: Generates today's student-friendly GK & Current Affairs digest."""
    client = get_client()
    today = date.today().strftime("%B %d, %Y")

    prompt = f"""
    You are the Daily News Digest Agent for 'Knowledge Hunt'.
    Provide 5 short, important, student-friendly current affairs & general knowledge headlines for {today} (India & World).
    Keep each point to 1-2 crisp lines with bullet points. Format cleanly for WhatsApp.
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return (
        f"📰 *Knowledge Hunt — Daily News Digest ({today})*\n\n"
        f"{response.text}\n\n"
        f"_(Reply *Menu* anytime to return to the Main Menu)_"
    )
