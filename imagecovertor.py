import os
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageOps, ExifTags
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

SUPPORTED_FORMATS = {
    "JPEG": "JPEG",
    "PNG": "PNG",
    "WEBP": "WEBP",
    "BMP": "BMP",
    "TIFF": "TIFF"
}

DEFAULT_QUALITY = 85
DEFAULT_MAX_SIZE = 0 


def human_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ImageConverterApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Image Format Converter")
        self.root.geometry("820x520")

        self.files = []  
        self.dest_dir = Path.cwd()
        self.output_format = tk.StringVar(value="JPEG")
        self.quality = tk.IntVar(value=DEFAULT_QUALITY)
        self.max_size = tk.IntVar(value=DEFAULT_MAX_SIZE)
        self.preserve_exif = tk.BooleanVar(value=True)
        self.overwrite = tk.BooleanVar(value=False)
        self._stop_requested = False

        self._build_ui()

    def _build_ui(self):
        top = ttk.Frame(self.root)
        top.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        left = ttk.Frame(top)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        right = ttk.Frame(top, width=300)
        right.pack(side=tk.RIGHT, fill=tk.Y)

        # File listbox with scrollbar
        self.file_listbox = tk.Listbox(left, selectmode=tk.EXTENDED)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(left, orient=tk.VERTICAL, command=self.file_listbox.yview)
        scrollbar.pack(side=tk.LEFT, fill=tk.Y)
        self.file_listbox.config(yscrollcommand=scrollbar.set)

        # Buttons under file list
        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill=tk.X, pady=6)
        add_btn = ttk.Button(btn_frame, text="Add files...", command=self.add_files)
        add_btn.pack(side=tk.LEFT, padx=3)
        add_dir_btn = ttk.Button(btn_frame, text="Add folder...", command=self.add_folder)
        add_dir_btn.pack(side=tk.LEFT, padx=3)
        remove_btn = ttk.Button(btn_frame, text="Remove selected", command=self.remove_selected)
        remove_btn.pack(side=tk.LEFT, padx=3)
        clear_btn = ttk.Button(btn_frame, text="Clear list", command=self.clear_list)
        clear_btn.pack(side=tk.LEFT, padx=3)

        # Right pane: options and actions
        opts = ttk.LabelFrame(right, text="Options")
        opts.pack(fill=tk.X, padx=6, pady=6)

        ttk.Label(opts, text="Output format:").grid(row=0, column=0, sticky=tk.W, padx=6, pady=4)
        fmt_combo = ttk.Combobox(opts, textvariable=self.output_format, values=list(SUPPORTED_FORMATS.keys()), state="readonly")
        fmt_combo.grid(row=0, column=1, sticky=tk.EW, padx=6, pady=4)
        fmt_combo.current(0)

        ttk.Label(opts, text="Quality (JPEG/WebP):").grid(row=1, column=0, sticky=tk.W, padx=6, pady=4)
        quality_spin = ttk.Spinbox(opts, from_=10, to=100, textvariable=self.quality, width=6)
        quality_spin.grid(row=1, column=1, sticky=tk.W, padx=6)

        ttk.Label(opts, text="Max dimension (px):").grid(row=2, column=0, sticky=tk.W, padx=6, pady=4)
        max_spin = ttk.Spinbox(opts, from_=0, to=10000, textvariable=self.max_size, width=8)
        max_spin.grid(row=2, column=1, sticky=tk.W, padx=6)
        ttk.Label(opts, text="(0 = no resize)").grid(row=2, column=2, sticky=tk.W, padx=6)

        exif_cb = ttk.Checkbutton(opts, text="Preserve EXIF metadata", variable=self.preserve_exif)
        exif_cb.grid(row=3, column=0, columnspan=2, sticky=tk.W, padx=6, pady=4)

        overwrite_cb = ttk.Checkbutton(opts, text="Overwrite existing files", variable=self.overwrite)
        overwrite_cb.grid(row=4, column=0, columnspan=2, sticky=tk.W, padx=6, pady=4)

        # Destination folder
        dest_frame = ttk.LabelFrame(right, text="Destination")
        dest_frame.pack(fill=tk.X, padx=6, pady=6)
        self.dest_label = ttk.Label(dest_frame, text=str(self.dest_dir), wraplength=260)
        self.dest_label.pack(side=tk.TOP, fill=tk.X, padx=6, pady=4)
        choose_btn = ttk.Button(dest_frame, text="Choose folder...", command=self.choose_dest)
        choose_btn.pack(side=tk.TOP, padx=6, pady=4)

        # Actions
        action_frame = ttk.Frame(right)
        action_frame.pack(fill=tk.X, padx=6, pady=6)
        convert_btn = ttk.Button(action_frame, text="Start conversion", command=self.start_conversion)
        convert_btn.pack(side=tk.LEFT, padx=6)
        stop_btn = ttk.Button(action_frame, text="Stop", command=self.request_stop)
        stop_btn.pack(side=tk.LEFT, padx=6)

        # Progress & log
        bottom = ttk.Frame(self.root)
        bottom.pack(fill=tk.BOTH, expand=False, padx=8, pady=(0,8))

        self.progress = ttk.Progressbar(bottom, orient=tk.HORIZONTAL, length=600, mode="determinate")
        self.progress.pack(fill=tk.X, padx=6, pady=6)

        log_frame = ttk.LabelFrame(bottom, text="Log")
        log_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.log_widget = scrolledtext.ScrolledText(log_frame, height=8, state=tk.DISABLED)
        self.log_widget.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # Bind double click to open file
        self.file_listbox.bind("<Double-Button-1>", self.open_selected_in_explorer)

    # ---------- UI helpers ----------
    def log(self, text: str):
        timestamped = f"[{human_time()}] {text}\n"
        self.log_widget.configure(state=tk.NORMAL)
        self.log_widget.insert(tk.END, timestamped)
        self.log_widget.see(tk.END)
        self.log_widget.configure(state=tk.DISABLED)
        print(timestamped, end="")  # also print to console

    def add_files(self):
        paths = filedialog.askopenfilenames(title="Select image files",
                                            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff"), ("All files", "*.*")])
        for p in paths:
            self._add_file(Path(p))

    def add_folder(self):
        folder = filedialog.askdirectory(title="Select folder with images")
        if not folder:
            return
        folder = Path(folder)
        count = 0
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp", "*.bmp", "*.tif", "*.tiff"):
            for f in folder.rglob(ext):
                self._add_file(f)
                count += 1
        self.log(f"Added {count} images from folder {folder}")

    def _add_file(self, p: Path):
        if not p.exists():
            return
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"):
            if p not in self.files:
                self.files.append(p)
                self.file_listbox.insert(tk.END, str(p))
        else:
            self.log(f"Skipped unsupported file: {p}")

    def remove_selected(self):
        sel = list(self.file_listbox.curselection())
        sel.reverse()
        for i in sel:
            txt = self.file_listbox.get(i)
            try:
                p = Path(txt)
                self.files.remove(p)
            except Exception:
                pass
            self.file_listbox.delete(i)

    def clear_list(self):
        self.files.clear()
        self.file_listbox.delete(0, tk.END)

    def choose_dest(self):
        d = filedialog.askdirectory(title="Choose destination folder", initialdir=str(self.dest_dir))
        if d:
            self.dest_dir = Path(d)
            self.dest_label.config(text=str(self.dest_dir))

    def open_selected_in_explorer(self, _event):
        sel = self.file_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        p = Path(self.file_listbox.get(idx))
        if p.exists():
            if sys.platform.startswith("win"):
                os.startfile(p.parent)
            elif sys.platform.startswith("darwin"):
                os.system(f"open {p.parent}")
            else:
                os.system(f"xdg-open {p.parent}")

    # ---------- Conversion logic ----------
    def start_conversion(self):
        if not self.files:
            messagebox.showinfo("No files", "Please add some image files first.")
            return
        if not self.dest_dir.exists():
            try:
                self.dest_dir.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                messagebox.showerror("Error", f"Cannot create destination folder: {e}")
                return

        self._stop_requested = False
        t = threading.Thread(target=self._convert_worker, daemon=True)
        t.start()

    def request_stop(self):
        self._stop_requested = True
        self.log("Stop requested; worker will stop after current file.")

    def _convert_worker(self):
        total = len(self.files)
        self.progress["maximum"] = total
        self.progress["value"] = 0
        success = 0
        failures = 0

        out_fmt = SUPPORTED_FORMATS.get(self.output_format.get(), "JPEG")
        quality = max(10, min(100, int(self.quality.get())))
        max_dim = max(0, int(self.max_size.get()))
        preserve_exif = bool(self.preserve_exif.get())
        overwrite = bool(self.overwrite.get())

        self.log(f"Starting conversion: {total} file(s) -> format {out_fmt}, quality {quality}, max_dim {max_dim}, preserve_exif {preserve_exif}")

        for idx, p in enumerate(list(self.files), start=1):
            if self._stop_requested:
                self.log("Conversion stopped by user.")
                break
            try:
                self.log(f"Processing [{idx}/{total}]: {p}")
                out_path = self._compute_output_path(p, out_fmt, overwrite)
                self._process_single(p, out_path, out_fmt, quality, max_dim, preserve_exif)
                self.log(f"Saved -> {out_path}")
                success += 1
            except Exception as e:
                failures += 1
                tb = traceback.format_exc()
                self.log(f"Failed {p}: {e}\n{tb}")
            finally:
                self.progress["value"] = idx

        self.log(f"Finished. Success: {success}, Failures: {failures}")
        messagebox.showinfo("Done", f"Conversion finished.\nSuccess: {success}\nFailures: {failures}")

    def _compute_output_path(self, src: Path, out_fmt: str, overwrite: bool) -> Path:
        suffix = "." + out_fmt.lower()
        name = src.stem
        candidate = self.dest_dir / (name + suffix)
        if overwrite:
            return candidate
        # if exists, make new name with index
        i = 1
        while candidate.exists():
            candidate = self.dest_dir / f"{name}_{i}{suffix}"
            i += 1
        return candidate

    def _process_single(self, src: Path, dst: Path, out_fmt: str, quality: int, max_dim: int, preserve_exif: bool):
        # Open with Pillow
        with Image.open(src) as im:
            # Convert mode if needed
            save_kwargs = {}
            if out_fmt.upper() == "JPEG":
                # JPEG doesn't support alpha channel; convert to RGB
                if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                    im = ImageOps.exif_transpose(im.convert("RGBA"))
                    background = Image.new("RGB", im.size, (255, 255, 255))
                    background.paste(im, mask=im.split()[3])  # 3 is alpha
                    im = background
                else:
                    im = ImageOps.exif_transpose(im.convert("RGB"))
                save_kwargs["quality"] = quality
                save_kwargs["subsampling"] = 0  # better quality by default
            elif out_fmt.upper() == "WEBP":
                # WebP supports transparency
                if im.mode not in ("RGB", "RGBA"):
                    im = ImageOps.exif_transpose(im.convert("RGBA"))
                save_kwargs["quality"] = quality
                save_kwargs["method"] = 6
            else:
                # For PNG, BMP, TIFF - keep mode but ensure exif transpose
                im = ImageOps.exif_transpose(im)

            # Resize if requested
            if max_dim > 0:
                im = self._resize_preserve_aspect(im, max_dim)

            # EXIF
            exif_bytes = None
            if preserve_exif:
                try:
                    exif = im.info.get("exif")
                    if exif:
                        exif_bytes = exif
                except Exception:
                    exif_bytes = None

            # Ensure parent exists
            dst.parent.mkdir(parents=True, exist_ok=True)

            # Final save
            # For formats that accept exif argument, pass it
            if exif_bytes and out_fmt.upper() in ("JPEG", "TIFF",):
                im.save(dst, format=out_fmt, exif=exif_bytes, **save_kwargs)
            else:
                im.save(dst, format=out_fmt, **save_kwargs)

    @staticmethod
    def _resize_preserve_aspect(im: Image.Image, max_dim: int) -> Image.Image:
        w, h = im.size
        if w <= max_dim and h <= max_dim:
            return im
        # Determine scale
        if w >= h:
            new_w = max_dim
            new_h = int(h * (max_dim / w))
        else:
            new_h = max_dim
            new_w = int(w * (max_dim / h))
        return im.resize((new_w, new_h), Image.LANCZOS)


def main():
    try:
        import PIL
    except Exception:
        print("Pillow is required. Install with: pip install pillow")
        return

    root = tk.Tk()
    app = ImageConverterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
