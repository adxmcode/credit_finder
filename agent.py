import os

from dotenv import load_dotenv
from google import genai
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

load_dotenv()

def initialize_client():
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except (KeyError, StreamlitSecretNotFoundError):
        api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "API key not found. Set GEMINI_API_KEY in the environment or Streamlit secrets."
        )

    return genai.Client(api_key=api_key)

#format user input
#tell AI agent to search official .edu catalogs
#input: school name, course title, and course number
def build_search_prompt(school_name, course_title, course_number):
    prompt = f"""
    Find course information by searching the web, prioritizing the school's official
    website and course catalog.
    Please find course "{course_number}: {course_title}" at the school named "{school_name}".
    Provide the following details if available:
    - Course Description
    - Prerequisites
    - Credits
    - Instructor Name
    - Schedule (Days and Times)

    Do not guess or invent information. If a detail or course cannot be verified,
    say it was not found. Note when instructor or schedule information is term-specific.
    """
    return prompt.strip()

def fetch_course_credits(school_name, course_title, course_number):
    client = initialize_client()
    prompt = build_search_prompt(school_name, course_title, course_number)

    response = client.interactions.create(
        model="gemini-helium",
        input=prompt,
        tools=[{"type": "google_search"}],
    )

    answer = response.output_text or ""
    citations = []
    seen_urls = set()

    for step in response.steps or []:
        if step.type != "model_output":
            continue
        for content in step.content or []:
            if content.type != "text":
                continue
            for annotation in content.annotations or []:
                if annotation.type != "url_citation" or not annotation.url:
                    continue
                if annotation.url in seen_urls:
                    continue
                seen_urls.add(annotation.url)
                citations.append(
                    f"- [{annotation.title or annotation.url}]({annotation.url})"
                )

    if citations:
        answer += "\n\n**Sources**\n" + "\n".join(citations)

    return answer