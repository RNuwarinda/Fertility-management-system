"""Basic Streamlit interface for the fertility management system."""

import sqlite3
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.appointment import Appointment
from models.woman import Woman
from services.database import DatabaseManager
from services.data_quality_checker import DataQualityChecker
from services.report_generator import ReportGenerator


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
    "Data Quality": "Review data-quality errors and warnings across saved records.",
    "Search Records": "Search saved women, assessments, investigations and appointments.",
}

navigation_icons = {
    "Dashboard": "▦",
    "Woman Registration": "＋",
    "Fertility Assessments": "▤",
    "Investigations": "⚕",
    "Appointments": "◷",
    "Reports": "▥",
    "Data Quality": "✓",
    "Search Records": "⌕",
}

st.sidebar.markdown(
    """
    <style>
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #123B50 0%, #102F40 100%);
        border-right: 1px solid rgba(220, 239, 235, 0.12);
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
        padding: 1.35rem 0.9rem 1rem;
    }
    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        padding: 0.95rem 0.85rem;
        margin: 0.1rem 0.1rem 1.45rem;
        border: 1px solid rgba(220, 239, 235, 0.16);
        border-radius: 14px;
        background: linear-gradient(
            135deg,
            rgba(40, 166, 161, 0.2),
            rgba(220, 239, 235, 0.06)
        );
    }
    .sidebar-brand-mark {
        display: flex;
        align-items: center;
        justify-content: center;
        flex: 0 0 2.45rem;
        height: 2.45rem;
        border-radius: 11px;
        color: #123B50;
        background: #DCEFEB;
        font-size: 1.25rem;
        font-weight: 700;
    }
    .sidebar-brand-title {
        color: #FFFFFF !important;
        font-size: 0.98rem;
        font-weight: 700;
        line-height: 1.25;
    }
    .sidebar-brand-subtitle {
        margin-top: 0.2rem;
        color: #D3E5E7 !important;
        font-size: 0.69rem;
        line-height: 1.35;
    }
    .sidebar-section-label {
        margin: 0 0.55rem 0.55rem;
        color: #B7D1D3 !important;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
    }
    section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"],
    section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"] *,
    section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label,
    section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label * {
        color: #EAF3F4 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"] {
        font-size: 0.72rem;
        font-weight: 600;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] {
        gap: 0.28rem;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] > label {
        padding: 0.48rem 0.6rem;
        margin: 0;
        border: 1px solid transparent;
        border-radius: 10px;
        transition: background-color 140ms ease, border-color 140ms ease;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] > label:hover {
        border-color: rgba(40, 166, 161, 0.34);
        background: rgba(40, 166, 161, 0.12);
    }
    section[data-testid="stSidebar"] [role="radiogroup"] > label:hover,
    section[data-testid="stSidebar"] [role="radiogroup"] > label:hover * {
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked) {
        border-color: rgba(40, 166, 161, 0.45);
        background: rgba(40, 166, 161, 0.2);
        box-shadow: inset 3px 0 0 #28A6A1;
        font-weight: 650;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked),
    section[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked) * {
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] [role="radiogroup"] input[type="radio"] {
        accent-color: #28A6A1;
    }
    @media (max-width: 640px) {
        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding: 1rem 0.7rem 0.8rem;
        }
        .sidebar-brand {
            padding: 0.8rem 0.7rem;
            margin-bottom: 1rem;
        }
    }
    </style>
    <div class="sidebar-brand">
        <div class="sidebar-brand-mark">✚</div>
        <div>
            <div class="sidebar-brand-title">Fertility Management</div>
            <div class="sidebar-brand-subtitle">
                Assessment · Investigation · Follow-up
            </div>
        </div>
    </div>
    <div class="sidebar-section-label">Workspace</div>
    """,
    unsafe_allow_html=True,
)

selected_section = st.sidebar.radio(
    "Navigation",
    options=list(section_descriptions),
    format_func=lambda section: f"{navigation_icons[section]}  {section}",
)

st.header(selected_section)
st.write(section_descriptions[selected_section])

if selected_section == "Dashboard":
    st.markdown(
        """
        <style>
        :root {
            --deep-teal: #123B50;
            --turquoise: #28A6A1;
            --mint-green: #DCEFEB;
            --warm-gold: #E9B872;
            --soft-grey: #F5F7FA;
            --ink: #203642;
            --muted: #657985;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--soft-grey);
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
        }
        .dashboard-hero {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            padding: 1.5rem 1.8rem;
            margin: 0.5rem 0 1.25rem 0;
            border-radius: 18px;
            color: #ffffff;
            background: linear-gradient(115deg, #123B50 0%, #1B6570 100%);
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .dashboard-kicker {
            color: var(--mint-green);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            margin-bottom: 0.35rem;
        }
        .dashboard-hero-title {
            font-size: 1.65rem;
            line-height: 1.25;
            font-weight: 700;
            margin: 0;
        }
        .dashboard-hero-copy {
            color: #E5F0F1;
            font-size: 0.98rem;
            margin-top: 0.45rem;
        }
        .demo-badge {
            flex: 0 0 auto;
            padding: 0.45rem 0.8rem;
            border: 1px solid rgba(255, 255, 255, 0.35);
            border-radius: 999px;
            color: #FFFFFF;
            background: rgba(255, 255, 255, 0.12);
            font-size: 0.78rem;
            font-weight: 650;
            letter-spacing: 0.04em;
        }
        .metric-card {
            min-height: 118px;
            padding: 1.15rem 1.25rem;
            border: 1px solid #E6ECEF;
            border-left: 5px solid var(--card-accent);
            border-radius: 14px;
            background: #FFFFFF;
            box-shadow: 0 4px 14px rgba(18, 59, 80, 0.055);
        }
        .metric-label {
            color: var(--muted);
            font-size: 0.86rem;
            font-weight: 600;
            line-height: 1.3;
        }
        .metric-value {
            color: var(--deep-teal);
            font-size: 2rem;
            font-weight: 750;
            line-height: 1.15;
            margin-top: 0.55rem;
        }
        .dashboard-section-note {
            color: var(--muted);
            font-size: 0.9rem;
            margin-top: -0.5rem;
            margin-bottom: 0.6rem;
            padding: 0.35rem 0.65rem;
            border-radius: 8px;
            background: var(--mint-green);
            display: inline-block;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="dashboard-hero">
            <div>
                <div class="dashboard-kicker">Care coordination overview</div>
                <div class="dashboard-hero-title">Fertility care dashboard</div>
                <div class="dashboard-hero-copy">
                    A clear snapshot of registered records and outstanding follow-ups.
                </div>
            </div>
            <div class="demo-badge">FICTIONAL DEMONSTRATION DATA</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    assessment_statuses = (
        "open",
        "in_progress",
        "completed",
        "follow_up_required",
        "cancelled",
    )
    investigation_statuses = (
        "requested",
        "pending",
        "completed",
        "cancelled",
    )
    outstanding_investigation_statuses = ("requested", "pending")
    outstanding_appointment_statuses = (
        "scheduled",
        "confirmed",
        "missed",
        "rescheduled",
    )
    today = date.today()

    try:
        with database_manager.connection() as connection:
            totals = connection.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM women) AS women_count,
                    (SELECT COUNT(*) FROM assessments) AS assessments_count,
                    (SELECT COUNT(*) FROM investigations) AS investigations_count,
                    (SELECT COUNT(*) FROM appointments) AS appointments_count
                """
            ).fetchone()
            assessment_status_rows = connection.execute(
                """
                SELECT status, COUNT(*) AS record_count
                FROM assessments
                GROUP BY status
                """
            ).fetchall()
            investigation_status_rows = connection.execute(
                """
                SELECT status, COUNT(*) AS record_count
                FROM investigations
                GROUP BY status
                """
            ).fetchall()
            appointment_rows = connection.execute(
                """
                SELECT
                    a.appointment_id,
                    w.full_name AS woman_name,
                    a.purpose,
                    a.appointment_date,
                    a.status
                FROM appointments AS a
                JOIN women AS w ON w.person_id = a.person_id
                WHERE a.appointment_date IS NOT NULL
                ORDER BY a.appointment_date, a.appointment_id
                """
            ).fetchall()
            outstanding_investigation_rows = connection.execute(
                """
                SELECT
                    i.investigation_id,
                    i.investigation_name,
                    i.status,
                    a.assessment_id,
                    w.full_name AS woman_name
                FROM investigations AS i
                JOIN assessments AS a ON a.assessment_id = i.assessment_id
                JOIN women AS w ON w.person_id = a.person_id
                WHERE i.status IN (?, ?)
                ORDER BY i.status, w.full_name, i.investigation_id
                """,
                outstanding_investigation_statuses,
            ).fetchall()
            outstanding_appointment_rows = connection.execute(
                """
                SELECT
                    a.appointment_id,
                    w.full_name AS woman_name,
                    a.purpose,
                    a.appointment_date,
                    a.status
                FROM appointments AS a
                JOIN women AS w ON w.person_id = a.person_id
                WHERE a.status IN (?, ?, ?, ?)
                ORDER BY a.status, a.appointment_date, a.appointment_id
                """,
                outstanding_appointment_statuses,
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load dashboard data from the database: {error}")
    else:
        metric_definitions = (
            ("Total women registered", totals["women_count"], "#28A6A1"),
            ("Total fertility assessments", totals["assessments_count"], "#123B50"),
            ("Total investigations", totals["investigations_count"], "#7BBFAE"),
            ("Total appointments", totals["appointments_count"], "#E9B872"),
        )
        metric_columns = st.columns(4)
        for column, (label, value, accent) in zip(
            metric_columns, metric_definitions
        ):
            with column:
                st.markdown(
                    f"""
                    <div class="metric-card" style="--card-accent: {accent};">
                        <div class="metric-label">{label}</div>
                        <div class="metric-value">{value:,}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.write("")
        chart_columns = st.columns(2)
        with chart_columns[0]:
            st.subheader("Assessment status")
            st.markdown(
                '<div class="dashboard-section-note">Current workflow status across all assessments.</div>',
                unsafe_allow_html=True,
            )
            if assessment_status_rows:
                counts_by_status = {
                    row["status"]: row["record_count"]
                    for row in assessment_status_rows
                }
                assessment_chart_data = pd.DataFrame(
                    {
                        "Status": assessment_statuses,
                        "Records": [
                            counts_by_status.get(status, 0)
                            for status in assessment_statuses
                        ],
                    }
                )
                assessment_figure = px.bar(
                    assessment_chart_data,
                    x="Records",
                    y="Status",
                    orientation="h",
                    color="Status",
                    category_orders={
                        "Status": list(reversed(assessment_statuses))
                    },
                    color_discrete_map={
                        "open": "#28A6A1",
                        "in_progress": "#123B50",
                        "completed": "#7BBFAE",
                        "follow_up_required": "#E9B872",
                        "cancelled": "#A8B4BA",
                    },
                )
                assessment_figure.update_layout(
                    showlegend=False,
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                    font_color="#203642",
                    margin=dict(l=12, r=12, t=18, b=12),
                    xaxis_title="Assessments",
                    yaxis_title=None,
                )
                assessment_figure.update_xaxes(
                    rangemode="tozero",
                    dtick=1,
                    gridcolor="#E8EEF1",
                )
                assessment_figure.update_traces(
                    texttemplate="%{x}",
                    textposition="outside",
                    cliponaxis=False,
                )
                st.plotly_chart(
                    assessment_figure,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.info("No assessment records are available yet.")

        with chart_columns[1]:
            st.subheader("Investigation status")
            st.markdown(
                '<div class="dashboard-section-note">Recorded investigation workflow status.</div>',
                unsafe_allow_html=True,
            )
            if investigation_status_rows:
                counts_by_status = {
                    row["status"]: row["record_count"]
                    for row in investigation_status_rows
                }
                investigation_chart_data = pd.DataFrame(
                    {
                        "Status": investigation_statuses,
                        "Records": [
                            counts_by_status.get(status, 0)
                            for status in investigation_statuses
                        ],
                    }
                )
                investigation_figure = px.bar(
                    investigation_chart_data,
                    x="Records",
                    y="Status",
                    orientation="h",
                    color="Status",
                    category_orders={
                        "Status": list(reversed(investigation_statuses))
                    },
                    color_discrete_map={
                        "requested": "#E9B872",
                        "pending": "#28A6A1",
                        "completed": "#7BBFAE",
                        "cancelled": "#A8B4BA",
                    },
                )
                investigation_figure.update_layout(
                    showlegend=False,
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                    font_color="#203642",
                    margin=dict(l=12, r=12, t=18, b=12),
                    xaxis_title="Investigations",
                    yaxis_title=None,
                )
                investigation_figure.update_xaxes(
                    rangemode="tozero",
                    dtick=1,
                    gridcolor="#E8EEF1",
                )
                investigation_figure.update_traces(
                    texttemplate="%{x}",
                    textposition="outside",
                    cliponaxis=False,
                )
                st.plotly_chart(
                    investigation_figure,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.info("No investigation records are available yet.")

        upcoming_appointments = []
        invalid_appointment_date_ids = []
        parsed_appointment_dates = {}
        for row in appointment_rows:
            appointment_id = row["appointment_id"]
            date_text = row["appointment_date"]
            try:
                appointment_date = date.fromisoformat(date_text)
                if appointment_date.isoformat() != date_text:
                    raise ValueError("Date is not in exact YYYY-MM-DD format.")
            except (TypeError, ValueError):
                invalid_appointment_date_ids.append(appointment_id)
                continue

            parsed_appointment_dates[appointment_id] = appointment_date
            if appointment_date >= today:
                upcoming_appointments.append(
                    {
                        "Appointment ID": appointment_id,
                        "Woman": row["woman_name"],
                        "Purpose": row["purpose"],
                        "Appointment date": appointment_date.strftime(
                            "%d %b %Y"
                        ),
                        "Status": row["status"],
                    }
                )

        st.subheader("Upcoming appointments")
        st.markdown(
            '<div class="dashboard-section-note">Appointments scheduled for today or a future date.</div>',
            unsafe_allow_html=True,
        )
        if upcoming_appointments:
            st.dataframe(
                pd.DataFrame(upcoming_appointments),
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("There are no upcoming appointments with a set date.")

        st.subheader("Outstanding follow-ups")
        st.markdown(
            '<div class="dashboard-section-note">Items that still need coordination or follow-up.</div>',
            unsafe_allow_html=True,
        )
        follow_up_columns = st.columns(2)
        with follow_up_columns[0]:
            st.markdown("#### Investigations")
            if outstanding_investigation_rows:
                investigation_follow_ups = [
                    {
                        "Investigation ID": row["investigation_id"],
                        "Investigation": row["investigation_name"],
                        "Woman": row["woman_name"],
                        "Assessment ID": row["assessment_id"],
                        "Status": row["status"],
                    }
                    for row in outstanding_investigation_rows
                ]
                st.dataframe(
                    pd.DataFrame(investigation_follow_ups),
                    hide_index=True,
                    use_container_width=True,
                )
            else:
                st.info("No requested or pending investigations.")

        with follow_up_columns[1]:
            st.markdown("#### Appointments")
            if outstanding_appointment_rows:
                appointment_follow_ups = []
                for row in outstanding_appointment_rows:
                    raw_date = row["appointment_date"]
                    if raw_date is None:
                        formatted_date = "Not set"
                    else:
                        parsed_date = parsed_appointment_dates.get(
                            row["appointment_id"]
                        )
                        if parsed_date is None:
                            formatted_date = "Invalid date"
                        else:
                            formatted_date = parsed_date.strftime("%d %b %Y")
                    appointment_follow_ups.append(
                        {
                            "Appointment ID": row["appointment_id"],
                            "Woman": row["woman_name"],
                            "Purpose": row["purpose"],
                            "Appointment date": formatted_date,
                            "Status": row["status"],
                        }
                    )
                st.dataframe(
                    pd.DataFrame(appointment_follow_ups),
                    hide_index=True,
                    use_container_width=True,
                )
            else:
                st.info("No outstanding appointments.")

        if invalid_appointment_date_ids:
            st.warning(
                "Some stored appointment dates are invalid and were omitted "
                "from the upcoming list: "
                + ", ".join(invalid_appointment_date_ids)
            )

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

if selected_section == "Reports":
    st.markdown(
        """
        <style>
        :root {
            --report-deep-teal: #123B50;
            --report-turquoise: #28A6A1;
            --report-mint: #DCEFEB;
            --report-gold: #E9B872;
            --report-soft-grey: #F5F7FA;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--report-soft-grey);
        }
        .reports-hero {
            padding: 1.35rem 1.65rem;
            margin: 0.5rem 0 1.2rem 0;
            border-radius: 16px;
            border-bottom: 4px solid var(--report-gold);
            color: #FFFFFF;
            background: linear-gradient(
                115deg,
                var(--report-deep-teal) 0%,
                var(--report-turquoise) 100%
            );
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .reports-hero-kicker {
            color: var(--report-mint);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
        }
        .reports-hero-title {
            margin-top: 0.25rem;
            font-size: 1.55rem;
            font-weight: 700;
        }
        .reports-hero-copy {
            margin-top: 0.3rem;
            color: #E5F0F1;
            font-size: 0.96rem;
        }
        .report-panel {
            padding: 1rem 1.15rem;
            border: 1px solid #E6ECEF;
            border-radius: 12px;
            background: #FFFFFF;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="reports-hero">
            <div class="reports-hero-kicker">Record summaries and coordination</div>
            <div class="reports-hero-title">Reports</div>
            <div class="reports-hero-copy">
                Review assessment records and outstanding follow-ups.
                Use fictional demonstration data only.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id, full_name, date_of_birth, contact_number
                FROM women
                ORDER BY full_name, person_id
                """
            ).fetchall()
            assessment_rows = connection.execute(
                """
                SELECT assessment_id, person_id, assessment_date, status, notes
                FROM assessments
                ORDER BY assessment_date, assessment_id
                """
            ).fetchall()
            investigation_rows = connection.execute(
                """
                SELECT
                    investigation_id,
                    assessment_id,
                    investigation_name,
                    investigation_date,
                    status,
                    result
                FROM investigations
                ORDER BY investigation_id
                """
            ).fetchall()
            appointment_rows = connection.execute(
                """
                SELECT
                    appointment_id,
                    person_id,
                    assessment_id,
                    purpose,
                    appointment_date,
                    status,
                    notes
                FROM appointments
                ORDER BY appointment_id
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load report data from the database: {error}")
    else:
        def parse_report_date(value):
            if value is None:
                return None
            parsed_date = date.fromisoformat(value)
            if parsed_date.isoformat() != value:
                raise ValueError("Date is not in exact YYYY-MM-DD format.")
            return parsed_date

        report_data_errors = []
        women_by_id = {}
        for row in woman_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=parse_report_date(row["date_of_birth"]),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                report_data_errors.append(
                    f"Woman ID '{row['person_id']}' could not be loaded: {error}"
                )
            else:
                women_by_id[woman.person_id] = woman

        assessments = []
        assessments_by_id = {}
        for row in assessment_rows:
            woman = women_by_id.get(row["person_id"])
            if woman is None:
                report_data_errors.append(
                    f"Assessment ID '{row['assessment_id']}' was omitted because "
                    "its woman could not be loaded."
                )
                continue

            try:
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=parse_report_date(
                        row["assessment_date"]
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                report_data_errors.append(
                    f"Assessment ID '{row['assessment_id']}' could not be "
                    f"loaded: {error}"
                )
            else:
                assessments.append(assessment)
                assessments_by_id[assessment.assessment_id] = assessment

        investigations = []
        for row in investigation_rows:
            assessment = assessments_by_id.get(row["assessment_id"])
            if assessment is None:
                report_data_errors.append(
                    f"Investigation ID '{row['investigation_id']}' was omitted "
                    "because its assessment could not be loaded."
                )
                continue

            try:
                investigation = Investigation(
                    investigation_id=row["investigation_id"],
                    assessment=assessment,
                    investigation_name=row["investigation_name"],
                    investigation_date=parse_report_date(
                        row["investigation_date"]
                    ),
                    status=row["status"],
                    result=row["result"],
                )
            except (TypeError, ValueError) as error:
                report_data_errors.append(
                    f"Investigation ID '{row['investigation_id']}' could not be "
                    f"loaded: {error}"
                )
            else:
                investigations.append(investigation)

        appointments = []
        for row in appointment_rows:
            woman = women_by_id.get(row["person_id"])
            if woman is None:
                report_data_errors.append(
                    f"Appointment ID '{row['appointment_id']}' was omitted "
                    "because its woman could not be loaded."
                )
                continue

            assessment = None
            if row["assessment_id"] is not None:
                assessment = assessments_by_id.get(row["assessment_id"])
                if assessment is None:
                    report_data_errors.append(
                        f"Appointment ID '{row['appointment_id']}' was omitted "
                        "because its assessment could not be loaded."
                    )
                    continue

            try:
                appointment = Appointment(
                    appointment_id=row["appointment_id"],
                    woman=woman,
                    purpose=row["purpose"],
                    assessment=assessment,
                    appointment_date=parse_report_date(
                        row["appointment_date"]
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                report_data_errors.append(
                    f"Appointment ID '{row['appointment_id']}' could not be "
                    f"loaded: {error}"
                )
            else:
                appointments.append(appointment)

        if report_data_errors:
            st.warning(
                f"{len(report_data_errors)} record(s) could not be included "
                "because their saved data did not pass model validation."
            )
            with st.expander("View records that could not be loaded"):
                for message in report_data_errors:
                    st.write(f"- {message}")

        report_generator = ReportGenerator(
            assessments=assessments,
            investigations=investigations,
            appointments=appointments,
        )
        individual_tab, all_assessments_tab, follow_ups_tab = st.tabs(
            [
                "Individual assessment",
                "All assessment summaries",
                "Outstanding follow-ups",
            ]
        )

        with individual_tab:
            st.subheader("Individual assessment report")
            if assessments:
                selected_report_assessment_id = st.selectbox(
                    "Select an assessment",
                    options=list(assessments_by_id),
                    format_func=lambda assessment_id: (
                        f"{assessments_by_id[assessment_id].woman.full_name} "
                        f"— Assessment {assessment_id}"
                    ),
                    key="individual_report_assessment",
                )
                selected_assessment = assessments_by_id[
                    selected_report_assessment_id
                ]
                individual_summary = (
                    report_generator.generate_assessment_summary(
                        selected_assessment
                    )
                )
                st.text_area(
                    "Assessment summary",
                    value=individual_summary,
                    height=430,
                    disabled=True,
                    key="individual_assessment_report_text",
                )
                st.download_button(
                    "Download individual report",
                    data=individual_summary.encode("utf-8"),
                    file_name="individual_assessment_report.txt",
                    mime="text/plain",
                    key="download_individual_assessment_report",
                )
            else:
                st.info("No valid assessment records are available to report.")

        with all_assessments_tab:
            st.subheader("All assessment summaries")
            all_summaries = (
                report_generator.generate_all_assessment_summaries()
            )
            if assessments:
                st.text_area(
                    "Assessment summaries",
                    value=all_summaries,
                    height=520,
                    disabled=True,
                    key="all_assessment_summaries_text",
                )
            else:
                st.info(all_summaries)
            st.download_button(
                "Download all summaries",
                data=all_summaries.encode("utf-8"),
                file_name="all_assessment_summaries.txt",
                mime="text/plain",
                key="download_all_assessment_summaries",
            )

        with follow_ups_tab:
            st.subheader("Outstanding follow-ups")
            follow_up_text = (
                report_generator.generate_outstanding_follow_ups()
            )
            st.text_area(
                "Follow-up report",
                value=follow_up_text,
                height=220,
                disabled=True,
                key="outstanding_follow_ups_text",
            )

            outstanding_investigations = [
                investigation
                for investigation in investigations
                if investigation.status in ("requested", "pending")
            ]
            outstanding_appointments = [
                appointment
                for appointment in appointments
                if appointment.status
                in ("scheduled", "confirmed", "missed", "rescheduled")
            ]

            table_columns = st.columns(2)
            with table_columns[0]:
                st.markdown("#### Investigations")
                if outstanding_investigations:
                    investigation_table = pd.DataFrame(
                        [
                            {
                                "Investigation ID": investigation.investigation_id,
                                "Woman": investigation.assessment.woman.full_name,
                                "Investigation": investigation.investigation_name,
                                "Date": (
                                    investigation.investigation_date.isoformat()
                                    if investigation.investigation_date
                                    is not None
                                    else "Not set"
                                ),
                                "Status": investigation.status,
                            }
                            for investigation in outstanding_investigations
                        ]
                    )
                    st.dataframe(
                        investigation_table,
                        hide_index=True,
                        use_container_width=True,
                    )
                else:
                    st.info("No requested or pending investigations.")

            with table_columns[1]:
                st.markdown("#### Appointments")
                if outstanding_appointments:
                    appointment_table = pd.DataFrame(
                        [
                            {
                                "Appointment ID": appointment.appointment_id,
                                "Woman": appointment.woman.full_name,
                                "Purpose": appointment.purpose,
                                "Date": (
                                    appointment.appointment_date.isoformat()
                                    if appointment.appointment_date is not None
                                    else "Not set"
                                ),
                                "Status": appointment.status,
                            }
                            for appointment in outstanding_appointments
                        ]
                    )
                    st.dataframe(
                        appointment_table,
                        hide_index=True,
                        use_container_width=True,
                    )
                else:
                    st.info("No outstanding appointments.")

            csv_columns = (
                "Record type",
                "Record ID",
                "Woman",
                "Investigation name",
                "Appointment purpose",
                "Date",
                "Status",
                "Assessment ID",
            )
            csv_rows = [
                {
                    "Record type": "Investigation",
                    "Record ID": investigation.investigation_id,
                    "Woman": investigation.assessment.woman.full_name,
                    "Investigation name": investigation.investigation_name,
                    "Appointment purpose": "",
                    "Date": (
                        investigation.investigation_date.isoformat()
                        if investigation.investigation_date is not None
                        else "Not set"
                    ),
                    "Status": investigation.status,
                    "Assessment ID": investigation.assessment.assessment_id,
                }
                for investigation in outstanding_investigations
            ]
            csv_rows.extend(
                {
                    "Record type": "Appointment",
                    "Record ID": appointment.appointment_id,
                    "Woman": appointment.woman.full_name,
                    "Investigation name": "",
                    "Appointment purpose": appointment.purpose,
                    "Date": (
                        appointment.appointment_date.isoformat()
                        if appointment.appointment_date is not None
                        else "Not set"
                    ),
                    "Status": appointment.status,
                    "Assessment ID": (
                        appointment.assessment.assessment_id
                        if appointment.assessment is not None
                        else ""
                    ),
                }
                for appointment in outstanding_appointments
            )
            follow_up_csv = pd.DataFrame(csv_rows, columns=csv_columns)
            st.download_button(
                "Download outstanding follow-ups as CSV",
                data=follow_up_csv.to_csv(index=False).encode("utf-8"),
                file_name="outstanding_follow_ups.csv",
                mime="text/csv",
                key="download_outstanding_follow_ups_csv",
            )

if selected_section == "Data Quality":
    st.markdown(
        """
        <style>
        :root {
            --quality-deep-teal: #123B50;
            --quality-turquoise: #28A6A1;
            --quality-mint: #DCEFEB;
            --quality-gold: #E9B872;
            --quality-soft-grey: #F5F7FA;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--quality-soft-grey);
        }
        .quality-hero {
            padding: 1.35rem 1.65rem;
            margin: 0.5rem 0 1.2rem 0;
            border-radius: 16px;
            border-bottom: 4px solid var(--quality-gold);
            color: #FFFFFF;
            background: linear-gradient(
                115deg,
                var(--quality-deep-teal) 0%,
                var(--quality-turquoise) 100%
            );
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .quality-hero-kicker {
            color: var(--quality-mint);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
        }
        .quality-hero-title {
            margin-top: 0.25rem;
            font-size: 1.55rem;
            font-weight: 700;
        }
        .quality-hero-copy {
            margin-top: 0.3rem;
            color: #E5F0F1;
            font-size: 0.96rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="quality-hero">
            <div class="quality-hero-kicker">Record integrity review</div>
            <div class="quality-hero-title">Data Quality</div>
            <div class="quality-hero-copy">
                Review existing assessment, investigation and appointment
                records. This page reports workflow and data-linkage issues;
                it does not make clinical recommendations.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("#### Checks performed")
    st.markdown(
        "- Completed investigations with no result recorded\n"
        "- Requested or pending investigations\n"
        "- Duplicate IDs within each record type\n"
        "- Investigation-to-assessment and appointment-to-woman relationship "
        "consistency"
    )

    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id, full_name, date_of_birth, contact_number
                FROM women
                ORDER BY person_id
                """
            ).fetchall()
            assessment_rows = connection.execute(
                """
                SELECT assessment_id, person_id, assessment_date, status, notes
                FROM assessments
                ORDER BY assessment_id
                """
            ).fetchall()
            investigation_rows = connection.execute(
                """
                SELECT
                    investigation_id,
                    assessment_id,
                    investigation_name,
                    investigation_date,
                    status,
                    result
                FROM investigations
                ORDER BY investigation_id
                """
            ).fetchall()
            appointment_rows = connection.execute(
                """
                SELECT
                    appointment_id,
                    person_id,
                    assessment_id,
                    purpose,
                    appointment_date,
                    status,
                    notes
                FROM appointments
                ORDER BY appointment_id
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load records for data-quality review: {error}")
    else:
        def parse_quality_date(value):
            if value is None:
                return None
            parsed_date = date.fromisoformat(value)
            if parsed_date.isoformat() != value:
                raise ValueError("Date is not in exact YYYY-MM-DD format.")
            return parsed_date

        reconstruction_errors = []
        women_by_id = {}
        for row in woman_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=parse_quality_date(row["date_of_birth"]),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                reconstruction_errors.append(
                    f"Woman ID '{row['person_id']}' could not be reconstructed: "
                    f"{error}"
                )
            else:
                women_by_id[woman.person_id] = woman

        assessments = []
        assessments_by_id = {}
        for row in assessment_rows:
            woman = women_by_id.get(row["person_id"])
            if woman is None:
                reconstruction_errors.append(
                    f"Assessment ID '{row['assessment_id']}' could not be "
                    "reconstructed because its woman record was unavailable."
                )
                continue

            try:
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=parse_quality_date(row["assessment_date"]),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                reconstruction_errors.append(
                    f"Assessment ID '{row['assessment_id']}' could not be "
                    f"reconstructed: {error}"
                )
            else:
                assessments.append(assessment)
                assessments_by_id[assessment.assessment_id] = assessment

        investigations = []
        for row in investigation_rows:
            assessment = assessments_by_id.get(row["assessment_id"])
            if assessment is None:
                reconstruction_errors.append(
                    f"Investigation ID '{row['investigation_id']}' could not be "
                    "reconstructed because its assessment record was unavailable."
                )
                continue

            try:
                investigation = Investigation(
                    investigation_id=row["investigation_id"],
                    assessment=assessment,
                    investigation_name=row["investigation_name"],
                    investigation_date=parse_quality_date(
                        row["investigation_date"]
                    ),
                    status=row["status"],
                    result=row["result"],
                )
            except (TypeError, ValueError) as error:
                reconstruction_errors.append(
                    f"Investigation ID '{row['investigation_id']}' could not be "
                    f"reconstructed: {error}"
                )
            else:
                investigations.append(investigation)

        appointments = []
        for row in appointment_rows:
            woman = women_by_id.get(row["person_id"])
            if woman is None:
                reconstruction_errors.append(
                    f"Appointment ID '{row['appointment_id']}' could not be "
                    "reconstructed because its woman record was unavailable."
                )
                continue

            assessment = None
            if row["assessment_id"] is not None:
                assessment = assessments_by_id.get(row["assessment_id"])
                if assessment is None:
                    reconstruction_errors.append(
                        f"Appointment ID '{row['appointment_id']}' could not be "
                        "reconstructed because its assessment record was "
                        "unavailable."
                    )
                    continue

            try:
                appointment = Appointment(
                    appointment_id=row["appointment_id"],
                    woman=woman,
                    purpose=row["purpose"],
                    assessment=assessment,
                    appointment_date=parse_quality_date(
                        row["appointment_date"]
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                reconstruction_errors.append(
                    f"Appointment ID '{row['appointment_id']}' could not be "
                    f"reconstructed: {error}"
                )
            else:
                appointments.append(appointment)

        if reconstruction_errors:
            st.error(
                f"{len(reconstruction_errors)} database record(s) could not "
                "be reconstructed. Checker results cover only records that "
                "were reconstructed successfully."
            )
            with st.expander("View database/model reconstruction errors"):
                for message in reconstruction_errors:
                    st.write(f"- {message}")

        checker = DataQualityChecker(
            assessments=assessments,
            investigations=investigations,
            appointments=appointments,
        )
        quality_messages = checker.check_data_quality()
        error_messages = [
            message
            for message in quality_messages
            if message.startswith("Error:")
        ]
        warning_messages = [
            message
            for message in quality_messages
            if message.startswith("Warning:")
        ]
        unclassified_messages = [
            message
            for message in quality_messages
            if not message.startswith(("Error:", "Warning:"))
        ]

        st.markdown("#### Checker findings")
        metric_columns = st.columns(3)
        metric_columns[0].metric("Total checker findings", len(quality_messages))
        metric_columns[1].metric("Errors", len(error_messages))
        metric_columns[2].metric("Warnings", len(warning_messages))

        if not woman_rows and not assessment_rows and not investigation_rows and not appointment_rows:
            st.info(
                "The database tables are empty. There are no saved records "
                "to inspect yet."
            )

        if not quality_messages:
            st.success("No data-quality issues were found in the reconstructed records.")
        else:
            result_columns = st.columns(2)
            with result_columns[0]:
                st.markdown("##### Errors")
                if error_messages:
                    for message in error_messages:
                        st.error(message)
                else:
                    st.success("No errors found.")

            with result_columns[1]:
                st.markdown("##### Warnings")
                if warning_messages:
                    for message in warning_messages:
                        st.warning(message)
                else:
                    st.success("No warnings found.")

        if unclassified_messages:
            st.error("The checker returned messages with an unrecognized prefix:")
            for message in unclassified_messages:
                st.write(f"- {message}")

if selected_section == "Search Records":
    st.markdown(
        """
        <style>
        :root {
            --search-deep-teal: #123B50;
            --search-turquoise: #28A6A1;
            --search-mint: #DCEFEB;
            --search-gold: #E9B872;
            --search-soft-grey: #F5F7FA;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--search-soft-grey);
        }
        .search-hero {
            padding: 1.35rem 1.65rem;
            margin: 0.5rem 0 1.2rem 0;
            border-radius: 16px;
            border-bottom: 4px solid var(--search-gold);
            color: #FFFFFF;
            background: linear-gradient(
                115deg,
                var(--search-deep-teal) 0%,
                var(--search-turquoise) 100%
            );
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .search-hero-kicker {
            color: var(--search-mint);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
        }
        .search-hero-title {
            margin-top: 0.25rem;
            font-size: 1.55rem;
            font-weight: 700;
        }
        .search-hero-copy {
            margin-top: 0.3rem;
            color: #E5F0F1;
            font-size: 0.96rem;
        }
        .search-count-card {
            min-height: 5.3rem;
            padding: 0.8rem 0.95rem;
            border: 1px solid #E2EAEC;
            border-top: 3px solid var(--search-turquoise);
            border-radius: 12px;
            background: #FFFFFF;
            box-shadow: 0 4px 14px rgba(18, 59, 80, 0.06);
        }
        .search-count-label {
            color: #657985;
            font-size: 0.76rem;
            font-weight: 600;
            line-height: 1.3;
        }
        .search-count-value {
            margin-top: 0.22rem;
            color: var(--search-deep-teal);
            font-size: 1.5rem;
            font-weight: 700;
            line-height: 1.1;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="search-hero">
            <div class="search-hero-kicker">Find saved records</div>
            <div class="search-hero-title">Search Records</div>
            <div class="search-hero-copy">
                Search the database by Woman ID, name, contact number,
                Assessment ID, Investigation ID or Appointment ID.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    search_text = st.text_input(
        "Search saved records",
        placeholder="Enter an ID, name or contact number",
        help=(
            "Searches are case-insensitive and include linked records where "
            "the woman's ID, name or contact number matches."
        ),
        key="search_records_query",
    ).strip()

    if not search_text:
        st.info("Enter a search term to find records in the database.")
    else:
        search_pattern = f"%{search_text}%"
        try:
            with database_manager.connection() as connection:
                woman_rows = connection.execute(
                    """
                    SELECT person_id, full_name, date_of_birth, contact_number
                    FROM women
                    WHERE person_id LIKE ? COLLATE NOCASE
                       OR full_name LIKE ? COLLATE NOCASE
                       OR contact_number LIKE ? COLLATE NOCASE
                    ORDER BY full_name, person_id
                    """,
                    (search_pattern, search_pattern, search_pattern),
                ).fetchall()
                assessment_rows = connection.execute(
                    """
                    SELECT
                        a.assessment_id,
                        a.person_id,
                        w.full_name AS woman_name,
                        w.date_of_birth,
                        w.contact_number,
                        a.assessment_date,
                        a.status,
                        a.notes
                    FROM assessments AS a
                    JOIN women AS w ON w.person_id = a.person_id
                    WHERE a.assessment_id LIKE ? COLLATE NOCASE
                       OR a.person_id LIKE ? COLLATE NOCASE
                       OR w.full_name LIKE ? COLLATE NOCASE
                       OR w.contact_number LIKE ? COLLATE NOCASE
                    ORDER BY a.assessment_date DESC, a.assessment_id
                    """,
                    (
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                    ),
                ).fetchall()
                investigation_rows = connection.execute(
                    """
                    SELECT
                        i.investigation_id,
                        i.assessment_id,
                        a.person_id,
                        w.full_name AS woman_name,
                        i.investigation_name,
                        i.investigation_date,
                        i.status,
                        i.result
                    FROM investigations AS i
                    JOIN assessments AS a
                        ON a.assessment_id = i.assessment_id
                    JOIN women AS w ON w.person_id = a.person_id
                    WHERE i.investigation_id LIKE ? COLLATE NOCASE
                       OR i.assessment_id LIKE ? COLLATE NOCASE
                       OR a.person_id LIKE ? COLLATE NOCASE
                       OR w.full_name LIKE ? COLLATE NOCASE
                       OR w.contact_number LIKE ? COLLATE NOCASE
                    ORDER BY i.investigation_id
                    """,
                    (
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                    ),
                ).fetchall()
                appointment_rows = connection.execute(
                    """
                    SELECT
                        ap.appointment_id,
                        ap.person_id,
                        w.full_name AS woman_name,
                        ap.assessment_id,
                        ap.purpose,
                        ap.appointment_date,
                        ap.status,
                        ap.notes
                    FROM appointments AS ap
                    JOIN women AS w ON w.person_id = ap.person_id
                    WHERE ap.appointment_id LIKE ? COLLATE NOCASE
                       OR ap.person_id LIKE ? COLLATE NOCASE
                       OR w.full_name LIKE ? COLLATE NOCASE
                       OR w.contact_number LIKE ? COLLATE NOCASE
                       OR ap.assessment_id LIKE ? COLLATE NOCASE
                    ORDER BY ap.appointment_date DESC, ap.appointment_id
                    """,
                    (
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                    ),
                ).fetchall()
        except sqlite3.Error as error:
            st.error(f"Could not search the database: {error}")
        else:
            record_groups = (
                ("Women", woman_rows),
                ("Fertility Assessments", assessment_rows),
                ("Investigations", investigation_rows),
                ("Appointments", appointment_rows),
            )
            total_matches = sum(len(rows) for _, rows in record_groups)
            summary_counts = (
                ("Women found", len(woman_rows)),
                ("Fertility assessments found", len(assessment_rows)),
                ("Investigations found", len(investigation_rows)),
                ("Appointments found", len(appointment_rows)),
            )
            summary_columns = st.columns(4)
            for column, (label, count) in zip(summary_columns, summary_counts):
                column.markdown(
                    f"""
                    <div class="search-count-card">
                        <div class="search-count-label">{label}</div>
                        <div class="search-count-value">{count}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            st.caption(
                "Counts represent matching database records in each category, "
                "not unique women."
            )

            if total_matches == 0:
                st.info(
                    f"No records matched '{search_text}'. Try another Woman ID, "
                    "name, contact number or record ID."
                )

            for section_title, rows in record_groups:
                st.markdown(f"#### {section_title}")
                if rows:
                    st.dataframe(
                        pd.DataFrame([dict(row) for row in rows]),
                        hide_index=True,
                        use_container_width=True,
                    )
                else:
                    st.caption(f"No matching {section_title.lower()} found.")

st.markdown(
    """
    <style>
    .app-footer {
        margin-top: 2.5rem;
        padding: 0.9rem 0 0.35rem;
        border-top: 1px solid #D9E1E5;
        color: #70808A;
        font-size: 0.78rem;
        text-align: center;
    }
    </style>
    <div class="app-footer">
        Conceptualised and developed by Roseline Nuwarinda · 2026
    </div>
    """,
    unsafe_allow_html=True,
)
