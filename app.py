"""Basic Streamlit interface for the fertility management system."""

import sqlite3
from datetime import date, datetime

import pandas as pd
import streamlit as st

from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.appointment import Appointment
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
    "Fertility Assessments": "Register an assessment for a woman already in the system.",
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

if selected_section == "Fertility Assessments":
    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id, full_name, date_of_birth, contact_number
                FROM women
                ORDER BY full_name
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load registered women: {error}")
    else:
        registered_women = {}
        for row in woman_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=date.fromisoformat(row["date_of_birth"]),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                st.error(
                    f"Could not load the saved woman with ID "
                    f"'{row['person_id']}': {error}"
                )
            else:
                registered_women[woman.person_id] = woman

        if not woman_rows:
            st.info("Register a woman before creating a fertility assessment.")
        elif not registered_women:
            st.warning(
                "No valid woman records are available for an assessment."
            )
        else:
            with st.form("fertility_assessment_form"):
                assessment_id = st.text_input("Assessment ID")
                selected_person_id = st.selectbox(
                    "Woman",
                    options=list(registered_women),
                    format_func=lambda person_id: (
                        f"{registered_women[person_id].full_name} "
                        f"(ID: {person_id})"
                    ),
                )
                assessment_date = st.date_input(
                    "Assessment date",
                    value=None,
                )
                status = st.selectbox(
                    "Status",
                    options=[
                        "open",
                        "in_progress",
                        "completed",
                        "follow_up_required",
                        "cancelled",
                    ],
                )
                notes = st.text_area("Notes (optional)")
                submitted = st.form_submit_button("Register assessment")

            if submitted:
                if assessment_date is None:
                    st.error("Please select an assessment date.")
                else:
                    try:
                        assessment = FertilityAssessment(
                            assessment_id=assessment_id,
                            woman=registered_women[selected_person_id],
                            assessment_date=assessment_date,
                            status=status,
                            notes=notes,
                        )
                    except (TypeError, ValueError) as error:
                        st.error(
                            f"Please check the assessment details: {error}"
                        )
                    else:
                        try:
                            with database_manager.connection() as connection:
                                connection.execute(
                                    """
                                    INSERT INTO assessments (
                                        assessment_id,
                                        person_id,
                                        assessment_date,
                                        status,
                                        notes
                                    )
                                    VALUES (?, ?, ?, ?, ?)
                                    """,
                                    (
                                        assessment.assessment_id,
                                        assessment.woman.person_id,
                                        assessment.assessment_date.isoformat(),
                                        assessment.status,
                                        assessment.notes,
                                    ),
                                )
                        except sqlite3.IntegrityError as error:
                            if "assessments.assessment_id" in str(error):
                                st.error(
                                    f"Assessment ID '{assessment.assessment_id}' "
                                    "is already registered."
                                )
                            else:
                                st.error(
                                    "The assessment could not be saved because "
                                    "it conflicts with a database rule."
                                )
                        except sqlite3.Error as error:
                            st.error(
                                f"Could not save the assessment: {error}"
                            )
                        else:
                            st.success("Fertility assessment registered successfully.")

if selected_section == "Investigations":
    try:
        with database_manager.connection() as connection:
            assessment_rows = connection.execute(
                """
                SELECT
                    a.assessment_id,
                    a.person_id,
                    a.assessment_date,
                    a.status,
                    a.notes,
                    w.full_name,
                    w.date_of_birth,
                    w.contact_number
                FROM assessments AS a
                JOIN women AS w ON w.person_id = a.person_id
                ORDER BY w.full_name, a.assessment_date
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load fertility assessments: {error}")
    else:
        registered_assessments = {}
        for row in assessment_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=date.fromisoformat(row["date_of_birth"]),
                    contact_number=row["contact_number"],
                )
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=date.fromisoformat(
                        row["assessment_date"]
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                st.error(
                    f"Could not load assessment '{row['assessment_id']}': "
                    f"{error}"
                )
            else:
                registered_assessments[assessment.assessment_id] = assessment

        if not assessment_rows:
            st.info(
                "Register a fertility assessment before adding an investigation."
            )
        elif not registered_assessments:
            st.warning(
                "No valid fertility assessments are available for an investigation."
            )
        else:
            st.info(
                "Use fictional demonstration data only. Do not enter real "
                "patient information."
            )

            with st.form("investigation_registration_form"):
                selected_assessment_id = st.selectbox(
                    "Fertility assessment",
                    options=list(registered_assessments),
                    format_func=lambda assessment_id: (
                        f"{registered_assessments[assessment_id].woman.full_name} "
                        f"(Assessment ID: {assessment_id})"
                    ),
                )
                st.caption(
                    "Add or remove rows in the table. All investigations will "
                    "be saved together for the selected assessment."
                )
                investigation_rows = st.data_editor(
                    pd.DataFrame(
                        [
                            {
                                "investigation_id": "",
                                "investigation_name": "",
                                "investigation_date": None,
                                "status": "requested",
                                "result": "",
                            },
                            {
                                "investigation_id": "",
                                "investigation_name": "",
                                "investigation_date": None,
                                "status": "requested",
                                "result": "",
                            },
                        ]
                    ),
                    num_rows="dynamic",
                    hide_index=True,
                    column_config={
                        "investigation_id": st.column_config.TextColumn(
                            "Investigation ID"
                        ),
                        "investigation_name": st.column_config.TextColumn(
                            "Investigation name"
                        ),
                        "investigation_date": st.column_config.DateColumn(
                            "Investigation date (optional)",
                            format="YYYY-MM-DD",
                        ),
                        "status": st.column_config.SelectboxColumn(
                            "Status",
                            options=[
                                "requested",
                                "pending",
                                "completed",
                                "cancelled",
                            ],
                        ),
                        "result": st.column_config.TextColumn(
                            "Recorded result (optional)"
                        ),
                    },
                    key="investigation_group_editor",
                )
                investigation_submitted = st.form_submit_button(
                    "Register all investigations"
                )

            if investigation_submitted:
                submitted_rows = investigation_rows.to_dict(orient="records")
                if len(submitted_rows) < 2:
                    st.error("Enter at least two investigations in the group.")
                else:
                    validated_investigations = []
                    validation_errors = []
                    seen_investigation_ids = set()
                    text_columns = (
                        "investigation_id",
                        "investigation_name",
                        "status",
                        "result",
                    )

                    for row_number, row in enumerate(
                        submitted_rows, start=1
                    ):
                        text_values = {
                            column: (
                                ""
                                if pd.isna(row[column])
                                else str(row[column])
                            )
                            for column in text_columns
                        }

                        row_date = row["investigation_date"]
                        if pd.isna(row_date):
                            row_date = None
                        elif isinstance(row_date, datetime):
                            row_date = row_date.date()

                        try:
                            investigation = Investigation(
                                investigation_id=text_values[
                                    "investigation_id"
                                ],
                                assessment=registered_assessments[
                                    selected_assessment_id
                                ],
                                investigation_name=(
                                    text_values["investigation_name"]
                                ),
                                investigation_date=row_date,
                                status=text_values["status"] or "requested",
                                result=text_values["result"],
                            )
                        except (TypeError, ValueError) as error:
                            validation_errors.append(
                                f"Row {row_number}: {error}"
                            )
                            continue

                        if (
                            investigation.investigation_id
                            in seen_investigation_ids
                        ):
                            validation_errors.append(
                                f"Row {row_number}: Investigation ID "
                                f"'{investigation.investigation_id}' is "
                                "duplicated in this group."
                            )
                            continue

                        seen_investigation_ids.add(
                            investigation.investigation_id
                        )
                        validated_investigations.append(investigation)

                    if validation_errors:
                        for validation_error in validation_errors:
                            st.error(validation_error)
                    else:
                        try:
                            with database_manager.connection() as connection:
                                for investigation in validated_investigations:
                                    connection.execute(
                                        """
                                        INSERT INTO investigations (
                                            investigation_id,
                                            assessment_id,
                                            investigation_name,
                                            investigation_date,
                                            status,
                                            result
                                        )
                                        VALUES (?, ?, ?, ?, ?, ?)
                                        """,
                                        (
                                            investigation.investigation_id,
                                            investigation.assessment.assessment_id,
                                            investigation.investigation_name,
                                            (
                                                investigation.investigation_date.isoformat()
                                                if investigation.investigation_date
                                                is not None
                                                else None
                                            ),
                                            investigation.status,
                                            investigation.result,
                                        ),
                                    )
                        except sqlite3.IntegrityError as error:
                            if "investigations.investigation_id" in str(error):
                                st.error(
                                    "An investigation ID is already registered. "
                                    "No investigations in this group were saved."
                                )
                            else:
                                st.error(
                                    "The group could not be saved because a "
                                    "database rule was violated. No "
                                    "investigations in this group were saved."
                                )
                        except sqlite3.Error as error:
                            st.error(
                                "A database error prevented the group from "
                                f"being saved: {error}. No investigations in "
                                "this group were saved."
                            )
                        else:
                            st.success(
                                f"Registered {len(validated_investigations)} "
                                "investigations successfully."
                            )

if selected_section == "Appointments":
    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id, full_name, date_of_birth, contact_number
                FROM women
                ORDER BY full_name
                """
            ).fetchall()
            assessment_rows = connection.execute(
                """
                SELECT assessment_id, person_id, assessment_date, status, notes
                FROM assessments
                ORDER BY assessment_date
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load women and assessments: {error}")
    else:
        women_by_id = {}
        for row in woman_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=date.fromisoformat(row["date_of_birth"]),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                st.error(
                    f"Could not load the saved woman with ID "
                    f"'{row['person_id']}': {error}"
                )
            else:
                women_by_id[woman.person_id] = woman

        assessments_by_id = {}
        for row in assessment_rows:
            woman = women_by_id.get(row["person_id"])
            if woman is None:
                st.error(
                    f"Could not load assessment '{row['assessment_id']}' "
                    "because its woman is unavailable."
                )
                continue

            try:
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=date.fromisoformat(
                        row["assessment_date"]
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                st.error(
                    f"Could not load assessment '{row['assessment_id']}': "
                    f"{error}"
                )
            else:
                assessments_by_id[assessment.assessment_id] = assessment

        if not woman_rows:
            st.info("Register a woman before creating an appointment.")
        elif not women_by_id:
            st.warning("No valid woman records are available for an appointment.")
        else:
            st.info(
                "Use fictional demonstration data only. Do not enter real "
                "patient information."
            )
            selected_person_id = st.selectbox(
                "Woman",
                options=list(women_by_id),
                format_func=lambda person_id: (
                    f"{women_by_id[person_id].full_name} "
                    f"(ID: {person_id})"
                ),
            )
            selected_woman = women_by_id[selected_person_id]
            linked_assessment_ids = [
                assessment_id
                for assessment_id, assessment in assessments_by_id.items()
                if assessment.woman is selected_woman
            ]
            assessment_options = [""] + linked_assessment_ids

            with st.form("appointment_registration_form"):
                appointment_id = st.text_input("Appointment ID")
                purpose = st.text_input("Purpose")
                selected_assessment_id = st.selectbox(
                    "Assessment (optional)",
                    options=assessment_options,
                    format_func=lambda assessment_id: (
                        "No assessment linked"
                        if not assessment_id
                        else (
                            f"Assessment {assessment_id} - "
                            f"{assessments_by_id[assessment_id].assessment_date}"
                        )
                    ),
                )
                appointment_date = st.date_input(
                    "Appointment date (optional)",
                    value=None,
                )
                appointment_status = st.selectbox(
                    "Status",
                    options=[
                        "scheduled",
                        "confirmed",
                        "completed",
                        "cancelled",
                        "missed",
                        "rescheduled",
                    ],
                )
                appointment_notes = st.text_area("Notes (optional)")
                appointment_submitted = st.form_submit_button(
                    "Register appointment"
                )

            if appointment_submitted:
                selected_assessment = (
                    assessments_by_id[selected_assessment_id]
                    if selected_assessment_id
                    else None
                )
                try:
                    appointment = Appointment(
                        appointment_id=appointment_id,
                        woman=selected_woman,
                        purpose=purpose,
                        assessment=selected_assessment,
                        appointment_date=appointment_date,
                        status=appointment_status,
                        notes=appointment_notes,
                    )
                except (TypeError, ValueError) as error:
                    st.error(
                        f"Please check the appointment details: {error}"
                    )
                else:
                    try:
                        with database_manager.connection() as connection:
                            connection.execute(
                                """
                                INSERT INTO appointments (
                                    appointment_id,
                                    person_id,
                                    assessment_id,
                                    purpose,
                                    appointment_date,
                                    status,
                                    notes
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    appointment.appointment_id,
                                    appointment.woman.person_id,
                                    (
                                        appointment.assessment.assessment_id
                                        if appointment.assessment is not None
                                        else None
                                    ),
                                    appointment.purpose,
                                    (
                                        appointment.appointment_date.isoformat()
                                        if appointment.appointment_date
                                        is not None
                                        else None
                                    ),
                                    appointment.status,
                                    appointment.notes,
                                ),
                            )
                    except sqlite3.IntegrityError as error:
                        if "appointments.appointment_id" in str(error):
                            st.error(
                                f"Appointment ID '{appointment.appointment_id}' "
                                "is already registered."
                            )
                        else:
                            st.error(
                                "The appointment could not be saved because "
                                "it conflicts with a database rule."
                            )
                    except sqlite3.Error as error:
                        st.error(
                            f"Could not save the appointment: {error}"
                        )
                    else:
                        st.success("Appointment registered successfully.")
