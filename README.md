# Fertility Care Management and Public Health Monitoring System

## Overview

This postgraduate academic project is a Streamlit application for organizing
fertility-care records and reviewing aggregate service activity. It combines
individual record management with administrative monitoring of recorded
assessments, investigations, appointments, documentation gaps and follow-up
statuses.

## Problem and rationale

Fertility care information can be fragmented across records, making it harder
to review a person's recorded care history or monitor service activity.
Incomplete documentation and unclear follow-up status can also limit
administrative oversight. This system brings related records together and
provides aggregate summaries to support review of service use, documentation
completeness and continuity signals.

## Aim and objectives

**Aim:** Develop an object-oriented information system for fertility-care
record management and aggregate public health monitoring.

**Objectives:**

- Record woman profiles, fertility assessments, investigations and appointments.
- Link records so an individual administrative journey can be reviewed.
- Validate model data and identify selected documentation and relationship
  issues.
- Provide search, individual reports and aggregate service summaries.
- Present existing records through origin-aware, date-filtered counts,
  status distributions and visualisations.

## Key features

- **Woman registration:** Captures a woman profile. The registration screen is
  explicitly for fictional demonstration data and warns against entering real
  patient information.
- **Fertility assessment management:** Records dated assessments, workflow
  status and notes for a linked woman.
- **Investigation registration and result documentation:** Records an
  investigation linked to an assessment, its date and status, and any supplied
  result text.
- **Appointment management:** Records appointment purpose, scheduled date,
  status and notes, with an optional link to an assessment.
- **Individual journey tracking:** Shows linked assessment, investigation,
  result-recording and appointment events, with administrative follow-up items.
- **Data quality monitoring:** Reports missing results for completed
  investigations, outstanding investigations, duplicate record identifiers
  and selected inconsistent relationships.
- **Search and reporting:** Searches saved records and provides individual
  assessment summaries, outstanding follow-up reports and an aggregate
  Facility Service Review.
- **Public health aggregate monitoring:** Summarizes women represented,
  assessments, investigations, appointments, status distributions, current
  result documentation, requested or pending investigations and missed
  appointments. Available filters select data origin and service activity
  dates.
- **Service gaps and management attention:** Presents aggregate administrative
  review prompts with counts, denominators where available and suggested
  administrative responses. These prompts are not clinical findings.
- **Data visualisations:** Shows record totals, status distributions,
  assessment and appointment activity over time, investigation types and
  investigation progress categories.

## Public health contribution

Aggregate summaries can help managers review the volume and recorded status
of service activity, identify completed investigations without documented
results, and see records marked for follow-up such as requested or pending
investigations and missed appointments. This supports administrative
monitoring of documentation completeness and continuity signals. It does not
establish why a gap exists, whether a service was clinically appropriate, or
whether a person received care outside the records held in the system.

## Technologies

- **Python 3.10 or later:** The source uses modern Python type-union syntax.
- **Object-oriented programming:** Domain records and application services
  are represented by classes.
- **SQLite:** Local relational storage through Python's standard-library
  `sqlite3` module.
- **Streamlit:** Interactive application and navigation.
- **Pandas:** Tabular handling and aggregate visualisation data.
- **Plotly:** Interactive charts and data visualisations.

The repository does not currently include `requirements.txt` or
`pyproject.toml`; the setup commands below install the third-party packages
imported by the application directly.

## Object-oriented design

The domain model separates a shared `Person` identity from the
`FertilityAssessment`, `Investigation` and `Appointment` records associated
with it. `Woman` inherits from `Person` and reuses its identity and contact
validation. Model state is stored in private attributes and exposed through
read-only properties. Constructors validate types, required text, dates,
workflow statuses and applicable record relationships; SQLite constraints
provide an additional persistence-level validation boundary.

Application responsibilities are separated into services. `DatabaseManager`
owns SQLite initialization and context-managed connections.
`DataQualityChecker`, `ReportGenerator` and `JourneyTracker` operate on
validated model collections. `JourneyEvent` is an immutable dataclass used
for timeline entries. Versioned schema changes are described by migration
objects and applied through an explicit migration runner. The Streamlit
interface and navigation are implemented in `app.py`.

## Project structure

```text
.
├── app.py
├── models/
│   ├── person.py
│   ├── woman.py
│   ├── fertility_assessment.py
│   ├── investigation.py
│   └── appointment.py
├── services/
│   ├── database.py
│   ├── migrations.py
│   ├── data_quality_checker.py
│   ├── journey_tracker.py
│   ├── report_generator.py
│   └── demo_*_generator.py
├── tests/
│   └── test_*.py
├── data/                   # Local database files; database files are Git-ignored
├── .gitignore
└── README.md
```

## Windows PowerShell setup

From the project directory, create and activate a virtual environment and
install the application's direct dependencies:

```powershell
Set-Location "C:\path\to\Fertility management system"
py -3 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install streamlit pandas plotly
```

The application uses `data\fertility_management.db` by default. On startup it
initializes the base tables, but it does not apply versioned migrations
automatically. The current public health features require schema version 1.
For a new local database, initialize the base schema and explicitly apply the
project migration before launching:

```powershell
python -c "from services.database import DatabaseManager; from services.migrations import migrate_database; manager = DatabaseManager(); manager.initialize_database(); print('Schema version:', migrate_database(manager))"
```

Only run this migration command for a new local database, or after following
the project's approved backup and migration procedure for an existing
database. Then start the application:

```powershell
streamlit run app.py
```

## Testing

With the virtual environment activated, run the complete `unittest` suite
from the project root:

```powershell
python -m unittest discover -s tests -v
```

## Data protection and limitations

- Demonstration records are fictional. Do not enter real patient information
  into the demonstration registration interface.
- The registration form does not provide operational patient registration.
  New records not explicitly assigned a data origin retain the database
  default of `unclassified`.
- The system does not diagnose infertility, interpret investigation results
  or recommend treatment.
- Aggregate records are not currently attributable to individual health
  facilities.
- The system has no population denominator and does not establish population
  prevalence or service coverage.
- Recorded dates and statuses do not prove when a result was entered or an
  appointment was actually attended.
- This is a management and monitoring tool, not a replacement for clinical
  judgement or established data-governance procedures.

## Author and academic context

**Author/developer:** Roseline Nuwarinda  
**Course:** CSC8101 Object-Oriented Programming  
**Institution:** Uganda Christian University
