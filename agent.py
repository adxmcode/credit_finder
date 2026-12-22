import os
from openai import OpenAI
from dotenv import load_dotenv
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

load_dotenv()

#read API key
#setup AI client connection
def initialize_client():
    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        try:
            api_key = st.secrets["OPENAI_API_KEY"]
        except (KeyError, StreamlitSecretNotFoundError):
            api_key = None

    if not api_key:
        raise ValueError(
            "API key not found. Set OPENAI_API_KEY in the environment or Streamlit secrets."
        )
    
    # Initialize the OpenAI client with the API key
    client = OpenAI(api_key=api_key)
    
    return client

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

#this is the result of the prompt from def build_search_prompt
def fetch_course_credits(school_name, course_title, course_number):
    client = initialize_client()
    prompt = build_search_prompt(school_name, course_title, course_number)
    
    # Send the prompt to the OpenAI API
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ]
    )
    
    # Extract the AI's response
    ai_response = response.choices[0].message.content
    
    return ai_response