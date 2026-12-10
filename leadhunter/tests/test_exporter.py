import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from modules.exporter import export_to_csv


class LeadExportTests(unittest.TestCase):
    def test_csv_export_includes_pipeline_status(self):
        lead = {
            "business_name": "Example Clinic",
            "pipeline_status": "Contacted",
            "analysis_raw": {"internal": "not exported"},
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("modules.exporter.DATA_DIR", Path(temp_dir)):
                output_path = export_to_csv([lead])
                exported = pd.read_csv(output_path)

        self.assertEqual(exported.loc[0, "pipeline_status"], "Contacted")
        self.assertNotIn("analysis_raw", exported.columns)


if __name__ == "__main__":
    unittest.main()
