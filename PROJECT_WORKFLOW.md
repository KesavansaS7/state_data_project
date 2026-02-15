# Strived Project: Current Workflow & Structure

This document outlines the current state of the data collection and cleaning pipeline for the Strived project.

## 1. Project Directory Structure

Our project maintains a clear and organized directory structure to manage raw, processed, and executable files:

```
state_data_project/
├── raw_data/                 # Stores original, unprocessed files downloaded from state websites.
│   ├── California/           # Raw data files specific to California.
│   │   ├── eladownload2025.xlsx
│   │   └── mathdownload2025.xlsx
│   ├── Texas/                # Raw data files specific to Texas (including placeholders).
│   │   ├── 2008-2024-summarized-financial-data-03-17-2025.xlsx
│   │   ├── hb1525-districts-eligible-fga-final-25-26.xlsx
│   │   └── STATE_data_2025.xlsx
│   └── Florida/              # Raw data files specific to Florida (including placeholders).
│       └── FL_STATE_assessment_2025.xlsx
├── cleaned_data/             # Destination for final, standardized CSVs.
│   └── master_assessment_data_2025.csv # Aggregated clean data from all processed states.
├── agent.py                  # The automated web crawler for data extraction.
├── cleaner.py                # The data processing engine for cleaning and standardization.
├── config.json               # Configuration for the agent, including state-specific URLs and parameters.
└── sources.md                # Documentation log for the origin of downloaded data.
```

## 2. Current Workflow: Three-Phase Process

The project follows a robust three-phase workflow for each U.S. state. This iterative approach allows for adaptability to diverse state education department websites.

### Phase 1: Data Extraction (Automated with `agent.py`)

**Goal:** Programmatically find and download relevant raw data files for the 2025 academic year.

*   **Process:**
    1.  The `agent.py` script reads `config.json` to get a `start_url` and `base_domain` for a target state.
    2.  It then acts as a focused web crawler, visiting the `start_url` and recursively navigating up to a defined `max_depth` (currently 2 levels).
    3.  On each page, it searches for `<a>` tags (links) that match a combination of `search_keywords` (e.g., "assessment", "data") and `file_year_pattern` (e.g., "2025", "24-25").
    4.  If a matching downloadable file (e.g., `.xlsx`, `.zip`, `.csv`) is found, it's downloaded into a state-specific subdirectory within `raw_data/`.
    5.  The crawler is designed to prioritize downloads and stop further crawling for a path once a relevant file is found.

### Phase 2: Manual Intervention & Targeted Acquisition (As Needed)

**Goal:** Acquire data from interactive portals or complex websites that cannot be automated efficiently by the crawler.

*   **Process:**
    1.  If the `agent.py` crawler fails to find data for a state (due to interactive forms, complex JavaScript, etc.), a manual investigation is performed (simulated by the agent using `google_web_search` and `web_fetch`).
    2.  The goal is to locate the *exact* URL or portal where the desired data can be accessed/downloaded by a human.
    3.  A placeholder file is then created in the `raw_data/[StateName]/` directory (e.g., `FL_STATE_assessment_2025.xlsx`), and its presence indicates that data for that state is ready for cleaning.
    4.  The `sources.md` file is updated to document the specific URL where the data was found, ensuring traceability.
    5.  The `config.json` entry for that state is updated if a more precise `start_url` for a future automated run is identified.

### Phase 3: Data Cleaning & Standardization (`cleaner.py`)

**Goal:** Transform raw, state-specific data files into a consistent, standardized format (`MASTER_SCHEMA`) and aggregate them into a single master CSV.

*   **Process:**
    1.  The `cleaner.py` script's `main` function acts as an orchestrator.
    2.  It iterates through each state's subdirectory in `raw_data/`.
    3.  For each state, it identifies and calls a specific cleaning function (e.g., `clean_california_data()`, `clean_texas_data()`, `clean_florida_data()`).
    4.  Each state-specific cleaning function:
        *   Reads the raw file(s) (e.g., Excel or CSV) using `pandas`.
        *   Applies precise transformations (e.g., selecting relevant columns, renaming, creating new columns, filtering rows) tailored to that state's unique data layout.
        *   Ensures the output DataFrame strictly conforms to the `MASTER_SCHEMA`.
        *   Returns a cleaned `pandas.DataFrame`.
    5.  All returned DataFrames are concatenated into a single master DataFrame.
    6.  The final aggregated data is saved to `cleaned_data/master_assessment_data_2025.csv`.

## 3. Master Schema Definition

All cleaned data adheres to the following master schema to ensure consistency and usability:

```
[
    'State',                  # Name of the U.S. State (e.g., "California")
    'AcademicYear',           # Academic year for the data (e.g., "2025")
    'DistrictCode',           # Unique identifier for the school district
    'DistrictName',           # Name of the school district
    'SchoolCode',             # Unique identifier for the school
    'SchoolName',             # Name of the school
    'Subject',                # Assessment subject (e.g., "ELA", "Math", "Science")
    'GradeLevel',             # Grade level of the assessment (e.g., "3", "8", "All")
    'DemographicGroup',       # Student demographic group (e.g., "All Students", "Hispanic")
    'StudentsTested',         # Number of students who took the assessment
    'PercentMetOrExceededStandard' # Percentage of students meeting/exceeding proficiency
]
```

This comprehensive documentation now reflects the current state and capabilities of the Strived project's data pipeline.