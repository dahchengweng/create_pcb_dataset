import cv2
import os
import csv
import numpy as np
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from PIL import Image, ImageTk, ImageFont, ImageDraw

class PCBAnnotator:
    def __init__(self, root, image_path=None):
        self.root = root
        self.root.title("PCB 標註工具")

        # ---------------------------------------------------------
        # 第一行控制列
        # ---------------------------------------------------------
        toolbar1 = tk.Frame(root)
        toolbar1.pack(side=tk.TOP, anchor="w", fill=tk.X)

        tk.Button(toolbar1, text="重製標記", command=self.reset_annotations).pack(side=tk.LEFT, padx=5)

        self.error_type = tk.StringVar()
        self.error_type.set("缺焊")
        self.error_type_combobox = ttk.Combobox(
            toolbar1,
            textvariable=self.error_type,
            values=["缺焊", "短路", "焊點過大", "焊點過小", "其他"],
            width=12
        )
        self.error_type_combobox.pack(side=tk.LEFT, padx=5)

        self.size_label = tk.Label(toolbar1, text="原圖: -")
        self.size_label.pack(side=tk.LEFT, padx=10)

        # ---------------------------------------------------------
        # 第二行控制列
        # ---------------------------------------------------------
        toolbar2 = tk.Frame(root)
        toolbar2.pack(side=tk.TOP, anchor="w", fill=tk.X)

        tk.Button(toolbar2, text="刪除標記", command=self.delete_selected_annotation).pack(side=tk.LEFT, padx=5)

        self.labeling_display_var = tk.StringVar()
        self.labeling_display_var.set("無標記")

        self.labeling_display_box = ttk.Combobox(
            toolbar2,
            textvariable=self.labeling_display_var,
            values=["無標記"],
            width=50,
            state="readonly"
        )
        self.labeling_display_box.pack(side=tk.LEFT, padx=5)
        self.labeling_display_box.bind("<<ComboboxSelected>>", self.on_labeling_select)

        tk.Button(toolbar2, text="儲存標記", command=self.save_markings).pack(side=tk.LEFT, padx=5)

        self.root.bind("<Delete>", self.on_delete_key)

        # ---------------------------------------------------------
        # Canvas & Log
        # ---------------------------------------------------------
        self.canvas = tk.Canvas(root, cursor="cross", bg="black")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.log_box = tk.Text(root, height=8, bg="#222", fg="#0f0")
        self.log_box.pack(fill=tk.X)

        # ---------------------------------------------------------
        # Data
        # ---------------------------------------------------------
        self.original_img = None
        self.display_img = None
        self.image_path = image_path

        self.annotations = []
        self.labeling_dict = []
        self.selected_annotation = None

        self.min_px = 10

        self.start_x = None
        self.start_y = None
        self.temp_rect_info = None

        # ---------------------------------------------------------
        # Viewport（縮放 + 拖曳）
        # ---------------------------------------------------------
        self.view_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        self.drag_start_x = None
        self.drag_start_y = None

        # 滾輪縮放
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Button-4>", self.on_mouse_wheel)
        self.canvas.bind("<Button-5>", self.on_mouse_wheel)

        # 右鍵 / 中鍵拖曳
        self.canvas.bind("<ButtonPress-2>", self.on_drag_start)
        self.canvas.bind("<B2-Motion>", self.on_drag_move)
        self.canvas.bind("<ButtonPress-3>", self.on_drag_start)
        self.canvas.bind("<B3-Motion>", self.on_drag_move)

        # 左鍵標記
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        if self.image_path:
            self.load_image_from_path(self.image_path)

    # ---------------------------------------------------------
    # Delete key
    # ---------------------------------------------------------
    def on_delete_key(self, event):
        self.delete_selected_annotation()

    # ---------------------------------------------------------
    def log(self, text):
        self.log_box.insert(tk.END, text + "\n")
        self.log_box.see(tk.END)

    # ---------------------------------------------------------
    # 載入圖片
    # ---------------------------------------------------------
    def load_image_from_path(self, path):
        if not os.path.exists(path):
            messagebox.showerror("錯誤", f"找不到圖片: {path}")
            return

        self.image_path = path
        self.original_img = cv2.imread(path)

        if self.original_img is None:
            messagebox.showerror("錯誤", "無法讀取圖片")
            return

        self.original_h, self.original_w = self.original_img.shape[:2]

        self.reset_annotations()
        self.redraw_image()

        self.log(f"載入圖片: {path}")
        self.log(f"原始尺寸: {self.original_w} x {self.original_h}")

    # ---------------------------------------------------------
    # 滾輪縮放
    # ---------------------------------------------------------
    def on_mouse_wheel(self, event):
        mouse_x = event.x
        mouse_y = event.y

        img_x_before = (mouse_x - self.offset_x) / self.view_scale
        img_y_before = (mouse_y - self.offset_y) / self.view_scale

        if hasattr(event, "delta"):
            delta = event.delta
        else:
            # For Linux event.num handling
            delta = 120 if event.num == 4 else -120

        if delta > 0:
            scale_factor = 1.1
        else:
            scale_factor = 0.9

        new_scale = max(0.2, min(5.0, self.view_scale * scale_factor))

        self.offset_x = mouse_x - img_x_before * new_scale
        self.offset_y = mouse_y - img_y_before * new_scale

        self.view_scale = new_scale
        self.redraw_image()

    # ---------------------------------------------------------
    # 拖曳圖片
    # ---------------------------------------------------------
    def on_drag_start(self, event):
        self.drag_start_x = event.x
        self.drag_start_y = event.y

    def on_drag_move(self, event):
        dx = event.x - self.drag_start_x
        dy = event.y - self.drag_start_y

        self.offset_x += dx
        self.offset_y += dy

        self.drag_start_x = event.x
        self.drag_start_y = event.y

        self.redraw_image()

    # ---------------------------------------------------------
    # 左鍵按下
    # ---------------------------------------------------------
    def on_mouse_down(self, event):
        self.start_x = (event.x - self.offset_x) / self.view_scale
        self.start_y = (event.y - self.offset_y) / self.view_scale

        self.selected_annotation = None
        for ann in self.annotations:
            X, Y, W, H = ann["X"], ann["Y"], ann["W"], ann["H"]

            disp_X = X * self.view_scale + self.offset_x
            disp_Y = Y * self.view_scale + self.offset_y
            disp_W = W * self.view_scale
            disp_H = H * self.view_scale

            if disp_X <= event.x <= disp_X + disp_W and disp_Y <= event.y <= disp_Y + disp_H:
                self.selected_annotation = ann
                break

        self.redraw_image()

    # ---------------------------------------------------------
    # 左鍵拖曳（暫時框）
    # ---------------------------------------------------------
    def on_mouse_drag(self, event):
        if self.selected_annotation:
            return

        if self.start_x is None or self.start_y is None:
            return

        cur_x = (event.x - self.offset_x) / self.view_scale
        cur_y = (event.y - self.offset_y) / self.view_scale

        x1 = min(self.start_x, cur_x)
        y1 = min(self.start_y, cur_y)
        w = abs(cur_x - self.start_x)
        h = abs(cur_y - self.start_y)

        if w < self.min_px or h < self.min_px:
            self.temp_rect_info = None
            self.redraw_image()
            return

        disp_x = x1 * self.view_scale + self.offset_x
        disp_y = y1 * self.view_scale + self.offset_y
        disp_w = w * self.view_scale
        disp_h = h * self.view_scale

        self.temp_rect_info = (disp_x, disp_y, disp_w, disp_h, self.error_type.get())
        self.redraw_image()

    # ---------------------------------------------------------
    # 左鍵放開（建立正式標記）
    # ---------------------------------------------------------
    def on_mouse_up(self, event):
        if self.selected_annotation:
            return

        self.temp_rect_info = None

        if self.start_x is None or self.start_y is None:
            return

        end_x = (event.x - self.offset_x) / self.view_scale
        end_y = (event.y - self.offset_y) / self.view_scale

        X = min(self.start_x, end_x)
        Y = min(self.start_y, end_y)
        W = abs(end_x - self.start_x)
        H = abs(end_y - self.start_y)

        if W < self.min_px or H < self.min_px:
            messagebox.showwarning("警告", f"標記範圍不能小於 {self.min_px} 像素")
            return

        defect = self.error_type.get()
        class_id = self.error_type_combobox.current()

        ann = {"type": defect, "X": X, "Y": Y, "W": W, "H": H}
        self.annotations.append(ann)

        self.labeling_dict.append({
            "image_path": self.image_path,
            "class_id": class_id,
            "defect_type": defect,
            "image_width": self.original_w,
            "image_height": self.original_h,
            "bbox_x": X,
            "bbox_y": Y,
            "bbox_w": W,
            "bbox_h": H,
            "is_defective": 1
        })

        self.update_labeling_display()
        self.redraw_image()

    # ---------------------------------------------------------
    # 刪除標記
    # ---------------------------------------------------------
    def delete_selected_annotation(self):
        if not self.selected_annotation:
            messagebox.showwarning("警告", "尚未選取任何標記")
            return

        ann = self.selected_annotation
        self.annotations.remove(ann)

        self.labeling_dict = [
            d for d in self.labeling_dict
            if not (
                d["bbox_x"] == ann["X"] and
                d["bbox_y"] == ann["Y"] and
                d["bbox_w"] == ann["W"] and
                d["bbox_h"] == ann["H"] and
                d["defect_type"] == ann["type"]
            )
        ]

        self.selected_annotation = None
        self.update_labeling_display()
        self.redraw_image()

    # ---------------------------------------------------------
    # 重繪畫面
    # ---------------------------------------------------------
    def redraw_image(self):
        if self.original_img is None:
            return

        scaled_w = int(self.original_w * self.view_scale)
        scaled_h = int(self.original_h * self.view_scale)

        # 防止尺寸為 0
        scaled_w = max(1, scaled_w)
        scaled_h = max(1, scaled_h)

        resized = cv2.resize(self.original_img, (scaled_w, scaled_h))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        self.display_img = ImageTk.PhotoImage(Image.fromarray(rgb))

        self.canvas.delete("all")
        self.canvas.create_image(self.offset_x, self.offset_y, anchor="nw", image=self.display_img)

        self.size_label.config(
            text=f"原圖: {self.original_w}x{self.original_h}  顯示倍率: {self.view_scale:.2f}"
        )

        for ann in self.annotations:
            X, Y, W, H = ann["X"], ann["Y"], ann["W"], ann["H"]

            disp_X = X * self.view_scale + self.offset_x
            disp_Y = Y * self.view_scale + self.offset_y
            disp_W = W * self.view_scale
            disp_H = H * self.view_scale

            color = "yellow" if ann is self.selected_annotation else "red"

            self.canvas.create_rectangle(
                disp_X, disp_Y, disp_X + disp_W, disp_Y + disp_H,
                outline=color, width=2
            )

            text_x = disp_X
            text_y = disp_Y - 15
            if text_y < 0:
                text_y = disp_Y + disp_H + 5

            self.canvas.create_text(
                text_x, text_y,
                text=ann["type"],
                fill=color,
                anchor="nw",
                font=("Microsoft JhengHei", 12)
            )

        if self.temp_rect_info:
            disp_x, disp_y, disp_w, disp_h, defect = self.temp_rect_info

            self.canvas.create_rectangle(
                disp_x, disp_y, disp_x + disp_w, disp_y + disp_h,
                outline="yellow", width=2
            )

            text_x = disp_x
            text_y = disp_y - 15
            if text_y < 0:
                text_y = disp_y + disp_h + 5

            self.canvas.create_text(
                text_x, text_y,
                text=defect,
                fill="yellow",
                anchor="nw",
                font=("Microsoft JhengHei", 12)
            )

    # ---------------------------------------------------------
    # 更新下拉式選單
    # ---------------------------------------------------------
    def update_labeling_display(self):
        if not self.labeling_dict:
            self.labeling_display_var.set("無標記")
            self.labeling_display_box["values"] = ["無標記"]
            return

        items = []
        for idx, d in enumerate(self.labeling_dict, start=1):
            items.append(
                f"#{idx} {d['defect_type']} | X={d['bbox_x']} Y={d['bbox_y']} W={d['bbox_w']} H={d['bbox_h']}"
            )

        self.labeling_display_box["values"] = items
        if self.labeling_display_var.get() not in items:
            self.labeling_display_var.set(items[0])

    # ---------------------------------------------------------
    # 選取標記
    # ---------------------------------------------------------
    def on_labeling_select(self, event=None):
        value = self.labeling_display_var.get()
        if not self.labeling_dict or value == "無標記":
            return

        idx = self.labeling_display_box.current()
        if idx < 0:
            return

        d = self.labeling_dict[idx]

        self.selected_annotation = None
        for ann in self.annotations:
            if (
                ann["X"] == d["bbox_x"] and
                ann["Y"] == d["bbox_y"] and
                ann["W"] == d["bbox_w"] and
                ann["H"] == d["bbox_h"] and
                ann["type"] == d["defect_type"]
            ):
                self.selected_annotation = ann
                break

        self.redraw_image()

    # ---------------------------------------------------------
    # 重設所有標記
    # ---------------------------------------------------------
    def reset_annotations(self):
        self.annotations = []
        self.labeling_dict = []
        self.selected_annotation = None
        self.temp_rect_info = None
        self.update_labeling_display()
        self.redraw_image()

    # ---------------------------------------------------------
    # 儲存標記（圖片 + CSV + YOLO）
    # ---------------------------------------------------------
    def save_markings(self):
        if not self.labeling_dict:
            messagebox.showwarning("警告", "沒有任何標記可儲存")
            return

        if self.original_img is None:
            messagebox.showwarning("警告", "尚未載入圖片")
            return

        # 讓使用者選擇資料夾
        folder = filedialog.askdirectory(title="選擇儲存資料夾")
        if not folder:
            return

        # 檔名與 base
        base = os.path.basename(self.image_path) if self.image_path else "image.jpg"
        name, ext = os.path.splitext(base)
        if ext == "":
            ext = ".jpg"

        # 0. 儲存原圖到使用者選擇的資料夾
        orig_save_path = os.path.join(folder, f"{name}{ext}")
        try:
            # original_img 是 BGR numpy array，直接用 cv2.imwrite
            cv2.imwrite(orig_save_path, self.original_img)
        except Exception:
            # fallback: 嘗試用 PIL 儲存（轉 RGB）
            try:
                pil_orig = Image.fromarray(cv2.cvtColor(self.original_img, cv2.COLOR_BGR2RGB))
                pil_orig.save(orig_save_path)
            except Exception as e:
                self.log(f"無法儲存原圖: {e}")

        # 1. 儲存標記後圖片
        marked_bgr = self.original_img.copy()

        for d in self.labeling_dict:
            x, y, w, h = int(d.get("bbox_x", 0)), int(d.get("bbox_y", 0)), int(d.get("bbox_w", 0)), int(d.get("bbox_h", 0))
            cv2.rectangle(marked_bgr, (x, y), (x + w, y + h), (0, 0, 255), 2)

        marked_rgb = cv2.cvtColor(marked_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(marked_rgb)
        draw = ImageDraw.Draw(pil_img)

        try:
            font = ImageFont.truetype("font/msjh.ttc", 20)
        except:
            font = ImageFont.load_default()

        for d in self.labeling_dict:
            x, y = int(d.get("bbox_x", 0)), int(d.get("bbox_y", 0))
            defect = d.get("defect_type", "")
            draw.text((x, max(0, y - 20)), defect, font=font, fill=(255, 0, 0))

        final_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        save_img_path = os.path.join(folder, f"{name}_marked.jpg")
        cv2.imwrite(save_img_path, final_bgr)

        # 2. 儲存 CSV（你指定的欄位順序）
        csv_path = os.path.join(folder, f"{name}.csv")

        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "image_path", "class_id", "defect_type",
                "image_width", "image_height",
                "bbox_x", "bbox_y", "bbox_w", "bbox_h",
                "is_defective"
            ])

            for d in self.labeling_dict:
                writer.writerow([
                    d.get("image_path", ""),
                    d.get("class_id", ""),
                    d.get("defect_type", ""),
                    d.get("image_width", ""),
                    d.get("image_height", ""),
                    d.get("bbox_x", ""),
                    d.get("bbox_y", ""),
                    d.get("bbox_w", ""),
                    d.get("bbox_h", ""),
                    d.get("is_defective", "")
                ])

        # 3. 儲存 YOLO txt（class_id + normalized bbox）
        txt_path = os.path.join(folder, f"{name}.txt")

        with open(txt_path, "w", encoding="utf-8") as f:
            for d in self.labeling_dict:
                class_id = d.get("class_id", 0)

                iw = d.get("image_width", getattr(self, "original_w", 0))
                ih = d.get("image_height", getattr(self, "original_h", 0))

                # 防止除以零
                if not iw or not ih:
                    continue

                x = d.get("bbox_x", 0)
                y = d.get("bbox_y", 0)
                w = d.get("bbox_w", 0)
                h = d.get("bbox_h", 0)

                cx = (x + w / 2) / iw
                cy = (y + h / 2) / ih
                nw = w / iw
                nh = h / ih

                f.write(f"{class_id} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}\n")

        # Log
        self.log(f"已儲存原圖: {orig_save_path}")
        self.log(f"已儲存標記圖片: {save_img_path}")
        self.log(f"已寫入 CSV: {csv_path}")
        self.log(f"已寫入 YOLO TXT: {txt_path}")
