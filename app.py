# adjust_tool.py
# Main application (Controller + View) using MVC structure.
# Requires: filter/image_filter.py, scaler/image_scaler.py, services/batch_service.py,
# services/user_history.py, utils/image_io.py

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk
import numpy as np
import cv2
import os

from filter.image_filter import ImageFilterPanel
from scaler.image_scaler import ImageScaler
from services.batch_service import BatchService
from services.user_history import UserHistory
from utils.image_io import ImageIO
from utils.pcb_annotator import PCBAnnotator





SUPPORTED_EXTS = [".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"]

class PCBTool:
    def __init__(self, root):
        self.root = root
        self.root.title("PCB Image Tool")

        # Models / Services
        self.history = UserHistory()
        self.batch_service = BatchService(app=self)

        # Image state
        self.loaded_filename = None
        self.loaded_cv = None
        self.current_cv = None
        self.preview_cv = None
        self.img = None
        self.tk_img = None
        self.original_width = 0
        self.original_height = 0

        # View state
        self.view_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        # Marking
        self.marking_mode = False
        self.manual_points = []
        self.manual_point_radius = 6
        self.show_manual_tip = True
        self.selected_marker_index = None

        # Build UI
        self._build_ui()
        # Bind keys
        self.root.bind("<Escape>", self.on_escape)
        self.root.bind("<Delete>", self.on_delete_key)

        # 用來記錄 PCBAnnotator 視窗
        self.pcb_window = None
        self.pcb_app = None

        # 主程式關閉時 → 一併關閉 PCBAnnotator
        self.root.protocol("WM_DELETE_WINDOW", self.on_main_close)



    def _build_ui(self):
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill="both", expand=True)

        self.left_frame = tk.Frame(self.main_frame)
        self.left_frame.pack(side="left", fill="both", expand=True)

        self.log_frame = tk.Frame(self.main_frame, width=320)
        self.log_frame.pack(side="right", fill="y")

        tk.Label(self.log_frame, text="操作紀錄 Log", font=("Arial", 12, "bold")).pack(pady=5)
        self.log_text = tk.Text(self.log_frame, width=40, height=40)
        self.log_text.pack(fill="both", expand=True)
        self.log_text.config(state="disabled")

        # toolbar
        self.toolbar = tk.Frame(self.left_frame)
        self.toolbar.pack(anchor="w", pady=5)

        self.btn_load = tk.Button(self.toolbar, text="載入圖片", command=self.load_image)
        self.btn_load.pack(side="left", padx=5)

        self.btn_save = tk.Button(self.toolbar, text="儲存圖片", command=self.save_image)
        self.btn_save.pack(side="left", padx=5)


        #新增一個marked tool的按鈕
        self.btn_mark_tool = tk.Button(self.toolbar, text="開啟 PCB 標註工具", command=self.open_pcb_tool)
        self.btn_mark_tool.pack(side="left", padx=5)


        # batch buttons (moved to main toolbar)
        self.btn_batch_filter = tk.Button(self.toolbar, text="批次處理影像", command=self.on_batch_filter)
        self.btn_batch_filter.pack(side="left", padx=5)

        self.btn_batch_scale = tk.Button(self.toolbar, text="批次處理縮放校正", command=self.on_batch_scale)
        self.btn_batch_scale.pack(side="left", padx=5)

        
        # Filter panel (View for filter)
        self.filter_panel = ImageFilterPanel(self.left_frame, app_reference=self)

        # Canvas
        self.canvas = tk.Canvas(self.left_frame, width=900, height=600, bg="gray")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Button-4>", self.on_mouse_wheel)
        self.canvas.bind("<Button-5>", self.on_mouse_wheel)
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_drag_move)
        self.canvas.bind("<ButtonPress-3>", self.on_drag_start)
        self.canvas.bind("<B3-Motion>", self.on_drag_move)

        # Info frame
        self.info_frame = tk.Frame(self.left_frame)
        self.info_frame.pack(anchor="w", pady=5, fill="x")

        tk.Label(self.info_frame, text="寬:").pack(side="left")
        self.entry_w = tk.Entry(self.info_frame, width=6)
        self.entry_w.pack(side="left", padx=3)
        self.entry_w.bind("<KeyRelease>", self.on_width_change)

        tk.Label(self.info_frame, text="高:").pack(side="left")
        self.entry_h = tk.Entry(self.info_frame, width=6)
        self.entry_h.pack(side="left", padx=3)
        self.entry_h.bind("<KeyRelease>", self.on_height_change)

        self.keep_ratio_var = tk.BooleanVar(value=True)
        self.chk_ratio = tk.Checkbutton(self.info_frame, text="維持比例", variable=self.keep_ratio_var, command=self.on_ratio_toggle)
        self.chk_ratio.pack(side="left", padx=10)

        self.scale_allow_batch_var = tk.BooleanVar(value=True)
        self.chk_scale_batch = tk.Checkbutton(self.info_frame, text="允許批次處理", variable=self.scale_allow_batch_var)
        self.chk_scale_batch.pack(side="left", padx=6)

        self.mul32_var = tk.BooleanVar(value=False)
        self.chk_mul32 = tk.Checkbutton(self.info_frame, text="32倍數", variable=self.mul32_var, command=self.on_mul32_toggle)
        self.chk_mul32.pack(side="left", padx=10)

        self.btn_scale = tk.Button(self.info_frame, text="縮放", command=self.scale_image)
        self.btn_scale.pack(side="left", padx=10)

        self.btn_reset = tk.Button(self.info_frame, text="重置", command=self.reset_view)
        self.btn_reset.pack(side="left", padx=10)

        self.auto_correct_allow_batch_var = tk.BooleanVar(value=True)
        self.chk_auto_batch = tk.Checkbutton(self.info_frame, text="允許批次處理", variable=self.auto_correct_allow_batch_var)
        self.chk_auto_batch.pack(side="left", padx=6)

        self.btn_auto_correct = tk.Button(self.info_frame, text="自動梯形校正", command=self.auto_trapezoid_correct)
        self.btn_auto_correct.pack(side="left", padx=5)

        self.btn_manual_correct = tk.Button(self.info_frame, text="手動校正", command=self.manual_correct_prompt)
        self.btn_manual_correct.pack(side="left", padx=5)

        tk.Label(self.info_frame, text="限制:").pack(side="left", padx=5)
        self.limit_var = tk.StringVar(value="無")
        self.limit_box = ttk.Combobox(self.info_frame, textvariable=self.limit_var, values=["無", "1k", "2k", "4k", "8k"], width=5, state="readonly")
        self.limit_box.pack(side="left", padx=5)
    
    def open_pcb_tool(self):

        # 1. 先開啟檔案選擇對話框
        image_path = filedialog.askopenfilename(
            title="選擇 PCB 圖片",
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.bmp")]
        )

        if not image_path:
            return  # 使用者按取消

        if not os.path.exists(image_path):
            self.log(f"找不到圖片: {image_path}")
            return

        # 2. 若之前已開啟 → 先關閉舊視窗
        if self.pcb_window is not None:
            try:
                self.pcb_window.destroy()
            except:
                pass
        self.log(f"開啟PCB圖片: {image_path}")
        # 3. 建立子視窗
        self.pcb_window = tk.Toplevel(self.root)
        self.pcb_window.title("PCB 標註工具")

        # 4. 傳入 image_path 給 PCBAnnotator
        self.pcb_app = PCBAnnotator(self.pcb_window, image_path=image_path)

        # 5. 子視窗關閉時 → 清除記錄
        self.pcb_window.protocol("WM_DELETE_WINDOW", self.on_pcb_close)
    # ---------------- Log ----------------
    def log(self, msg):
        self.history.add(msg)
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ---------------- Load / Save ----------------
    def load_image(self):
        file_path = filedialog.askopenfilename(parent=self.root, filetypes=[("Image Files", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"), ("All Files", "*.*")])
        if not file_path:
            return
        cv_img = ImageIO.read(file_path)
        if cv_img is None:
            messagebox.showerror("錯誤", "無法讀取圖片", parent=self.root)
            return
        self.loaded_filename = file_path
        self.loaded_cv = cv_img.copy()
        self.current_cv = cv_img.copy()
        self.preview_cv = None
        pil_img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.img = pil_img
        self.original_width, self.original_height = pil_img.size
        self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(self.original_height))
        self.view_scale = 1.0; self.offset_x = 0; self.offset_y = 0
        if self.marking_mode:
            self.exit_marking_mode(cancel=True)
        try:
            self.filter_panel.load_defaults()
        except:
            pass
        self.redraw_canvas()
        self.log(f"載入圖片: {file_path} ({self.original_width} x {self.original_height})")

    def save_image(self):
        if self.current_cv is None:
            messagebox.showwarning("警告", "尚未載入圖片，無法儲存", parent=self.root)
            return
        base = os.path.basename(self.loaded_filename) if self.loaded_filename else "output"
        name, ext = os.path.splitext(base)
        default_name = name + ".jpg"
        file_path = filedialog.asksaveasfilename(parent=self.root, initialfile=default_name, defaultextension=".jpg", filetypes=[("JPEG Image", "*.jpg"), ("PNG Image", "*.png"), ("All Files", "*.*")])
        if not file_path:
            return
        ok = ImageIO.write(file_path, self.current_cv)
        if ok:
            self.log(f"儲存圖片: {file_path}")
        else:
            messagebox.showerror("錯誤", "儲存失敗", parent=self.root)

    # ---------------- Canvas / View ----------------
    def redraw_canvas(self):
        if self.current_cv is None and self.preview_cv is None:
            self.canvas.delete("all"); return
        display_cv = self.preview_cv if self.preview_cv is not None else self.current_cv
        if display_cv is None:
            self.canvas.delete("all"); return
        pil_img = Image.fromarray(cv2.cvtColor(display_cv, cv2.COLOR_BGR2RGB))
        self.img = pil_img
        w = int(self.img.width * self.view_scale); h = int(self.img.height * self.view_scale)
        if w <= 0 or h <= 0: return
        img_copy = self.img.resize((w, h), Image.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(img_copy)
        self.canvas.delete("all")
        self.canvas.create_image(self.offset_x, self.offset_y, anchor="nw", image=self.tk_img)
        if self.marking_mode and self.manual_points:
            for idx, pt in enumerate(self.manual_points):
                cx, cy, item_id, selected, src_pt = pt
                color = "yellow" if selected else "red"
                r = self.manual_point_radius
                item = self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="black")
                self.manual_points[idx] = (cx, cy, item, selected, src_pt)

    def on_mouse_wheel(self, event):
        if self.img is None:
            return
        old_scale = self.view_scale
        if hasattr(event, "delta"):
            if event.delta > 0:
                self.view_scale *= 1.1
            else:
                self.view_scale /= 1.1
        else:
            if event.num == 4:
                self.view_scale *= 1.1
            else:
                self.view_scale /= 1.1
        self.view_scale = max(0.1, min(self.view_scale, 10))
        mouse_x = event.x; mouse_y = event.y
        self.offset_x = mouse_x - (mouse_x - self.offset_x) * (self.view_scale / old_scale)
        self.offset_y = mouse_y - (mouse_y - self.offset_y) * (self.view_scale / old_scale)
        self.redraw_canvas()

    def on_drag_start(self, event):
        self.drag_start_x = event.x; self.drag_start_y = event.y

    def on_drag_move(self, event):
        dx = event.x - self.drag_start_x; dy = event.y - self.drag_start_y
        self.offset_x += dx; self.offset_y += dy
        self.drag_start_x = event.x; self.drag_start_y = event.y
        self.redraw_canvas()

    def on_canvas_click(self, event):
        if self.marking_mode:
            self.handle_mark_click(event); return
        self.drag_start_x = event.x; self.drag_start_y = event.y

    # ---------------- Width/Height helpers ----------------
    def on_width_change(self, event):
        if not self.keep_ratio_var.get():
            return
        try:
            new_w = int(self.entry_w.get())
            if self.original_width == 0:
                return
            ratio = new_w / self.original_width
            new_h = int(self.original_height * ratio)
            self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(new_h))
        except:
            pass

    def on_height_change(self, event):
        if not self.keep_ratio_var.get():
            return
        try:
            new_h = int(self.entry_h.get())
            if self.original_height == 0:
                return
            ratio = new_h / self.original_height
            new_w = int(self.original_width * ratio)
            self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(new_w))
        except:
            pass

    def on_ratio_toggle(self):
        if self.keep_ratio_var.get():
            self.mul32_var.set(False)

    def on_mul32_toggle(self):
        if self.mul32_var.get():
            self.keep_ratio_var.set(False)

    # ---------------- Scale image (apply to current_cv) ----------------
    def scale_image(self):
        if self.current_cv is None:
            messagebox.showwarning("警告", "請先載入圖片", parent=self.root)
            return

        limit = self.get_limit()

        # --- 先用 ImageScaler 做初步縮放（一般模式 / 32 倍數模式） ---
        try:
            new_cv = ImageScaler.apply_scale(
                cv_img=self.current_cv,
                entry_w=self.entry_w,
                entry_h=self.entry_h,
                keep_ratio=self.keep_ratio_var.get(),
                mul32=self.mul32_var.get(),
                limit=limit,
                original_size=(self.original_width, self.original_height)
            )
        except Exception as e:
            messagebox.showerror("錯誤", f"縮放失敗: {e}", parent=self.root)
            return

        # ============================================================
        #   🔥 修正重點：32 倍數模式必須強制最大邊 = limit
        # ============================================================
        if self.mul32_var.get() and limit is not None:
            h, w = new_cv.shape[:2]
            max_side = max(w, h)

            # 若最大邊沒有等於 limit → 再縮放一次
            if max_side != limit:
                scale = limit / max_side
                new_w = int(w * scale)
                new_h = int(h * scale)

                # 取最接近的 32 倍數（round，而不是 floor）
                new_w = max(32, round(new_w / 32) * 32)
                new_h = max(32, round(new_h / 32) * 32)

                new_cv = cv2.resize(new_cv, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

        # --- 套用縮放結果 ---
        self.current_cv = new_cv
        self.preview_cv = None

        # 更新 PIL 與 UI
        self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.original_width, self.original_height = self.img.size

        self.entry_w.delete(0, tk.END)
        self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END)
        self.entry_h.insert(0, str(self.original_height))

        self.view_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        self.redraw_canvas()
        self.log(f"縮放完成: {self.original_width} x {self.original_height}")

    def get_limit(self):
        mapping = {"無": None, "1k": 1280, "2k": 2560, "4k": 4096, "8k": 8192}
        return mapping[self.limit_var.get()]

    # ---------------- Auto trapezoid correct (single image) ----------------
    def auto_trapezoid_correct(self):
        if self.current_cv is None:
            messagebox.showwarning("警告", "請先載入圖片", parent=self.root); return
        self.log("開始自動梯形校正...")
        corrected = self._auto_trapezoid_correct_image(self.current_cv)
        if corrected is None:
            self.log("自動校正失敗：未偵測到可校正輪廓")
            messagebox.showinfo("自動校正", "未偵測到可校正輪廓", parent=self.root)
            return
        self.current_cv = corrected
        self.preview_cv = None
        self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.original_width, self.original_height = self.img.size
        self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(self.original_height))
        self.view_scale = 1.0; self.offset_x = 0; self.offset_y = 0
        self.redraw_canvas()
        self.log(f"自動校正完成: {self.original_width} x {self.original_height}")
        messagebox.showinfo("自動校正", "自動校正完成", parent=self.root)

    def _auto_trapezoid_correct_image(self, cv_img):
        try:
            img_gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(img_gray, (5, 5), 0)
            edged = cv2.Canny(blurred, 50, 150)
            contours, _ = cv2.findContours(edged.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                return None
            contours = sorted(contours, key=cv2.contourArea, reverse=True)
            quad = None
            for cnt in contours:
                peri = cv2.arcLength(cnt, True)
                approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
                if len(approx) == 4:
                    quad = approx.reshape(4, 2)
                    break
            if quad is None:
                return None
            src_pts = self.order_points(quad)
            (tl, tr, br, bl) = src_pts
            widthA = np.linalg.norm(br - bl); widthB = np.linalg.norm(tr - tl)
            maxWidth = int(max(widthA, widthB))
            heightA = np.linalg.norm(tr - br); heightB = np.linalg.norm(tl - bl)
            maxHeight = int(max(heightA, heightB))
            dst = np.array([[0,0],[maxWidth-1,0],[maxWidth-1,maxHeight-1],[0,maxHeight-1]], dtype="float32")
            M = cv2.getPerspectiveTransform(src_pts.astype("float32"), dst)
            warped = cv2.warpPerspective(cv_img, M, (maxWidth, maxHeight))
            return warped
        except Exception:
            return None
    def reset_view(self):
        """
        Restore current_cv to the originally loaded image (loaded_cv),
        reset preview, view transform, size entries and filter panel defaults.
        """
        if self.loaded_cv is None:
            return
        # restore image
        self.current_cv = self.loaded_cv.copy()
        self.preview_cv = None
        try:
            self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
            self.original_width, self.original_height = self.img.size
        except Exception:
            # fallback: keep previous sizes if conversion fails
            pass

        # update UI entries
        try:
            self.entry_w.delete(0, tk.END)
            self.entry_w.insert(0, str(self.original_width))
            self.entry_h.delete(0, tk.END)
            self.entry_h.insert(0, str(self.original_height))
        except Exception:
            pass

        # reset view transform
        self.view_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        # reset last scaled sizes
        try:
            self.last_scaled_w = self.original_width
            self.last_scaled_h = self.original_height
        except Exception:
            pass

        # exit marking mode if active
        if getattr(self, "marking_mode", False):
            try:
                self.exit_marking_mode(cancel=True)
            except Exception:
                self.marking_mode = False
                self.manual_points = []

        # reset filter panel preview/defaults if panel exists
        try:
            if hasattr(self, "filter_panel") and self.filter_panel is not None:
                self.filter_panel.load_defaults()
        except Exception:
            pass

        # redraw canvas and log
        try:
            self.redraw_canvas()
            self.log(f"重置顯示與尺寸，恢復原始圖片大小: {self.original_width} x {self.original_height}")
        except Exception:
            pass

    # ---------------- Manual marking (kept in controller) ----------------
    def manual_correct_prompt(self):
        if self.current_cv is None:
            messagebox.showwarning("警告", "請先載入圖片", parent=self.root); return
        if self.show_manual_tip:
            tip_win = tk.Toplevel(self.root)
            tip_win.title("手動校正說明")
            tip_win.transient(self.root)
            tip_win.grab_set()
            tk.Label(tip_win, text="請選擇四個頂點（順序不限），完成後會要求確認。", wraplength=380).pack(pady=10)
            tk.Label(tip_win, text="標記：點擊畫面新增紅色點；點選點會變黃色（選取），按 Delete 或再次點選可刪除。按 Esc 可取消標記階段。", wraplength=380).pack(pady=5)
            dont_show_var = tk.BooleanVar(value=False)
            chk = tk.Checkbutton(tip_win, text="下次不再顯示此說明", variable=dont_show_var)
            chk.pack(pady=5)
            def on_confirm_tip():
                if dont_show_var.get():
                    self.show_manual_tip = False
                tip_win.destroy()
                self.enter_marking_mode()
            btn_confirm = tk.Button(tip_win, text="確定", command=on_confirm_tip)
            btn_confirm.pack(pady=10)
            self.center_window(tip_win)
            tip_win.wait_window()
        else:
            self.enter_marking_mode()

    def enter_marking_mode(self):
        if self.current_cv is None:
            return
        self.marking_mode = True
        self.manual_points = []
        self.selected_marker_index = None
        self.log("進入手動標記階段：請在 Canvas 上點選 4 個頂點")
        self.redraw_canvas()

    def exit_marking_mode(self, cancel=False):
        for _, _, item_id, _, _ in self.manual_points:
            try: self.canvas.delete(item_id)
            except: pass
        self.manual_points = []
        self.marking_mode = False
        self.selected_marker_index = None
        if cancel:
            self.log("手動標記已取消並清除")
        else:
            self.log("離開手動標記階段")
        self.redraw_canvas()

    def handle_mark_click(self, event):
        cx = event.x; cy = event.y
        hit_index = None
        for idx, (mx, my, item_id, selected, src_pt) in enumerate(self.manual_points):
            dist = ((mx - cx)**2 + (my - cy)**2)**0.5
            if dist <= self.manual_point_radius * 1.5:
                hit_index = idx; break
        if hit_index is not None:
            mx, my, item_id, selected, src_pt = self.manual_points[hit_index]
            if selected:
                try: self.canvas.delete(item_id)
                except: pass
                del self.manual_points[hit_index]
                self.log(f"刪除標記點 {hit_index + 1}")
            else:
                for i in range(len(self.manual_points)):
                    mx2, my2, item2, sel2, sp2 = self.manual_points[i]
                    try: self.canvas.delete(item2)
                    except: pass
                    new_sel = (i == hit_index)
                    color = "yellow" if new_sel else "red"
                    r = self.manual_point_radius
                    new_item = self.canvas.create_oval(mx2 - r, my2 - r, mx2 + r, my2 + r, fill=color, outline="black")
                    self.manual_points[i] = (mx2, my2, new_item, new_sel, sp2)
                self.log(f"選取標記點 {hit_index + 1}（黃色）")
            if len(self.manual_points) == 4:
                self.confirm_manual_points()
            return
        img_x = int((cx - self.offset_x) / self.view_scale)
        img_y = int((cy - self.offset_y) / self.view_scale)
        if img_x < 0 or img_y < 0 or img_x >= self.img.width or img_y >= self.img.height:
            return
        r = self.manual_point_radius
        item = self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill="red", outline="black")
        self.manual_points.append((cx, cy, item, False, (img_x, img_y)))
        self.log(f"新增標記點 {len(self.manual_points)}: image({img_x}, {img_y})")
        if len(self.manual_points) == 4:
            self.confirm_manual_points()

    def confirm_manual_points(self):
        src_pts = [pt[4] for pt in self.manual_points]
        ans = messagebox.askyesno("確認標記", f"已選取 4 個頂點，是否套用校正？", parent=self.root)
        if not ans:
            self.log("使用者取消套用手動校正，保留標記以便編輯"); return
        src_np = np.array(src_pts, dtype="float32")
        ordered = self.order_points(src_np)
        (tl, tr, br, bl) = ordered
        widthA = np.linalg.norm(br - bl); widthB = np.linalg.norm(tr - tl)
        maxWidth = int(max(widthA, widthB))
        heightA = np.linalg.norm(tr - br); heightB = np.linalg.norm(tl - bl)
        maxHeight = int(max(heightA, heightB))
        if maxWidth <= 0 or maxHeight <= 0:
            messagebox.showerror("錯誤", "計算目標尺寸失敗", parent=self.root); self.exit_marking_mode(cancel=True); return
        dst = np.array([[0,0],[maxWidth-1,0],[maxWidth-1,maxHeight-1],[0,maxHeight-1]], dtype="float32")
        M = cv2.getPerspectiveTransform(ordered.astype("float32"), dst)
        warped = cv2.warpPerspective(self.current_cv, M, (maxWidth, maxHeight))
        self.current_cv = warped
        self.preview_cv = None
        self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.original_width, self.original_height = self.img.size
        self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(self.original_height))
        self.view_scale = 1.0; self.offset_x = 0; self.offset_y = 0
        self.exit_marking_mode(cancel=False)
        self.redraw_canvas()
        self.log(f"手動校正完成: {self.original_width} x {self.original_height}")
        messagebox.showinfo("手動校正", "手動校正完成", parent=self.root)

    # ---------------- Callbacks from filter panel ----------------
    def on_filter_preview(self, filtered_cv, scale=1.0):
        if filtered_cv is None:
            self.preview_cv = None
            self.redraw_canvas()
            return
        base = self.current_cv
        if base is None:
            return
        if scale < 1.0:
            h, w = base.shape[:2]
            preview_up = cv2.resize(filtered_cv, (w, h), interpolation=cv2.INTER_LINEAR)
            self.preview_cv = preview_up
        else:
            self.preview_cv = filtered_cv
        self.redraw_canvas()

    def on_filter_auto_apply(self, key):
        filtered = self.filter_panel.apply_and_get()
        if filtered is None:
            return
        self.current_cv = filtered
        self.preview_cv = None
        self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.original_width, self.original_height = self.img.size
        self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(self.original_height))
        self.view_scale = 1.0; self.offset_x = 0; self.offset_y = 0
        self.redraw_canvas()
        self.log(f"自動套用參數: {key}，已套用至圖片本體")

    def apply_filters_to_image(self):
        filtered = self.filter_panel.apply_and_get()
        if filtered is None:
            messagebox.showwarning("警告", "沒有可套用的影像", parent=self.root); return
        self.current_cv = filtered
        self.preview_cv = None
        self.img = Image.fromarray(cv2.cvtColor(self.current_cv, cv2.COLOR_BGR2RGB))
        self.original_width, self.original_height = self.img.size
        self.entry_w.delete(0, tk.END); self.entry_w.insert(0, str(self.original_width))
        self.entry_h.delete(0, tk.END); self.entry_h.insert(0, str(self.original_height))
        self.view_scale = 1.0; self.offset_x = 0; self.offset_y = 0
        self.redraw_canvas()
        self.log("已將影像調整套用至圖片本體")

    # ---------------- Batch entry points (toolbar) ----------------
    def on_batch_filter(self):
        # delegate to batch service
        self.batch_service.batch_filter(folder=None, filter_panel=self.filter_panel)

    def on_batch_scale(self):
        self.batch_service.batch_scale_correct(folder=None, scaler=ImageScaler, app=self)

    # ---------------- helpers ----------------
    def order_points(self, pts):
        rect = np.zeros((4, 2), dtype="float32")
        s = pts.sum(axis=1)
        rect[0] = pts[np.argmin(s)]
        rect[2] = pts[np.argmax(s)]
        diff = np.diff(pts, axis=1)
        rect[1] = pts[np.argmin(diff)]
        rect[3] = pts[np.argmax(diff)]
        return rect

    def center_window(self, win, width=None, height=None):
        win.update_idletasks()
        if width and height:
            win.geometry(f"{width}x{height}")
        root_x = self.root.winfo_rootx(); root_y = self.root.winfo_rooty()
        root_w = self.root.winfo_width(); root_h = self.root.winfo_height()
        if root_w <= 1 or root_h <= 1:
            screen_w = win.winfo_screenwidth(); screen_h = win.winfo_screenheight()
            win_w = win.winfo_reqwidth(); win_h = win.winfo_reqheight()
            x = (screen_w - win_w) // 2; y = (screen_h - win_h) // 2
        else:
            win.update_idletasks()
            win_w = win.winfo_reqwidth(); win_h = win.winfo_reqheight()
            x = root_x + (root_w - win_w) // 2; y = root_y + (root_h - win_h) // 2
        win.geometry(f"+{x}+{y}")
        win.lift(); win.update_idletasks()

    def on_escape(self, event):
        if self.marking_mode:
            self.exit_marking_mode(cancel=True)

    def on_delete_key(self, event):
        if self.marking_mode and self.selected_marker_index is not None:
            idx = self.selected_marker_index
            try:
                _, _, item_id, _, _ = self.manual_points[idx]
                self.canvas.delete(item_id)
                del self.manual_points[idx]
                self.selected_marker_index = None
                self.log(f"刪除標記點 {idx + 1}（Delete）")
            except:
                pass
    # ---------------------------------------------------------
    # 主程式關閉 → 一併關閉 PCBAnnotator
    # ---------------------------------------------------------
    def on_main_close(self):
        if self.pcb_window is not None:
            try:
                self.pcb_window.destroy()
            except:
                pass
        self.root.destroy()

    # ---------------------------------------------------------
    # PCBAnnotator 視窗關閉
    # ---------------------------------------------------------
    def on_pcb_close(self):
        self.pcb_window.destroy()
        self.pcb_window = None
        self.pcb_app = None

if __name__ == "__main__":
    root = tk.Tk()
    app = PCBTool(root)
    root.mainloop()
