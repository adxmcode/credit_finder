from agent import fetch_course_credits


#Strips accidental spaces and verifies that neither field is empty (None or ""), returning an error message if either is missing.
def validate_inputs(school_name, course_title, course_number):
    if not school_name or not school_name.strip():
        return "Error: School name is required."
    if not course_title or not course_title.strip():
        return "Error: Course title is required."
    if not course_number or not course_number.strip():
        return "Error: Course number is required."
    return None

#below is display.
#we are displaying the app title, two required text input boxes, search button and disclaimer (smaller font)
def render_ui():
    import streamlit as st

    st.title("Course Credit Finder")
    
    school_name = st.text_input("Enter School Name:", key="school_name")
    course_title = st.text_input("Enter Course Title:", key="course_title")
    course_number = st.text_input("Enter Course Number:", key="course_number")
    
    if st.button("Search"):
        error_message = validate_inputs(school_name, course_title, course_number)
        if error_message:
            st.error(error_message)
        else:
            with st.spinner("Searching with Gemini..."):
                result = fetch_course_credits(school_name, course_title, course_number)

            st.subheader("Search Results:")
            if result and result.strip():
                st.write(result)
            else:
                st.warning("Gemini returned an empty response. Please try again.")
    
    st.markdown("<small>Disclaimer: This tool is for informational purposes only. Always verify course information with the official school catalog.</small>", unsafe_allow_html=True)


def handle_search():
    import streamlit as st

    school_name = st.session_state.get("school_name", "")
    course_title = st.session_state.get("course_title", "")
    course_number = st.session_state.get("course_number", "")
    
    error_message = validate_inputs(school_name, course_title, course_number)
    if error_message:
        st.error(error_message)
    else:
        # Call the function to fetch course credits
        result = fetch_course_credits(school_name, course_title, course_number)
        st.subheader("Search Results:")
        st.write(result)


if __name__ == "__main__":
    render_ui()
    