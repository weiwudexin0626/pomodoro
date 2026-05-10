"""Theme definitions and auto-detection for Xiaomi-style Pomodoro timer."""

import time

LIGHT_THEME = {
    'name': 'light',
    'bg': '#F2F2F7',
    'card_bg': '#FFFFFF',
    'card_border': '#E5E5EA',
    'primary': '#FF6700',
    'primary_hover': '#E55A00',
    'primary_light': '#FFF2E8',
    'primary_dim': '#FFCDA8',
    'text': '#1D1D1F',
    'text_secondary': '#8E8E93',
    'text_tertiary': '#C7C7CC',
    'progress_bg': '#F0F0F5',
    'nav_bg': '#FFFFFF',
    'nav_border': '#E5E5EA',
    'input_bg': '#F0F0F5',
    'input_border': '#DCDCE0',
    'danger': '#E53935',
    'danger_light': '#FFEBEE',
    'success': '#43A047',
    'warning': '#FFA726',
    'shadow': '#D0D0D8',
    'overlay': 'gray80',
    'timer_ring_bg': '#EEEEF2',
    'button_text': '#FFFFFF',
    'separator': '#EEEEF2',
    'record_bg': '#FAFAFC',
    'record_bg_hover': '#F5F5F7',
    'record_overtime': '#FFF0F0',
    'switch_bg': '#E0E0E4',
    'switch_bg_active': '#FF6700',
}

DARK_THEME = {
    'name': 'dark',
    'bg': '#000000',
    'card_bg': '#1C1C1E',
    'card_border': '#2C2C2E',
    'primary': '#FF6700',
    'primary_hover': '#FF8533',
    'primary_light': '#2D1808',
    'primary_dim': '#4A2810',
    'text': '#F5F5F7',
    'text_secondary': '#98989D',
    'text_tertiary': '#48484A',
    'progress_bg': '#2C2C2E',
    'nav_bg': '#1C1C1E',
    'nav_border': '#2C2C2E',
    'input_bg': '#1C1C1E',
    'input_border': '#2C2C2E',
    'danger': '#FF453A',
    'danger_light': '#2D1518',
    'success': '#32D74B',
    'warning': '#FF9F0A',
    'shadow': '#000000',
    'overlay': 'gray30',
    'timer_ring_bg': '#2C2C2E',
    'button_text': '#FFFFFF',
    'separator': '#2C2C2E',
    'record_bg': '#1C1C1E',
    'record_bg_hover': '#242426',
    'record_overtime': '#2D1518',
    'switch_bg': '#3A3A3C',
    'switch_bg_active': '#FF6700',
}


class ThemeManager:
    def __init__(self, storage):
        self.storage = storage
        self._current_theme = LIGHT_THEME
        self._mode = 'auto'

    def get_theme(self):
        settings = self.storage.load_settings()
        mode = settings.get('theme', 'auto')
        self._mode = mode

        if mode == 'auto':
            hour = time.localtime().tm_hour
            self._current_theme = DARK_THEME if (hour >= 19 or hour < 7) else LIGHT_THEME
        elif mode == 'dark':
            self._current_theme = DARK_THEME
        else:
            self._current_theme = LIGHT_THEME

        return self._current_theme

    @property
    def mode(self):
        return self._mode

    @property
    def theme(self):
        return self._current_theme

    def is_dark(self):
        return self._current_theme['name'] == 'dark'
