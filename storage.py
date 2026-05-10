"""Data persistence layer for Pomodoro timer."""

import json
import os
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).parent / 'data'


class Storage:
    def __init__(self):
        self.data_dir = DATA_DIR
        self.data_dir.mkdir(exist_ok=True)
        self.records_file = self.data_dir / 'records.json'
        self.settings_file = self.data_dir / 'settings.json'
        self._ensure_files()

    def _ensure_files(self):
        if not self.records_file.exists():
            self._save_json(self.records_file, [])
        if not self.settings_file.exists():
            self._save_json(self.settings_file, self._default_settings())

    def _load_json(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def _save_json(self, path, data):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _default_settings(self):
        return {
            'focus_duration': 25,
            'short_break_duration': 5,
            'long_break_duration': 15,
            'long_break_interval': 4,
            'sound_enabled': True,
            'theme': 'auto',
            'always_on_top': False,
            'fullscreen': False,
            'record_points': [],
        }

    def load_records(self):
        records = self._load_json(self.records_file)
        records.sort(key=lambda r: r.get('date', ''), reverse=True)
        return records

    def save_record(self, record):
        records = self._load_json(self.records_file)
        record['id'] = datetime.now().strftime('%Y%m%d%H%M%S%f')
        record['date'] = datetime.now().isoformat()
        records.append(record)
        self._save_json(self.records_file, records)
        return record['id']

    def delete_record(self, record_id):
        records = self._load_json(self.records_file)
        records = [r for r in records if r['id'] != record_id]
        self._save_json(self.records_file, records)

    def clear_records(self):
        self._save_json(self.records_file, [])

    def load_settings(self):
        settings = self._load_json(self.settings_file)
        defaults = self._default_settings()
        for key in defaults:
            if key not in settings:
                settings[key] = defaults[key]
        return settings

    def save_settings(self, settings):
        self._save_json(self.settings_file, settings)

    def get_stats(self):
        records = self.load_records()
        today = datetime.now().strftime('%Y-%m-%d')
        today_records = [r for r in records if r.get('date', '').startswith(today)]
        total_sessions = len(records)
        today_sessions = len(today_records)
        total_focus = sum(r.get('elapsed', 0) for r in records)
        today_focus = sum(r.get('elapsed', 0) for r in today_records)
        overtime_count = sum(1 for r in records if r.get('overtime', 0) > 0)
        return {
            'total_sessions': total_sessions,
            'today_sessions': today_sessions,
            'total_focus_seconds': int(total_focus),
            'today_focus_seconds': int(today_focus),
            'overtime_count': overtime_count,
        }
