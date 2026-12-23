from agent import find_course_catalogs
from ddgs.exceptions import DDGSException


def validate_inputs(school_name, subject):
    if not school_name or not school_name.strip():
        return "School name is required."
    if not subject or not subject.strip():
        return "Course subject or prefix is required."
    return None


def display_results(st, result):
    if result["cached"]:
        st.caption("Loaded from the local cache.")

    if not result["sources"]:
        st.info(
            "No matching catalog pages were found. Check the school name or try a "
            "different subject prefix."
        )
        return

    st.success(f"Found {len(result['sources'])} likely catalog page(s).")
    for source in result["sources"]:
        st.markdown(f"**{source['title']}**")
        st.caption(source["domain"])
        if source["snippet"]:
            st.write(source["snippet"])
        st.link_button("Open catalog page", source["url"])

    st.caption(
        "Catalog links are selected from web search results. Confirm the school and "
        "catalog year after opening a page."
    )


def render_ui():
    import streamlit as st

    st.title("Course Catalog Finder")
    st.write(
        "Enter a school and course subject prefix to find its catalog pages."
    )

    school_name = st.text_input(
        "School or university name:",
        key="school_name",
        placeholder="Arizona State University",
    )
    subject = st.text_input(
        "Course subject or prefix:",
        key="subject",
        placeholder="ENG, HON, MAT",
    )

    if st.button("Find catalog"):
        error_message = validate_inputs(school_name, subject)
        if error_message:
            st.error(error_message)
        else:
            try:
                with st.spinner("Finding school catalog pages..."):
                    result = find_course_catalogs(school_name, subject)
                st.subheader("Catalog pages")
                display_results(st, result)
            except DDGSException as error:
                st.error(f"Web search failed: {error}")


if __name__ == "__main__":
    render_ui()
