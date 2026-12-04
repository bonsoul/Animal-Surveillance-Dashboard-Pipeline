"""Clean, validate, and load VEES datasets into Databend."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
from pathlib import Path
from typing import Callable

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent
CLEANED_DIR = PROJECT_ROOT / "Cleaned Data"
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("vees_pipeline")


DATASETS = {
    "events": ("Kabs_cleaned.csv", "events"),
    "amr": ("AMR_CLEANED.csv", "amr_surveillance"),
    "community": ("community_data.csv", "community_reports"),
    "lims": ("lims_cleaned.csv", "lims_diseases"),
    "vaccination": ("vaccination_cleaned.csv", "vaccination"),
    "wildlife": ("wildlife_cleaned_df.csv", "wildlife_events"),
    "zero_reports": ("zero_cleaned.csv", "zero_reports"),
}


def _clean_events() -> pd.DataFrame:
    from Cleaning_Scripts.kabs_clean_script import DEFAULT_OUTPUT, DEFAULT_RAW, run_pipeline

    return run_pipeline(DEFAULT_RAW, DEFAULT_OUTPUT)


def _clean_amr() -> pd.DataFrame:
    from Cleaning_Scripts.amr import clean_amr_data

    return clean_amr_data()


def _clean_community() -> pd.DataFrame:
    from Cleaning_Scripts.community import clean_community_data

    return clean_community_data()


def _clean_lims() -> pd.DataFrame:
    from Cleaning_Scripts.lims_cleaning import DEFAULT_INPUT, clean

    return clean(str(DEFAULT_INPUT))


def _clean_vaccination() -> pd.DataFrame:
    from Cleaning_Scripts.vaccination_cleaning import (
        DEFAULT_INPUT,
        DEFAULT_OUTPUT,
        clean_vaccination_data,
    )

    return clean_vaccination_data(DEFAULT_INPUT, DEFAULT_OUTPUT)


def _clean_wildlife() -> pd.DataFrame:
    from Cleaning_Scripts.wildlife_cleaning import clean_wildlife_events

    return clean_wildlife_events()


def _clean_zero_reports() -> pd.DataFrame:
    from Cleaning_Scripts.zero_reports import clean_zero_reports

    return clean_zero_reports()


CLEANERS: dict[str, Callable[[], pd.DataFrame]] = {
    "events": _clean_events,
    "amr": _clean_amr,
    "community": _clean_community,
    "lims": _clean_lims,
    "vaccination": _clean_vaccination,
    "wildlife": _clean_wildlife,
    "zero_reports": _clean_zero_reports,
}


def normalize_columns(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Convert headers to safe, unique snake_case identifiers."""
    normalized = dataframe.copy()
    columns = (
        normalized.columns.astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"[^a-z0-9]+", "_", regex=True)
        .str.strip("_")
    )
    if any(not column for column in columns):
        raise ValueError("Dataset contains a blank column name.")
    if columns.duplicated().any():
        duplicates = sorted(set(columns[columns.duplicated(keep=False)]))
        raise ValueError(
            "Column names are duplicated after normalization: "
            + ", ".join(duplicates)
        )
    normalized.columns = columns
    return normalized


def inspect_dataframe(dataframe: pd.DataFrame) -> dict[str, object]:
    """Check dataset structure and report common data-quality concerns."""
    if dataframe.empty:
        raise ValueError("Dataset has no rows.")
    if len(dataframe.columns) == 0:
        raise ValueError("Dataset has no columns.")

    dataframe = normalize_columns(dataframe)
    warnings: list[str] = []
    duplicate_rows = int(dataframe.duplicated().sum())
    if duplicate_rows:
        warnings.append(f"{duplicate_rows} duplicate row(s)")

    negative_counts: dict[str, int] = {}
    invalid_coordinates: dict[str, int] = {}
    count_pattern = re.compile(
        r"(^|_)(count|number|total|sick|dead|risk|vaccinated|"
        r"beneficiar|affected|herd|examined)(_|$)"
    )
    for column in dataframe.columns:
        values = dataframe[column]
        if count_pattern.search(column):
            numeric = pd.to_numeric(values, errors="coerce")
            count = int((numeric < 0).sum())
            if count:
                negative_counts[column] = count
        if column in {"latitude", "longitude"}:
            numeric = pd.to_numeric(values, errors="coerce")
            lower, upper = (-90, 90) if column == "latitude" else (-180, 180)
            count = int(((numeric < lower) | (numeric > upper)).sum())
            if count:
                invalid_coordinates[column] = count

    if negative_counts:
        warnings.append(f"negative count values: {negative_counts}")
    if invalid_coordinates:
        warnings.append(f"out-of-range coordinates: {invalid_coordinates}")

    return {
        "rows": int(len(dataframe)),
        "columns": int(len(dataframe.columns)),
        "null_cells": int(dataframe.isna().sum().sum()),
        "duplicate_rows": duplicate_rows,
        "warnings": warnings,
    }


def clean_datasets(dataset_names: list[str]) -> None:
    """Run the existing cleaners and write their standardized CSV outputs."""
    for name in dataset_names:
        output_path = CLEANED_DIR / DATASETS[name][0]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        dataframe = CLEANERS[name]()
        dataframe.to_csv(output_path, index=False)
        log.info("Cleaned %s: %s rows -> %s", name, f"{len(dataframe):,}", output_path)


def validate_datasets(dataset_names: list[str]) -> None:
    for name in dataset_names:
        input_path = CLEANED_DIR / DATASETS[name][0]
        if not input_path.is_file():
            raise FileNotFoundError(f"Cleaned dataset not found: {input_path}")
        report = inspect_dataframe(pd.read_csv(input_path, low_memory=False))
        log.info("%s: %s", name, json.dumps(report, sort_keys=True))


def get_databend_engine():
    dsn = os.environ.get("DATABEND_DSN", "").strip()
    if not dsn:
        raise RuntimeError(
            "DATABEND_DSN is required. Set it to the Databend connection string."
        )
    if not dsn.startswith("databend://"):
        raise ValueError("DATABEND_DSN must use the databend:// scheme.")

    from sqlalchemy import create_engine

    return create_engine(dsn, pool_pre_ping=True)


def load_datasets(
    dataset_names: list[str],
    if_exists: str = "replace",
    batch_size: int = 1000,
) -> None:
    if batch_size < 1:
        raise ValueError("Batch size must be a positive integer.")

    from sqlalchemy import text

    engine = get_databend_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        for name in dataset_names:
            input_path = CLEANED_DIR / DATASETS[name][0]
            if not input_path.is_file():
                raise FileNotFoundError(f"Cleaned dataset not found: {input_path}")
            dataframe = normalize_columns(
                pd.read_csv(input_path, low_memory=False)
            )
            inspect_dataframe(dataframe)
            for column in dataframe.columns:
                dataframe[column] = dataframe[column].map(
                    lambda value: json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (list, dict))
                    else value
                )

            table_name = DATASETS[name][1]
            dataframe.to_sql(
                name=table_name,
                con=engine,
                if_exists=if_exists,
                index=False,
                chunksize=batch_size,
            )
            log.info("Loaded %s: %s rows -> %s", name, f"{len(dataframe):,}", table_name)
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("clean", "validate", "load", "run"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument(
            "--dataset",
            choices=["all", *DATASETS],
            default="all",
            help="Dataset to process (default: all).",
        )
        if command in {"load", "run"}:
            subparser.add_argument(
                "--if-exists",
                choices=("replace", "append", "fail"),
                default="replace",
                help="Databend table behavior (default: replace).",
            )
            subparser.add_argument(
                "--batch-size",
                type=int,
                default=1000,
                help="Rows per insert batch (default: 1000).",
            )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    dataset_names = list(DATASETS) if args.dataset == "all" else [args.dataset]

    if args.command in {"clean", "run"}:
        clean_datasets(dataset_names)
    if args.command in {"validate", "run"}:
        validate_datasets(dataset_names)
    if args.command in {"load", "run"}:
        load_datasets(
            dataset_names,
            if_exists=args.if_exists,
            batch_size=args.batch_size,
        )


if __name__ == "__main__":
    main()
