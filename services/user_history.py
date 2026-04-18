# services/user_history.py
# Simple user history logger (in-memory, optional export)

import time
import json

class UserHistory:
    def __init__(self):
        self.entries = []

    def add(self, message):
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        self.entries.append({"time": ts, "msg": message})

    def clear(self):
        self.entries = []

    def export_json(self, path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.entries, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False
