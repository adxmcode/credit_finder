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
    You are an AI agent tasked with searching official .edu catalogs for course information.
    Please find course "{course_number}: {course_title}" at the school named "{school_name}".
    Provide the following details if available:
    - Course Description
    - Prerequisites
    - Credits
    - Instructor Name
    - Schedule (Days and Times)
    
    If the course is not found, please indicate that as well.
    """
    return prompt.strip()

def fetch_course_credits(school_name, course_title, course_number):
    client = initialize_client()
    prompt = build_search_prompt(school_name, course_title, course_number)

    response = client.interactions.create(
        model="gemini-helium",
        input=prompt,
    )

    return response.output_text