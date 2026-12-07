"""Basic Streamlit interface for the fertility management system."""

import sqlite3
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman
from services.database import DatabaseManager
from services.data_quality_checker import DataQualityChecker
from services.journey_tracker import JourneyTracker
from services.migrations import (
    _classify_synthetic_demo_women,
    migrate_database,
)
from services.demo_data_generator import generate_demo_women
from services.demo_assessment_generator import generate_demo_assessments
from services.demo_appointment_generator import generate_demo_appointments
from services.demo_investigation_generator import generate_demo_investigations
from services.report_generator import ReportGenerator


st.set_page_config(
    page_title="Fertility Care Management and Public Health Monitoring System",
    layout="wide",
)


@st.cache_resource
def initialize_database() -> DatabaseManager:
    """Create and initialize the shared database manager."""
    database_manager = DatabaseManager()
    database_manager.initialize_database()
    migrate_database(database_manager)

    try:
        enable_demo_data = st.secrets.get("ENABLE_DEMO_DATA", False)
    except StreamlitSecretNotFoundError:
        enable_demo_data = False

    if enable_demo_data:
        generate_demo_women(database_manager)
        generate_demo_assessments(database_manager)
        generate_demo_appointments(database_manager)
        generate_demo_investigations(database_manager)

        with database_manager.connection() as connection:
            _classify_synthetic_demo_women(connection)

        with database_manager.connection() as connection:
            origin_counts = connection.execute(
                "SELECT data_origin, COUNT(*) FROM women GROUP BY data_origin"
            ).fetchall()

        st.sidebar.write("Temporary cloud database check")
        st.sidebar.write({
            "demo_seeding_enabled": enable_demo_data,
            "women_by_data_origin": {
                origin: count for origin, count in origin_counts
            },
        })

    return database_manager



database_manager = initialize_database()


def _add_investigation_entry_row() -> None:
    """Append a stable row ID for the investigation entry form."""
    row_ids = st.session_state["investigation_entry_row_ids"]
    next_row_id = st.session_state["investigation_entry_next_row_id"]
    st.session_state["investigation_entry_row_ids"] = [
        *row_ids,
        next_row_id,
    ]
    st.session_state["investigation_entry_next_row_id"] = next_row_id + 1


def _remove_investigation_entry_row(row_id: int) -> None:
    """Remove one investigation row while retaining at least one row."""
    row_ids = st.session_state["investigation_entry_row_ids"]
    if len(row_ids) > 1 and row_id in row_ids:
        st.session_state["investigation_entry_row_ids"] = [
            existing_id for existing_id in row_ids if existing_id != row_id
        ]


_PUBLIC_HEALTH_ORIGIN_OPTIONS = {
    "Synthetic demonstration records": "synthetic_demo",
    "Operational records": "operational",
    "Unclassified records": "unclassified",
    "All records": None,
}


def _render_public_health_filters(
    key_prefix: str,
) -> tuple[str, str | None, date | None, date | None]:
    """Render origin and optional service-date filters."""
    origin_label = st.selectbox(
        "Data origin",
        options=list(_PUBLIC_HEALTH_ORIGIN_OPTIONS),
        index=3,
        key=f"{key_prefix}_public_health_origin",
    )
    date_columns = st.columns(2)
    with date_columns[0]:
        activity_start = st.date_input(
            "Service activity from (optional)",
            value=None,
            key=f"{key_prefix}_public_health_activity_start",
        )
    with date_columns[1]:
        activity_end = st.date_input(
            "Service activity through (optional)",
            value=None,
            key=f"{key_prefix}_public_health_activity_end",
        )
    return (
        origin_label,
        _PUBLIC_HEALTH_ORIGIN_OPTIONS[origin_label],
        activity_start,
        activity_end,
    )


def _public_health_where(
    data_origin: str | None,
    activity_start: date | None,
    activity_end: date | None,
    date_expression: str | None = None,
) -> tuple[str, tuple[str, ...]]:
    """Build a parameterized filter using fixed internal SQL expressions."""
    conditions = []
    parameters = []
    if data_origin is not None:
        conditions.append("w.data_origin = ?")
        parameters.append(data_origin)
    if date_expression is not None and activity_start is not None:
        conditions.append(f"{date_expression} >= ?")
        parameters.append(activity_start.isoformat())
    if date_expression is not None and activity_end is not None:
        conditions.append(f"{date_expression} <= ?")
        parameters.append(activity_end.isoformat())
    return " AND ".join(conditions) or "1 = 1", tuple(parameters)


def _load_public_health_aggregates(
    connection: sqlite3.Connection,
    data_origin: str | None,
    activity_start: date | None,
    activity_end: date | None,
) -> dict[str, int | dict[str, int]]:
    """Load origin-aware aggregate counts without selecting patient details."""
    women_where, women_parameters = _public_health_where(
        data_origin, None, None
    )
    women_count = connection.execute(
        f"SELECT COUNT(*) FROM women AS w WHERE {women_where}",
        women_parameters,
    ).fetchone()[0]

    assessment_where, assessment_parameters = _public_health_where(
        data_origin,
        activity_start,
        activity_end,
        "a.assessment_date",
    )
    assessment_rows = connection.execute(
        f"""
        SELECT a.status, COUNT(*) AS record_count
        FROM assessments AS a
        JOIN women AS w ON w.person_id = a.person_id
        WHERE {assessment_where}
        GROUP BY a.status
        """,
        assessment_parameters,
    ).fetchall()

    investigation_where, investigation_parameters = _public_health_where(
        data_origin,
        activity_start,
        activity_end,
        "i.investigation_date",
    )
    investigation_rows = connection.execute(
        f"""
        SELECT i.status, COUNT(*) AS record_count
        FROM investigations AS i
        JOIN assessments AS a ON a.assessment_id = i.assessment_id
        JOIN women AS w ON w.person_id = a.person_id
        WHERE {investigation_where}
        GROUP BY i.status
        """,
        investigation_parameters,
    ).fetchall()
    result_documentation = connection.execute(
        f"""
        SELECT
            COALESCE(
                SUM(CASE WHEN TRIM(COALESCE(i.result, '')) <> '' THEN 1 ELSE 0 END),
                0
            ) AS with_results,
            COALESCE(
                SUM(CASE WHEN TRIM(COALESCE(i.result, '')) = '' THEN 1 ELSE 0 END),
                0
            ) AS without_results
        FROM investigations AS i
        JOIN assessments AS a ON a.assessment_id = i.assessment_id
        JOIN women AS w ON w.person_id = a.person_id
        WHERE {investigation_where} AND i.status = 'completed'
        """,
        investigation_parameters,
    ).fetchone()

    appointment_where, appointment_parameters = _public_health_where(
        data_origin,
        activity_start,
        activity_end,
        "ap.appointment_date",
    )
    appointment_rows = connection.execute(
        f"""
        SELECT ap.status, COUNT(*) AS record_count
        FROM appointments AS ap
        JOIN women AS w ON w.person_id = ap.person_id
        WHERE {appointment_where}
        GROUP BY ap.status
        """,
        appointment_parameters,
    ).fetchall()

    origin_where, origin_parameters = _public_health_where(
        data_origin, None, None
    )
    unrecorded_date_counts = {
        "assessments": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM assessments AS a
            JOIN women AS w ON w.person_id = a.person_id
            WHERE {origin_where} AND a.assessment_date IS NULL
            """,
            origin_parameters,
        ).fetchone()[0],
        "investigations": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM investigations AS i
            JOIN assessments AS a ON a.assessment_id = i.assessment_id
            JOIN women AS w ON w.person_id = a.person_id
            WHERE {origin_where} AND i.investigation_date IS NULL
            """,
            origin_parameters,
        ).fetchone()[0],
        "appointments": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM appointments AS ap
            JOIN women AS w ON w.person_id = ap.person_id
            WHERE {origin_where} AND ap.appointment_date IS NULL
            """,
            origin_parameters,
        ).fetchone()[0],
    }
    unrecorded_date_denominators = {
        "assessments": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM assessments AS a
            JOIN women AS w ON w.person_id = a.person_id
            WHERE {origin_where}
            """,
            origin_parameters,
        ).fetchone()[0],
        "investigations": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM investigations AS i
            JOIN assessments AS a ON a.assessment_id = i.assessment_id
            JOIN women AS w ON w.person_id = a.person_id
            WHERE {origin_where}
            """,
            origin_parameters,
        ).fetchone()[0],
        "appointments": connection.execute(
            f"""
            SELECT COUNT(*)
            FROM appointments AS ap
            JOIN women AS w ON w.person_id = ap.person_id
            WHERE {origin_where}
            """,
            origin_parameters,
        ).fetchone()[0],
    }

    return {
        "women_count": int(women_count),
        "assessment_status_counts": {
            row["status"]: int(row["record_count"])
            for row in assessment_rows
        },
        "investigation_status_counts": {
            row["status"]: int(row["record_count"])
            for row in investigation_rows
        },
        "appointment_status_counts": {
            row["status"]: int(row["record_count"])
            for row in appointment_rows
        },
        "completed_investigations_with_results": int(
            result_documentation["with_results"]
        ),
        "completed_investigations_without_results": int(
            result_documentation["without_results"]
        ),
        "unrecorded_date_counts": {
            record_type: int(count)
            for record_type, count in unrecorded_date_counts.items()
        },
        "unrecorded_date_denominators": {
            record_type: int(count)
            for record_type, count in unrecorded_date_denominators.items()
        },
    }


st.title("Fertility Care Management and Public Health Monitoring System")
st.write(
    "Manage individual fertility care records and monitor aggregate service "
    "activity, documentation and administrative follow-up."
)

section_descriptions = {
    "Dashboard": "Review aggregate service activity and individual care coordination.",
    "Woman Registration": "Register a fictional woman profile for demonstration purposes.",
    "Fertility Assessments": "Register an assessment for a woman already in the system.",
    "Investigations": "This section will display investigation records and their recorded results.",
    "Appointments": "This section will display appointments and outstanding follow-ups.",
    "Reports": (
        "Review individual summaries, follow-ups and aggregate "
        "public health activity."
    ),
    "Data Quality": "Review data-quality errors and warnings across saved records.",
    "Search Records": "Search saved women, assessments, investigations and appointments.",
    "Visualisations": "Explore aggregate charts based on saved system records.",
    "Journey Tracker": "Review a woman's linked administrative record history.",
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
    "Visualisations": "▥",
    "Journey Tracker": "↗",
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
                <div class="dashboard-kicker">
                    Care management · public health monitoring
                </div>
                <div class="dashboard-hero-title">
                    Fertility Care Management and Public Health Monitoring System
                </div>
                <div class="dashboard-hero-copy">
                    Monitor aggregate service activity and current documentation,
                    alongside individual care coordination.
                </div>
            </div>
            <div class="demo-badge">FILTER AGGREGATES BY DATA ORIGIN</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.subheader("Public health monitoring (aggregate)")
    st.caption(
        "Aggregate counts contain no patient names or record IDs. Service-date "
        "filters use assessment_date, investigation_date and appointment_date; "
        "these are not registration, result-entry or attendance dates. Women "
        "represented is not date-filtered because registration dates are not stored."
    )
    (
        dashboard_origin_label,
        dashboard_data_origin,
        dashboard_activity_start,
        dashboard_activity_end,
    ) = _render_public_health_filters("dashboard")
    dashboard_date_range_invalid = (
        dashboard_activity_start is not None
        and dashboard_activity_end is not None
        and dashboard_activity_start > dashboard_activity_end
    )
    if dashboard_date_range_invalid:
        st.error("The service activity start date must not be after the end date.")
    else:
        try:
            with database_manager.connection() as connection:
                public_health_metrics = _load_public_health_aggregates(
                    connection,
                    dashboard_data_origin,
                    dashboard_activity_start,
                    dashboard_activity_end,
                )
        except sqlite3.Error as error:
            st.error(
                f"Could not load aggregate public health data: {error}"
            )
        else:
            st.caption(
                f"Data origin: {dashboard_origin_label}. "
                "Records with an unrecorded service date are included when no "
                "date filter is selected and excluded when a date filter is active."
            )
            st.caption(
                "Women represented is an all-time count for the selected origin; "
                "it is independent of the service activity date filter."
            )
            assessment_counts = public_health_metrics[
                "assessment_status_counts"
            ]
            investigation_counts = public_health_metrics[
                "investigation_status_counts"
            ]
            appointment_counts = public_health_metrics[
                "appointment_status_counts"
            ]
            if not isinstance(assessment_counts, dict) or not isinstance(
                investigation_counts, dict
            ) or not isinstance(appointment_counts, dict):
                raise TypeError("Aggregate status counts have an invalid shape.")

            aggregate_totals = (
                ("Women represented", public_health_metrics["women_count"]),
                ("Assessments recorded", sum(assessment_counts.values())),
                ("Investigations recorded", sum(investigation_counts.values())),
                ("Appointments recorded", sum(appointment_counts.values())),
            )
            aggregate_columns = st.columns(4)
            for column, (label, value) in zip(
                aggregate_columns, aggregate_totals
            ):
                column.metric(label, value)

            status_columns = st.columns(3)
            status_distributions = (
                (
                    "Assessment status distribution",
                    (
                        "open",
                        "in_progress",
                        "completed",
                        "follow_up_required",
                        "cancelled",
                    ),
                    assessment_counts,
                ),
                (
                    "Investigation status distribution",
                    ("requested", "pending", "completed", "cancelled"),
                    investigation_counts,
                ),
                (
                    "Appointment status distribution",
                    (
                        "scheduled",
                        "confirmed",
                        "completed",
                        "cancelled",
                        "missed",
                        "rescheduled",
                    ),
                    appointment_counts,
                ),
            )
            for column, (title, statuses, counts) in zip(
                status_columns, status_distributions
            ):
                with column:
                    st.markdown(f"#### {title}")
                    if not counts:
                        st.caption("No records in this selection (zero).")
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Status": status.replace("_", " ").title(),
                                    "Records": counts.get(status, 0),
                                }
                                for status in statuses
                            ]
                        ),
                        hide_index=True,
                        use_container_width=True,
                    )

            completed_with_results = public_health_metrics[
                "completed_investigations_with_results"
            ]
            completed_without_results = public_health_metrics[
                "completed_investigations_without_results"
            ]
            if not isinstance(completed_with_results, int) or not isinstance(
                completed_without_results, int
            ):
                raise TypeError("Aggregate result counts have an invalid shape.")
            completed_investigation_denominator = (
                completed_with_results + completed_without_results
            )
            if completed_investigation_denominator:
                with_results_rate = (
                    completed_with_results
                    / completed_investigation_denominator
                )
                without_results_rate = (
                    completed_without_results
                    / completed_investigation_denominator
                )
            result_columns = st.columns(2)
            with result_columns[0]:
                st.metric(
                    "Completed investigations with documented results",
                    completed_with_results,
                )
                if completed_investigation_denominator:
                    st.caption(
                        f"{completed_with_results} of "
                        f"{completed_investigation_denominator} completed "
                        "investigations in this selection "
                        f"({with_results_rate:.1%})."
                    )
                else:
                    st.caption(
                        "Proportion unavailable: no completed investigations "
                        "in this selection (count is zero)."
                    )
            with result_columns[1]:
                st.metric(
                    "Completed investigations without documented results",
                    completed_without_results,
                )
                if completed_investigation_denominator:
                    st.caption(
                        f"{completed_without_results} of "
                        f"{completed_investigation_denominator} completed "
                        "investigations in this selection "
                        f"({without_results_rate:.1%})."
                    )
                else:
                    st.caption(
                        "Proportion unavailable: no completed investigations "
                        "in this selection (count is zero)."
                    )
            st.caption(
                "Result documentation is a measure of current saved record "
                "status, not a historical result-entry rate. Missing results "
                "are documentation gaps, not clinical findings."
            )

            follow_up_total = sum(
                investigation_counts.get(status, 0)
                for status in ("requested", "pending")
            )
            follow_up_columns = st.columns(2)
            follow_up_columns[0].metric(
                "Outstanding requested or pending investigations",
                follow_up_total,
            )
            follow_up_columns[1].metric(
                "Missed appointments",
                appointment_counts.get("missed", 0),
            )
            unrecorded_date_counts = public_health_metrics[
                "unrecorded_date_counts"
            ]
            unrecorded_date_denominators = public_health_metrics[
                "unrecorded_date_denominators"
            ]
            if not isinstance(unrecorded_date_counts, dict) or not isinstance(
                unrecorded_date_denominators, dict
            ):
                raise TypeError("Unrecorded date aggregates have an invalid shape.")
            st.caption(
                "Records with no stored service date (all records for the "
                "selected origin, regardless of the active date filter): "
                f"assessments {unrecorded_date_counts.get('assessments', 0)}, "
                f"investigations {unrecorded_date_counts.get('investigations', 0)}, "
                f"appointments {unrecorded_date_counts.get('appointments', 0)}."
            )
            st.subheader("Service Gaps and Management Attention")
            st.caption(
                "These are administrative review prompts based on aggregate "
                "records, not clinical findings. Missing-date counts use all "
                "records for the selected origin, not only the selected period. "
                "Facility attribution is unavailable because records are not "
                "linked to facilities."
            )
            service_gap_findings = (
                ReportGenerator.generate_service_gap_findings(
                    assessment_status_counts=assessment_counts,
                    investigation_status_counts=investigation_counts,
                    appointment_status_counts=appointment_counts,
                    completed_investigations_with_results=(
                        completed_with_results
                    ),
                    completed_investigations_without_results=(
                        completed_without_results
                    ),
                    unrecorded_date_counts=unrecorded_date_counts,
                    unrecorded_date_denominators=(
                        unrecorded_date_denominators
                    ),
                )
            )
            st.dataframe(
                pd.DataFrame(service_gap_findings),
                hide_index=True,
                use_container_width=True,
            )

    st.divider()
    st.subheader("Care coordination snapshot (all data origins)")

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
        date_of_birth = st.date_input(
            "Date of birth",
            value=None,
            min_value=date(1950, 1, 1),
            max_value=date.today(),
        )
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

            if "investigation_entry_row_ids" not in st.session_state:
                st.session_state["investigation_entry_row_ids"] = [0, 1]
                st.session_state["investigation_entry_next_row_id"] = 2

            investigation_entries = []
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
                    "Add entry rows as needed. All investigations will be "
                    "saved together for the selected assessment."
                )
                for row_number, row_id in enumerate(
                    st.session_state["investigation_entry_row_ids"],
                    start=1,
                ):
                    st.caption(f"Investigation row {row_number}")
                    row_columns = st.columns(
                        [1.05, 1.35, 1.3, 1.0, 1.35, 0.8]
                    )
                    with row_columns[0]:
                        investigation_id = st.text_input(
                            "Investigation ID",
                            key=f"investigation_entry_id_{row_id}",
                        )
                    with row_columns[1]:
                        investigation_name = st.text_input(
                            "Investigation name",
                            key=f"investigation_entry_name_{row_id}",
                        )
                    with row_columns[2]:
                        investigation_date = st.date_input(
                            "Date (optional)",
                            value=None,
                            key=f"investigation_entry_date_{row_id}",
                        )
                    with row_columns[3]:
                        investigation_status = st.selectbox(
                            "Status",
                            options=[
                                "requested",
                                "pending",
                                "completed",
                                "cancelled",
                            ],
                            key=f"investigation_entry_status_{row_id}",
                        )
                    with row_columns[4]:
                        investigation_result = st.text_input(
                            "Recorded result (optional)",
                            key=f"investigation_entry_result_{row_id}",
                        )
                    with row_columns[5]:
                        st.form_submit_button(
                            "Remove",
                            key=f"remove_investigation_entry_{row_id}",
                            help=f"Remove investigation row {row_number}",
                            disabled=(
                                len(
                                    st.session_state[
                                        "investigation_entry_row_ids"
                                    ]
                                )
                                == 1
                            ),
                            on_click=_remove_investigation_entry_row,
                            args=(row_id,),
                        )

                    investigation_entries.append(
                        {
                            "investigation_id": investigation_id,
                            "investigation_name": investigation_name,
                            "investigation_date": investigation_date,
                            "status": investigation_status,
                            "result": investigation_result,
                        }
                    )

                action_columns = st.columns([1, 2])
                with action_columns[0]:
                    st.form_submit_button(
                        "Add investigation",
                        key="add_investigation_entry",
                        on_click=_add_investigation_entry_row,
                    )
                with action_columns[1]:
                    investigation_submitted = st.form_submit_button(
                        "Register all investigations"
                    )

            if investigation_submitted:
                submitted_rows = investigation_entries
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
        (
            individual_tab,
            all_assessments_tab,
            follow_ups_tab,
            aggregate_public_health_tab,
        ) = st.tabs(
            [
                "Individual assessment",
                "All assessments",
                "Outstanding follow-ups",
                "Facility Service Review",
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

        with aggregate_public_health_tab:
            st.subheader("Facility Service Review")
            st.caption(
                "This report contains aggregate counts only. It does not show "
                "patient names or record IDs. Result documentation reflects "
                "current saved status, not a historical result-entry rate. "
                "Records are not linked to facilities, so the review is "
                "system-level rather than facility-specific."
            )
            (
                report_origin_label,
                report_data_origin,
                report_activity_start,
                report_activity_end,
            ) = _render_public_health_filters("reports")
            report_date_range_invalid = (
                report_activity_start is not None
                and report_activity_end is not None
                and report_activity_start > report_activity_end
            )
            if report_date_range_invalid:
                st.error(
                    "The service activity start date must not be after the end date."
                )
            else:
                try:
                    with database_manager.connection() as connection:
                        public_health_metrics = _load_public_health_aggregates(
                            connection,
                            report_data_origin,
                            report_activity_start,
                            report_activity_end,
                        )
                except sqlite3.Error as error:
                    st.error(
                        f"Could not load aggregate report data: {error}"
                    )
                else:
                    aggregate_report = (
                        ReportGenerator.generate_aggregate_public_health_report(
                            data_origin_label=report_origin_label,
                            women_count=public_health_metrics["women_count"],
                            assessment_status_counts=public_health_metrics[
                                "assessment_status_counts"
                            ],
                            investigation_status_counts=public_health_metrics[
                                "investigation_status_counts"
                            ],
                            appointment_status_counts=public_health_metrics[
                                "appointment_status_counts"
                            ],
                            completed_investigations_with_results=(
                                public_health_metrics[
                                    "completed_investigations_with_results"
                                ]
                            ),
                            completed_investigations_without_results=(
                                public_health_metrics[
                                    "completed_investigations_without_results"
                                ]
                            ),
                            unrecorded_date_counts=public_health_metrics[
                                "unrecorded_date_counts"
                            ],
                            unrecorded_date_denominators=public_health_metrics[
                                "unrecorded_date_denominators"
                            ],
                            activity_start=report_activity_start,
                            activity_end=report_activity_end,
                        )
                    )
                    st.text_area(
                        "Facility Service Review",
                        value=aggregate_report,
                        height=520,
                        disabled=True,
                        key="aggregate_public_health_report_text",
                    )
                    st.download_button(
                        "Download Facility Service Review",
                        data=aggregate_report.encode("utf-8"),
                        file_name="facility_service_review.txt",
                        mime="text/plain",
                        key="download_facility_service_review",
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

if selected_section == "Journey Tracker":
    st.markdown(
        """
        <style>
        :root {
            --journey-deep-teal: #123B50;
            --journey-turquoise: #28A6A1;
            --journey-mint: #DCEFEB;
            --journey-gold: #E9B872;
            --journey-soft-grey: #F5F7FA;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--journey-soft-grey);
        }
        .journey-hero {
            padding: 1.35rem 1.65rem;
            margin: 0.5rem 0 1.2rem 0;
            border-radius: 16px;
            border-bottom: 4px solid var(--journey-gold);
            color: #FFFFFF;
            background: linear-gradient(
                115deg,
                var(--journey-deep-teal) 0%,
                var(--journey-turquoise) 100%
            );
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .journey-hero-kicker {
            color: var(--journey-mint);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
        }
        .journey-hero-title {
            margin-top: 0.25rem;
            font-size: 1.55rem;
            font-weight: 700;
        }
        .journey-hero-copy {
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
        <div class="journey-hero">
            <div class="journey-hero-kicker">Administrative record history</div>
            <div class="journey-hero-title">
                Fertility Assessment Journey Tracker
            </div>
            <div class="journey-hero-copy">
                Review linked assessments, investigations, results,
                appointments and outstanding administrative follow-ups.
                This view does not infer clinical progress or recommend care.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    def parse_journey_date(value, field_name, record_id):
        if value is None:
            return None
        try:
            parsed_date = date.fromisoformat(value)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{field_name} for record '{record_id}' is not a valid date."
            ) from error
        if parsed_date.isoformat() != value:
            raise ValueError(
                f"{field_name} for record '{record_id}' is not in "
                "YYYY-MM-DD format."
            )
        return parsed_date

    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id, full_name, date_of_birth, contact_number
                FROM women
                ORDER BY full_name, person_id
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load women for the journey tracker: {error}")
    else:
        women_by_id = {}
        reconstruction_errors = []
        for row in woman_rows:
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=parse_journey_date(
                        row["date_of_birth"],
                        "Date of birth",
                        row["person_id"],
                    ),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                reconstruction_errors.append(
                    f"Woman ID '{row['person_id']}' could not be loaded: {error}"
                )
            else:
                women_by_id[woman.person_id] = woman

        if reconstruction_errors:
            st.warning(
                f"{len(reconstruction_errors)} woman record(s) could not be "
                "loaded for selection."
            )
            with st.expander("View woman records that could not be loaded"):
                for message in reconstruction_errors:
                    st.write(f"- {message}")

        if not woman_rows:
            st.info(
                "No women are registered yet. Register a fictional woman "
                "before viewing a journey."
            )
        elif not women_by_id:
            st.error("No valid woman records are available for the journey tracker.")
        else:
            selected_person_id = st.selectbox(
                "Select a woman",
                options=list(women_by_id),
                format_func=lambda person_id: (
                    f"{women_by_id[person_id].full_name} "
                    f"(Woman ID: {person_id})"
                ),
                key="journey_tracker_person_id",
            )
            selected_woman = women_by_id[selected_person_id]
            st.subheader(selected_woman.full_name)
            st.caption(f"Woman ID: {selected_woman.person_id}")

            try:
                with database_manager.connection() as connection:
                    assessment_rows = connection.execute(
                        """
                        SELECT assessment_id, person_id, assessment_date, status, notes
                        FROM assessments
                        WHERE person_id = ?
                        ORDER BY assessment_date, assessment_id
                        """,
                        (selected_person_id,),
                    ).fetchall()
                    investigation_rows = connection.execute(
                        """
                        SELECT
                            i.investigation_id,
                            i.assessment_id,
                            i.investigation_name,
                            i.investigation_date,
                            i.status,
                            i.result
                        FROM investigations AS i
                        JOIN assessments AS a
                            ON a.assessment_id = i.assessment_id
                        WHERE a.person_id = ?
                        ORDER BY i.investigation_date, i.investigation_id
                        """,
                        (selected_person_id,),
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
                        WHERE person_id = ?
                        ORDER BY appointment_date, appointment_id
                        """,
                        (selected_person_id,),
                    ).fetchall()
            except sqlite3.Error as error:
                st.error(f"Could not load this woman's journey records: {error}")
            else:
                assessments = []
                assessments_by_id = {}
                for row in assessment_rows:
                    try:
                        assessment = FertilityAssessment(
                            assessment_id=row["assessment_id"],
                            woman=selected_woman,
                            assessment_date=parse_journey_date(
                                row["assessment_date"],
                                "Assessment date",
                                row["assessment_id"],
                            ),
                            status=row["status"],
                            notes=row["notes"],
                        )
                    except (TypeError, ValueError) as error:
                        reconstruction_errors.append(
                            f"Assessment ID '{row['assessment_id']}' could not "
                            f"be loaded: {error}"
                        )
                    else:
                        assessments.append(assessment)
                        assessments_by_id[assessment.assessment_id] = assessment

                investigations = []
                for row in investigation_rows:
                    assessment = assessments_by_id.get(row["assessment_id"])
                    if assessment is None:
                        reconstruction_errors.append(
                            f"Investigation ID '{row['investigation_id']}' was "
                            "omitted because its assessment could not be loaded."
                        )
                        continue
                    try:
                        investigation = Investigation(
                            investigation_id=row["investigation_id"],
                            assessment=assessment,
                            investigation_name=row["investigation_name"],
                            investigation_date=parse_journey_date(
                                row["investigation_date"],
                                "Investigation date",
                                row["investigation_id"],
                            ),
                            status=row["status"],
                            result=row["result"],
                        )
                    except (TypeError, ValueError) as error:
                        reconstruction_errors.append(
                            f"Investigation ID '{row['investigation_id']}' "
                            f"could not be loaded: {error}"
                        )
                    else:
                        investigations.append(investigation)

                appointments = []
                for row in appointment_rows:
                    assessment = None
                    if row["assessment_id"] is not None:
                        assessment = assessments_by_id.get(row["assessment_id"])
                        if assessment is None:
                            reconstruction_errors.append(
                                f"Appointment ID '{row['appointment_id']}' was "
                                "omitted because its assessment could not be loaded."
                            )
                            continue
                    try:
                        appointment = Appointment(
                            appointment_id=row["appointment_id"],
                            woman=selected_woman,
                            purpose=row["purpose"],
                            assessment=assessment,
                            appointment_date=parse_journey_date(
                                row["appointment_date"],
                                "Appointment date",
                                row["appointment_id"],
                            ),
                            status=row["status"],
                            notes=row["notes"],
                        )
                    except (TypeError, ValueError) as error:
                        reconstruction_errors.append(
                            f"Appointment ID '{row['appointment_id']}' could "
                            f"not be loaded: {error}"
                        )
                    else:
                        appointments.append(appointment)

                if reconstruction_errors:
                    st.warning(
                        f"{len(reconstruction_errors)} record(s) could not be "
                        "included in this journey."
                    )
                    with st.expander("View journey records that could not be loaded"):
                        for message in reconstruction_errors:
                            st.write(f"- {message}")

                journey_tracker = JourneyTracker(
                    selected_woman,
                    assessments=assessments,
                    investigations=investigations,
                    appointments=appointments,
                )
                outstanding_follow_ups = (
                    journey_tracker.get_outstanding_follow_ups()
                )
                metric_columns = st.columns(4)
                metric_columns[0].metric("Assessments", len(assessments))
                metric_columns[1].metric("Investigations", len(investigations))
                metric_columns[2].metric("Appointments", len(appointments))
                metric_columns[3].metric(
                    "Outstanding follow-ups",
                    len(outstanding_follow_ups),
                )

                unrecorded_stages = journey_tracker.get_unrecorded_stages()
                with st.expander("Record coverage", expanded=bool(unrecorded_stages)):
                    st.caption(
                        "A stage without a saved record is informational only; "
                        "the system does not assume every woman must have every "
                        "record type."
                    )
                    if unrecorded_stages:
                        for stage in unrecorded_stages:
                            st.info(f"No {stage.lower()} record is currently on file.")
                    else:
                        st.success(
                            "Assessment, investigation and appointment records "
                            "are present for this woman."
                        )

                st.subheader("Chronological record timeline")
                st.caption(
                    "Registration dates, result-entry dates and actual "
                    "appointment outcome dates are not stored. Such events "
                    "are labelled as undated rather than assigned an inferred "
                    "date."
                )
                timeline_rows = [
                    {
                        "Date": (
                            event.event_date.isoformat()
                            if event.event_date is not None
                            else "Not recorded"
                        ),
                        "Date basis": event.date_label,
                        "Event": event.title,
                        "Record type": event.record_type,
                        "Record ID": event.record_id,
                        "Status": event.status,
                        "Details": event.details,
                    }
                    for event in journey_tracker.get_timeline()
                ]
                st.dataframe(
                    pd.DataFrame(timeline_rows),
                    hide_index=True,
                    use_container_width=True,
                )

                st.subheader("Inspect linked records")
                assessment_tab, investigation_tab, appointment_tab = st.tabs(
                    ["Assessments", "Investigations", "Appointments"]
                )
                with assessment_tab:
                    if assessments:
                        st.dataframe(
                            pd.DataFrame(
                                [
                                    {
                                        "Assessment ID": assessment.assessment_id,
                                        "Assessment date": assessment.assessment_date.isoformat(),
                                        "Status": assessment.status,
                                        "Notes": assessment.notes,
                                    }
                                    for assessment in assessments
                                ]
                            ),
                            hide_index=True,
                            use_container_width=True,
                        )
                    else:
                        st.info(
                            "No assessment records are linked to this woman yet."
                        )

                with investigation_tab:
                    if investigations:
                        st.dataframe(
                            pd.DataFrame(
                                [
                                    {
                                        "Investigation ID": investigation.investigation_id,
                                        "Assessment ID": investigation.assessment.assessment_id,
                                        "Investigation": investigation.investigation_name,
                                        "Investigation date": (
                                            investigation.investigation_date.isoformat()
                                            if investigation.investigation_date
                                            is not None
                                            else "Not set"
                                        ),
                                        "Status": investigation.status,
                                        "Recorded result": investigation.result,
                                    }
                                    for investigation in investigations
                                ]
                            ),
                            hide_index=True,
                            use_container_width=True,
                        )
                    else:
                        st.info(
                            "No investigation records are linked to this woman yet."
                        )

                with appointment_tab:
                    if appointments:
                        st.dataframe(
                            pd.DataFrame(
                                [
                                    {
                                        "Appointment ID": appointment.appointment_id,
                                        "Assessment ID": (
                                            appointment.assessment.assessment_id
                                            if appointment.assessment is not None
                                            else "Not linked"
                                        ),
                                        "Purpose": appointment.purpose,
                                        "Scheduled date": (
                                            appointment.appointment_date.isoformat()
                                            if appointment.appointment_date
                                            is not None
                                            else "Not set"
                                        ),
                                        "Status": appointment.status,
                                        "Notes": appointment.notes,
                                    }
                                    for appointment in appointments
                                ]
                            ),
                            hide_index=True,
                            use_container_width=True,
                        )
                    else:
                        st.info(
                            "No appointment records are linked to this woman yet."
                        )

                st.subheader("Outstanding administrative follow-ups")
                if outstanding_follow_ups:
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Record type": follow_up.record_type,
                                    "Record ID": follow_up.record_id,
                                    "Date": (
                                        follow_up.event_date.isoformat()
                                        if follow_up.event_date is not None
                                        else "Not set"
                                    ),
                                    "Date basis": follow_up.date_label,
                                    "Status": follow_up.status,
                                    "Details": follow_up.details,
                                }
                                for follow_up in outstanding_follow_ups
                            ]
                        ),
                        hide_index=True,
                        use_container_width=True,
                    )
                else:
                    st.success(
                        "No outstanding administrative follow-ups were found."
                    )

if selected_section == "Visualisations":
    st.markdown(
        """
        <style>
        :root {
            --viz-deep-teal: #123B50;
            --viz-turquoise: #28A6A1;
            --viz-mint: #DCEFEB;
            --viz-gold: #E9B872;
            --viz-soft-grey: #F5F7FA;
        }
        [data-testid="stAppViewContainer"] {
            background: var(--viz-soft-grey);
        }
        .visualisations-hero {
            padding: 1.35rem 1.65rem;
            margin: 0.5rem 0 1.2rem 0;
            border-radius: 16px;
            border-bottom: 4px solid var(--viz-gold);
            color: #FFFFFF;
            background: linear-gradient(
                115deg,
                var(--viz-deep-teal) 0%,
                var(--viz-turquoise) 100%
            );
            box-shadow: 0 8px 24px rgba(18, 59, 80, 0.12);
        }
        .visualisations-hero-kicker {
            color: var(--viz-mint);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
        }
        .visualisations-hero-title {
            margin-top: 0.25rem;
            font-size: 1.55rem;
            font-weight: 700;
        }
        .visualisations-hero-copy {
            margin-top: 0.3rem;
            color: #E5F0F1;
            font-size: 0.96rem;
        }
        .visualisation-note {
            margin: 0.15rem 0 0.65rem;
            padding: 0.45rem 0.7rem;
            border-radius: 8px;
            background: var(--viz-mint);
            color: #365764;
            font-size: 0.86rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="visualisations-hero">
            <div class="visualisations-hero-kicker">Live records · interactive charts</div>
            <div class="visualisations-hero-title">Visualisations</div>
            <div class="visualisations-hero-copy">
                Explore saved system records by category. Charts show record
                counts only and do not provide clinical interpretation.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    visualisation_category = st.selectbox(
        "Choose a visualisation category",
        options=[
            "Overall system overview",
            "Woman records",
            "Fertility assessments",
            "Investigations",
            "Appointments",
        ],
        key="visualisations_category",
    )

    try:
        with database_manager.connection() as connection:
            woman_rows = connection.execute(
                """
                SELECT person_id
                FROM women
                """
            ).fetchall()
            assessment_rows = connection.execute(
                """
                SELECT assessment_id, assessment_date, status
                FROM assessments
                """
            ).fetchall()
            investigation_rows = connection.execute(
                """
                SELECT
                    investigation_id,
                    investigation_name,
                    investigation_date,
                    status
                FROM investigations
                """
            ).fetchall()
            appointment_rows = connection.execute(
                """
                SELECT appointment_id, appointment_date, status
                FROM appointments
                """
            ).fetchall()
    except sqlite3.Error as error:
        st.error(f"Could not load visualisation data from the database: {error}")
    else:
        chart_palette = [
            "#123B50",
            "#28A6A1",
            "#7BBFAE",
            "#E9B872",
            "#A8B4BA",
            "#6A9E9B",
        ]
        assessment_status_colors = {
            "open": "#28A6A1",
            "in_progress": "#123B50",
            "completed": "#7BBFAE",
            "follow_up_required": "#E9B872",
            "cancelled": "#A8B4BA",
        }
        investigation_status_colors = {
            "requested": "#E9B872",
            "pending": "#28A6A1",
            "completed": "#7BBFAE",
            "cancelled": "#A8B4BA",
        }
        appointment_status_colors = {
            "scheduled": "#28A6A1",
            "confirmed": "#123B50",
            "completed": "#7BBFAE",
            "cancelled": "#A8B4BA",
            "missed": "#E9B872",
            "rescheduled": "#6A9E9B",
        }

        def prepare_chart_records(rows, date_field):
            prepared_records = []
            missing_date_count = 0
            invalid_date_count = 0
            for source_row in rows:
                record = dict(source_row)
                raw_date = record[date_field]
                if raw_date is None or raw_date == "":
                    record["_chart_date"] = None
                    missing_date_count += 1
                else:
                    try:
                        parsed_date = date.fromisoformat(raw_date)
                        if parsed_date.isoformat() != raw_date:
                            raise ValueError(
                                "Date is not in exact YYYY-MM-DD format."
                            )
                    except (TypeError, ValueError):
                        record["_chart_date"] = None
                        invalid_date_count += 1
                    else:
                        record["_chart_date"] = parsed_date
                prepared_records.append(record)
            return prepared_records, missing_date_count, invalid_date_count

        assessment_records, missing_assessment_dates, invalid_assessment_dates = (
            prepare_chart_records(assessment_rows, "assessment_date")
        )
        investigation_records, missing_investigation_dates, invalid_investigation_dates = (
            prepare_chart_records(investigation_rows, "investigation_date")
        )
        appointment_records, missing_appointment_dates, invalid_appointment_dates = (
            prepare_chart_records(appointment_rows, "appointment_date")
        )

        def apply_date_filter(records, missing_count, invalid_count, label, key):
            valid_date_records = [
                record
                for record in records
                if record["_chart_date"] is not None
            ]
            if not valid_date_records:
                if missing_count or invalid_count:
                    st.info(
                        f"No usable {label.lower()} dates are available. "
                        "Non-time charts include all saved records; time-based "
                        "charts cannot be displayed."
                    )
                return records

            earliest_date = min(
                record["_chart_date"] for record in valid_date_records
            )
            latest_date = max(
                record["_chart_date"] for record in valid_date_records
            )
            selected_range = st.date_input(
                f"Filter {label.lower()} by date range",
                value=(earliest_date, latest_date),
                min_value=earliest_date,
                max_value=latest_date,
                key=key,
            )
            if isinstance(selected_range, (tuple, list)):
                range_start = selected_range[0] or earliest_date
                range_end = selected_range[1] or latest_date
            else:
                range_start = selected_range or earliest_date
                range_end = selected_range or latest_date
            if range_start > range_end:
                range_start, range_end = range_end, range_start

            if missing_count or invalid_count:
                excluded_count = missing_count + invalid_count
                st.caption(
                    f"{excluded_count} record(s) with missing or invalid dates "
                    "are excluded while a date filter is active."
                )
            st.caption(
                f"Showing records dated {range_start.isoformat()} through "
                f"{range_end.isoformat()}."
            )
            return [
                record
                for record in valid_date_records
                if range_start <= record["_chart_date"] <= range_end
            ]

        def style_figure(figure, title, height=380, left_margin=24):
            figure.update_layout(
                title={
                    "text": title,
                    "x": 0.02,
                    "xanchor": "left",
                    "font": {"size": 18},
                },
                height=height,
                autosize=True,
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                font=dict(
                    family="Arial, sans-serif",
                    size=13,
                    color="#203642",
                ),
                margin=dict(l=left_margin, r=24, t=62, b=32),
                hoverlabel=dict(
                    bgcolor="#FFFFFF",
                    font=dict(size=13, color="#203642"),
                ),
            )
            return figure

        def show_doughnut(records, category_field, title, color_map):
            if not records:
                st.info(f"No records are available for {title.lower()}.")
                return
            counts = (
                pd.DataFrame(records)
                .groupby(category_field)
                .size()
                .reset_index(name="Records")
            )
            if counts.empty:
                st.info(f"No categorized records are available for {title.lower()}.")
                return
            counts["Chart label"] = counts[category_field].map(
                lambda value: str(value).replace("_", " ").title()
            )
            display_colors = {
                row["Chart label"]: color_map.get(
                    row[category_field],
                    chart_palette[index % len(chart_palette)],
                )
                for index, (_, row) in enumerate(counts.iterrows())
            }
            figure = px.pie(
                counts,
                names="Chart label",
                values="Records",
                color="Chart label",
                hole=0.58,
                color_discrete_map=display_colors,
            )
            style_figure(figure, title, height=430)
            figure.update_layout(
                margin=dict(l=20, r=20, t=62, b=105),
                legend=dict(
                    title=dict(text=""),
                    orientation="h",
                    x=0.5,
                    xanchor="center",
                    y=-0.18,
                    yanchor="top",
                    font=dict(size=11),
                ),
            )
            figure.update_traces(
                textinfo="none",
                hovertemplate="%{label}: %{value} records "
                "(%{percent})<extra></extra>",
            )
            st.plotly_chart(
                figure,
                use_container_width=True,
                config={"displayModeBar": False},
            )

        def show_monthly_timeline(records, title):
            dated_records = [
                record
                for record in records
                if record["_chart_date"] is not None
            ]
            if not dated_records:
                st.info(f"No dated records are available for {title.lower()}.")
                return
            timeline = pd.DataFrame(
                {"Date": [record["_chart_date"] for record in dated_records]}
            )
            timeline["Month"] = (
                pd.to_datetime(timeline["Date"])
                .dt.to_period("M")
                .dt.to_timestamp()
            )
            monthly_counts = (
                timeline.groupby("Month")
                .size()
                .reset_index(name="Records")
            )
            figure = px.line(
                monthly_counts,
                x="Month",
                y="Records",
                markers=True,
            )
            style_figure(figure, title, height=380)
            figure.update_layout(showlegend=False)
            figure.update_xaxes(
                title_text="Month",
                tickformat="%b %Y",
                nticks=6,
                tickangle=-30,
                automargin=True,
                gridcolor="#E8EEF1",
            )
            figure.update_yaxes(
                title_text="Records",
                rangemode="tozero",
                tickformat=",d",
                nticks=6,
                gridcolor="#E8EEF1",
            )
            figure.update_traces(
                line=dict(color="#28A6A1", width=2.5),
                marker=dict(color="#123B50", size=7),
                hovertemplate="%{x|%B %Y}<br>Records: %{y}<extra></extra>",
            )
            st.plotly_chart(
                figure,
                use_container_width=True,
                config={"displayModeBar": False},
            )

        def show_investigation_type_chart(records):
            if not records:
                st.info("No investigations are available for the selected range.")
                return
            type_counts = (
                pd.DataFrame(records)
                .groupby("investigation_name")
                .size()
                .reset_index(name="Records")
                .sort_values("Records", ascending=True)
            )
            full_names = type_counts["investigation_name"].astype(str).tolist()
            short_names = [
                name if len(name) <= 38 else f"{name[:35]}..."
                for name in full_names
            ]
            chart_height = min(650, max(380, 130 + len(type_counts) * 30))
            left_margin = min(
                250,
                max(145, max((len(name) for name in short_names), default=0) * 6),
            )
            figure = px.bar(
                type_counts,
                x="Records",
                y="investigation_name",
                orientation="h",
                color_discrete_sequence=["#28A6A1"],
                labels={
                    "investigation_name": "Investigation name/type",
                    "Records": "Number of investigations",
                },
            )
            style_figure(
                figure,
                "Investigations by name/type",
                height=chart_height,
                left_margin=left_margin,
            )
            figure.update_layout(showlegend=False)
            figure.update_xaxes(
                title_text="Number of investigations",
                rangemode="tozero",
                tickformat=",d",
                nticks=6,
                gridcolor="#E8EEF1",
            )
            figure.update_yaxes(
                title_text=None,
                tickmode="array",
                tickvals=full_names,
                ticktext=short_names,
                tickfont=dict(size=11),
                categoryorder="array",
                categoryarray=full_names,
                automargin=True,
            )
            figure.update_traces(
                hovertemplate="%{y}: %{x} investigations<extra></extra>"
            )
            st.plotly_chart(
                figure,
                use_container_width=True,
                config={"displayModeBar": False},
            )

        if visualisation_category == "Overall system overview":
            totals = {
                "Women": len(woman_rows),
                "Assessments": len(assessment_rows),
                "Investigations": len(investigation_rows),
                "Appointments": len(appointment_rows),
            }
            st.markdown(
                '<div class="visualisation-note">All-time record totals. '
                "The database does not store a common registration timestamp "
                "for comparing these categories over a shared date range.</div>",
                unsafe_allow_html=True,
            )
            if not any(totals.values()):
                st.info("No saved records are available to compare yet.")
            else:
                overview_data = pd.DataFrame(
                    {
                        "Record type": list(totals),
                        "Records": list(totals.values()),
                    }
                )
                figure = px.bar(
                    overview_data,
                    x="Record type",
                    y="Records",
                    color="Record type",
                    color_discrete_map={
                        "Women": "#28A6A1",
                        "Assessments": "#123B50",
                        "Investigations": "#7BBFAE",
                        "Appointments": "#E9B872",
                    },
                )
                style_figure(
                    figure,
                    "Total records by category",
                    height=400,
                )
                figure.update_layout(showlegend=False)
                figure.update_yaxes(
                    title_text="Records",
                    rangemode="tozero",
                    tickformat=",d",
                    nticks=6,
                    gridcolor="#E8EEF1",
                )
                figure.update_xaxes(title_text=None)
                figure.update_traces(
                    hovertemplate="%{x}: %{y} records<extra></extra>"
                )
                st.plotly_chart(
                    figure,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )

        elif visualisation_category == "Woman records":
            st.metric("Total registered women", len(woman_rows))
            if not woman_rows:
                st.info("No women are registered yet.")
            st.info(
                "Women registration-over-time charts are unavailable because "
                "the women table stores date of birth, but not a registration "
                "or creation date. Date of birth is not used as a proxy."
            )

        elif visualisation_category == "Fertility assessments":
            if not assessment_records:
                st.info("No fertility assessments are available yet.")
            else:
                filtered_assessments = apply_date_filter(
                    assessment_records,
                    missing_assessment_dates,
                    invalid_assessment_dates,
                    "assessment",
                    "visualisations_assessment_date_range",
                )
                chart_columns = st.columns(2)
                with chart_columns[0]:
                    st.caption(
                        "Assessment status counts for the selected date range."
                    )
                    show_doughnut(
                        filtered_assessments,
                        "status",
                        "Assessments by status",
                        assessment_status_colors,
                    )
                with chart_columns[1]:
                    st.caption(
                        "Monthly number of assessments recorded in the selected range."
                    )
                    show_monthly_timeline(
                        filtered_assessments,
                        "Assessments recorded over time",
                    )

        elif visualisation_category == "Investigations":
            if not investigation_records:
                st.info("No investigations are available yet.")
            else:
                filtered_investigations = apply_date_filter(
                    investigation_records,
                    missing_investigation_dates,
                    invalid_investigation_dates,
                    "investigation",
                    "visualisations_investigation_date_range",
                )
                chart_columns = st.columns(2)
                with chart_columns[0]:
                    st.caption(
                        "Status counts for investigations in the selected range."
                    )
                    show_doughnut(
                        filtered_investigations,
                        "status",
                        "Investigations by status",
                        investigation_status_colors,
                    )
                with chart_columns[1]:
                    st.caption(
                        "Counts use the investigation name saved in each record."
                    )
                    show_investigation_type_chart(filtered_investigations)

                st.caption(
                    "Requested and pending are grouped as outstanding; "
                    "completed and cancelled remain separate."
                )
                investigation_progress = []
                for record in filtered_investigations:
                    if record["status"] in ("requested", "pending"):
                        progress = "Outstanding"
                    elif record["status"] == "completed":
                        progress = "Completed"
                    else:
                        progress = "Cancelled / other"
                    investigation_progress.append(
                        {"Progress": progress, "Records": 1}
                    )
                show_doughnut(
                    investigation_progress,
                    "Progress",
                    "Outstanding versus completed investigations",
                    {
                        "Outstanding": "#E9B872",
                        "Completed": "#28A6A1",
                        "Cancelled / other": "#A8B4BA",
                    },
                )

        elif visualisation_category == "Appointments":
            if not appointment_records:
                st.info("No appointments are available yet.")
            else:
                filtered_appointments = apply_date_filter(
                    appointment_records,
                    missing_appointment_dates,
                    invalid_appointment_dates,
                    "appointment",
                    "visualisations_appointment_date_range",
                )
                chart_columns = st.columns(2)
                with chart_columns[0]:
                    st.caption(
                        "Appointment status counts for the selected date range."
                    )
                    show_doughnut(
                        filtered_appointments,
                        "status",
                        "Appointments by status",
                        appointment_status_colors,
                    )
                with chart_columns[1]:
                    st.caption(
                        "Monthly counts use the saved appointment date, not a "
                        "record-creation timestamp."
                    )
                    show_monthly_timeline(
                        filtered_appointments,
                        "Appointments over time by appointment date",
                    )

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
