"""Check the exact packaged bytes, then exercise the unpacked Windows launchers."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_windows_alpha import KIT_FILES, SOURCES


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def verify_and_extract(zip_path, unpacked, revision):
    digest = sha256(zip_path.read_bytes()).hexdigest()
    expected = zip_path.with_suffix(".sha256").read_text(encoding="ascii").strip()
    require(expected == f"{digest}  {zip_path.name}", "ZIP checksum mismatch.")
    names = {f"SmartPriceAI/{name}" for name in SOURCES} | set(KIT_FILES)
    with ZipFile(zip_path) as archive:
        require(sorted(archive.namelist()) == sorted(names | {"MANIFEST.json"}),
                "ZIP contents differ from the offline package allowlist.")
        require(archive.testzip() is None, "ZIP CRC check failed.")
        manifest = json.loads(archive.read("MANIFEST.json"))
        require(manifest["revision"] == revision and manifest["test_only"] is True,
                "Incorrect revision or demo flag.")
        require(manifest["files"] == {name: sha256(archive.read(name)).hexdigest() for name in names},
                "Manifest file hashes do not match.")
        fixture = json.loads(archive.read("SmartPriceAI/alfadata.json"))
        require(fixture["test_only"] is True and all(row["sku"].startswith("DEMO-") for row in fixture["items"]),
                "Only fictional fixtures belong in this ZIP.")
        require(revision.encode() in archive.read("START-HAR.txt"), "Revision missing from the guide.")
        archive.extractall(unpacked)
    return digest


def run(argv, cwd, env, input_text=""):
    return subprocess.run(argv, cwd=cwd, env=env, input=input_text, encoding="utf-8",
                          errors="replace", capture_output=True, timeout=30, check=False)


def test_portable(unpacked, env):
    env = dict(env, PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    env.pop("TINYFISH_API_KEY", None)
    probe = '''import sys
from unittest.mock import patch
import alfaprov
with patch("socket.socket", side_effect=AssertionError("network unavailable")):
    raise SystemExit(alfaprov.main())
'''
    checked = run([sys.executable, "-B", "-c", probe, "--verify"], unpacked / "SmartPriceAI", env)
    require(checked.returncode == 0 and "30/30" in checked.stdout,
            f"Offline fixture check failed: {checked.stdout} {checked.stderr}")
    http = '''import json, tempfile
from pathlib import Path
from datetime import datetime, timezone
import alfaprov as a
with tempfile.TemporaryDirectory() as d:
    data = a.fixture_data()
    s = a.setup(Path(d) / "session", data, datetime.now(timezone.utc))
    clock = datetime.now(timezone.utc)
    normal = s.app(clock=lambda: clock)
    app = a.demo_app(normal, a.check(data, normal, s, clock))
    assert "FIKTIVA KASSOR" in a.response(app, "/").decode()
    base = json.loads(a.response(app, "/api/purchase-plan"))
    expired = json.loads(a.response(app, "/api/utgangen"))
    assert base["test_only"] and not base["search_links"] and "catalog" not in base
    assert [r["total"] for r in base["options"]] == ["240.00", "250.00"]
    assert [r["total"] for r in expired["options"]] == ["250.00"]
    assert json.loads(a.response(app, "/api/offertprov"))["passed"] == 30
'''
    checked = run([sys.executable, "-B", "-c", http], unpacked / "SmartPriceAI", env)
    require(checked.returncode == 0, f"Packaged HTML/JSON check failed: {checked.stderr}")
    print("Offline package verified: 240/250 SEK, expired checkout excluded, quote tests 30/30.")


def test_windows(unpacked, clean_local):
    root = Path(os.environ["SystemRoot"])
    cmd = root / "System32" / "cmd.exe"
    clean_local.mkdir()
    temp = clean_local / "Temp"
    temp.mkdir()
    system_path = str(root / "System32")
    clean = {"SystemRoot": str(root), "ComSpec": str(cmd), "PATH": system_path,
             "PATHEXT": ".COM;.EXE;.BAT;.CMD", "LOCALAPPDATA": str(clean_local),
             "APPDATA": str(clean_local), "USERPROFILE": str(clean_local),
             "TEMP": str(temp), "TMP": str(temp), "PYTHONNOUSERSITE": "1"}
    base = [str(cmd), "/d", "/c"]
    missing = run(base + ["Starta-Alfatest.cmd", "--verify"], unpacked, clean)
    require(missing.returncode == 10 and "Python 3.10" in missing.stderr and
            "Inget installerades automatiskt" in missing.stderr, f"No-Python check failed: {missing.stderr}")
    missing_manual = run(base + ["Mata-In-Testkassor.cmd", "--no-browser"], unpacked, clean)
    require(missing_manual.returncode == 10 and "Python 3.10" in missing_manual.stderr,
            f"No-Python manual check failed: {missing_manual.stderr}")
    with_python = dict(clean, PATH=system_path + os.pathsep + str(Path(sys.executable).parent))
    verify = run(base + ["Starta-Alfatest.cmd", "--verify"], unpacked, with_python)
    require(verify.returncode == 0 and "30/30" in verify.stdout,
            f"Packaged launcher check failed: {verify.stdout} {verify.stderr}")
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    answers = ("9", "1", "12345", "2", "DEMO-A17", "Provmarke", "2",
               "DEMO-B42", "Provmarke", "", "3",
               "2", "1", stamp, "12345", "2", "3", "ja", "ja", "190", "50", "0", "240", "ja",
               "2", "2", stamp, "12345", "2", "3", "ja", "ja", "175", "65", "10", "250", "ja", "0")
    manual = run(base + ["Mata-In-Testkassor.cmd", "--no-browser"], unpacked, with_python,
                 "\n".join(answers) + "\n")
    require(manual.returncode == 0 and manual.stdout.count("Kassa sparad") == 2 and
            "Ogiltigt fysiskt antal." in manual.stdout, f"Manual launcher check failed: {manual.stderr}")
    print("Windows: both CMD launchers tested, missing Python explained, list input retried.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--require-windows", action="store_true")
    args = parser.parse_args()
    require(re.fullmatch(r"[a-f0-9]{40}", args.revision), "Expected a full commit SHA.")
    require(not args.require_windows or os.name == "nt", "Windows verification requires a Windows runner.")
    with TemporaryDirectory(prefix="smartprice package ") as temp:
        root = Path(temp)
        unpacked = root / "unpacked ZIP"
        digest = verify_and_extract(args.zip, unpacked, args.revision)
        test_portable(unpacked, os.environ)
        if os.name == "nt":
            test_windows(unpacked, root / "empty local profile")
            print(f"WINDOWS_ZIP_VERIFIED_SHA256={digest}")
        else:
            print(f"PORTABLE_ZIP_VERIFIED_SHA256={digest}")


if __name__ == "__main__":
    main()
