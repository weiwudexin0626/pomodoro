"""Xiaomi-style Pomodoro timer UI."""

import tkinter as tk
from tkinter import ttk, messagebox
import math
import threading
import winsound
from datetime import datetime, timedelta

from engine import TimerState, TimerMode
from themes import ThemeManager

# ═══════════════════════════════════════════════════════════
#  Squircle drawing
# ═══════════════════════════════════════════════════════════

def squircle_coords(cx, cy, w, h, n=4, num_points=120):
    """Superellipse (squircle) point coordinates. n=4 gives Xiaomi R-corner."""
    a, b = w / 2, h / 2
    coords = []
    for i in range(num_points):
        t = 2 * math.pi * i / num_points
        cos_t, sin_t = math.cos(t), math.sin(t)
        sx = 1 if cos_t >= 0 else -1
        sy = 1 if sin_t >= 0 else -1
        x = cx + a * (abs(cos_t) ** (2 / n)) * sx
        y = cy + b * (abs(sin_t) ** (2 / n)) * sy
        coords.extend([x, y])
    return coords


def draw_squircle_bg(canvas, x1, y1, x2, y2, fill, outline='', width=1, n=4, tag=''):
    w, h = x2 - x1, y2 - y1
    cx, cy = x1 + w / 2, y1 + h / 2
    coords = squircle_coords(cx, cy, w, h, n=n)
    return canvas.create_polygon(coords, fill=fill, outline=outline,
                                 width=width, smooth=True, tags=tag)


def draw_squircle_btn(canvas, x1, y1, x2, y2, fill, text, text_color, font, n=4, tag=''):
    """Draw a squircle button with centered text."""
    w, h = x2 - x1, y2 - y1
    bg = draw_squircle_bg(canvas, x1, y1, x2, y2, fill, n=n, tag=tag)
    cx, cy = x1 + w / 2, y1 + h / 2
    txt = canvas.create_text(cx, cy, text=text, fill=text_color,
                             font=font, tags=tag)
    return bg, txt


# ═══════════════════════════════════════════════════════════
#  Sound
# ═══════════════════════════════════════════════════════════

class SoundManager:
    def __init__(self):
        self.enabled = True
        self._alarm_active = False

    def set_enabled(self, val):
        self.enabled = val

    def _beep(self, freq, duration):
        if not self.enabled:
            return
        try:
            threading.Thread(target=lambda: winsound.Beep(freq, duration),
                             daemon=True).start()
        except Exception:
            pass

    def warning_beep(self):
        """Last 10 seconds: short high beep."""
        self._beep(880, 120)

    def point_beep(self):
        """Record point hit: medium beep."""
        self._beep(660, 150)

    def alarm_beep(self):
        """Timer finished: urgent beep."""
        self._beep(1000, 200)

    def start_alarm_loop(self):
        self._alarm_active = True

    def stop_alarm_loop(self):
        self._alarm_active = False

    def alarm_tick(self):
        if self._alarm_active:
            self.alarm_beep()
            return True
        return False


# ═══════════════════════════════════════════════════════════
#  Timer Face  (circular squircle display)
# ═══════════════════════════════════════════════════════════

class TimerFace(tk.Canvas):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, highlightthickness=0, **kwargs)
        self._overlay_label = None
        self._overlay_job = None
        self.bind('<Configure>', self._on_resize)

    def _on_resize(self, event):
        self.redraw(None)

    # ── public draw ──────────────────────────────────

    def redraw(self, engine, theme=None):
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10 or theme is None:
            return

        self.delete('all')

        # Timer face dimensions — large, centered, dominant
        face_size = min(w - 30, h - 40)
        face_size = max(face_size, 160)
        fx1 = (w - face_size) / 2
        fy1 = (h - face_size) / 2
        fx2 = fx1 + face_size
        fy2 = fy1 + face_size

        # Shadow
        if theme['name'] == 'light':
            draw_squircle_bg(self, fx1 + 3, fy1 + 3, fx2 + 3, fy2 + 3,
                             fill=theme['shadow'], outline='', n=4, tag='shadow')

        # Background squircle
        draw_squircle_bg(self, fx1, fy1, fx2, fy2,
                         fill=theme['card_bg'], outline=theme['card_border'],
                         width=1, n=4, tag='face_bg')

        if engine is None:
            self.create_text(w / 2, h / 2, text='番茄钟',
                             fill=theme['text_tertiary'],
                             font=('Microsoft YaHei UI', 20))
            return

        # Progress ring
        self._draw_progress_ring(fx1, fy1, fx2, fy2, engine, theme)

        # Time text — large, centered
        total_secs = engine.get_display_seconds()
        minutes = total_secs // 60
        seconds = total_secs % 60
        if engine.is_alarming():
            time_str = f'+{minutes:02d}:{seconds:02d}'
            time_color = theme['danger']
        else:
            time_str = f'{minutes:02d}:{seconds:02d}'
            time_color = theme['text']

        cx = (fx1 + fx2) / 2
        cy = (fy1 + fy2) / 2
        font_size = max(36, int(face_size * 0.20))
        self.create_text(cx, cy - int(face_size * 0.12), text=time_str,
                         fill=time_color,
                         font=('Segoe UI', font_size, 'bold'), tags='time')

        # Mode label below time — with generous spacing
        if engine.mode:
            mode_text = engine.mode.label()
            if engine.state == TimerState.PAUSED:
                mode_text += ' · 已暂停'
            elif engine.state == TimerState.IDLE:
                mode_text += ' · 就绪'
            label_size = max(10, int(face_size * 0.055))
            self.create_text(cx, cy + int(face_size * 0.24), text=mode_text,
                             fill=theme['text_secondary'],
                             font=('Microsoft YaHei UI', label_size), tags='mode')

        # Overlay if active
        if self._overlay_label:
            self._draw_overlay(fx1, fy1, fx2, fy2, theme)

    def _draw_progress_ring(self, x1, y1, x2, y2, engine, theme):
        if not engine.is_countdown():
            return
        progress = engine.get_progress()
        if progress <= 0 or engine.state == TimerState.IDLE:
            return

        pad = int((x2 - x1) * 0.06)
        ring_w = max(6, int((x2 - x1) * 0.04))
        arc_color = theme['danger'] if engine.is_alarming() else theme['primary']
        arc_bg = theme['timer_ring_bg']

        # Background ring
        self.create_arc(x1 + pad, y1 + pad, x2 - pad, y2 - pad,
                        outline=arc_bg, width=ring_w, style='arc',
                        start=90, extent=-359)

        # Progress arc
        extent = -int(360 * progress)
        if abs(extent) < 2:
            extent = -2
        self.create_arc(x1 + pad, y1 + pad, x2 - pad, y2 - pad,
                        outline=arc_color, width=ring_w, style='arc',
                        start=90, extent=extent)

        # Rounded cap dot
        angle_rad = math.radians(90 - 360 * progress)
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        r = ((x2 - pad) - (x1 + pad)) / 2
        dot_r = ring_w / 2
        dot_x = cx + r * math.cos(angle_rad)
        dot_y = cy - r * math.sin(angle_rad)
        self.create_oval(dot_x - dot_r, dot_y - dot_r,
                         dot_x + dot_r, dot_y + dot_r,
                         fill=arc_color, outline='')

    def _draw_overlay(self, x1, y1, x2, y2, theme):
        """Record point label overlay."""
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2 - 20
        # Semi-transparent background
        self.create_rectangle(x1, y1, x2, y2, fill=theme['overlay'], outline='',
                              stipple='gray25', tags='overlay')
        self.create_text(cx, cy, text=self._overlay_label,
                         fill=theme['primary'], font=('Microsoft YaHei UI', 16, 'bold'),
                         tags='overlay')

    def show_overlay(self, label, duration_ms=3000):
        self._overlay_label = label
        self.event_generate('<<Redraw>>')

    def hide_overlay(self):
        self._overlay_label = None
        self.event_generate('<<Redraw>>')


# ═══════════════════════════════════════════════════════════
#  Records View
# ═══════════════════════════════════════════════════════════

class RecordsView(tk.Frame):
    def __init__(self, parent, storage, theme_manager, **kwargs):
        super().__init__(parent, **kwargs)
        self.storage = storage
        self.theme_manager = theme_manager
        self._records = []
        self._build_ui()

    def _build_ui(self):
        # Stats bar
        self.stats_frame = tk.Frame(self)
        self.stats_frame.pack(fill='x', padx=16, pady=(16, 4))

        self.stats_today = tk.Label(self.stats_frame, font=('Microsoft YaHei UI', 11))
        self.stats_today.pack(side='left', padx=(0, 16))
        self.stats_total = tk.Label(self.stats_frame, font=('Microsoft YaHei UI', 11))
        self.stats_total.pack(side='left', padx=(0, 16))
        self.stats_ot = tk.Label(self.stats_frame, font=('Microsoft YaHei UI', 11))
        self.stats_ot.pack(side='left')

        # Clear button
        self.clear_btn = tk.Label(self.stats_frame, text='清空记录', cursor='hand2',
                                  font=('Microsoft YaHei UI', 10))
        self.clear_btn.pack(side='right')
        self.clear_btn.bind('<Button-1>', self._on_clear)

        # Separator
        self.sep = tk.Frame(self, height=1)
        self.sep.pack(fill='x', padx=16, pady=4)

        # Scrollable list
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.records_frame = tk.Frame(self.canvas)

        self.records_frame.bind('<Configure>',
                                lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.win_id = self.canvas.create_window((0, 0), window=self.records_frame, anchor='nw')

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side='left', fill='both', expand=True, padx=(16, 0), pady=(0, 8))
        self.scrollbar.pack(side='right', fill='y', padx=(0, 8), pady=(0, 8))

        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.win_id, width=e.width))
        self.canvas.bind_all('<MouseWheel>', self._on_mousewheel)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

    def refresh(self):
        self._records = self.storage.load_records()
        theme = self.theme_manager.get_theme()
        self._apply_stats(theme)
        self._render_list(theme)
        self._apply_theme(theme)

    def _apply_stats(self, theme):
        stats = self.storage.get_stats()
        today_min = stats['today_focus_seconds'] // 60
        total_hours = stats['total_focus_seconds'] / 3600

        self.stats_today.config(
            text=f'今日: {stats["today_sessions"]}次 · {today_min}分钟',
            fg=theme['text'])
        self.stats_total.config(
            text=f'总计: {stats["total_sessions"]}次 · {total_hours:.1f}小时',
            fg=theme['text_secondary'])
        self.stats_ot.config(
            text=f'超时: {stats["overtime_count"]}次',
            fg=theme['warning'] if stats['overtime_count'] > 0 else theme['text_secondary'])
        self.clear_btn.config(fg=theme['danger'], bg=theme['bg'])

    def _render_list(self, theme):
        for w in self.records_frame.winfo_children():
            w.destroy()

        if not self._records:
            lbl = tk.Label(self.records_frame, text='暂无记录\n开始你的第一个番茄吧',
                           font=('Microsoft YaHei UI', 13), fg=theme['text_tertiary'],
                           bg=theme['bg'])
            lbl.pack(pady=60)
            return

        for rec in self._records:
            self._render_record_card(rec, theme)

    def _render_record_card(self, rec, theme):
        card = tk.Frame(self.records_frame, bg=theme['record_bg'], cursor='arrow')
        card.pack(fill='x', pady=(0, 8), ipady=10, ipadx=12)

        is_overtime = rec.get('overtime', 0) > 0
        card_bg = theme['record_overtime'] if is_overtime else theme['record_bg']

        try:
            dt = datetime.fromisoformat(rec['date'])
            date_str = dt.strftime('%m-%d %H:%M')
        except Exception:
            date_str = rec.get('date', '?')

        mode_label = rec.get('mode_label', rec.get('mode', '?'))
        elapsed_min = rec.get('elapsed', 0) // 60
        overtime_sec = rec.get('overtime', 0)
        task_label = rec.get('task', '')

        text = f'{date_str}  |  {mode_label}  ·  {elapsed_min}分钟'
        if is_overtime:
            text += f'  ·  超时 {overtime_sec}秒'
        if task_label:
            text += f'\n📌 {task_label}'

        fg = theme['danger'] if is_overtime else theme['text']

        info = tk.Label(card, text=text, font=('Microsoft YaHei UI', 11),
                        fg=fg, bg=card_bg, justify='left', anchor='w')
        info.pack(side='left', fill='x', expand=True)

        # Record points if any
        rps = rec.get('triggered_points', [])
        if rps:
            rp_text = ' · '.join(p['label'] for p in rps)
            rp_lbl = tk.Label(card, text=f'记录点: {rp_text}',
                              font=('Microsoft YaHei UI', 9),
                              fg=theme['text_secondary'], bg=card_bg)
            rp_lbl.pack(side='left', padx=(8, 0))

        # Delete button
        del_btn = tk.Label(card, text='✕', font=('Segoe UI', 12),
                           fg=theme['text_tertiary'], bg=card_bg, cursor='hand2',
                           padx=8)
        del_btn.pack(side='right')
        del_btn.bind('<Button-1>', lambda e, rid=rec['id']: self._delete_record(rid))

    def _delete_record(self, record_id):
        self.storage.delete_record(record_id)
        self.refresh()

    def _on_clear(self, event):
        theme = self.theme_manager.get_theme()
        if messagebox.askyesno('确认', '确定要清空所有历史记录吗？', parent=self):
            self.storage.clear_records()
            self.refresh()

    def _apply_theme(self, theme):
        self.configure(bg=theme['bg'])
        self.stats_frame.configure(bg=theme['bg'])
        self.sep.configure(bg=theme['separator'])
        self.canvas.configure(bg=theme['bg'])
        self.records_frame.configure(bg=theme['bg'])
        self.stats_today.configure(bg=theme['bg'])
        self.stats_total.configure(bg=theme['bg'])
        self.stats_ot.configure(bg=theme['bg'])
        self.clear_btn.configure(bg=theme['bg'])


# ═══════════════════════════════════════════════════════════
#  Settings View
# ═══════════════════════════════════════════════════════════

class SettingsView(tk.Frame):
    def __init__(self, parent, storage, theme_manager, app, **kwargs):
        super().__init__(parent, **kwargs)
        self.storage = storage
        self.theme_manager = theme_manager
        self.app = app
        self._entries = {}
        self._toggles = {}
        self._build_ui()

    def _build_ui(self):
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas)

        self.inner.bind('<Configure>',
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.win_id = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.scrollbar.pack(side='right', fill='y')

        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.win_id, width=e.width))

        self._create_sections()

    def _create_sections(self):
        self._section('计时设置')
        self._spin_row('专注时长 (分钟)', 'focus_duration', 1, 120, 25)
        self._spin_row('短休息 (分钟)', 'short_break_duration', 1, 30, 5)
        self._spin_row('长休息 (分钟)', 'long_break_duration', 1, 60, 15)
        self._spin_row('长休息间隔 (个番茄)', 'long_break_interval', 1, 10, 4)

        self._section('提示音')
        self._toggle_row('启用提示音', 'sound_enabled', True)

        self._section('外观')
        self._theme_buttons()
        self._toggle_row('窗口置顶', 'always_on_top', False)

        self._section('记录点预设 (正计时)')
        self._record_points_section()

        self._section('数据管理')
        self._button_row('清空所有历史记录', self._clear_history, 'danger')

    def _section(self, title):
        lbl = tk.Label(self.inner, text=title,
                       font=('Microsoft YaHei UI', 12, 'bold'))
        lbl.pack(fill='x', padx=20, pady=(20, 8), anchor='w')

    def _spin_row(self, label, key, min_val, max_val, default):
        theme = self.theme_manager.get_theme()
        row = tk.Frame(self.inner, bg=theme['bg'])
        row.pack(fill='x', padx=20, pady=2)

        lbl = tk.Label(row, text=label, font=('Microsoft YaHei UI', 11),
                       bg=theme['bg'], fg=theme['text'], anchor='w')
        lbl.pack(side='left')

        var = tk.IntVar(value=default)
        spin = ttk.Spinbox(row, from_=min_val, to=max_val, textvariable=var,
                           width=6, font=('Segoe UI', 11))
        spin.pack(side='right', padx=(8, 0))
        spin.bind('<<Increment>>', lambda e, k=key, v=var: self._on_setting_change(k, v.get()))
        spin.bind('<<Decrement>>', lambda e, k=key, v=var: self._on_setting_change(k, v.get()))
        spin.bind('<FocusOut>', lambda e, k=key, v=var: self._on_setting_change(k, v.get()))
        self._entries[key] = var

    def _toggle_row(self, label, key, default):
        theme = self.theme_manager.get_theme()
        row = tk.Frame(self.inner, bg=theme['bg'])
        row.pack(fill='x', padx=20, pady=2)

        lbl = tk.Label(row, text=label, font=('Microsoft YaHei UI', 11),
                       bg=theme['bg'], fg=theme['text'])
        lbl.pack(side='left')

        var = tk.BooleanVar(value=default)
        self._toggles[key] = var

        # Custom toggle button drawn on canvas
        toggle_canvas = tk.Canvas(row, width=44, height=24, highlightthickness=0, bg=theme['bg'])
        toggle_canvas.pack(side='right', padx=(8, 0))

        def draw_toggle(v=None):
            val = var.get()
            toggle_canvas.delete('all')
            bg_color = theme['switch_bg_active'] if val else theme['switch_bg']
            knob_x = 26 if val else 6
            # Track
            toggle_canvas.create_oval(2, 4, 20, 20, fill=bg_color, outline='')
            toggle_canvas.create_oval(24, 4, 42, 20, fill=bg_color, outline='')
            toggle_canvas.create_rectangle(11, 4, 33, 20, fill=bg_color, outline='')
            # Knob
            toggle_canvas.create_oval(knob_x, 2, knob_x + 16, 22, fill='white', outline='')

        toggle_canvas.bind('<Button-1>', lambda e: [var.set(not var.get()), draw_toggle(),
                                                     self._on_setting_change(key, var.get())])
        draw_toggle()
        self._toggles[f'{key}_canvas'] = toggle_canvas
        self._toggles[f'{key}_draw'] = draw_toggle

    def _theme_buttons(self):
        theme = self.theme_manager.get_theme()
        row = tk.Frame(self.inner, bg=theme['bg'])
        row.pack(fill='x', padx=20, pady=4)

        settings = self.storage.load_settings()
        current = settings.get('theme', 'auto')
        self._theme_var = tk.StringVar(value=current)

        for mode, label in [('light', '浅色'), ('dark', '深色'), ('auto', '自动')]:
            btn = tk.Label(row, text=label, font=('Microsoft YaHei UI', 11),
                           cursor='hand2', padx=14, pady=4)
            btn.pack(side='left', padx=(0, 8))
            btn.bind('<Button-1>', lambda e, m=mode: self._on_theme_change(m))

    def _record_points_section(self):
        theme = self.theme_manager.get_theme()
        self._rp_frame = tk.Frame(self.inner, bg=theme['bg'])
        self._rp_frame.pack(fill='x', padx=20, pady=4)

        # Add row
        add_row = tk.Frame(self._rp_frame, bg=theme['bg'])
        add_row.pack(fill='x', pady=(0, 8))

        tk.Label(add_row, text='时间(秒)', font=('Microsoft YaHei UI', 10),
                 bg=theme['bg'], fg=theme['text_secondary']).pack(side='left', padx=(0, 4))
        self._rp_seconds_var = tk.StringVar(value='900')
        rp_sec = ttk.Entry(add_row, textvariable=self._rp_seconds_var, width=6,
                           font=('Segoe UI', 11))
        rp_sec.pack(side='left', padx=(0, 8))

        tk.Label(add_row, text='标签', font=('Microsoft YaHei UI', 10),
                 bg=theme['bg'], fg=theme['text_secondary']).pack(side='left', padx=(0, 4))
        self._rp_label_var = tk.StringVar(value='')
        rp_lbl = ttk.Entry(add_row, textvariable=self._rp_label_var, width=14,
                           font=('Microsoft YaHei UI', 11))
        rp_lbl.pack(side='left', padx=(0, 8))

        add_btn = tk.Label(add_row, text='+ 添加', cursor='hand2',
                           font=('Microsoft YaHei UI', 10))
        add_btn.pack(side='left')
        add_btn.bind('<Button-1>', self._add_record_point)

        # List of existing points
        self._rp_list_frame = tk.Frame(self._rp_frame, bg=theme['bg'])
        self._rp_list_frame.pack(fill='x')

    def _add_record_point(self, event=None):
        try:
            seconds = int(self._rp_seconds_var.get())
        except ValueError:
            return
        label = self._rp_label_var.get().strip()
        if not label:
            return
        settings = self.storage.load_settings()
        rps = settings.get('record_points', [])
        rps.append({'seconds': seconds, 'label': label})
        settings['record_points'] = rps
        self.storage.save_settings(settings)
        self._rp_seconds_var.set('')
        self._rp_label_var.set('')
        self._render_rp_list()

    def _render_rp_list(self):
        theme = self.theme_manager.get_theme()
        for w in self._rp_list_frame.winfo_children():
            w.destroy()
        settings = self.storage.load_settings()
        rps = settings.get('record_points', [])
        for i, rp in enumerate(rps):
            row = tk.Frame(self._rp_list_frame, bg=theme['bg'])
            row.pack(fill='x', pady=1)
            mins = rp['seconds'] // 60
            secs = rp['seconds'] % 60
            text = f'{mins:02d}:{secs:02d}  —  {rp["label"]}'
            tk.Label(row, text=text, font=('Microsoft YaHei UI', 10),
                     bg=theme['bg'], fg=theme['text']).pack(side='left')
            del_btn = tk.Label(row, text='✕', cursor='hand2',
                               font=('Segoe UI', 10))
            del_btn.pack(side='right', padx=(8, 0))
            del_btn.bind('<Button-1>', lambda e, idx=i: self._remove_record_point(idx))

    def _remove_record_point(self, index):
        settings = self.storage.load_settings()
        rps = settings.get('record_points', [])
        if 0 <= index < len(rps):
            rps.pop(index)
        settings['record_points'] = rps
        self.storage.save_settings(settings)
        self._render_rp_list()

    def _button_row(self, label, cmd, style='normal'):
        theme = self.theme_manager.get_theme()
        row = tk.Frame(self.inner, bg=theme['bg'])
        row.pack(fill='x', padx=20, pady=4)
        fg = theme['danger'] if style == 'danger' else theme['primary']
        btn = tk.Label(row, text=label, cursor='hand2', fg=fg,
                       font=('Microsoft YaHei UI', 11), bg=theme['bg'])
        btn.pack(anchor='w')
        btn.bind('<Button-1>', lambda e: cmd())

    def _on_setting_change(self, key, value):
        settings = self.storage.load_settings()
        settings[key] = value
        self.storage.save_settings(settings)
        # Immediate effect for some settings
        if key == 'always_on_top':
            self.app.apply_window_settings()
        elif key == 'sound_enabled':
            self.app.sound.set_enabled(value)

    def _on_theme_change(self, mode):
        settings = self.storage.load_settings()
        settings['theme'] = mode
        self.storage.save_settings(settings)
        self.app.apply_theme()

    def _clear_history(self):
        if messagebox.askyesno('确认', '确定要清空所有历史记录吗？', parent=self):
            self.storage.clear_records()
            if hasattr(self.app, 'records_view'):
                self.app.records_view.refresh()

    def refresh(self):
        settings = self.storage.load_settings()
        theme = self.theme_manager.get_theme()

        for key, var in self._entries.items():
            val = settings.get(key, var.get())
            var.set(val)

        for key, var in self._toggles.items():
            if key.endswith('_canvas') or key.endswith('_draw'):
                continue
            setting_key = key
            val = settings.get(setting_key, var.get())
            var.set(val)
            if f'{key}_draw' in self._toggles:
                self._toggles[f'{key}_draw']()

        self._render_rp_list()
        self._apply_theme(theme)

    def _apply_theme(self, theme):
        self.configure(bg=theme['bg'])
        self.canvas.configure(bg=theme['bg'])
        self.inner.configure(bg=theme['bg'])

        for child in self.inner.winfo_children():
            if isinstance(child, tk.Frame):
                try:
                    child.configure(bg=theme['bg'])
                except Exception:
                    pass

        # Update toggle canvases
        for key in self._toggles:
            if key.endswith('_canvas'):
                self._toggles[key].configure(bg=theme['bg'])
            elif key.endswith('_draw'):
                self._toggles[key]()


# ═══════════════════════════════════════════════════════════
#  Main Application
# ═══════════════════════════════════════════════════════════

class PomodoroApp:
    def __init__(self, root, engine, storage, theme_manager):
        self.root = root
        self.engine = engine
        self.storage = storage
        self.theme_manager = theme_manager
        self.sound = SoundManager()
        self._focus_count = 0
        self._alarm_job_id = None
        self._point_overlay_jobs = []
        self._task_label = tk.StringVar(value='')

        self._setup_window()
        self._load_settings()
        self._build_ui()
        self._bind_engine()
        self.apply_theme()
        self.show_timer()
        self._start_tick()

    # ── window ────────────────────────────────────────

    def _setup_window(self):
        self.root.title('番茄钟')
        self.root.geometry('400x700')
        self.root.minsize(340, 560)
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)

        try:
            self.root.iconbitmap(default='')
        except Exception:
            pass

        # Pystray setup
        self._tray_icon = None
        self._setup_tray()

    def _setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw

            def create_image():
                img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
                draw = ImageDraw.Draw(img)
                draw.ellipse([10, 10, 54, 54], fill='#FF6700')
                draw.ellipse([22, 22, 42, 42], fill='white')
                return img

            def on_tray_click(icon, item):
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
                icon.stop()

            menu = pystray.Menu(
                pystray.MenuItem('显示窗口', on_tray_click, default=True),
                pystray.MenuItem('退出', lambda icon: self._quit_app()),
            )
            self._tray_icon = pystray.Icon('pomodoro', create_image(), '番茄钟', menu)
        except Exception:
            self._tray_icon = None

    def apply_window_settings(self):
        settings = self.storage.load_settings()
        self.root.wm_attributes('-topmost', settings.get('always_on_top', False))
        self.root.wm_attributes('-fullscreen', settings.get('fullscreen', False))

    # ── settings ──────────────────────────────────────

    def _load_settings(self):
        settings = self.storage.load_settings()
        self.engine.set_duration(settings['focus_duration'])
        self.engine.clear_record_points()
        for rp in settings.get('record_points', []):
            self.engine.add_record_point(rp['seconds'], rp['label'])
        self.sound.set_enabled(settings.get('sound_enabled', True))
        self.apply_window_settings()

    # ── UI build ──────────────────────────────────────

    def _build_ui(self):
        theme = self.theme_manager.get_theme()

        self.main_frame = tk.Frame(self.root, bg=theme['bg'])
        self.main_frame.pack(fill='both', expand=True)

        # Content area
        self.content = tk.Frame(self.main_frame, bg=theme['bg'])
        self.content.pack(fill='both', expand=True, padx=0, pady=0)

        # ── Timer view ──
        self.timer_view = tk.Frame(self.content, bg=theme['bg'])
        self._build_timer_view()

        # ── Records view ──
        self.records_view = RecordsView(self.content, self.storage, self.theme_manager)

        # ── Settings view ──
        self.settings_view = SettingsView(self.content, self.storage, self.theme_manager, self)

        # Navigation bar
        self._build_nav()

    def _build_timer_view(self):
        theme = self.theme_manager.get_theme()

        # Top padding
        spacer_top = tk.Frame(self.timer_view, height=12, bg=theme['bg'])
        spacer_top.pack(fill='x')

        # Task entry — minimal, bottom-border style
        task_frame = tk.Frame(self.timer_view, bg=theme['bg'])
        task_frame.pack(fill='x', padx=28, pady=(0, 4))

        self.task_entry = tk.Entry(task_frame, textvariable=self._task_label,
                                   font=('Microsoft YaHei UI', 13),
                                   bg=theme['bg'], fg=theme['text'],
                                   relief='flat', insertbackground=theme['primary'],
                                   justify='center')
        self.task_entry.insert(0, '')
        self.task_entry.pack(fill='x', ipady=6)

        # Bottom border line for the entry
        task_line = tk.Frame(task_frame, height=1, bg=theme['input_border'])
        task_line.pack(fill='x')

        # Mode selector — segmented pill on a canvas
        mode_frame = tk.Frame(self.timer_view, bg=theme['bg'])
        mode_frame.pack(fill='x', padx=28, pady=(16, 12))

        self._mode_canvas = tk.Canvas(mode_frame, height=36, highlightthickness=0, bg=theme['bg'])
        self._mode_canvas.pack(fill='x')
        self._mode_canvas.bind('<Configure>', self._draw_mode_selector)
        self._mode_canvas.bind('<Button-1>', self._on_mode_click)

        self._mode_buttons = {}
        self._mode_labels_text = [
            (TimerMode.FOCUS, '专注'),
            (TimerMode.SHORT_BREAK, '短休'),
            (TimerMode.LONG_BREAK, '长休'),
            (TimerMode.STOPWATCH, '正计时'),
        ]

        # Timer face — the hero element
        self.timer_face = TimerFace(self.timer_view, bg=theme['bg'], height=340)
        self.timer_face.pack(fill='both', expand=True, padx=16, pady=(0, 8))
        self.timer_face.bind('<<Redraw>>', lambda e: self._redraw_timer())

        # Primary button — large, full-width pill
        btn_frame = tk.Frame(self.timer_view, bg=theme['bg'])
        btn_frame.pack(fill='x', padx=28, pady=(0, 6))

        self._primary_btn_canvas = tk.Canvas(btn_frame, height=52,
                                             highlightthickness=0, bg=theme['bg'])
        self._primary_btn_canvas.pack(fill='x')
        self._primary_btn_canvas.bind('<Button-1>', self._on_primary_click)
        self._primary_btn_canvas.bind('<Configure>', self._draw_primary_btn)

        # Secondary row
        sec_frame = tk.Frame(self.timer_view, bg=theme['bg'])
        sec_frame.pack(fill='x', padx=28, pady=(2, 12))

        self._reset_btn = tk.Label(sec_frame, text='重置', cursor='hand2',
                                   font=('Microsoft YaHei UI', 11))
        self._reset_btn.pack(side='left')
        self._reset_btn.bind('<Button-1>', lambda e: self._on_reset())

        self._add_rp_btn = tk.Label(sec_frame, text='标记此刻', cursor='hand2',
                                    font=('Microsoft YaHei UI', 11))
        self._add_rp_btn.pack(side='right')
        self._add_rp_btn.bind('<Button-1>', lambda e: self._on_add_record_point())

    def _build_nav(self):
        theme = self.theme_manager.get_theme()
        self._nav_sep = tk.Frame(self.main_frame, height=1, bg=theme['nav_border'])
        self._nav_sep.pack(fill='x', side='bottom')

        nav = tk.Frame(self.main_frame, bg=theme['nav_bg'], height=48)
        nav.pack(fill='x', side='bottom')
        nav.pack_propagate(False)

        inner = tk.Frame(nav, bg=theme['nav_bg'])
        inner.pack(expand=True)

        self._nav_btns = {}

        def make_nav(key, text):
            btn = tk.Label(inner, text=text, font=('Microsoft YaHei UI', 11),
                           cursor='hand2', padx=20, pady=12)
            btn.pack(side='left')
            btn.bind('<Button-1>', lambda e: self._on_nav(key))
            self._nav_btns[key] = btn

        make_nav('timer', '⏱ 计时')
        make_nav('records', '📊 记录')
        make_nav('settings', '⚙ 设置')

    # ── navigation ────────────────────────────────────

    def show_timer(self):
        self.records_view.pack_forget()
        self.settings_view.pack_forget()
        self.timer_view.pack(fill='both', expand=True)
        self._redraw_timer()

    def show_records(self):
        self.timer_view.pack_forget()
        self.settings_view.pack_forget()
        self.records_view.pack(fill='both', expand=True)
        self.records_view.refresh()

    def show_settings(self):
        self.timer_view.pack_forget()
        self.records_view.pack_forget()
        self.settings_view.pack(fill='both', expand=True)
        self.settings_view.refresh()

    def _on_nav(self, key):
        if key == 'timer':
            self.show_timer()
        elif key == 'records':
            self.show_records()
        elif key == 'settings':
            self.show_settings()

    # ── mode control ──────────────────────────────────

    def _on_mode_change(self, mode):
        self.engine.reset()
        self.engine.set_mode(mode)
        settings = self.storage.load_settings()

        if mode == TimerMode.FOCUS:
            self.engine.set_duration(settings['focus_duration'])
        elif mode == TimerMode.SHORT_BREAK:
            self.engine.set_duration(settings['short_break_duration'])
        elif mode == TimerMode.LONG_BREAK:
            self.engine.set_duration(settings['long_break_duration'])
        elif mode == TimerMode.STOPWATCH:
            self.engine.set_duration(0)
            self.engine.clear_record_points()
            for rp in settings.get('record_points', []):
                self.engine.add_record_point(rp['seconds'], rp['label'])

        self._stop_alarm()
        self._update_mode_btn_styles()
        self._redraw_timer()
        self._draw_primary_btn()

    def _draw_mode_selector(self, event=None):
        theme = self.theme_manager.get_theme()
        c = self._mode_canvas
        c.delete('all')
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 20 or h < 10:
            return

        n = len(self._mode_labels_text)
        seg_w = (w - 4) / n
        r = h / 2 - 2  # radius

        for i, (mode, label) in enumerate(self._mode_labels_text):
            x1 = i * seg_w + 2
            x2 = (i + 1) * seg_w + 2
            y1 = 2
            y2 = h - 2
            active = self.engine.mode == mode

            if active:
                # Active segment — orange filled pill
                draw_squircle_bg(c, x1 + 1, y1, x2 - 1, y2,
                                 fill=theme['primary'], outline='', n=3.5, tag='seg')
                txt_fg = 'white'
            else:
                txt_fg = theme['text_secondary']

            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            c.create_text(cx, cy, text=label, fill=txt_fg,
                          font=('Microsoft YaHei UI', 11), tags='seg')

        # Track background (behind everything)
        c.tag_lower('seg')
        draw_squircle_bg(c, 2, 2, w - 2, h - 2,
                         fill=theme['input_bg'], outline='', n=3.5, tag='track')
        c.tag_lower('track')

    def _on_mode_click(self, event):
        c = self._mode_canvas
        w = c.winfo_width()
        n = len(self._mode_labels_text)
        seg_w = (w - 4) / n
        idx = int(event.x / seg_w)
        if 0 <= idx < n:
            self._on_mode_change(self._mode_labels_text[idx][0])

    def _update_mode_btn_styles(self):
        self._draw_mode_selector()

    # ── primary button ────────────────────────────────

    def _draw_primary_btn(self, event=None):
        theme = self.theme_manager.get_theme()
        c = self._primary_btn_canvas
        c.delete('all')
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 20 or h < 10:
            return

        if self.engine.is_alarming():
            label = '确认完成'
            fill = theme['danger']
        elif self.engine.is_running():
            label = '暂停'
            fill = theme['primary']
        elif self.engine.is_paused():
            label = '继续'
            fill = theme['primary']
        else:
            label = '开始'
            fill = theme['primary']

        draw_squircle_btn(c, 4, 4, w - 4, h - 4, fill, label, 'white',
                          ('Microsoft YaHei UI', 14, 'bold'), n=4, tag='primary')

    def _on_primary_click(self, event):
        if self.engine.is_alarming():
            self._confirm_alarm()
        elif self.engine.is_running():
            self.engine.pause()
            self._draw_primary_btn()
        elif self.engine.is_paused() or self.engine.is_idle():
            self.engine.start()
            self._draw_primary_btn()
        self._redraw_timer()

    def _on_reset(self):
        self.engine.reset()
        self._stop_alarm()
        self._draw_primary_btn()
        self._redraw_timer()

    def _on_add_record_point(self):
        """Instantly mark a record point at the current timer reading."""
        if not self.engine.is_running():
            return

        # Current reading
        total_secs = self.engine.get_display_seconds()
        minutes = total_secs // 60
        seconds = total_secs % 60
        time_str = f'{minutes:02d}:{seconds:02d}'

        dialog = tk.Toplevel(self.root)
        dialog.title('标记记录点')
        dialog.geometry('300x165')
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        theme = self.theme_manager.get_theme()
        dialog.configure(bg=theme['card_bg'])

        # Current time display
        header = tk.Label(dialog, text=f'当前时间: {time_str}',
                          font=('Microsoft YaHei UI', 11, 'bold'),
                          bg=theme['card_bg'], fg=theme['primary'])
        header.pack(pady=(16, 8))

        # Label input
        tk.Label(dialog, text='备注 (可选)', font=('Microsoft YaHei UI', 10),
                 bg=theme['card_bg'], fg=theme['text_secondary']).pack()

        label_var = tk.StringVar(value='')
        label_entry = ttk.Entry(dialog, textvariable=label_var, width=28,
                                font=('Microsoft YaHei UI', 12))
        label_entry.pack(pady=(4, 10))
        label_entry.focus()

        def do_mark():
            label = label_var.get().strip() or f'{time_str}'
            point = self.engine.mark_record_point(label)
            self.timer_face.show_overlay(label, 2500)
            self.root.after(2500, self.timer_face.hide_overlay)
            self.sound.point_beep()
            for i in range(1, 3):
                self.root.after(i * 1000, lambda: self.sound.point_beep())
            dialog.destroy()

        # Buttons
        btn_frame = tk.Frame(dialog, bg=theme['card_bg'])
        btn_frame.pack()

        cancel_btn = tk.Label(btn_frame, text='取消', cursor='hand2',
                              font=('Microsoft YaHei UI', 11),
                              fg=theme['text_secondary'], bg=theme['card_bg'],
                              padx=12, pady=4)
        cancel_btn.pack(side='left', padx=(0, 16))
        cancel_btn.bind('<Button-1>', lambda e: dialog.destroy())

        mark_btn = tk.Label(btn_frame, text='标记', cursor='hand2',
                            font=('Microsoft YaHei UI', 11, 'bold'),
                            fg=theme['primary'], bg=theme['card_bg'],
                            padx=12, pady=4)
        mark_btn.pack(side='left')
        mark_btn.bind('<Button-1>', lambda e: do_mark())
        label_entry.bind('<Return>', lambda e: do_mark())

    # ── alarm confirm ─────────────────────────────────

    def _confirm_alarm(self):
        result = self.engine.confirm_alarm()
        self._stop_alarm()

        # Save record
        record = {
            'mode': result['mode'],
            'mode_label': result['mode_label'],
            'duration_set': result['duration_set'],
            'elapsed': result['elapsed'],
            'overtime': result['overtime'],
            'on_time': result['on_time'],
            'triggered_points': result['triggered_points'],
            'task': self._task_label.get().strip(),
            'date': datetime.now().isoformat(),
        }
        self.storage.save_record(record)

        # Auto-advance: focus → break, break → focus
        if self.engine.mode == TimerMode.FOCUS:
            self._focus_count += 1
            settings = self.storage.load_settings()
            interval = settings.get('long_break_interval', 4)
            if self._focus_count >= interval:
                self._focus_count = 0
                next_mode = TimerMode.LONG_BREAK
                next_dur = settings['long_break_duration']
            else:
                next_mode = TimerMode.SHORT_BREAK
                next_dur = settings['short_break_duration']
            self._switch_mode(next_mode, next_dur)
        elif self.engine.mode in (TimerMode.SHORT_BREAK, TimerMode.LONG_BREAK):
            settings = self.storage.load_settings()
            self._switch_mode(TimerMode.FOCUS, settings['focus_duration'])
        else:
            self._draw_primary_btn()
            self._redraw_timer()

    def _switch_mode(self, mode, duration):
        self.engine.reset()
        self.engine.set_mode(mode)
        self.engine.set_duration(duration)
        # Reload record points for stopwatch
        if mode == TimerMode.STOPWATCH:
            settings = self.storage.load_settings()
            self.engine.clear_record_points()
            for rp in settings.get('record_points', []):
                self.engine.add_record_point(rp['seconds'], rp['label'])
        self._draw_primary_btn()
        self._redraw_timer()

    # ── tick loop ─────────────────────────────────────

    def _start_tick(self):
        self.engine.tick()
        if self.engine.is_alarming() and self.sound.alarm_tick():
            if not self._alarm_job_id:
                self._schedule_alarm_beep()
        self._redraw_timer()

        # Auto theme check every 30 seconds
        if not hasattr(self, '_tick_count'):
            self._tick_count = 0
        self._tick_count += 1
        if self._tick_count % 300 == 0:  # every 30s at 100ms tick
            prev_mode = self.theme_manager.mode
            self.theme_manager.get_theme()
            if self.theme_manager.mode == 'auto' or prev_mode != self.theme_manager.mode:
                self.apply_theme()

        self.root.after(100, self._start_tick)

    def _schedule_alarm_beep(self):
        if not self.engine.is_alarming():
            self._alarm_job_id = None
            return
        self.sound.alarm_tick()
        self._alarm_job_id = self.root.after(500, self._schedule_alarm_beep)

    def _stop_alarm(self):
        self.sound.stop_alarm_loop()
        if self._alarm_job_id:
            self.root.after_cancel(self._alarm_job_id)
            self._alarm_job_id = None

    # ── engine callbacks ──────────────────────────────

    def _bind_engine(self):
        self.engine.on_warning(self._on_warning_beep)
        self.engine.on_point(self._on_record_point_hit)
        self.engine.on_alarm(self._on_alarm_change)

    def _on_warning_beep(self, action):
        self.sound.warning_beep()

    def _on_record_point_hit(self, point):
        self.sound.point_beep()
        self.timer_face.show_overlay(point['label'], 3000)
        # 3 beeps over 3 seconds
        for i in range(1, 4):
            self.root.after(i * 1000, lambda: self.sound.point_beep())
        self.root.after(3000, self.timer_face.hide_overlay)

    def _on_alarm_change(self, action):
        if action == 'start':
            self.sound.start_alarm_loop()
            self._schedule_alarm_beep()
        self._draw_primary_btn()
        self._redraw_timer()

    # ── redraw ────────────────────────────────────────

    def _redraw_timer(self):
        theme = self.theme_manager.get_theme()
        self.timer_face.redraw(self.engine, theme)
        self._draw_primary_btn()
        # Update record point button state
        if self.engine.is_running():
            self._add_rp_btn.configure(fg=theme['primary'], cursor='hand2')
        else:
            self._add_rp_btn.configure(fg=theme['text_tertiary'], cursor='arrow')

    # ── theme ─────────────────────────────────────────

    def apply_theme(self):
        theme = self.theme_manager.get_theme()

        self.root.configure(bg=theme['bg'])
        self.main_frame.configure(bg=theme['bg'])
        self.content.configure(bg=theme['bg'])
        self.timer_view.configure(bg=theme['bg'])
        self.timer_face.configure(bg=theme['bg'])

        # Task entry
        self.task_entry.configure(bg=theme['bg'], fg=theme['text'],
                                  insertbackground=theme['primary'],
                                  highlightbackground=theme['bg'],
                                  highlightthickness=0)

        # Mode selector
        self._mode_canvas.configure(bg=theme['bg'])
        self._draw_mode_selector()

        # Control buttons
        self._reset_btn.configure(bg=theme['bg'], fg=theme['text_secondary'])
        self._add_rp_btn.configure(bg=theme['bg'], fg=theme['text_secondary'])
        self._primary_btn_canvas.configure(bg=theme['bg'])

        # Nav
        for key, btn in self._nav_btns.items():
            current = {
                'timer': self.timer_view.winfo_ismapped(),
                'records': self.records_view.winfo_ismapped(),
                'settings': self.settings_view.winfo_ismapped(),
            }
            is_current = current.get(key, False)
            btn.configure(bg=theme['nav_bg'],
                          fg=theme['primary'] if is_current else theme['text_secondary'])

        self._draw_primary_btn()
        self._redraw_timer()

        if hasattr(self, 'records_view'):
            self.records_view._apply_theme(theme)
        if hasattr(self, 'settings_view'):
            self.settings_view._apply_theme(theme)

        self._nav_sep.configure(bg=theme['nav_border'])

    # ── window management ─────────────────────────────

    def toggle_topmost(self):
        current = self.root.wm_attributes('-topmost')
        self.root.wm_attributes('-topmost', not current)

    def toggle_fullscreen(self):
        current = self.root.wm_attributes('-fullscreen')
        self.root.wm_attributes('-fullscreen', not current)

    def minimize_to_tray(self):
        if self._tray_icon:
            self.root.withdraw()
            threading.Thread(target=self._tray_icon.run, daemon=True).start()
        else:
            self.root.iconify()

    def _on_close(self):
        settings = self.storage.load_settings()
        self.root.withdraw()
        # For now, close directly. Could minimize to tray instead.
        self._quit_app()

    def _quit_app(self):
        self._stop_alarm()
        if self._tray_icon:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        self.root.quit()
        self.root.destroy()
