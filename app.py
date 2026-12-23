from agent import fetch_course_credits, summarize_credit_values
from ddgs.exceptions import DDGSException


#Strips accidental spaces and verifies that neither field is empty (None or ""), returning an error message if either is missing.
def validate_inputs(school_name, course_title, course_number):
    if not school_name or not school_name.strip():
        return "Error: School name is required."
    if not course_title or not course_title.strip():
        return "Error: Course title is required."
    if not course_number or not course_number.strip():
        return "Error: Course number is required."
    return None


def display_results(st, result, course_title, course_number):
    if result["cached"]:
        st.caption("Loaded from the local cache.")

    if not result["sources"]:
        st.info("No catalog pages were found. Try a different course title or number.")
        return

    credit_support = summarize_credit_values(result["sources"])
    if len(credit_support) == 1:
        credit_value, source_count = next(iter(credit_support.items()))
        unit = "credit" if credit_value == "1" else "credits"
        st.metric(
            f"Credits for {course_title} {course_number}",
            f"{credit_value} {unit}",
        )
        st.caption(
            f"This value was found in {source_count} source(s). Verify the linked "
            "catalog and year before relying on it."
        )
    elif credit_support:
        conflicts = ", ".join(
            f"{value} {'credit' if value == '1' else 'credits'} "
            f"({count} source(s))"
            for value, count in sorted(credit_support.items())
        )
        st.warning(
            f"Sources disagree on the credit value: {conflicts}. Check the catalog "
            "year and course details in the linked sources."
        )
    else:
        st.info("No credit value could be extracted for this course.")

    for source in result["sources"]:
        st.markdown(f"**{source['title']}**")
        st.link_button("Open source", source["url"])

        if source["catalog_year"]:
            st.caption(f"Detected catalog year: {source['catalog_year']}")
        if result["requested_catalog_year"]:
            st.caption(
                f"Requested catalog year: {result['requested_catalog_year']}"
            )

        if source["fetch_error"]:
            st.caption(source["fetch_error"])
        elif source["credits"]:
            st.write(
                "Possible credit value(s) near the course code: "
                + ", ".join(source["credits"])
            )
            st.caption(f"Extracted from {source['credit_source']}.")
        else:
            st.write("No credit value was extracted near the course code.")

    st.caption(
        "Credit values are automatically extracted candidates. Verify them in the "
        "linked official catalog, especially when comparing catalog years or lab sections."
    )


#below is display.
#we are displaying the app title, two required text input boxes, search button and disclaimer (smaller font)
def render_ui():
    import streamlit as st

    st.title("Course Credit Finder")
    
    school_name = st.text_input("Enter School Name:", key="school_name")
    course_title = st.text_input(
        "Enter Course Title or Subject (for example, ENG):",
        key="course_title",
    )
    course_number = st.text_input("Enter Course Number:", key="course_number")
    catalog_year = st.text_input(
        "Catalog year (optional):",
        key="catalog_year",
        placeholder="For example, 2025-2026",
    )
    
    if st.button("Search"):
        error_message = validate_inputs(school_name, course_title, course_number)
        if error_message:
            st.error(error_message)
        else:
            try:
                with st.spinner("Searching school catalogs..."):
                    result = fetch_course_credits(
                        school_name, course_title, course_number, catalog_year
                    )

                st.subheader("Catalog search results:")
                display_results(st, result, course_title, course_number)
            except DDGSException as error:
                st.error(f"Web search failed: {error}")
    
    st.markdown(
        "<small>Results are parsed from search results and linked catalog pages. "
        "Always verify course information with the official school catalog.</small>",
        unsafe_allow_html=True,
    )


def handle_search():
    import streamlit as st

    school_name = st.session_state.get("school_name", "")
    course_title = st.session_state.get("course_title", "")
    course_number = st.session_state.get("course_number", "")
    catalog_year = st.session_state.get("catalog_year", "")
    
    error_message = validate_inputs(school_name, course_title, course_number)
    if error_message:
        st.error(error_message)
    else:
        result = fetch_course_credits(
            school_name, course_title, course_number, catalog_year
        )
        st.subheader("Catalog search results:")
        display_results(st, result, course_title, course_number)


if __name__ == "__main__":
    render_ui()