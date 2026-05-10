"""Timer state machine for Pomodoro with countdown, countup, record points, and overtime."""

import time
from enum import Enum


class TimerState(Enum):
    IDLE = 'idle'
    RUNNING = 'running'
    PAUSED = 'paused'
    ALARMING = 'alarming'


class TimerMode(Enum):
    FOCUS = 'focus'
    SHORT_BREAK = 'short_break'
    LONG_BREAK = 'long_break'
    STOPWATCH = 'stopwatch'

    def label(self):
        return {
            TimerMode.FOCUS: '专注',
            TimerMode.SHORT_BREAK: '短休息',
            TimerMode.LONG_BREAK: '长休息',
            TimerMode.STOPWATCH: '正计时',
        }[self]


class PomodoroEngine:
    def __init__(self):
        self.state = TimerState.IDLE
        self.mode = TimerMode.FOCUS
        self.duration = 25 * 60
        self.elapsed = 0.0
        self.remaining = float(self.duration)
        self.overtime_seconds = 0.0
        self.record_points = []
        self.triggered_points = []
        self.last_tick = 0.0
        self.prev_remaining_int = self.duration

        self.tick_callbacks = []
        self.state_callbacks = []
        self.point_callbacks = []
        self.alarm_callbacks = []
        self.warning_callbacks = []
        self.overtime_tick_callbacks = []

    # ── setup ──────────────────────────────────────────────

    def set_duration(self, minutes):
        self.duration = int(minutes) * 60
        if self.state == TimerState.IDLE:
            self.remaining = float(self.duration)
            self.elapsed = 0.0
            self.prev_remaining_int = int(self.remaining)

    def set_mode(self, mode: TimerMode):
        self.mode = mode

    def add_record_point(self, seconds, label):
        self.record_points.append({'seconds': int(seconds), 'label': str(label), 'triggered': False})

    def remove_record_point(self, index):
        if 0 <= index < len(self.record_points):
            self.record_points.pop(index)

    def clear_record_points(self):
        self.record_points = []
        self.triggered_points = []

    def mark_record_point(self, label):
        """Instantly record a point at the current display time. Returns the point."""
        current = self.get_display_seconds()
        point = {'seconds': current, 'label': str(label), 'triggered': True}
        self.triggered_points.append(point)
        # Also fire the point callback for UI overlay
        self._emit_point(point)
        return point

    # ── controls ───────────────────────────────────────────

    def start(self):
        if self.state in (TimerState.IDLE, TimerState.PAUSED):
            self.state = TimerState.RUNNING
            self.last_tick = time.time()
            if self.mode != TimerMode.STOPWATCH and self.remaining <= 0:
                self.remaining = float(self.duration)
            self._emit_state()

    def pause(self):
        if self.state == TimerState.RUNNING:
            self.state = TimerState.PAUSED
            self._emit_state()

    def reset(self):
        self.state = TimerState.IDLE
        self.remaining = float(self.duration)
        self.elapsed = 0.0
        self.overtime_seconds = 0.0
        self.prev_remaining_int = int(self.remaining)
        for p in self.record_points:
            p['triggered'] = False
        self.triggered_points = []
        self._emit_state()

    def confirm_alarm(self):
        result = {
            'mode': self.mode.value,
            'mode_label': self.mode.label(),
            'duration_set': self.duration,
            'elapsed': round(self.elapsed),
            'overtime': round(self.overtime_seconds),
            'on_time': self.overtime_seconds < 1,
            'triggered_points': list(self.triggered_points),
        }
        self.reset()
        return result

    # ── tick ───────────────────────────────────────────────

    def tick(self):
        if self.state != TimerState.RUNNING and self.state != TimerState.ALARMING:
            return

        now = time.time()
        dt = now - self.last_tick
        self.last_tick = now

        if self.state == TimerState.ALARMING:
            self.overtime_seconds += dt
            self._emit_overtime_tick()
            self._emit_tick()
            return

        if self.mode == TimerMode.STOPWATCH:
            self.elapsed += dt
            self._check_record_points(int(self.elapsed), countdown=False)
        else:
            prev_rem = self.remaining
            self.remaining -= dt
            self.elapsed += dt

            if self.remaining <= 0:
                self.remaining = 0.0
                self.overtime_seconds = 0.0
                self.state = TimerState.ALARMING
                self._emit_state()
                self._emit_alarm('start')
                return

            # last-10-seconds warning
            cur_int = int(self.remaining)
            if prev_rem > 10 and self.remaining <= 10:
                self._emit_warning('start')
            elif self.remaining <= 10 and cur_int != self.prev_remaining_int:
                self._emit_warning('tick')

            self.prev_remaining_int = cur_int
            self._check_record_points(int(self.remaining), countdown=True)

        self._emit_tick()

    def _check_record_points(self, current_val, countdown):
        for p in self.record_points:
            if p['triggered']:
                continue
            hit = (countdown and current_val <= p['seconds']) or \
                  (not countdown and current_val >= p['seconds'])
            if hit:
                p['triggered'] = True
                self.triggered_points.append({
                    'seconds': p['seconds'],
                    'label': p['label'],
                })
                self._emit_point(p)

    # ── display helpers ────────────────────────────────────

    def get_display_seconds(self):
        if self.mode == TimerMode.STOPWATCH:
            return int(self.elapsed)
        if self.state == TimerState.ALARMING:
            return int(self.overtime_seconds)
        return int(max(0, self.remaining))

    def get_progress(self):
        if self.mode == TimerMode.STOPWATCH or self.duration == 0:
            return 0.0
        return max(0.0, min(1.0, self.remaining / self.duration))

    def is_countdown(self):
        return self.mode != TimerMode.STOPWATCH

    def is_alarming(self):
        return self.state == TimerState.ALARMING

    def is_running(self):
        return self.state == TimerState.RUNNING

    def is_paused(self):
        return self.state == TimerState.PAUSED

    def is_idle(self):
        return self.state == TimerState.IDLE

    # ── callbacks ──────────────────────────────────────────

    def on_tick(self, cb):
        self.tick_callbacks.append(cb)

    def on_state(self, cb):
        self.state_callbacks.append(cb)

    def on_point(self, cb):
        self.point_callbacks.append(cb)

    def on_alarm(self, cb):
        self.alarm_callbacks.append(cb)

    def on_warning(self, cb):
        self.warning_callbacks.append(cb)

    def on_overtime_tick(self, cb):
        self.overtime_tick_callbacks.append(cb)

    def _emit_tick(self):
        for cb in self.tick_callbacks:
            cb(self)

    def _emit_state(self):
        for cb in self.state_callbacks:
            cb(self.state, self.mode)

    def _emit_point(self, point):
        for cb in self.point_callbacks:
            cb(point)

    def _emit_alarm(self, action):
        for cb in self.alarm_callbacks:
            cb(action)

    def _emit_warning(self, action):
        for cb in self.warning_callbacks:
            cb(action)

    def _emit_overtime_tick(self):
        for cb in self.overtime_tick_callbacks:
            cb(self.overtime_seconds)
