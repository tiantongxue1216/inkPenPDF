"""One command to rebuild both distributables.

    python tools/build_release.py            # onedir + onefile + zip + selfcheck
    python tools/build_release.py --dir      # onedir only (fast)

The onedir build is the recommended download: it runs from a normal folder, so
group policies that block execution from %TEMP% never get in the way. The
onefile build is kept for people who want a single file.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
DIST = os.path.join(ROOT, "dist")
RELEASE = os.path.join(ROOT, "release")
WORK = os.path.join(ROOT, "_work")
NAME = "InkPenPDF"

#: big files nothing in this app touches; dropping them saves ~25 MB
TRIM = [
    "pymupdf/layout",
    "pymupdf/mupdf-devel",
    "PySide6/opengl33sw.dll",
    "PySide6/opengl32sw.dll",
]


def run(args: list[str]) -> None:
    print("$", " ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def pyinstaller(onedir: bool, distpath: str, workpath: str, name: str) -> None:
    mode = "--onedir" if onedir else "--onefile"
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            mode,
            "--windowed",
            "--name",
            name,
            "--icon",
            os.path.join("assets", "app.ico"),
            "--add-data",
            "assets;assets",
            "--distpath",
            distpath,
            "--workpath",
            workpath,
            "main.py",
        ]
    )


def trim(package: str) -> int:
    internal = os.path.join(package, "_internal")
    saved = 0
    for rel in TRIM:
        path = os.path.join(internal, *rel.split("/"))
        if not os.path.exists(path):
            continue
        if os.path.isdir(path):
            saved += sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(path) for f in fs)
            shutil.rmtree(path)
        else:
            saved += os.path.getsize(path)
            os.remove(path)
    return saved


def write_launcher(package: str) -> str:
    """The .cmd must be GBK: cmd.exe parses batch files in the ANSI code page."""
    template = os.path.join(ROOT, "tools", "release", "launcher.cmd.txt")
    target = os.path.join(package, "启动墨笔PDF.cmd")
    text = open(template, encoding="utf-8").read()
    with open(target, "wb") as fh:
        fh.write(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("gbk"))
    return target


def add_docs(package: str) -> None:
    src = os.path.join(ROOT, "tools", "release", "使用说明.txt")
    shutil.copy(src, os.path.join(package, "使用说明.txt"))


def selfcheck(exe: str) -> bool:
    print("--- selfcheck:", exe)
    result = subprocess.run([exe, "--selfcheck"], capture_output=True, text=True, timeout=180)
    print(result.stdout.strip())
    if result.returncode != 0:
        print("!!! selfcheck failed with", result.returncode)
    return result.returncode == 0


def zip_package(package: str) -> str:
    os.makedirs(RELEASE, exist_ok=True)
    target = os.path.join(RELEASE, f"{NAME}-win64.zip")
    if os.path.exists(target):
        os.remove(target)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for folder, _, files in os.walk(package):
            for name in files:
                full = os.path.join(folder, name)
                zf.write(full, os.path.join(NAME, os.path.relpath(full, package)))
    return target


def main() -> int:
    dir_only = "--dir" in sys.argv
    ok = True

    pyinstaller(True, OUT, WORK, NAME)
    package = os.path.join(OUT, NAME)
    saved = trim(package)
    write_launcher(package)
    add_docs(package)
    print(f"trimmed {saved / 1048576:.1f} MB")
    ok &= selfcheck(os.path.join(package, NAME + ".exe"))
    archive = zip_package(package)
    print(f"zip: {archive} {os.path.getsize(archive) / 1048576:.1f} MB")

    if not dir_only:
        pyinstaller(False, DIST, os.path.join(ROOT, "_work2"), NAME + "-single")
        single = os.path.join(DIST, NAME + "-single.exe")
        ok &= selfcheck(single)
        os.makedirs(RELEASE, exist_ok=True)
        shutil.copy(single, os.path.join(RELEASE, NAME + ".exe"))
        print(f"single: {os.path.getsize(single) / 1048576:.1f} MB")

    print("ALL GOOD" if ok else "SOMETHING FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
