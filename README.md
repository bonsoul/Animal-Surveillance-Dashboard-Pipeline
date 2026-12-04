# VEES Data Pipeline

Cleaning workflows for VEES disease-surveillance data, with Databend as the
supported analytics warehouse.

![VEES medallion architecture](Images/vees_medallion_architecture.png)

## Project structure

- `Raw_Datasets/`: source Excel and CSV files.
- `Cleaning_Scripts/`: dataset-specific cleaners used by `vees_pipeline.py`.
- `02cleaning_scripts/`: harmonized medallion cleaning workflow.
- `Cleaned Data/`: generated CSVs.
- `vees_pipeline.py`: clean, validate, and load command-line workflow.
- `Postgre_Schemes/` and `Postgres_DB/`: legacy PostgreSQL utilities.

## Setup

Use Python 3.13 or later. Create a virtual environment and install dependencies:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell instead:
# .venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
```

Set `DATABEND_DSN` in the shell before running the warehouse pipeline. It does
not load `.env` files automatically.

Linux/macOS:

```bash
export DATABEND_DSN='databend://USER:PASSWORD@HOST:443/DATABASE?warehouse=WAREHOUSE'
```

Windows PowerShell:

```powershell
$env:DATABEND_DSN = "databend://USER:PASSWORD@HOST:443/DATABASE?warehouse=WAREHOUSE"
```

For self-hosted Databend, use the server's host and port, typically:

```text
databend://USER:PASSWORD@HOST:8000/DATABASE?sslmode=disable
```

The database must already exist, and the Databend user needs permission to
create and write tables. Databend Cloud connections also need the warehouse
query parameter. Keep real credentials out of Git and rotate any credentials
committed previously; removing a file does not erase it from Git history.

## Databend workflow

Run commands from the repository root:

```bash
python vees_pipeline.py clean
python vees_pipeline.py validate
python vees_pipeline.py load
```

Or clean, validate, and load all datasets in one run:

```bash
python vees_pipeline.py run
```

Select one dataset with `--dataset`, for example:

```bash
python vees_pipeline.py run --dataset amr
```

The supported dataset names are `events`, `amr`, `community`, `lims`,
`vaccination`, `wildlife`, and `zero_reports`.

| Dataset | Raw source | Cleaned CSV | Databend table |
| --- | --- | --- | --- |
| Events | `Raw_Datasets/combined_reports.xlsx` | `Cleaned Data/Kabs_cleaned.csv` | `events` |
| AMR surveillance | `Raw_Datasets/ACTIVE AMR SURVEILLANCE DATA_NVLs.xlsx` | `Cleaned Data/AMR_CLEANED.csv` | `amr_surveillance` |
| Community reports | `Raw_Datasets/Community Reports_ KABS.csv` | `Cleaned Data/community_data.csv` | `community_reports` |
| LIMS diseases | `Raw_Datasets/Diseases_LIMS_Combined.csv` | `Cleaned Data/lims_cleaned.csv` | `lims_diseases` |
| Vaccination | `Raw_Datasets/reports_2026-08-18.xls` | `Cleaned Data/vaccination_cleaned.csv` | `vaccination` |
| Wildlife events | `Raw_Datasets/Wildlife events_KABS.xls` | `Cleaned Data/wildlife_cleaned_df.csv` | `wildlife_events` |
| Zero reports | `Raw_Datasets/Zero Report_KABS.xls` | `Cleaned Data/zero_cleaned.csv` | `zero_reports` |

`clean` regenerates CSVs from the existing cleaners in `Cleaning_Scripts/`;
`validate` checks existing CSVs without changing them; `load` sends existing
CSVs to Databend. This is separate from the `02cleaning_scripts/` workflow.

Validation stops for missing or empty files and ambiguous column names. It
reports null cells, duplicate rows, negative counts, and out-of-range
coordinates as warnings; these findings do not currently block loads. The
loader normalizes column names to snake_case and lets pandas infer value types.
Array-like strings are not parsed into Databend array columns.

Loads default to `--if-exists replace`, which drops and recreates the
destination table. `--if-exists append` adds rows and may duplicate data on
repeated runs; `--if-exists fail` refuses to load when the table exists.

## Medallion cleaning workflow

The separate automated pipeline cleans all source datasets:

```bash
python 02cleaning_scripts/run_all_cleaning.py
```

To clean only selected datasets:

```bash
python 02cleaning_scripts/run_all_cleaning.py --only zero_report_cleaning clean_amr
```

For KABS exports, place new files in `data/kabs1.0_raw/` or `data/kabs2.0_raw/`
using the `<form>_DDMMYYYY.csv` naming pattern. See the scripts in
`02cleaning_scripts/` for the detailed outputs and source-specific options.
The meat-inspection step also requires R (`Rscript`) to read the KABS 1.0
`.rds` input.

## Legacy PostgreSQL scripts

The scripts under `Postgre_Schemes/` and `Postgres_DB/` are not used by the
Databend workflow. They require connection values from the environment and no
longer use hardcoded password defaults. Prefer `vees_pipeline.py` for new
warehouse loads.

## Tests

```bash
python -m unittest discover -s tests -v
```
