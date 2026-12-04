import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import vees_pipeline


class NormalizeColumnsTests(unittest.TestCase):
    def test_normalizes_column_names(self):
        dataframe = pd.DataFrame({"County Name": ["Nairobi"], "Number Dead": [1]})

        result = vees_pipeline.normalize_columns(dataframe)

        self.assertEqual(list(result.columns), ["county_name", "number_dead"])

    def test_rejects_duplicate_normalized_column_names(self):
        dataframe = pd.DataFrame([["a", "b"]], columns=["County-Name", "County Name"])

        with self.assertRaisesRegex(ValueError, "duplicated"):
            vees_pipeline.normalize_columns(dataframe)

    def test_rejects_blank_normalized_column_names(self):
        dataframe = pd.DataFrame([["value"]], columns=["---"])

        with self.assertRaisesRegex(ValueError, "blank column"):
            vees_pipeline.normalize_columns(dataframe)


class InspectDataFrameTests(unittest.TestCase):
    def test_reports_common_quality_issues(self):
        dataframe = pd.DataFrame(
            {
                "Number Dead": [2, -1, -1],
                "Latitude": [1.0, 100.0, 100.0],
                "County": ["A", "B", "B"],
            }
        )

        report = vees_pipeline.inspect_dataframe(dataframe)

        self.assertEqual(report["rows"], 3)
        self.assertEqual(report["duplicate_rows"], 1)
        self.assertEqual(
            report["warnings"],
            [
                "1 duplicate row(s)",
                "negative count values: {'number_dead': 2}",
                "out-of-range coordinates: {'latitude': 2}",
            ],
        )

    def test_rejects_empty_dataset(self):
        with self.assertRaisesRegex(ValueError, "no rows"):
            vees_pipeline.inspect_dataframe(pd.DataFrame(columns=["County"]))

    def test_requires_databend_dsn(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "DATABEND_DSN is required"):
                vees_pipeline.get_databend_engine()

    def test_rejects_non_databend_dsn(self):
        with patch.dict("os.environ", {"DATABEND_DSN": "postgresql://host/db"}):
            with self.assertRaisesRegex(ValueError, "databend://"):
                vees_pipeline.get_databend_engine()


class CleanDatasetsTests(unittest.TestCase):
    def test_runs_cleaner_and_writes_standardized_csv(self):
        dataframe = pd.DataFrame({"County Name": ["Nairobi"]})
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(vees_pipeline, "CLEANED_DIR", Path(directory)),
                patch.dict(vees_pipeline.CLEANERS, {"events": lambda: dataframe}),
            ):
                vees_pipeline.clean_datasets(["events"])
                result = pd.read_csv(Path(directory) / "Kabs_cleaned.csv")

        self.assertEqual(result.to_dict(orient="records"), [{"County Name": "Nairobi"}])


if __name__ == "__main__":
    unittest.main()
