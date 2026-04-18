# services/batch_service.py
# BatchService: handles batch_filter and batch_scale_correct in background threads.
# Includes ProgressWindow used only by batch operations.

import threading
import os
import cv2
import numpy as np
import tkinter as tk
from tkinter import messagebox
from utils.image_io import ImageIO

SUPPORTED_EXTS = [".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"]

class ProgressWindow:
    def __init__(self, parent, total, title):
        self.parent = parent
        self.total = total
        self.top = tk.Toplevel(parent)
        self.top.title(title)
        self.top.transient(parent)
        self.top.grab_set()
        self.label = tk.Label(self.top, text="準備中...")
        self.label.pack(padx=12, pady=(12,6))
        self.progress = tk.ttk.Progressbar(self.top, length=420, mode="determinate", maximum=total)
        self.progress.pack(padx=12, pady=6)
        self.cancelled = False
        btn_frame = tk.Frame(self.top)
        btn_frame.pack(pady=(6,12))
        self.btn_cancel = tk.Button(btn_frame, text="取消", command=self._on_cancel)
        self.btn_cancel.pack(side="left", padx=6)
        self.top.protocol("WM_DELETE_WINDOW", self._on_cancel)
        try:
            self.top.update_idletasks()
            w = self.top.winfo_width(); h = self.top.winfo_height()
            sw = self.top.winfo_screenwidth(); sh = self.top.winfo_screenheight()
            x = (sw - w) // 2; y = (sh - h) // 2
            self.top.geometry(f"+{x}+{y}")
        except:
            pass

    def update(self, idx, fname):
        try:
            self.label.config(text=f"處理 {idx}/{self.total}：{fname}")
            self.progress['value'] = idx
            self.top.update_idletasks()
        except:
            pass

    def _on_cancel(self):
        self.cancelled = True
        try: self.top.destroy()
        except: pass

    def close(self):
        try: self.top.destroy()
        except: pass

class BatchService:
    def __init__(self, app=None):
        self.app = app

    def _select_folder(self, title):
        folder = tk.filedialog.askdirectory(parent=self.app.root, title=title)
        if not folder:
            return None, []
        files = [f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f)) and os.path.splitext(f)[1].lower() in SUPPORTED_EXTS]
        files.sort()
        if not files:
            tk.messagebox.showinfo("批次處理", "選擇的資料夾內沒有支援的圖片檔案。", parent=self.app.root)
            return None, []
        return folder, files

    def _ask_overwrite_strategy(self, target_paths):
        existing = [p for p in target_paths if os.path.exists(p)]
        if not existing:
            return "all"
        res = tk.messagebox.askquestion("覆寫確認", "目標資料夾中已有部分檔案。請選擇：\n\n按「是」= 全部覆寫\n按「否」= 全部跳過已存在檔案\n按「取消」= 逐一詢問", icon='warning', parent=self.app.root)
        if res == "yes": return "all"
        if res == "no": return "skip"
        return "ask"

    def batch_filter(self, folder=None, filter_panel=None):
        # folder optional: if None, ask user
        if folder is None:
            folder, files = self._select_folder("選擇要批次處理的資料夾（影像）")
            if not folder: return
        else:
            files = [f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS]
            files.sort()
        target_dir = os.path.join(folder, "filter"); os.makedirs(target_dir, exist_ok=True)
        target_paths = [os.path.join(target_dir, os.path.splitext(f)[0] + "_filter" + os.path.splitext(f)[1]) for f in files]
        strategy = self._ask_overwrite_strategy(target_paths)
        thread = threading.Thread(target=self._batch_filter_worker, args=(folder, files, target_dir, strategy, filter_panel), daemon=True)
        thread.start()

    def _batch_filter_worker(self, folder, files, target_dir, strategy, filter_panel):
        total = len(files)
        prog = ProgressWindow(self.app.root, total, "批次處理影像進度")
        for idx, fname in enumerate(files, start=1):
            if prog.cancelled:
                break
            src_path = os.path.join(folder, fname)
            ext = os.path.splitext(fname)[1]
            target_path = os.path.join(target_dir, os.path.splitext(fname)[0] + "_filter" + ext)
            if os.path.exists(target_path):
                if strategy == "skip":
                    if self.app: self.app.log(f"跳過已存在檔案: {target_path}")
                    prog.update(idx, fname); continue
                elif strategy == "ask":
                    ans = tk.messagebox.askyesno("覆寫檔案？", f"檔案已存在：{target_path}\n是否覆寫？", parent=self.app.root)
                    if not ans:
                        if self.app: self.app.log(f"使用者選擇跳過: {target_path}")
                        prog.update(idx, fname); continue
            try:
                cv_img = ImageIO.read(src_path)
                if cv_img is None:
                    raise ValueError("無法讀取圖片")
                filtered = filter_panel.apply_filters(cv_img)
                ok = ImageIO.write(target_path, filtered)
                if not ok:
                    raise IOError("寫入失敗")
                if self.app: self.app.log(f"已處理並儲存: {target_path}")
            except Exception as e:
                if self.app: self.app.log(f"處理失敗: {src_path} -> {e}")
            prog.update(idx, fname)
        prog.close()
        if self.app:
            if prog.cancelled:
                self.app.log("批次處理已取消")
            else:
                self.app.log("批次處理完成")

    def batch_scale_correct(self, folder=None, scaler=None, app=None):
        if folder is None:
            folder, files = self._select_folder("選擇要批次處理的資料夾（縮放校正）")
            if not folder: return
        else:
            files = [f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS]
            files.sort()
        target_dir = os.path.join(folder, "scale"); os.makedirs(target_dir, exist_ok=True)
        target_paths = [os.path.join(target_dir, os.path.splitext(f)[0] + "_scale" + os.path.splitext(f)[1]) for f in files]
        strategy = self._ask_overwrite_strategy(target_paths)
        thread = threading.Thread(target=self._batch_scale_worker, args=(folder, files, target_dir, strategy, scaler, app), daemon=True)
        thread.start()

    def _batch_scale_worker(self, folder, files, target_dir, strategy, scaler, app):
        total = len(files)
        prog = ProgressWindow(self.app.root, total, "批次縮放校正進度")
        for idx, fname in enumerate(files, start=1):
            if prog.cancelled:
                break
            src_path = os.path.join(folder, fname)
            ext = os.path.splitext(fname)[1]
            target_path = os.path.join(target_dir, os.path.splitext(fname)[0] + "_scale" + ext)
            if os.path.exists(target_path):
                if strategy == "skip":
                    if self.app: self.app.log(f"跳過已存在檔案: {target_path}")
                    prog.update(idx, fname); continue
                elif strategy == "ask":
                    ans = tk.messagebox.askyesno("覆寫檔案？", f"檔案已存在：{target_path}\n是否覆寫？", parent=self.app.root)
                    if not ans:
                        if self.app: self.app.log(f"使用者選擇跳過: {target_path}")
                        prog.update(idx, fname); continue
            try:
                cv_img = ImageIO.read(src_path)
                if cv_img is None:
                    raise ValueError("無法讀取圖片")
                do_scale = bool(self.app.scale_allow_batch_var.get()) if hasattr(self.app, "scale_allow_batch_var") else True
                if do_scale:
                    cv_img = scaler.apply_scale(cv_img=cv_img,
                                                entry_w=self.app.entry_w,
                                                entry_h=self.app.entry_h,
                                                keep_ratio=self.app.keep_ratio_var.get(),
                                                mul32=self.app.mul32_var.get(),
                                                limit=self.app.get_limit(),
                                                original_size=(self.app.original_width, self.app.original_height))
                do_auto = bool(self.app.auto_correct_allow_batch_var.get()) if hasattr(self.app, "auto_correct_allow_batch_var") else True
                if do_auto:
                    corrected = app._auto_trapezoid_correct_image(cv_img) if app else None
                    if corrected is not None:
                        cv_img = corrected
                ok = ImageIO.write(target_path, cv_img)
                if not ok:
                    raise IOError("寫入失敗")
                if self.app: self.app.log(f"已處理並儲存: {target_path}")
            except Exception as e:
                if self.app: self.app.log(f"處理失敗: {src_path} -> {e}")
            prog.update(idx, fname)
        prog.close()
        if self.app:
            if prog.cancelled:
                self.app.log("批次縮放校正已取消")
            else:
                self.app.log("批次縮放校正完成")
