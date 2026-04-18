# filter/image_filter.py
# ImageFilterPanel: filter UI and apply_filters logic (no batch buttons)

import tkinter as tk
from tkinter import ttk, messagebox
import cv2
import numpy as np

class ImageFilterPanel:
    def __init__(self, parent, app_reference=None):
        self.parent = parent
        self.app = app_reference
        self.defaults = {"sharpness":1.0, "contrast":1.0, "brightness":0, "saturation":1.0, "kernel":3}
        self.params = self.defaults.copy()
        self.saved_params = self.defaults.copy()
        self.frame = tk.LabelFrame(parent, text="影像調整", padx=6, pady=6)
        self.frame.pack(fill="x", padx=6, pady=6)
        self._build_rows()
        self._debounce_after_id = None
        self._debounce_ms = 120

    def _build_rows(self):
        # sharpness
        row = tk.Frame(self.frame); row.pack(fill="x", pady=3)
        self.sharpness_value_label = tk.Label(row, text=f"清晰度: {self.params['sharpness']:.2f}", width=14, anchor="w")
        self.sharpness_value_label.pack(side="left")
        self.sharpness_slider = tk.Scale(row, from_=0.0, to=10.0, resolution=0.1, orient="horizontal", length=300, command=self._on_sharpness_change)
        self.sharpness_slider.set(self.params["sharpness"]); self.sharpness_slider.pack(side="left", padx=4)
        self.kernel_box = ttk.Combobox(row, values=["3x3","5x5","7x7","9x9"], width=5, state="readonly"); self.kernel_box.current(0); self.kernel_box.pack(side="left", padx=6)
        tk.Button(row, text="自動", command=self.auto_sharpness).pack(side="left", padx=3)
        tk.Button(row, text="儲存", command=lambda: self.save_param("sharpness")).pack(side="left", padx=3)
        tk.Button(row, text="重置", command=lambda: self.reset_param("sharpness")).pack(side="left", padx=3)

        # contrast
        row = tk.Frame(self.frame); row.pack(fill="x", pady=3)
        self.contrast_value_label = tk.Label(row, text=f"對比度: {self.params['contrast']:.2f}", width=14, anchor="w"); self.contrast_value_label.pack(side="left")
        self.contrast_slider = tk.Scale(row, from_=0.2, to=5.0, resolution=0.01, orient="horizontal", length=300, command=self._on_contrast_change)
        self.contrast_slider.set(self.params["contrast"]); self.contrast_slider.pack(side="left", padx=4)
        tk.Button(row, text="自動", command=self.auto_contrast).pack(side="left", padx=3)
        tk.Button(row, text="儲存", command=lambda: self.save_param("contrast")).pack(side="left", padx=3)
        tk.Button(row, text="重置", command=lambda: self.reset_param("contrast")).pack(side="left", padx=3)

        # brightness
        row = tk.Frame(self.frame); row.pack(fill="x", pady=3)
        self.brightness_value_label = tk.Label(row, text=f"亮度: {self.params['brightness']}", width=14, anchor="w"); self.brightness_value_label.pack(side="left")
        self.brightness_slider = tk.Scale(row, from_=-255, to=255, resolution=1, orient="horizontal", length=300, command=self._on_brightness_change)
        self.brightness_slider.set(self.params["brightness"]); self.brightness_slider.pack(side="left", padx=4)
        tk.Button(row, text="自動", command=self.auto_brightness).pack(side="left", padx=3)
        tk.Button(row, text="儲存", command=lambda: self.save_param("brightness")).pack(side="left", padx=3)
        tk.Button(row, text="重置", command=lambda: self.reset_param("brightness")).pack(side="left", padx=3)

        # saturation
        row = tk.Frame(self.frame); row.pack(fill="x", pady=3)
        self.saturation_value_label = tk.Label(row, text=f"飽和度: {self.params['saturation']:.2f}", width=14, anchor="w"); self.saturation_value_label.pack(side="left")
        self.saturation_slider = tk.Scale(row, from_=0.0, to=3.0, resolution=0.01, orient="horizontal", length=300, command=self._on_saturation_change)
        self.saturation_slider.set(self.params["saturation"]); self.saturation_slider.pack(side="left", padx=4)
        tk.Button(row, text="自動", command=self.auto_saturation).pack(side="left", padx=3)
        tk.Button(row, text="儲存", command=lambda: self.save_param("saturation")).pack(side="left", padx=3)
        tk.Button(row, text="重置", command=lambda: self.reset_param("saturation")).pack(side="left", padx=3)

        # apply button
        btn_row = tk.Frame(self.frame); btn_row.pack(fill="x", pady=(6,2))
        self.apply_btn = tk.Button(btn_row, text="套用調整到圖片", command=self._on_apply_clicked)
        self.apply_btn.pack(side="left", padx=4)

    # callbacks
    def _on_sharpness_change(self, val):
        self.params["sharpness"] = float(val); self.sharpness_value_label.config(text=f"清晰度: {float(val):.2f}"); self._debounced_preview()
    def _on_contrast_change(self, val):
        self.params["contrast"] = float(val); self.contrast_value_label.config(text=f"對比度: {float(val):.2f}"); self._debounced_preview()
    def _on_brightness_change(self, val):
        self.params["brightness"] = int(float(val)); self.brightness_value_label.config(text=f"亮度: {self.params['brightness']}"); self._debounced_preview()
    def _on_saturation_change(self, val):
        self.params["saturation"] = float(val); self.saturation_value_label.config(text=f"飽和度: {float(val):.2f}"); self._debounced_preview()

    def _debounced_preview(self):
        if self._debounce_after_id:
            try: self.parent.after_cancel(self._debounce_after_id)
            except: pass
        self._debounce_after_id = self.parent.after(self._debounce_ms, self._notify_app_preview)

    # auto heuristics
    def auto_sharpness(self):
        if not self._has_image(): return
        cv_img = self._get_current_cv()
        gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        var = cv2.Laplacian(gray, cv2.CV_64F).var()
        if var < 30: val = 6.0
        elif var < 100: val = 3.0
        elif var < 300: val = 1.5
        else: val = 0.8
        val = max(0.0, min(10.0, val))
        self.sharpness_slider.set(val); self.params["sharpness"] = val; self.saved_params["sharpness"] = val
        if self.app and hasattr(self.app, "on_filter_auto_apply"):
            try: self.app.on_filter_auto_apply("sharpness")
            except: pass
        else: self._notify_app_preview()

    def auto_contrast(self):
        if not self._has_image(): return
        cv_img = self._get_current_cv()
        gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        std = gray.std()
        if std < 20: val = 3.0
        elif std < 40: val = 1.8
        elif std < 80: val = 1.2
        else: val = 0.9
        val = max(0.2, min(5.0, val))
        self.contrast_slider.set(val); self.params["contrast"] = val; self.saved_params["contrast"] = val
        if self.app and hasattr(self.app, "on_filter_auto_apply"):
            try: self.app.on_filter_auto_apply("contrast")
            except: pass
        else: self._notify_app_preview()

    def auto_brightness(self):
        if not self._has_image(): return
        cv_img = self._get_current_cv()
        hsv = cv2.cvtColor(cv_img, cv2.COLOR_BGR2HSV)
        v = hsv[:, :, 2].mean()
        delta = int(128 - v); delta = max(-255, min(255, delta))
        self.brightness_slider.set(delta); self.params["brightness"] = delta; self.saved_params["brightness"] = delta
        if self.app and hasattr(self.app, "on_filter_auto_apply"):
            try: self.app.on_filter_auto_apply("brightness")
            except: pass
        else: self._notify_app_preview()

    def auto_saturation(self):
        if not self._has_image(): return
        cv_img = self._get_current_cv()
        hsv = cv2.cvtColor(cv_img, cv2.COLOR_BGR2HSV).astype("float32")
        mean_s = hsv[:, :, 1].mean()
        if mean_s < 20: val = 2.0
        elif mean_s < 60: val = 1.3
        else: val = 0.95
        val = max(0.0, min(3.0, val))
        self.saturation_slider.set(val); self.params["saturation"] = val; self.saved_params["saturation"] = val
        if self.app and hasattr(self.app, "on_filter_auto_apply"):
            try: self.app.on_filter_auto_apply("saturation")
            except: pass
        else: self._notify_app_preview()

    # save/reset
    def save_param(self, key):
        self.saved_params[key] = self.params[key]
        try: messagebox.showinfo("儲存參數", f"{key} 參數已儲存: {self.saved_params[key]}", parent=self.parent)
        except: pass

    def reset_param(self, key):
        self.params[key] = self.defaults[key]; self.saved_params[key] = self.defaults[key]
        if key == "sharpness":
            self.sharpness_slider.set(self.defaults["sharpness"]); self.kernel_box.current(0); self.sharpness_value_label.config(text=f"清晰度: {self.defaults['sharpness']:.2f}")
        elif key == "contrast":
            self.contrast_slider.set(self.defaults["contrast"]); self.contrast_value_label.config(text=f"對比度: {self.defaults['contrast']:.2f}")
        elif key == "brightness":
            self.brightness_slider.set(self.defaults["brightness"]); self.brightness_value_label.config(text=f"亮度: {self.defaults['brightness']}")
        elif key == "saturation":
            self.saturation_slider.set(self.defaults["saturation"]); self.saturation_value_label.config(text=f"飽和度: {self.defaults['saturation']:.2f}")
        self._notify_app_preview()

    # apply filters
    def apply_filters(self, cv_img):
        if cv_img is None: return None
        img = cv_img.copy()
        k_text = self.kernel_box.get()
        ksize = 3
        if k_text and "x" in k_text:
            try: ksize = int(k_text.split("x")[0])
            except: ksize = 3
        if ksize % 2 == 0: ksize += 1
        sharp_strength = float(self.params["sharpness"])
        if sharp_strength > 0.01:
            blurred = cv2.GaussianBlur(img, (ksize, ksize), 0)
            alpha = min(10.0, sharp_strength)
            unsharp = cv2.addWeighted(img, 1.0 + alpha, blurred, -alpha, 0)
            img = unsharp
        contrast = float(self.params["contrast"])
        brightness = int(self.params["brightness"])
        img = img.astype("float32")
        img = img * contrast + brightness
        img = np.clip(img, 0, 255).astype("uint8")
        sat = float(self.params["saturation"])
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype("float32")
        hsv[:, :, 1] = hsv[:, :, 1] * sat
        hsv[:, :, 1] = np.clip(hsv[:, :, 1], 0, 255)
        img = cv2.cvtColor(hsv.astype("uint8"), cv2.COLOR_HSV2BGR)
        return img

    # helpers
    def _has_image(self):
        return (self.app and hasattr(self.app, "current_cv") and self.app.current_cv is not None)

    def _get_current_cv(self):
        if self.app and hasattr(self.app, "current_cv"):
            return self.app.current_cv
        return None

    def _notify_app_preview(self):
        if not self.app: return
        base = self._get_current_cv()
        if base is None: return
        preview_base = base
        h, w = preview_base.shape[:2]
        max_preview = 1200
        scale = 1.0
        if max(w, h) > max_preview:
            scale = max_preview / max(w, h)
            preview_base = cv2.resize(preview_base, (int(w*scale), int(h*scale)), interpolation=cv2.INTER_AREA)
        filtered = self.apply_filters(preview_base)
        if hasattr(self.app, "on_filter_preview"):
            try: self.app.on_filter_preview(filtered, scale)
            except: pass

    def _on_apply_clicked(self):
        if self.app and hasattr(self.app, "apply_filters_to_image"):
            self.app.apply_filters_to_image()
        else:
            base = self._get_current_cv()
            if base is None:
                try: messagebox.showwarning("警告", "沒有可套用的影像", parent=self.parent)
                except: pass
                return
            filtered = self.apply_filters(base)
            if filtered is not None and self.app:
                self.app.current_cv = filtered
                self.app.preview_cv = None
                self.app.img = Image.fromarray(cv2.cvtColor(self.app.current_cv, cv2.COLOR_BGR2RGB))
                self.app.redraw_canvas()
                if self.app: self.app.log("已將影像調整套用至圖片本體")

    def load_defaults(self):
        self.params = self.defaults.copy()
        self.saved_params = self.defaults.copy()
        self.sharpness_slider.set(self.params["sharpness"])
        self.contrast_slider.set(self.params["contrast"])
        self.brightness_slider.set(self.params["brightness"])
        self.saturation_slider.set(self.params["saturation"])
        self.kernel_box.current(0)
        self._notify_app_preview()

    def get_saved_params(self):
        return self.saved_params.copy()

    def apply_and_get(self):
        base = self._get_current_cv()
        if base is None:
            return None
        return self.apply_filters(base)
