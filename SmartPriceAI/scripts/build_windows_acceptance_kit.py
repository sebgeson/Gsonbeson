"""Build the separate test kit around the already-built, unchanged product ZIP."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_windows_alpha import KIT, ROOT, text_bytes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--revision", required=True)
    a = p.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", a.revision) or a.archive.name != f"SmartPrice-Alfatest-{a.revision[:7]}.zip":
        p.error("Kandidatens fullständiga revision måste matcha filnamnet.")
    content = a.archive.read_bytes()
    digest = sha256(content).hexdigest()
    checksum = f"{digest}  {a.archive.name}\n"
    if a.archive.with_suffix(".sha256").read_text(encoding="ascii") != checksum:
        raise ValueError("Produktens sparade kontrollsumma matchar inte.")
    with ZipFile(a.archive) as original:
        manifest = json.loads(original.read("MANIFEST.json"))
        if manifest["revision"] != a.revision or manifest["fixtures_test_only"] is not True:
            raise ValueError("Kandidatens manifest matchar inte.")
    launcher = text_bytes(KIT / "Starta-Alfatest.cmd").decode()
    if launcher.count(" -m alfaprov %*") != 2:
        raise ValueError("Startfilens Python-rader matchar inte.")
    if launcher.count('pushd "%~dp0SmartPriceAI"') != 1:
        raise ValueError("Startfilens arbetsmapp matchar inte.")
    launcher = launcher.replace('pushd "%~dp0SmartPriceAI"', 'pushd "%~dp0"')
    launcher = launcher.replace(" -m alfaprov %*", ' "%~dp0run_windows_alpha_kit.py" %*')
    launcher = launcher.replace("Se START-HAR.txt.", "Se LAS-MIG.txt.").replace("popd\nexit /b %result%",
                    'popd\nif "%~1"=="" pause >nul\nexit /b %result%')
    files = {a.archive.name: content, a.archive.with_suffix(".sha256").name: checksum.encode("ascii"),
             "KANDIDAT.json": (json.dumps({"revision": a.revision, "sha256": digest}, indent=2) + "\n").encode(),
             "KOR-WINDOWS-PROV.cmd": launcher.replace("\n", "\r\n").encode(),
             "LAS-MIG.txt": text_bytes(KIT / "WINDOWS-PROV.txt")}
    for name in ("run_windows_alpha_kit.py", "test_windows_alpha_package.py", "build_windows_alpha.py"):
        files[name] = text_bytes(ROOT / "scripts" / name)
    a.out.mkdir(parents=True, exist_ok=True)
    target = a.out / f"SmartPrice-Windows-prov-{a.revision[:7]}.zip"
    with ZipFile(target, "x", ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            item = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system, item.external_attr = 3, 0o100644 << 16
            z.writestr(item, data, compress_type=ZIP_DEFLATED)
    print(target)


if __name__ == "__main__":
    main()
