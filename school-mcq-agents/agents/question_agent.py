import os
import json
from pypdf import PdfReader
from google import genai
from google.genai import types

def get_client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found in environment variables.")
    return genai.Client(api_key=api_key)

def load_chapter_text(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    return "\n".join([page.extract_text() or "" for page in reader.pages])

def run_question_agent(pdf_path: str, asked_questions: list) -> dict:
    """Goal-Based Agent: Generates 1 unique MCQ strictly from the textbook PDF."""
    pdf_text = load_chapter_text(pdf_path)
    client = get_client()

    prompt = f"""
    You are the Question Generator Agent for school students.
    Goal: Create 1 accurate MCQ strictly from the textbook content below.
    Constraint: Do NOT repeat any of these previously asked questions: {asked_questions}
    Mix between 'Single Choice' and 'Multiple Choice (Select all that apply)'.

    Return ONLY valid JSON:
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
        "topic": "Specific sub-topic from the chapter",
        "explanation": "Clear explanation based on the textbook"
    }}

    TEXTBOOK CONTENT:
    {pdf_text[:25000]}
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )
    return json.loads(response.text)
