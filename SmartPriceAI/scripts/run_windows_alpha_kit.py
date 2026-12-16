"""Run a pinned SmartPrice acceptance package without touching any ordinary list."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable", action="store_true", help="preflight only: does not certify Windows")
    args = parser.parse_args()
    if not args.portable and os.name != "nt":
        parser.error("Det här provet måste köras på Windows. Använd --portable enbart för förkontroll.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    with tempfile.NamedTemporaryFile(prefix=f"SmartPrice-prov-{stamp}-", suffix=".txt",
                                     dir=ROOT, delete=False) as report_file:
        report = Path(report_file.name)

    result, output, revision, digest = 1, "", "okänd", "ej verifierad"
    try:
        candidate = json.loads((ROOT / "KANDIDAT.json").read_text(encoding="utf-8"))
        revision = candidate["revision"]
        digest = candidate["sha256"]
        if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Ogiltig versionsinformation.")
        archive = ROOT / f"SmartPrice-Alfatest-{revision[:7]}.zip"
        if sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError("Kandidatens kontrollsumma matchar inte. Ingen startfil kördes.")
        verifier = (ROOT / "test_windows_alpha_package.py").resolve()
        cmd = [sys.executable, "-B", str(verifier), str(archive), "--revision", revision]
        if not args.portable:
            cmd.append("--require-windows")
        run = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=180, encoding="utf-8",
                             errors="replace", env=dict(os.environ, PYTHONUTF8="1", PYTHONPATH=""))
        output = run.stdout + run.stderr
        marker = f"{'WINDOWS' if os.name == 'nt' else 'PORTABLE'}_ZIP_VERIFIED_SHA256={digest}"
        if run.returncode == 0 and marker in output:
            result = 0
        elif run.returncode == 0:
            output += "\nTestet gav ingen verifierad kontrollsumma."
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        output = str(exc)

    if result:
        status = "UNDERKÄND / AVBRUTEN"
    elif args.portable:
        status = "PORTABEL FÖRKONTROLL GODKÄND – INTE WINDOWS-VERIFIERING"
    else:
        status = "AUTOMATISKT WINDOWS-PROV GODKÄNT"
    for private, replacement in ((str(ROOT), "<PROVMAPP>"), (tempfile.gettempdir(), "<TEMP>"),
                                  (str(Path.home()), "<HEM>")):
        if private not in ("", "/", "\\"):
            output = re.sub(re.escape(private), lambda _: replacement, output, flags=re.IGNORECASE)
    report.write_text(f"{status}\nKandidat: {revision}\nSHA-256: {digest}\nUTC: {stamp}\n"
                      f"Plattform: {platform.system()} | Python: {platform.python_version()}\n\n"
                      f"{output.rstrip()}\n", encoding="utf-8")
    print(status)
    print(f"Resultat: {report.name}")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
