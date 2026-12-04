"""
Vaccination Data Cleaning Script
Cleans raw vaccination report data by dropping unnecessary columns,
handling missing values appropriately, and saving to CSV.
"""

from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = PROJECT_ROOT / "Raw_Datasets" / "reports_2026-08-18.xls"
DEFAULT_OUTPUT = PROJECT_ROOT / "Cleaned Data" / "vaccination_cleaned.csv"


def clean_vaccination_data(
    input_path: str | Path = DEFAULT_INPUT,
    output_path: str | Path = DEFAULT_OUTPUT,
) -> pd.DataFrame:
    """
    Clean the raw vaccination data.

    Parameters
    ----------
    input_path : str
        Path to the raw Excel file.
    output_path : str
        Path to save the cleaned CSV.

    Returns
    -------
    pd.DataFrame
        The cleaned DataFrame.
    """
    # Load the data
    df = pd.read_excel(input_path)
    print(f"Loaded {len(df)} rows from {input_path}")

    # Drop inappropriate / sensitive columns
    drop_cols = [
        "Id",
        "Latitude.1",
        "Longitude.1",
        "Submitter Name",
        "Submitter Role",
        "Submitter Username",
        "Submitter UUID",
    ]
    df = df.drop(columns=drop_cols, errors="ignore")
    print(f"Dropped columns: {drop_cols}")

    # Numeric columns: keep as NaN (proper missing value)
    # String columns: fill with "Unknown"
    str_cols = ["Specify other disease", "Vaccination Site(s)", "Submitter Organization"]
    present_str_cols = [column for column in str_cols if column in df.columns]
    df[present_str_cols] = df[present_str_cols].fillna("Unknown")

    # Ensure correct data types
    numeric_columns = [
        "Latitude",
        "Longitude",
        "Total number vaccinated",
        "Number of beneficiaries (HHs)",
    ]
    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    print("\nCleaned data info:")
    print(df.info())

    # Save cleaned data
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"\nSaved cleaned data to {output_path}")

    return df


if __name__ == "__main__":
    clean_vaccination_data()
