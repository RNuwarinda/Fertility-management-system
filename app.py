"""Basic Streamlit interface for the fertility management system."""

import sqlite3

import streamlit as st

from models.woman import Woman
from services.database import DatabaseManager


st.set_page_config(
    page_title="Fertility Assessment and Investigation Management System",
    layout="wide",
)


@st.cache_resource
def initialize_database() -> DatabaseManager:
    """Create and initialize the shared database manager."""
    database_manager = DatabaseManager()
    database_manager.initialize_database()
    return database_manager


database_manager = initialize_database()

st.title("Fertility Assessment and Investigation Management System")
st.write(
    "Manage fictional patient profiles, assessment records, investigations, "
    "appointments and follow-ups."
)

section_descriptions = {
    "Dashboard": "A general overview of assessment and follow-up records will appear here.",
    "Woman Registration": "Register a fictional woman profile for demonstration purposes.",
    "Fertility Assessments": "This section will display fertility assessment records.",
    "Investigations": "This section will display investigation records and their recorded results.",
    "Appointments": "This section will display appointments and outstanding follow-ups.",
    "Reports": "This section will provide summaries of assessment and follow-up records.",
}

selected_section = st.sidebar.radio(
    "Navigation",
    options=list(section_descriptions),
)

st.header(selected_section)
st.write(section_descriptions[selected_section])

if selected_section == "Woman Registration":
    st.info("Use fictional demonstration data only. Do not enter real patient information.")

    with st.form("woman_registration_form"):
        woman_id = st.text_input("Woman ID")
        full_name = st.text_input("Full name")
        date_of_birth = st.date_input("Date of birth", value=None)
        contact_number = st.text_input("Contact number")
        submitted = st.form_submit_button("Register woman")

    if submitted:
        if date_of_birth is None:
            st.error("Please select a date of birth.")
        else:
            try:
                woman = Woman(
                    person_id=woman_id,
                    full_name=full_name,
                    date_of_birth=date_of_birth,
                    contact_number=contact_number,
                )
            except (TypeError, ValueError) as error:
                st.error(f"Please check the registration details: {error}")
            else:
                try:
                    with database_manager.connection() as connection:
                        connection.execute(
                            """
                            INSERT INTO women (
                                person_id,
                                full_name,
                                date_of_birth,
                                contact_number
                            )
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                woman.person_id,
                                woman.full_name,
                                woman.date_of_birth.isoformat(),
                                woman.contact_number,
                            ),
                        )
                except sqlite3.IntegrityError as error:
                    if "women.person_id" in str(error):
                        st.error(
                            f"Woman ID '{woman.person_id}' is already registered."
                        )
                    else:
                        st.error(
                            "The registration could not be saved because it "
                            "conflicts with a database rule."
                        )
                else:
                    st.success("Woman registered successfully.")
