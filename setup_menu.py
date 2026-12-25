"""Add (default) or remove (--uninstall) the Explorer right-click entries.

Only touches the current user's settings, so no administrator rights needed.
"""
import ctypes
import os
import subprocess
import sys
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
HEIC = r"Software\Classes\SystemFileAssociations\.heic\shell"
HEIF = r"Software\Classes\SystemFileAssociations\.heif\shell"
FOLDER = r"Software\Classes\Directory\shell"
# (registry key, menu text, format). Explorer hides file entries when more than
# 100 files are selected; the folder entry covers bigger batches.
ENTRIES = [
    (HEIC + r"\HeicToJpg", "Convert to JPG", "jpg"),
    (HEIC + r"\HeicToPng", "Convert to PNG", "png"),
    (HEIF + r"\HeicToJpg", "Convert to JPG", "jpg"),
    (HEIF + r"\HeicToPng", "Convert to PNG", "png"),
    (FOLDER + r"\HeicToJpg", "Convert HEIC photos to JPG", "jpg"),
]


def install():
    print("Installing the image libraries (needs internet the first time)...")
    subprocess.check_call([sys.executable, "-m", "venv", VENV])
    subprocess.check_call([
        os.path.join(VENV, "Scripts", "python.exe"), "-m", "pip", "install",
        "--quiet", "--disable-pip-version-check",
        "-r", os.path.join(HERE, "requirements.txt")])

    pythonw = os.path.join(VENV, "Scripts", "pythonw.exe")
    script = os.path.join(HERE, "heic_convert.py")
    for key, title, fmt in ENTRIES:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, title)
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, "imageres.dll,-72")
            # Without this, Explorer hides the entry above 15 files.
            winreg.SetValueEx(k, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
            with winreg.CreateKey(k, "command") as c:
                winreg.SetValueEx(c, None, 0, winreg.REG_SZ,
                                  f'"{pythonw}" "{script}" --format {fmt} "%1"')
    print("\nDone. Right-click HEIC files, choose 'Show more options',"
          "\nthen 'Convert to JPG' or 'Convert to PNG'.")


def uninstall():
    for key, _, _ in ENTRIES:
        for path in (key + r"\command", key):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            except FileNotFoundError:
                pass
    print("Removed from the right-click menu. You can now delete this folder.")


if __name__ == "__main__":
    uninstall() if "--uninstall" in sys.argv else install()
    # Tell Explorer that file associations changed.
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
