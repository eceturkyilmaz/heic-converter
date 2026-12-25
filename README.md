# HEIC Converter

Adds "Convert to JPG" and "Convert to PNG" to the Windows right-click menu for HEIC/HEIF photos.

## Use

1. Select one or more HEIC files (up to 100) in File Explorer.
2. Right-click and choose **Show more options** (or press Shift+F10).
3. Choose **Convert to JPG** or **Convert to PNG**.

For more than 100 photos, right-click the folder that contains them and choose **Show more options > Convert HEIC photos to JPG**. Subfolders are not included.

New images are saved next to the originals. The originals are not changed, and existing files are never overwritten: you get `photo (1).jpg` instead.

## JPG or PNG?

Use JPG for photos: it opens everywhere, the files are small, and quality is set high (95). PNG avoids any further quality loss, but photos become several times larger.

## Install / uninstall

1. Install [Python](https://www.python.org/downloads/) if you do not have it, and tick **Add python.exe to PATH**.
2. On the GitHub page, choose **Code > Download ZIP** and extract it to a folder you will keep.
3. Double-click `install.bat`. It needs internet the first time. Conversion itself works offline.

To remove the menu entries, double-click `uninstall.bat`.

If you move or rename this folder, run `install.bat` again, because the menu points to this location.
