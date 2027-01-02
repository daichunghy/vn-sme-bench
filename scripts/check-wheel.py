"""Verify required benchmark resources and license metadata in a built wheel."""

from email.parser import BytesParser
from pathlib import Path, PurePosixPath
import sys
from zipfile import BadZipFile, ZipFile


REQUIRED_RESOURCES = {
    "vn_sme_bench/packs/vn-retail-v1/profile.json",
    "vn_sme_bench/packs/vn-retail-v1/tasks/payment-reconciliation.json",
    "vn_sme_bench/packs/vn-retail-v1/policies/payment-reconciliation-v1.json",
    "vn_sme_bench/workflow/pack.schema.json",
    "vn_sme_bench/workflow/vn-procurement-v1.json",
}


def check_wheel(wheel: Path) -> None:
    with ZipFile(wheel) as archive:
        names = set(archive.namelist())
        if len(names) != len(archive.namelist()):
            raise ValueError("Wheel contains duplicate archive entries")
        missing = REQUIRED_RESOURCES - names
        if missing:
            raise ValueError(f"Missing packaged resources: {sorted(missing)}")
        metadata_paths = [name for name in names if name.endswith(".dist-info/METADATA")]
        if len(metadata_paths) != 1:
            raise ValueError("Expected exactly one wheel METADATA file")
        metadata_path = metadata_paths[0]
        metadata = BytesParser().parsebytes(archive.read(metadata_path))
        if metadata.get_all("License-Expression") != ["Apache-2.0"] or metadata.get("License") is not None:
            raise ValueError("Wheel must declare the SPDX License-Expression Apache-2.0")
        if metadata.get_all("License-File") != ["LICENSE"]:
            raise ValueError("Wheel must declare its LICENSE file")
        license_path = str(PurePosixPath(metadata_path).parent / "licenses" / "LICENSE")
        if license_path not in names:
            raise ValueError("Wheel does not include its declared LICENSE")
        repository_license = Path(__file__).resolve().parents[1] / "LICENSE"
        if archive.read(license_path) != repository_license.read_bytes():
            raise ValueError("Wheel LICENSE differs from repository LICENSE")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/check-wheel.py WHEEL", file=sys.stderr)
        return 2
    try:
        check_wheel(Path(sys.argv[1]))
    except (OSError, ValueError, BadZipFile) as exc:
        print(f"wheel check failed: {exc}", file=sys.stderr)
        return 1
    print("Wheel includes required task resources and Apache-2.0 license metadata")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
