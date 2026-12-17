"""Scale/offset suggestion from calibration points (channel check page).

Pure functions, no I/O. A point is ``(raw, actual)``: the signed register
count read (or the DAC count written) and the value measured with a reference
meter. The result is only a suggestion: the operator edits ``hardware.py``.
"""
import math


def fit_scale(points):
    """``{'scale', 'offset', 'points', 'max_error'}`` for ``actual = raw * scale + offset``.

    One point: line through zero (offset 0). Two or more: least squares.
    Raises ValueError when the points cannot define a line (raw 0 only, all
    raw values equal).
    """
    points = [(float(raw), float(actual)) for raw, actual in points]
    if not points:
        raise ValueError('Chưa có điểm hiệu chuẩn.')
    if any(not (math.isfinite(r) and math.isfinite(a)) for r, a in points):
        raise ValueError('Điểm hiệu chuẩn phải là số hữu hạn.')
    if len(points) == 1:
        raw, actual = points[0]
        if raw == 0:
            raise ValueError('Một điểm với mã thô 0 không xác định được hệ số; cấp mức khác 0.')
        scale, offset = actual / raw, 0.0
    else:
        n = len(points)
        mean_r = sum(r for r, _ in points) / n
        mean_a = sum(a for _, a in points) / n
        spread = sum((r - mean_r) ** 2 for r, _ in points)
        if spread == 0:
            raise ValueError('Các điểm có cùng mã thô; cần ít nhất hai mức khác nhau.')
        scale = sum((r - mean_r) * (a - mean_a) for r, a in points) / spread
        offset = mean_a - scale * mean_r
    error = max(abs(r * scale + offset - a) for r, a in points)
    return dict(scale=scale, offset=offset, points=len(points), max_error=error)
