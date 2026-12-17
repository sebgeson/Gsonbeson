"""Build the reproducible Windows alpha ZIP without real checkout captures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "packaging" / "windows-alpha"
SOURCES = (
    "examples/catalog_search.py", "examples/guided_checkout_review.py",
    "examples/import_postnord_two_cart_capture.py", "examples/manual_basket.py",
    "examples/purchase_list_view.py", "examples/quote_acceptance.py",
    "examples/quote_test_view.py", "examples/shopping_workflow.py",
    "providers/fallback.py", "providers/http_clients.py",
    "src/__init__.py", "src/offer_extraction.py", "src/checkout_validation.py",
    "src/combined_checkout.py", "src/purchase_plan.py", "src/web_results.py",
)
KIT_FILES = {
    "Starta-Alfatest.cmd": "Starta-Alfatest.cmd",
    "Mata-In-Testkassor.cmd": "Mata-In-Testkassor.cmd",
    "START-HAR.txt": "START-HAR.txt",
    "Starta-SmartPrice.cmd": "Starta-SmartPrice.cmd",
    "SmartPriceAI/alfaprov.py": "alfaprov.py",
    "SmartPriceAI/alfadata.json": "alfadata.json",
}


def text_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def build(dest, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Provide the complete Git commit SHA (40 lowercase hex digits).")
    files = {f"SmartPriceAI/{name}": text_bytes(ROOT / name) for name in SOURCES}
    files.update({out: text_bytes(KIT / name) for out, name in KIT_FILES.items()})
    guide = files["START-HAR.txt"]
    if guide.count(b"@REVISION@") != 1:
        raise ValueError("The start guide must identify the exact revision.")
    files["START-HAR.txt"] = guide.replace(b"@REVISION@", revision.encode("ascii"))
    for name in files:
        if name.endswith(".cmd"):
            files[name] = files[name].replace(b"\n", b"\r\n")
    files["MANIFEST.json"] = (json.dumps({
        "revision": revision, "test_only": False, "fixtures_test_only": True, "format": 2,
        "files": {name: sha256(data).hexdigest() for name, data in files.items()},
    }, sort_keys=True, indent=2) + "\n").encode("utf-8")
    dest.mkdir(parents=True, exist_ok=True)
    file = dest / f"SmartPrice-Alfatest-{revision[:7]}.zip"
    with ZipFile(file, "x", ZIP_STORED) as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    file = build(args.out, args.revision)
    digest = sha256(file.read_bytes()).hexdigest()
    file.with_suffix(".sha256").write_bytes(f"{digest}  {file.name}\n".encode("ascii"))
    print(f"Built {file.name} SHA256={digest}")


if __name__ == "__main__":
    main()
