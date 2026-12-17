"""Waveforms of the "Quan sat tin hieu" frame, drawn from the bench declaration
(hardware.py Monitor): three-phase AC and a PWM square wave. Pure functions,
never hardware data and never used to judge a test."""
import math
from dataclasses import dataclass

PHASES = ('A', 'B', 'C')


@dataclass(frozen=True)
class WaveFrame:
    """Traces to draw: ``traces`` = ((name, ((t_ms, v), ...)), ...)."""
    traces: tuple
    window_ms: float
    low: float
    high: float


def _window(frequency_hz, cycles):
    if not math.isfinite(frequency_hz) or frequency_hz <= 0:
        raise ValueError('Invalid frequency')
    return cycles * 1000 / frequency_hz


def ac3_frame(rms, frequency_hz, cycles=2, points_per_cycle=72, phase=0.0):
    """Three sines 120 degrees apart, peak = rms * sqrt(2); rms 0 = three flat 0 V lines.
    ``phase`` (in periods) shifts the window along time: the display scrolls."""
    window = _window(frequency_hz, cycles)
    peak = rms * math.sqrt(2)
    count = cycles * points_per_cycle
    traces = []
    for index, name in enumerate(PHASES):
        shift = index * 2 * math.pi / 3
        points = tuple((window * k / count,
                        peak * math.sin(2 * math.pi * (cycles * k / count + phase) - shift) if peak else 0.0)
                       for k in range(count + 1))
        traces.append((name, points))
    bound = max(peak, 1.0) * 1.15
    return WaveFrame(tuple(traces), window, -bound, bound)


def pwm_frame(frequency_hz, duty_percent, amplitude, cycles=4, phase=0.0):
    """Square wave with vertical edges; amplitude 0 = a flat 0 V line.
    ``phase`` (in periods) shifts the window along time: the display scrolls."""
    if not 0 < duty_percent < 100:
        raise ValueError('Invalid duty')
    window = _window(frequency_hz, cycles)
    period = window / cycles
    on = period * duty_percent / 100
    if amplitude:
        # Edges of the signal seen through a window starting at ``phase`` periods.
        shift = (phase % 1) * period
        level = lambda t: amplitude if (t + shift) % period < on else 0.0
        edges = sorted({e - shift for c in range(cycles + 2) for e in (c * period, c * period + on)
                        if 0 < e - shift < window})
        points = [(0.0, level(0.0))]
        for edge in edges:
            points.extend(((edge, points[-1][1]), (edge, level(edge + 1e-9))))
        points.append((window, points[-1][1]))
    else:
        points = [(0.0, 0.0), (window, 0.0)]
    top = max(amplitude, 1.0)
    return WaveFrame((('PWM', tuple(points)),), window, -0.15 * top, 1.2 * top)


def monitor_frame(channel, active, level=None, phase=0.0):
    """Frame of one declared channel: its waveform when ``active``, else 0 V
    lines on the same axes (the operator compares at the same scale)."""
    if channel['kind'] == 'ac3':
        rms = level if level is not None else channel['levels'][0]
        full = ac3_frame(rms, channel['frequency_hz'])
        frame = ac3_frame(rms, channel['frequency_hz'], phase=phase) if active else ac3_frame(0, channel['frequency_hz'])
    else:
        full = pwm_frame(channel['frequency_hz'], channel['duty_percent'], channel['amplitude'])
        frame = (pwm_frame(channel['frequency_hz'], channel['duty_percent'], channel['amplitude'], phase=phase)
                 if active else pwm_frame(channel['frequency_hz'], channel['duty_percent'], 0))
    return WaveFrame(frame.traces, frame.window_ms, full.low, full.high)
