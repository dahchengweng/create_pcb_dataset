# scaler/image_scaler.py
# ImageScaler: encapsulates scaling logic used by main app and batch service.

import cv2
import math

class ImageScaler:
    @staticmethod
    def apply_scale(cv_img, entry_w, entry_h, keep_ratio, mul32, limit, original_size=None):
        """
        cv_img: numpy BGR image
        entry_w, entry_h: tk.Entry widgets (or ints). If widget, read .get()
        keep_ratio: bool
        mul32: bool
        limit: int or None
        original_size: (orig_w, orig_h) used for ratio calculations if needed
        Returns resized image or original if no change.
        """
        h, w = cv_img.shape[:2]
        new_w, new_h = w, h
        # read entries
        try:
            if hasattr(entry_w, "get"):
                ew = int(entry_w.get()); eh = int(entry_h.get())
            else:
                ew = int(entry_w); eh = int(entry_h)
        except:
            ew, eh = w, h

        if mul32:
            R = w / h if h != 0 else 1.0
            limit_val = limit or max(w, h)
            best_w, best_h = 32, 32
            best_diff = float("inf")
            max_a = max(1, limit_val // 32)
            max_b = max(1, limit_val // 32)
            for a in range(1, max_a + 1):
                for b in range(1, max_b + 1):
                    ww = a * 32; hh = b * 32
                    diff = abs((ww / hh) - R)
                    if diff < best_diff:
                        best_diff = diff; best_w = ww; best_h = hh
            new_w, new_h = ImageScaler.adjust_32_with_limit(best_w, best_h, limit)
        else:
            new_w, new_h = ew, eh
            if limit:
                max_dim = max(new_w, new_h)
                if max_dim > limit:
                    scale = limit / max_dim
                    new_w = int(new_w * scale); new_h = int(new_h * scale)
            if keep_ratio:
                ratio = (original_size[0] / original_size[1]) if original_size and original_size[1] != 0 else (w / h if h != 0 else 1.0)
                new_h = int(new_w / ratio)

        new_w = max(1, new_w); new_h = max(1, new_h)
        if new_w == w and new_h == h:
            return cv_img
        resized = cv2.resize(cv_img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)
        return resized

    @staticmethod
    def adjust_32_with_limit(w, h, limit):
        """
        正確版本：
        1. 先把 (w, h) 強制縮放到最大邊 = limit
        2. 再把兩邊取最接近的 32 倍數
        """
        if limit is None:
            # 無限制 → 直接取 32 倍數
            w = max(32, round(w / 32) * 32)
            h = max(32, round(h / 32) * 32)
            return w, h

        # Step 1：強制最大邊 = limit
        scale = limit / max(w, h)
        w = w * scale
        h = h * scale

        # Step 2：取最接近的 32 倍數（round，而不是 floor）
        w = max(32, round(w / 32) * 32)
        h = max(32, round(h / 32) * 32)

        return int(w), int(h)
