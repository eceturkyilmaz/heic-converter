"""Convert HEIC/HEIF images to JPG or PNG, saved next to the originals.

    heic_convert.py --format jpg FILE_OR_FOLDER [...]

Explorer starts this program once per selected file. Each copy drops its files
into a small queue folder; the first copy takes a lock and converts everything,
the others exit straight away. That way a selection gets one progress window.
"""
import argparse
import msvcrt
import os
import sys
import tempfile
import threading
import time
import uuid

QUEUE = os.path.join(tempfile.gettempdir(), "HeicConverterQueue")
STALE_SECONDS = 60    # jobs left behind by a crashed run are ignored after this
SETTLE_SECONDS = 1.0  # how long to wait for Explorer to start more copies
JPG_QUALITY = 95


# ---------------------------------------------------------------- queue

def enqueue(fmt, paths):
    os.makedirs(QUEUE, exist_ok=True)
    name = os.path.join(QUEUE, f"{time.time_ns()}-{uuid.uuid4().hex}")
    with open(name + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join([fmt, *paths]))
    os.replace(name + ".tmp", name + ".job")  # appears complete or not at all


def pending():
    return sorted(n for n in os.listdir(QUEUE) if n.endswith(".job"))


def take_jobs():
    """Remove all queued jobs and return them as (format, path) pairs."""
    result = []
    for name in pending():
        full = os.path.join(QUEUE, name)
        try:
            stale = time.time() - os.path.getmtime(full) > STALE_SECONDS
            with open(full, encoding="utf-8") as f:
                fmt, *paths = f.read().split("\n")
            os.remove(full)
        except OSError:
            continue  # briefly held by e.g. antivirus; picked up next time
        if not stale:
            result += [(fmt, p) for p in paths]
    return result


def try_lock():
    f = open(os.path.join(QUEUE, "lock"), "a+b")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f  # Windows releases the lock if we crash
    except OSError:
        f.close()
        return None


# ---------------------------------------------------------------- conversion

def save_new(folder, stem, ext, data):
    """Write data to a new file, never replacing an existing one."""
    n = 0
    while True:
        suffix = f" ({n})" if n else ""
        target = os.path.join(folder, f"{stem}{suffix}.{ext}")
        try:
            f = open(target, "xb")
        except FileExistsError:
            n += 1
            continue
        try:
            with f:
                f.write(data)
        except BaseException:
            os.remove(target)  # e.g. disk full: leave no broken image behind
            raise
        return target


def convert(path, fmt):
    import io
    from PIL import Image
    import pillow_heif
    pillow_heif.register_heif_opener()

    with Image.open(path) as img:
        img.load()  # also applies the photo's rotation
        exif = img.info.get("exif")
        options = {"icc_profile": img.info.get("icc_profile")}
        if fmt == "jpg":
            if img.has_transparency_data:  # JPG has no transparency: use white
                rgba = img.convert("RGBA")
                img = Image.new("RGB", rgba.size, "white")
                img.paste(rgba, mask=rgba.getchannel("A"))
            elif img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            options.update(format="JPEG", quality=JPG_QUALITY, optimize=True)
            if exif and len(exif) > 65000:  # more than a JPG can hold
                exif = None
        else:
            options["format"] = "PNG"
        if exif:
            options["exif"] = exif
        out = io.BytesIO()
        img.save(out, **options)

    folder, name = os.path.split(os.path.abspath(path))
    target = save_new(folder, os.path.splitext(name)[0], fmt, out.getbuffer())
    try:  # keep the date so sorting by date still works
        st = os.stat(path)
        os.utime(target, (st.st_atime, st.st_mtime))
    except OSError:
        pass
    return target


class Batch:
    """Converts queued files in the background; the window reads its counters."""

    def __init__(self):
        self.total = self.done = 0
        self.errors = []
        self.cancelled = False
        self.finished = False

    def run(self):
        try:
            self._run()
        except Exception as e:
            self.errors.append(f"Unexpected problem: {e}")
        finally:
            self.finished = True

    def _run(self):
        from concurrent.futures import ThreadPoolExecutor
        workers = min(4, os.cpu_count() or 1)  # big photos need lots of memory
        with ThreadPoolExecutor(workers) as pool:
            last_activity = time.monotonic()
            while True:
                jobs = take_jobs()
                if jobs and not self.cancelled:
                    self.total += len(jobs)
                    for fmt, path in jobs:
                        pool.submit(self._one, path, fmt)
                if jobs or self.done < self.total:
                    last_activity = time.monotonic()
                if time.monotonic() - last_activity > SETTLE_SECONDS:
                    return
                time.sleep(0.1)

    def _one(self, path, fmt):
        try:
            if not self.cancelled:
                convert(path, fmt)
        except Exception as e:
            self.errors.append(f"{os.path.basename(path)}: {friendly(e)}")
        finally:
            with _count_lock:
                self.done += 1


_count_lock = threading.Lock()


def friendly(e):
    from PIL import UnidentifiedImageError
    if isinstance(e, UnidentifiedImageError):
        return "not a valid image, or the file is damaged"
    if isinstance(e, FileNotFoundError):
        return "file not found"
    if isinstance(e, PermissionError):
        return "no permission to read the file or save in this folder"
    return str(e) or type(e).__name__


# ---------------------------------------------------------------- window

def run_with_window(batch):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("HEIC Converter")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=16)
    frame.pack()
    label = ttk.Label(frame, text="Starting...", width=48)
    label.pack(anchor="w")
    bar = ttk.Progressbar(frame, length=340)
    bar.pack(pady=10)

    def cancel():
        batch.cancelled = True
        button.config(state="disabled")

    button = ttk.Button(frame, text="Cancel", command=cancel)
    button.pack(anchor="e")
    root.protocol("WM_DELETE_WINDOW", cancel)

    def refresh():
        if batch.finished:
            root.destroy()
            return
        if batch.cancelled:
            label.config(text="Cancelling...")
        elif batch.total:
            label.config(text=f"Converted {batch.done} of {batch.total}")
            bar.config(maximum=batch.total, value=batch.done)
        root.after(100, refresh)

    threading.Thread(target=batch.run, daemon=True).start()
    refresh()
    root.mainloop()


def message_box(text):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, "HEIC Converter", 0x30 | 0x10000)


def show_errors(batch):
    lines = batch.errors[:15]
    if len(batch.errors) > 15:
        lines.append(f"...and {len(batch.errors) - 15} more")
    message_box("Some files could not be converted:\n\n" + "\n".join(lines))


def expand(paths):
    """Replace each folder by the HEIC files directly inside it."""
    files = []
    for path in map(os.path.abspath, paths):
        if os.path.isdir(path):
            files += [e.path for e in os.scandir(path)
                      if e.is_file() and e.name.lower().endswith((".heic", ".heif"))]
        else:
            files.append(path)
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--format", choices=["jpg", "png"], default="jpg")
    parser.add_argument("--quiet", action="store_true",
                        help="no windows; print errors instead")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()

    files = expand(args.files)
    if not files:
        message = "There are no HEIC files in this folder."
        print(message) if args.quiet else message_box(message)
        return 0
    enqueue(args.format, files)
    failed = False
    # Look again after unlocking: a job may have arrived just before we let go.
    while pending():
        lock = try_lock()
        if lock is None:
            break  # another copy is running and will take our files
        batch = Batch()
        with lock:
            batch.run() if args.quiet else run_with_window(batch)
        if batch.errors:
            failed = True
            if args.quiet:
                print("\n".join(batch.errors), file=sys.stderr)
            else:
                show_errors(batch)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
