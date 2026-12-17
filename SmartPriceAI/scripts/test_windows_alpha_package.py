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
        require(manifest["revision"] == revision and manifest["format"] == 2
                and manifest["test_only"] is False and manifest["fixtures_test_only"] is True,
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


def run_guided(argv, cwd, env, storage):
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    answers = ("1", "12345", "2", "DEMO-A17", "Provmarke", "2",
               "DEMO-B42", "Provmarke", "3", "4", "1",
               "2", "1", stamp, "12345", "2", "3", "ja", "ja", "190", "50", "0", "240", "ja", "ja",
               "2", "2", stamp, "12345", "2", "3", "ja", "ja", "175", "65", "10", "250", "ja", "ja", "0")
    created = run(argv, cwd, env, "\n".join(answers) + "\n")
    require(created.returncode == 0 and created.stdout.count("Kassa sparad") == 2
            and "Välj 0, 1, 2, 3 eller 5." in created.stdout
            and "https://www.google.com/search?" in created.stdout,
            f"Guided startup failed: {created.stdout} {created.stderr}")
    files = sorted(storage.glob("lista-*/*.json"))
    require(len(files) == 3, "Expected one local list and exactly two saved checkouts.")
    saved = {p: p.read_bytes() for p in files}
    opened = run(argv, cwd, env, "1\n0\n")
    require(opened.returncode == 0 and "Leverans: 1)" not in opened.stdout
            and "https://www.google.com/search?" in opened.stdout,
            "The same list did not reopen on a second launch.")
    require({p: p.read_bytes() for p in files} == saved, "A read-only restart changed files.")
    isolated = run(argv[:-1] + ["annan-lista"], cwd, env,
                   "2\n12345\n1\nDEMO-C10\nProvmarke\n1\n0\n")
    second = storage / "lista-annan-lista" / "inkopslista.json"
    require(isolated.returncode == 0 and second.is_file()
            and set(json.loads(second.read_text(encoding="utf-8"))["items"]) == {"demo-c10"}
            and {p: p.read_bytes() for p in files} == saved,
            "Creating a separate delivery list changed the original list or its reviews.")
    rejected = run(argv[:-1] + ["../inte-en-lista"], cwd, env, "0\n")
    require(rejected.returncode != 0 and "Listnamn" in rejected.stderr,
            "Invalid local list identifiers must be rejected.")
    # Exercise the actual launcher with an unavailable quote, a correction in
    # the same minute, then explicit recovery from an unreadable saved file.
    def review(slot, goods, shipping, fees, total, available):
        return ("2", slot, stamp, "12345", "2", "3", "ja", "ja",
                goods, shipping, fees, total, "ja", available)
    blocked = run(argv, cwd, env, "\n".join(("5", "1", stamp, "ja", "0")) + "\n")
    require(blocked.returncode == 0 and "Spärr sparad utan kassabelopp" in blocked.stdout
            and "Frakt från kassan" not in blocked.stdout
            and "Kassa sparad" not in blocked.stdout,
            f"Guided block was not saved as a status: {blocked.stdout} {blocked.stderr}")
    blocked_probe = """import sys
from pathlib import Path
from unittest.mock import patch
from alfaprov import payload, workflow
with patch('socket.socket', side_effect=AssertionError('unexpected network')):
    result = payload(workflow.Session(Path(sys.argv[1])).app())
    assert result['status'] == 'only_complete_option'
    assert [row['total'] for row in result['options']] == ['250.00']
    assert result['capture_coverage']['merchants'][0]['status'] == 'checkout_not_purchasable'
"""
    probe_cwd = cwd / "SmartPriceAI" if (cwd / "SmartPriceAI").is_dir() else cwd
    hidden = run([sys.executable, "-B", "-c", blocked_probe, str(files[0].parent)], probe_cwd, env)
    require(hidden.returncode == 0, f"Blocked merchant still ranked after restart: {hidden.stderr}")
    changes = review("1", "192", "50", "0", "242", "ja") + ("ja", "0")
    fixed = run(argv, cwd, env, "\n".join(changes) + "\n")
    require(fixed.returncode == 0 and fixed.stdout.count("Kassa sparad") == 1
            and "finns kvar i historiken" in fixed.stdout,
            f"Guided correction or buyability failed: {fixed.stdout} {fixed.stderr}")
    damaged = files[0].parent / "review-oljemagasinet.se-damaged.json"
    damaged.write_bytes(b"{")
    recovery = review("2", "176", "65", "10", "251", "ja") + ("ja", "0")
    recovered = run(argv, cwd, env, "\n".join(recovery) + "\n")
    require(recovered.returncode == 0 and "finns kvar i historiken" in recovered.stdout
            and damaged.read_bytes() == b"{" and {p: p.read_bytes() for p in files} == saved,
            f"Guided recovery changed history or failed: {recovered.stdout} {recovered.stderr}")
    probe = """import json, sys
from pathlib import Path
from unittest.mock import patch
from alfaprov import payload, workflow
with patch('socket.socket', side_effect=AssertionError('unexpected network')):
    result = payload(workflow.Session(Path(sys.argv[1])).app())
    assert result['status'] == 'compared'
    assert [row['total'] for row in result['options']] == ['242.00', '251.00']
    assert [row['total'] for row in result['best_options']] == ['242.00']
"""
    checked = run([sys.executable, "-B", "-c", probe, str(files[0].parent)],
                  cwd / "SmartPriceAI" if (cwd / "SmartPriceAI").is_dir() else cwd, env)
    require(checked.returncode == 0, f"Guided comparison did not reopen: {checked.stderr}")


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
    missing_guided = run(base + ["Starta-SmartPrice.cmd", "--no-browser"], unpacked, clean)
    require(missing_guided.returncode == 10 and "Python 3.10" in missing_guided.stderr,
            f"No-Python guided check failed: {missing_guided.stderr}")
    with_python = dict(clean, PATH=system_path + os.pathsep + str(Path(sys.executable).parent))
    verify = run(base + ["Starta-Alfatest.cmd", "--verify"], unpacked, with_python)
    require(verify.returncode == 0 and "30/30" in verify.stdout,
            f"Packaged launcher check failed: {verify.stdout} {verify.stderr}")
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    answers = ("9", "1", "12345", "2", "DEMO-A17", "Provmarke", "2",
               "DEMO-B42", "Provmarke", "", "3",
               "2", "1", stamp, "12345", "2", "3", "ja", "ja", "190", "50", "0", "240", "ja", "ja",
               "2", "2", stamp, "12345", "2", "3", "ja", "ja", "175", "65", "10", "250", "ja", "ja", "0")
    manual = run(base + ["Mata-In-Testkassor.cmd", "--no-browser"], unpacked, with_python,
                 "\n".join(answers) + "\n")
    require(manual.returncode == 0 and manual.stdout.count("Kassa sparad") == 2 and
            "Ogiltigt fysiskt antal." in manual.stdout, f"Manual launcher check failed: {manual.stderr}")
    guided = base + ["Starta-SmartPrice.cmd", "--no-browser", "--session", "windows-prov"]
    run_guided(guided, unpacked, with_python, clean_local / "SmartPricePrivatAlpha")
    print("Windows: three CMD launchers tested, including checkout correction, recovery and restart.")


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
            state = root / "clean user"
            state.mkdir()
            env = dict(os.environ, HOME=str(state), PYTHONPATH="", PYTHONNOUSERSITE="1", PYTHONUTF8="1")
            guided = [sys.executable, "-B", "-m", "alfaprov", "--guided", "--no-browser", "--session", "linux-prov"]
            run_guided(guided, unpacked / "SmartPriceAI", env, state / ".smartprice-privat-alpha")
            print("Guided list: correction and recovery survived restart; amountless block stayed out of ranking after restart.")
            print(f"PORTABLE_ZIP_VERIFIED_SHA256={digest}")


if __name__ == "__main__":
    main()
