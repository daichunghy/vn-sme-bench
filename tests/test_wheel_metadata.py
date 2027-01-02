from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
CHECK = runpy.run_path(str(ROOT / "scripts" / "check-wheel.py"))
METADATA = "vn_sme_bench-0.4.0.dist-info/METADATA"
LICENSE = "vn_sme_bench-0.4.0.dist-info/licenses/LICENSE"
RESOURCE = "vn_sme_bench/workflow/pack.schema.json"


class WheelMetadataTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            name: b"fixture" for name in CHECK["REQUIRED_RESOURCES"]
        }
        self.files[METADATA] = (
            b"Metadata-Version: 2.4\n"
            b"License-Expression: Apache-2.0\n"
            b"License-File: LICENSE\n\n"
        )
        self.files[LICENSE] = (ROOT / "LICENSE").read_bytes()

    def check(self, files):
        with TemporaryDirectory() as directory:
            wheel = Path(directory) / "fixture.whl"
            with ZipFile(wheel, "w") as archive:
                for name, data in files.items():
                    archive.writestr(name, data)
            CHECK["check_wheel"](wheel)

    def test_valid_license_metadata_and_required_resources(self):
        self.check(self.files)

    def test_rejects_old_or_incorrect_license_metadata(self):
        for replacement in (b"License: Apache-2.0", b"License-Expression: MIT"):
            with self.subTest(replacement=replacement):
                files = dict(self.files)
                files[METADATA] = files[METADATA].replace(b"License-Expression: Apache-2.0", replacement)
                with self.assertRaisesRegex(ValueError, "SPDX License-Expression"):
                    self.check(files)

    def test_rejects_missing_resource_or_license_and_changed_license(self):
        for key, message in ((RESOURCE, "Missing packaged resources"), (LICENSE, "does not include")):
            with self.subTest(key=key):
                files = dict(self.files)
                del files[key]
                with self.assertRaisesRegex(ValueError, message):
                    self.check(files)
        files = dict(self.files)
        files[LICENSE] = b"wrong license"
        with self.assertRaisesRegex(ValueError, "differs from repository"):
            self.check(files)
