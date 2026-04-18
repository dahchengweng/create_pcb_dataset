# utils/image_io.py
# Image read/write helpers that support unicode paths and multiple formats.

import cv2
import os

class ImageIO:
    @staticmethod
    def read(path):
        try:
            arr = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            return arr
        except Exception:
            try:
                # fallback
                with open(path, "rb") as f:
                    data = f.read()
                arr = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
                return arr
            except Exception:
                return None

    @staticmethod
    def write(path, cv_img):
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext in [".jpg", ".jpeg"]:
                ok, buf = cv2.imencode(".jpg", cv_img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            elif ext == ".png":
                ok, buf = cv2.imencode(".png", cv_img, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
            elif ext in [".tif", ".tiff"]:
                ok, buf = cv2.imencode(".tiff", cv_img)
            else:
                ok, buf = cv2.imencode(ext if ext else ".jpg", cv_img)
            if not ok:
                return False
            with open(path, "wb") as f:
                f.write(buf.tobytes())
            return True
        except Exception:
            return False

# Note: numpy import used by read; import here to avoid circular issues
import numpy as np
