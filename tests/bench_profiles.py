"""Nạp giá thử cho test, độc lập với cờ ``Meter/Adc.installed``/``Manual.ask`` người dùng đặt khi chạy thử phần cứng.

``benches/a45/hardware.py`` có thể để ``installed=False`` (chưa gắn mô-đun đo) và ``ask=False`` (không hỏi tần số);
các test logic đọc mô-đun và nhập tay cần mọi mô-đun "có gắn" và mọi ô nhập tay được hỏi, nên bản nạp cho test bật
lại tất cả. Test riêng cho trường hợp không gắn/không hỏi tự đặt ``False``.
"""
from src.common.profiles import load_profile as _load_profile, validate_profile


def load_profile(path=None):
    profile = _load_profile() if path is None else _load_profile(path)
    for entry in profile.hardware.get('stm32_io', {}).get('inputs', {}).values():
        if entry.get('kind') in ('meter', 'adc'):
            entry['installed'] = True
        if entry.get('kind') == 'manual':
            entry['ask'] = True
    validate_profile(profile)
    return profile
