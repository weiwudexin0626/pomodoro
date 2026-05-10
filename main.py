"""Xiaomi-style Pomodoro Timer — entry point."""

import ctypes
import sys
import os

# Enable Windows high-DPI awareness before any tkinter init
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # System
    except Exception:
        pass

import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import PomodoroEngine
from storage import Storage
from themes import ThemeManager
from ui import PomodoroApp


def main():
    root = tk.Tk()
    storage = Storage()
    engine = PomodoroEngine()
    theme_manager = ThemeManager(storage)
    app = PomodoroApp(root, engine, storage, theme_manager)

    # Keyboard shortcuts
    root.bind('<space>', lambda e: app._on_primary_click(None))
    root.bind('<Escape>', lambda e: app.toggle_fullscreen())

    # Right-click context menu
    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label='切换置顶', command=app.toggle_topmost)
    menu.add_command(label='切换全屏', command=app.toggle_fullscreen)
    menu.add_command(label='最小化到托盘', command=app.minimize_to_tray)
    menu.add_separator()
    menu.add_command(label='退出', command=app._quit_app)

    def show_menu(event):
        menu.tk_popup(event.x_root, event.y_root)

    root.bind('<Button-3>', show_menu)

    root.mainloop()


if __name__ == '__main__':
    main()
