#!/usr/bin/env python3
"""
ranimvi - Random Image Viewer for Windows
Usage: python ranimvi.py [directory] [interval_seconds]
"""

import sys
import random
import tkinter as tk
import tkinter.ttk as ttk
from tkinter import filedialog, messagebox
from pathlib import Path

try:
    from PIL import Image, ImageTk
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "エラー",
        "Pillow が必要です。\npip install Pillow を実行してください。"
    )
    sys.exit(1)

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif'}
DEFAULT_INTERVAL = 5.0


class IntervalDialog(tk.Toplevel):
    def __init__(self, parent, current_seconds, current_prob):
        super().__init__(parent)
        self.title("表示間隔の設定")
        self.resizable(False, False)
        self.result = None

        self.transient(parent)
        self.grab_set()

        frame = tk.Frame(self, padx=20, pady=15)
        frame.pack(fill=tk.BOTH, expand=True)

        # --- 表示間隔 ---
        tk.Label(frame, text="表示間隔（秒）:").pack(anchor=tk.W)

        self._label_var = tk.StringVar(value=f"{current_seconds} 秒")
        tk.Label(frame, textvariable=self._label_var, font=("", 12, "bold")).pack(pady=(4, 8))

        self._scale_var = tk.IntVar(value=int(current_seconds))
        scale = ttk.Scale(
            frame,
            from_=1, to=30,
            orient=tk.HORIZONTAL,
            variable=self._scale_var,
            length=260,
            command=self._on_scale
        )
        scale.pack()

        row = tk.Frame(frame)
        tk.Label(row, text="1秒").pack(side=tk.LEFT)
        tk.Label(row, text="30秒").pack(side=tk.RIGHT)
        row.pack(fill=tk.X, pady=(4, 0))

        # --- 目印の表示確率 ---
        tk.Label(frame, text="目印の表示確率:").pack(anchor=tk.W, pady=(16, 0))

        self._prob_label_var = tk.StringVar(value=f"{current_prob} %")
        tk.Label(frame, textvariable=self._prob_label_var, font=("", 12, "bold")).pack(pady=(4, 8))

        self._prob_var = tk.IntVar(value=int(current_prob))
        prob_scale = ttk.Scale(
            frame,
            from_=0, to=100,
            orient=tk.HORIZONTAL,
            variable=self._prob_var,
            length=260,
            command=self._on_prob_scale
        )
        prob_scale.pack()

        prob_row = tk.Frame(frame)
        tk.Label(prob_row, text="0%").pack(side=tk.LEFT)
        tk.Label(prob_row, text="100%").pack(side=tk.RIGHT)
        prob_row.pack(fill=tk.X, pady=(4, 0))

        btn_frame = tk.Frame(self, padx=20, pady=10)
        btn_frame.pack(fill=tk.X)
        tk.Button(btn_frame, text="OK", width=8, command=self._ok).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(btn_frame, text="キャンセル", width=8, command=self._cancel).pack(side=tk.RIGHT)

        self.bind("<Return>", lambda _: self._ok())
        self.bind("<Escape>", lambda _: self._cancel())

        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{px}+{py}")

        self.wait_window()

    def _on_scale(self, _=None):
        v = int(self._scale_var.get())
        self._label_var.set(f"{v} 秒")

    def _on_prob_scale(self, _=None):
        raw = self._prob_var.get()
        snapped = round(raw / 10) * 10
        self._prob_var.set(snapped)
        self._prob_label_var.set(f"{snapped} %")

    def _ok(self):
        self.result = (int(self._scale_var.get()), int(self._prob_var.get()))
        self.destroy()

    def _cancel(self):
        self.destroy()


class RanimviApp:
    def __init__(self, root: tk.Tk, directory: str, interval_sec: float):
        self.root = root
        self.directory = Path(directory)
        self.interval_ms = int(interval_sec * 1000)

        self._images: list[Path] = []
        self._index: int = 0
        self._paused: bool = False
        self._after_id = None
        self._photo = None
        self._resize_after_id = None
        self._current_path: Path | None = None
        self._marker_prob: int = 0

        self.root.title("ranimvi")
        self.root.geometry("800x600")
        self.root.configure(bg="#000000")

        self._canvas = tk.Canvas(self.root, bg="#000000", highlightthickness=0)
        self._canvas.pack(fill=tk.BOTH, expand=True)

        self._canvas.bind("<Button-1>", self._on_left_click)
        self._canvas.bind("<Button-3>", self._on_right_click)
        self.root.bind("<Configure>", self._on_resize)
        self.root.bind("<KeyPress>", self._on_key)

        self._menu = tk.Menu(self.root, tearoff=0)
        self._menu.add_command(label="設定...", command=self._open_interval_dialog)
        self._menu.add_command(label="フォルダを変更...", command=self._change_folder)
        self._menu.add_separator()
        self._menu.add_command(label="終了", command=self.root.destroy)

        if not self._scan_and_shuffle():
            messagebox.showerror("エラー", f"画像が見つかりません:\n{self.directory}")
            self.root.destroy()
            return

        self._show_current()
        self._schedule_next()

    def _scan_images(self) -> list[Path]:
        try:
            return [
                p for p in self.directory.iterdir()
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
            ]
        except OSError:
            return []

    def _scan_and_shuffle(self) -> bool:
        images = self._scan_images()
        if not images:
            return False
        random.shuffle(images)
        self._images = images
        self._index = 0
        return True

    def _schedule_next(self):
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
        if not self._paused:
            self._after_id = self.root.after(self.interval_ms, self._advance)

    def _advance(self):
        self._after_id = None
        self._index += 1
        if self._index >= len(self._images):
            self._scan_and_shuffle()
        self._show_current()
        self._schedule_next()

    def _show_current(self):
        if not self._images:
            return
        path = self._images[self._index]
        self._current_path = path
        self._render(path)
        self._update_marker()
        self._update_title()

    def _render(self, path: Path):
        try:
            img = Image.open(path)
            img.load()
        except Exception:
            self._next_skip()
            return

        cw = self._canvas.winfo_width()
        ch = self._canvas.winfo_height()
        if cw < 10 or ch < 10:
            cw, ch = 800, 600

        img_ratio = img.width / img.height
        canvas_ratio = cw / ch
        if img_ratio > canvas_ratio:
            new_w = cw
            new_h = int(cw / img_ratio)
        else:
            new_h = ch
            new_w = int(ch * img_ratio)

        resized = img.resize((new_w, new_h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(resized)

        self._canvas.delete("all")
        self._canvas.create_image(cw // 2, ch // 2, image=self._photo, anchor=tk.CENTER)

    def _next_skip(self):
        self._images.pop(self._index)
        if self._index >= len(self._images):
            if not self._scan_and_shuffle():
                return
        self._show_current()

    def _update_title(self):
        name = self._current_path.name if self._current_path else ""
        total = len(self._images)
        idx = self._index + 1
        paused = " [停止中]" if self._paused else ""
        self.root.title(f"ranimvi - {name} ({idx}/{total}){paused}")

    def _update_marker(self):
        self._canvas.delete("marker")
        if self._marker_prob > 0 and random.randint(1, 100) <= self._marker_prob:
            r = 7
            margin = 14
            cw = self._canvas.winfo_width()
            if cw < 10:
                cw = 800
            x = cw - margin
            y = margin
            self._canvas.create_oval(
                x - r, y - r, x + r, y + r,
                fill="#FF4444", outline="", tags="marker"
            )

    def _on_left_click(self, _event):
        self._paused = not self._paused
        if self._paused:
            if self._after_id is not None:
                self.root.after_cancel(self._after_id)
                self._after_id = None
        else:
            self._schedule_next()
        self._update_title()

    def _on_right_click(self, event):
        self._menu.tk_popup(event.x_root, event.y_root)

    def _on_key(self, event):
        key = event.keysym
        if key in ("Escape", "q", "Q"):
            self.root.destroy()
        elif key in ("space", "Right"):
            if self._after_id is not None:
                self.root.after_cancel(self._after_id)
                self._after_id = None
            self._advance()
        elif key == "Left":
            if self._after_id is not None:
                self.root.after_cancel(self._after_id)
                self._after_id = None
            self._index = max(0, self._index - 2)
            self._advance()

    def _on_resize(self, _event):
        if self._resize_after_id is not None:
            self.root.after_cancel(self._resize_after_id)
        self._resize_after_id = self.root.after(150, self._do_resize)

    def _do_resize(self):
        self._resize_after_id = None
        if self._current_path:
            self._render(self._current_path)

    def _open_interval_dialog(self):
        current_sec = self.interval_ms // 1000
        dlg = IntervalDialog(self.root, current_sec, self._marker_prob)
        if dlg.result is not None:
            new_sec, new_prob = dlg.result
            self.interval_ms = new_sec * 1000
            self._marker_prob = new_prob
            if not self._paused:
                self._schedule_next()

    def _change_folder(self):
        new_dir = filedialog.askdirectory(title="フォルダを選択", initialdir=str(self.directory))
        if not new_dir:
            return
        self.directory = Path(new_dir)
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        if not self._scan_and_shuffle():
            messagebox.showerror("エラー", f"画像が見つかりません:\n{self.directory}")
            return
        self._show_current()
        if not self._paused:
            self._schedule_next()


def main():
    args = sys.argv[1:]

    directory = args[0] if len(args) >= 1 else None
    interval_sec = DEFAULT_INTERVAL
    if len(args) >= 2:
        try:
            interval_sec = float(args[1])
            interval_sec = max(1.0, min(30.0, interval_sec))
        except ValueError:
            pass

    root = tk.Tk()
    root.withdraw()

    if not directory:
        directory = filedialog.askdirectory(title="画像フォルダを選択してください")
        if not directory:
            sys.exit(0)

    root.deiconify()
    RanimviApp(root, directory, interval_sec)
    root.mainloop()


if __name__ == "__main__":
    main()
