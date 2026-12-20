"""Load and validate a bench profile.

A bench is a folder ``benches/<bench>/``:
- ``hardware.py``: ``HARDWARE = Bench(...)`` (``src/common/hardware_spec.py``). Python
  declarations reviewed like ``src/``; this loader executes the file.
- ``tests.yaml``: self-tests, tests, steps, limits, sequences. Data only
  (``yaml`` safe loader, duplicate and unknown keys rejected).
- ``mock.yaml`` (optional): simulated replies of the virtual COM port.
They compile into the ``Profile`` dicts (system/target/hardware/fixtures) that the
runner uses; ``validate_profile`` checks everything in one place.
"""
import importlib.util
import math
from copy import deepcopy
from pathlib import Path

import yaml

from src.common.hardware_spec import Bench
from src.common.testing import DEFAULT_PROFILE, Profile
from src.common.config import MAX_MONITOR_CHANNELS


class ProfileError(ValueError):
    pass


def _require(condition, where, message):
    if not condition:
        raise ProfileError(f"{where}: {message}")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class _YamlLoader(yaml.SafeLoader):
    """Safe loader that refuses a key written twice (PyYAML keeps the last one)."""


def _unique_mapping(loader, node):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"khóa bị lặp: {key}", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep=True)


_YamlLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def _read_yaml(path):
    try:
        with path.open(encoding="utf-8") as stream:
            value = yaml.load(stream, Loader=_YamlLoader)
    except (OSError, yaml.YAMLError) as error:
        raise ProfileError(f"{path.name}: {error}") from error
    _require(isinstance(value, dict) and value.get("schema_version") == 1, path.name, "schema_version phải bằng 1")
    return value


def _read_hardware(path):
    file = path / "hardware.py"
    _require(file.is_file(), path, "Thiếu hardware.py")
    try:
        spec = importlib.util.spec_from_file_location(f"bench_hardware_{path.name}", file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        bench = getattr(module, "HARDWARE", None)
        _require(isinstance(bench, Bench), file.name, "Phải khai báo HARDWARE = Bench(...)")
        return bench.to_profile_dicts()
    except ProfileError:
        raise
    except Exception as error:  # Any mistake in the declarations: report it, never start.
        raise ProfileError(f"{file.name}: {type(error).__name__}: {error}") from error


def _keys(item, allowed, where):
    _require(isinstance(item, dict), where, "Phải là object")
    unknown = set(item) - allowed
    _require(not unknown, where, f"Khóa không hỗ trợ: {', '.join(sorted(map(str, unknown)))}")


TEST_KEYS = {"id", "name", "group", "source", "power", "stop_on_fail", "preparation", "cleanup", "independence",
             "dependencies", "issues", "notes", "steps"}
STEP_KEYS = {"title", "set", "check", "capability", "wait_ms", "timing_basis", "issues", "meter"}
# Step ``meter``: how the PC reads its RS485 meters in this step.
METER_KEYS = {"settle_ms", "window_ms", "reduce", "rounds"}
CHECK_KEYS = {"signal", "nominal", "tolerance", "absolute", "basis"}


def _actions(values, where):
    """``{signal: value}`` → ``[{"signal", "value"}]`` in written order."""
    _require(isinstance(values, dict), where, "set phải là {tín hiệu: giá trị}")
    return [{"signal": sid, "value": value} for sid, value in values.items()]


def _check(item, where, units):
    """``[signal, nominal, tolerance(, basis)]`` or ``{signal, nominal, tolerance, absolute?, basis?}``."""
    if isinstance(item, list):
        _require(len(item) in (3, 4), where, "check dạng danh sách phải là [tín hiệu, danh định, dung sai(, căn cứ)]")
        item = dict(zip(("signal", "nominal", "tolerance", "basis"), item))
    else:
        _keys(item, CHECK_KEYS, where)
        _require("nominal" in item and "tolerance" in item, where, "check phải có nominal và tolerance (null = chưa có)")
    check = dict(item)
    check["unit"] = units.get(check.get("signal"))
    return check


def _step(item, number, where, units, defaults):
    _keys(item, STEP_KEYS, where)
    step = {"id": f"S{number:02}", "issues": []}
    step.update(deepcopy(defaults))
    step.update({key: value for key, value in item.items() if key not in ("set", "check")})
    step["actions"] = _actions(item.get("set", {}), where)
    checks = item.get("check", [])
    _require(isinstance(checks, list), where, "check phải là danh sách")
    step["checks"] = [_check(check, where, units) for check in checks]
    return step


def _tests(items, label, units, test_defaults, step_defaults, numbered):
    _require(isinstance(items, list) and items, label, "Danh sách bài trống")
    tests = []
    for index, item in enumerate(items, 1):
        where = str(item.get("id", f"{label}[{index}]")) if isinstance(item, dict) else f"{label}[{index}]"
        _keys(item, TEST_KEYS, where)
        test = {"dependencies": [], "issues": []}
        test.update(deepcopy(test_defaults))
        test.update({key: value for key, value in item.items() if key != "steps"})
        if numbered:
            test["number"] = index
        steps = item.get("steps")
        _require(isinstance(steps, list) and steps, where, "Bài không có bước")
        test["steps"] = [_step(step, number, f"{where}/S{number:02}", units, step_defaults)
                         for number, step in enumerate(steps, 1)]
        tests.append(test)
    return tests


def _compile_tests(document, units):
    """tests.yaml → (target dict, diagnostics list)."""
    _keys(document, {"schema_version", "target", "defaults", "sequences", "diagnostics", "tests"}, "tests.yaml")
    defaults = document.get("defaults", {})
    _keys(defaults, {"test", "step"}, "tests.yaml/defaults")
    test_defaults, step_defaults = defaults.get("test", {}), defaults.get("step", {})
    _keys(test_defaults, TEST_KEYS - {"id", "name", "steps"}, "defaults.test")
    _keys(step_defaults, STEP_KEYS - {"title", "set", "check"}, "defaults.step")
    sequences = {}
    for name, item in (document.get("sequences") or {}).items():
        _keys(item, {"basis", "set"}, f"sequences.{name}")
        sequences[name] = {"basis": item.get("basis"), "actions": _actions(item.get("set", {}), f"sequences.{name}")}
    target = dict(document.get("target") or {})
    _require("tests" not in target and "sequences" not in target, "tests.yaml/target", "tests/sequences đặt ở cấp gốc")
    target.update(schema_version=1, sequences=sequences,
                  tests=_tests(document.get("tests"), "tests", units, test_defaults, step_defaults, True))
    diagnostics = _tests(document.get("diagnostics"), "diagnostics", units, {}, step_defaults, False)
    return target, diagnostics


def load_profile(path=DEFAULT_PROFILE):
    """Load ``benches/<bench>/`` (a file inside it is accepted too)."""
    path = Path(path).resolve()
    if path.is_file():
        path = path.parent
    _require(path.is_dir(), path, "Không có thư mục giá thử")
    system, hardware = _read_hardware(path)
    units = {signal["id"]: signal["unit"] for signal in system["signals"]}
    _require((path / "tests.yaml").is_file(), path, "Thiếu tests.yaml")
    try:
        target, diagnostics = _compile_tests(_read_yaml(path / "tests.yaml"), units)
    except (KeyError, TypeError, AttributeError) as error:
        raise ProfileError(f"tests.yaml: cấu trúc không hợp lệ: {error}") from error
    system.update(schema_version=1, diagnostics=diagnostics)
    fixtures = _read_yaml(path / "mock.yaml") if (path / "mock.yaml").is_file() else {}
    profile = Profile(system, target, hardware, fixtures, path)
    validate_profile(profile)
    return profile


def validate_profile(profile):
    try:
        _validate_profile(profile)
    except (KeyError, TypeError, AttributeError) as error:
        raise ProfileError(f"Cấu trúc cấu hình không hợp lệ: {error}") from error


def _validate_profile(profile):
    system, target, hardware = profile.system, profile.target, profile.hardware
    # "Quan sát tín hiệu": waveforms drawn from their declaration (Monitor), not bench signals.
    channels = system.get('monitor_channels', [])
    _require(isinstance(channels, list) and len(channels) <= MAX_MONITOR_CHANNELS,
             'monitor_channels', f'Chỉ chọn tối đa {MAX_MONITOR_CHANNELS} kênh quan trọng')
    establish = {t.get('id') for t in target.get('tests', []) if isinstance(t, dict) and t.get('power') == 'establish'}
    channel_ids = set()
    for channel in channels:
        _require(isinstance(channel, dict), 'monitor_channels', 'Kênh phải là object')
        _require(all(isinstance(channel.get(k), str) and channel[k].strip()
                     for k in ('id', 'label', 'unit')), 'monitor_channels', 'Thiếu id/label/unit')
        cid = channel['id']
        _require(channel.get('kind') in ('ac3', 'pwm'), cid, 'kind phải là ac3 hoặc pwm')
        _require(cid not in channel_ids, 'monitor_channels', 'ID kênh trùng')
        channel_ids.add(cid)
        _require(channel.get('after') == 'self_test' or channel.get('after') in establish, cid,
                 "after phải là 'self_test' hoặc ID bài power: establish")
        _require(_number(channel.get('frequency_hz')) and channel['frequency_hz'] > 0, cid, 'frequency_hz phải > 0')
        if channel['kind'] == 'ac3':
            levels = channel.get('levels')
            _require(isinstance(levels, list) and levels and all(_number(v) and v > 0 for v in levels), cid,
                     'levels phải là danh sách mức hiệu dụng > 0')
        else:
            _require(_number(channel.get('amplitude')) and channel['amplitude'] > 0, cid, 'amplitude phải > 0')
            _require(_number(channel.get('duty_percent')) and 0 < channel['duty_percent'] < 100, cid,
                     'duty_percent phải trong (0, 100)')
    for doc, label in ((system, "system"), (target, "target")):
        _require(isinstance(doc.get("id"), str) and isinstance(doc.get("name"), str), label, "Thiếu id/name")
    signals = {}
    _require(isinstance(system.get("signals"), list) and system["signals"], "signals", "Danh sách trống")
    for signal in system["signals"]:
        sid = signal.get("id")
        _require(isinstance(sid, str) and sid and sid not in signals, "signals", f"ID sai/trùng: {sid}")
        _require(signal.get("kind") in ("number", "boolean", "state"), sid, "kind không hỗ trợ")
        _require(all(isinstance(signal.get(k), str) for k in ("label", "group", "unit")), sid, "Thiếu nhãn/nhóm/đơn vị")
        _require(_number(signal.get("stale_ms")) and signal["stale_ms"] > 0, sid, "stale_ms phải > 0")
        _require(_int(signal.get("decimals"), 0, 6), sid, "decimals phải từ 0 đến 6")
        _require(signal.get("source") in ("measured", "confirmed", "derived"), sid, "source không hợp lệ")
        _require(isinstance(signal.get("states"), dict), sid, "states phải là object")
        signals[sid] = signal
    capabilities = hardware.get("capabilities", [])
    for role, sid in system.get("status_signals", {}).items():
        _require(role in ("ready", "output", "fault") and sid in signals, "status_signals", f"Vai trò/tín hiệu không hợp lệ: {role}/{sid}")
    _require(isinstance(capabilities, list), "hardware", "capabilities phải là danh sách")
    from src.common.stm32 import cpu_map_for
    try:
        cpu_map = cpu_map_for(hardware)
    except ValueError as error:
        raise ProfileError(f"hardware.cpu_map: {error}") from error
    _require(hardware.get("production_ready") is False, "hardware", "Đường chạy thật chưa được phê duyệt")
    sequences = target.get("sequences", {})
    _validate_stm32_io(hardware.get("stm32_io"), signals, cpu_map)
    meters = [sid for sid, entry in hardware["stm32_io"].get("inputs", {}).items()
              if isinstance(entry, dict) and entry.get("kind") in ("meter", "meter_link")]
    bus = hardware.get("meter_bus")
    _require(not meters or isinstance(bus, dict), "hardware.meter_bus", "Có input meter nhưng thiếu meter_bus")
    if bus is not None:
        _require(isinstance(bus, dict) and bus.get("baudrate") in (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)
                 and bus.get("parity") in ("N", "E", "O") and bus.get("stop_bits") in (1, 2)
                 and _int(bus.get("timeout_ms"), 50, 5000) and _int(bus.get("rounds", 1), 1, 10),
                 "hardware.meter_bus", "baudrate/parity/stop_bits/timeout_ms (50–5000)/rounds (1–10) không hợp lệ")
    _require(isinstance(sequences, dict) and sequences, "target.sequences", "Thiếu trình tự chuẩn bị/kết thúc")
    for name, sequence in sequences.items():
        where = f"sequences.{name}"
        _require(isinstance(sequence, dict) and isinstance(sequence.get("basis"), str), where, "Thiếu basis")
        _require(isinstance(sequence.get("actions"), list), where, "actions phải là danh sách")
        _check_actions(sequence["actions"], signals, where)
    for tests, label in ((target.get("tests"), "target.tests"), (system.get("diagnostics"), "system.diagnostics")):
        _require(isinstance(tests, list) and tests, label, "Danh sách bài trống")
        ids = [test.get("id") for test in tests]
        _require(all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids), label, "ID bài sai/trùng")
        graph = {}
        for test in tests:
            tid = test["id"]
            for key in ("name", "group", "source"):
                _require(isinstance(test.get(key), str), tid, f"Thiếu {key}")
            _require(isinstance(test.get("issues"), list), tid, "Thiếu danh sách issues")
            deps = test.get("dependencies")
            _require(isinstance(deps, list) and all(d in ids for d in deps), tid, "Tham chiếu bài phụ thuộc sai")
            graph[tid] = deps
            _require(test.get("preparation") in sequences and test.get("cleanup") in sequences, tid,
                     "preparation/cleanup phải là ID trong target.sequences")
            _require(test.get("independence") in ("mock_only", "verified", "unknown"), tid, "Thiếu chính sách phụ thuộc")
            _require(isinstance(test.get("stop_on_fail", False), bool), tid, "stop_on_fail phải là true/false")
            # Supplies held between tests: 'establish' tests switch them on and
            # leave them on; 'require' tests run only while they are held.
            _require(test.get("power") in (None, "establish", "require"), tid, "power phải là establish hoặc require")
            _require(isinstance(test.get("steps"), list) and test["steps"], tid, "Bài không có bước")
            step_ids = set()
            for step in test["steps"]:
                where = f"{tid}/{step.get('id')}"
                _require(isinstance(step.get("id"), str) and step["id"] not in step_ids, where, "ID bước sai/trùng")
                step_ids.add(step["id"])
                _require(step.get("capability") in capabilities, where, "Phần cứng thiếu khả năng yêu cầu")
                _require(_number(step.get("wait_ms")) and step["wait_ms"] >= 0, where, "wait_ms không hợp lệ")
                _require(isinstance(step.get("issues"), list), where, "Thiếu issues")
                _check_actions(step.get("actions", []), signals, where)
                meter = step.get("meter")
                if meter is not None:
                    _keys(meter, METER_KEYS, f"{where}/meter")
                    _require(meter.get("reduce", "mean") in ("mean", "max", "min"), where, "meter.reduce: mean/max/min")
                    _require(all(_number(meter.get(k, 0)) and 0 <= meter.get(k, 0) <= 600000
                                 for k in ("settle_ms", "window_ms")), where, "meter settle_ms/window_ms 0–600000")
                    _require("rounds" not in meter or _int(meter["rounds"], 1, 10), where, "meter.rounds 1–10")
                # Only a pure stimulate/hold step may have no measurement.
                _require(isinstance(step.get("checks"), list)
                         and (bool(step["checks"]) or step["capability"] == "stimulate"), where, "Bước không có phép đo")
                for check in step["checks"]:
                    sid = check.get("signal")
                    _require(sid in signals, where, f"Tín hiệu đo không tồn tại: {sid}")
                    _require(check.get("unit") == signals[sid]["unit"], where, "Đơn vị không khớp tín hiệu")
                    nominal, tolerance = check.get("nominal"), check.get("tolerance")
                    _require(nominal is None or _number(nominal), where, "nominal sai")
                    _require(tolerance is None or (_number(tolerance) and tolerance >= 0), where, "tolerance phải >= 0 hoặc null")
                    _require(isinstance(check.get("absolute", False), bool), where, "absolute phải là true/false")
        visited, active = set(), set()

        def visit(tid):
            _require(tid not in active, label, f"Phụ thuộc vòng tại {tid}")
            if tid in visited:
                return
            active.add(tid)
            for dep in graph[tid]:
                visit(dep)
            active.remove(tid)
            visited.add(tid)

        for tid in ids:
            visit(tid)
    _validate_stm32_plan(profile)


def _check_actions(actions, signals, where):
    for action in actions:
        sid = action.get("signal")
        _require(sid in signals, where, f"Tín hiệu yêu cầu không tồn tại: {sid}")
        # null = open the contact (release the pin / switch the relay off).
        _require("value" in action and (action["value"] is None or _number(action["value"])), where,
                 "Giá trị yêu cầu không hợp lệ")


def _int(value, low, high):
    return type(value) is int and low <= value <= high


def _validate_stm32_io(io, signals, cpu_map):
    """Structure of the runner map for one CPU firmware; semantics stay 'assumed'."""
    from src.common.stm32 import IO_STATUSES
    where = "hardware.stm32_io"
    _require(isinstance(io, dict), where, "Thiếu ánh xạ thanh ghi CPU")
    writable = set(cpu_map.bench_writable)
    _require(_int(io.get("slave"), 1, 247), where, "slave phải từ 1 đến 247")
    mux_registers = io.get("mux_registers") or [io.get("mux_register")]
    _require(isinstance(mux_registers, list) and mux_registers and len(set(mux_registers)) == len(mux_registers)
             and all(name in writable for name in mux_registers), where,
             "mux_registers (hoặc mux_register) phải là các thanh ghi MUX được ghi, không trùng")
    hold = io.get("hold_registers", [])
    _require(isinstance(hold, list) and all(name in writable for name in hold), where,
             "hold_registers phải là danh sách thanh ghi được ghi")
    for key in ("mux_settle_ms", "di_update_ms", "break_ms", "selector_break_ms"):
        _require(_number(io.get(key, 0)) and io.get(key, 0) >= 0, where, f"{key} không hợp lệ")
    layout = io.get("mux_layout", {})
    banks, bank_bits = layout.get("banks", 1), layout.get("bank_bits", 16)
    _require(isinstance(layout, dict) and _int(banks, 1, 16) and _int(bank_bits, 1, 16) and banks * bank_bits <= 16,
             f"{where}.mux_layout", "banks × bank_bits phải ≤ 16 bit")
    # RLMUX firmware indexes Mux_Decoder[32] without a bounds check: a channel
    # >= channels would drive random relays, so the limit is mandatory.
    channels = layout.get("channels", 1 << bank_bits)
    _require(_int(channels, 1, 1 << bank_bits), f"{where}.mux_layout", "channels phải từ 1 tới 2^bank_bits")
    _require(_int(layout.get("idle_channel", 0), 0, channels - 1), f"{where}.mux_layout", "idle_channel ngoài dải")
    for key in ("session", "safe_state"):
        block = io.get(key)
        _require(isinstance(block, dict) and block, f"{where}.{key}", "Thiếu thanh ghi")
        for name, value in block.items():
            _require(name in writable, f"{where}.{key}", f"Bộ chạy bài không được ghi {name}")
            _require(_int(value, 0, 0xFFFF), f"{where}.{key}", f"{name} phải là word 0–65535")
    _require(io["session"].get("Mode") == 1, f"{where}.session", "Mode phải bằng 1 (AutoComputer)")
    _require(all(name in io["safe_state"] for name in mux_registers), f"{where}.safe_state", "Thiếu thanh ghi MUX")
    _require(all(name in io["safe_state"] for name in hold), f"{where}.safe_state", "Thiếu thanh ghi hold_registers")
    forced = io.get("hmi_forced_bits", {})
    _require(isinstance(forced, dict) and all(isinstance(v, list) for v in forced.values()), where,
             "hmi_forced_bits phải là {thanh ghi: [bit]}")
    owners = {}

    def claim(register, bit, sid):
        _require(register in writable, sid, f"register {register} không hợp lệ")
        _require(register in io["safe_state"], sid, f"{register} phải có trong safe_state")
        _require(_int(bit, 0, 15), sid, "bit phải từ 0 đến 15")
        # Firmware turns these on by itself after a reset / when Mode != 1.
        _require(bit not in forced.get(register, []), sid, f"{register}.bit{bit} bị HMI CPU tự bật, không được dùng")
        _require((register, bit) not in owners, sid, f"Trùng {register}.bit{bit} với {owners.get((register, bit))}")
        owners[(register, bit)] = sid

    dac = io.get("dac")
    if dac is not None:
        _require(isinstance(dac, dict) and dac.get("register") == "DAC_val", f"{where}.dac",
                 "DAC phải dùng DAC_val")
        _require(all(_number(dac.get(k)) for k in ("scale", "offset", "min", "max")) and dac["scale"] != 0
                 and dac["min"] < dac["max"], f"{where}.dac", "scale/offset/min/max không hợp lệ")
        _require(_int(dac.get("count_min"), -32768, 32767) and _int(dac.get("count_max"), -32768, 32767)
                 and dac["count_min"] < dac["count_max"], f"{where}.dac", "count_min/count_max không hợp lệ")
    sources = io.get("sources", {})
    _require(isinstance(sources, dict), where, "sources phải là object")
    for name, source in sources.items():
        _require(isinstance(source, dict) and (source.get("dac") is True or _number(source.get("value"))),
                 f"{where}.sources.{name}", "Nguồn phải có value hoặc dac: true")
        _require(source.get("dac") is not True or dac is not None, f"{where}.sources.{name}", "Thiếu khối dac")
    outputs = io.get("outputs", {})
    for name, source in sources.items():
        enable = source.get("enable")
        _require(enable is None or (enable in outputs and outputs[enable].get("kind") == "bit"),
                 f"{where}.sources.{name}", "enable phải là output kind bit")
    pins = set()
    for board in io.get("matrix_boards", []):
        bid = f"{where}.matrix_boards[{board.get('id')}]"
        _require(isinstance(board, dict) and _int(board.get("id"), 1, 247), bid, "Thiếu id bo")
        size = board.get("size", {})
        _require(_int(size.get("inputs"), 1, 16) and _int(size.get("outputs"), 1, 16), bid, "size không hợp lệ")
        # out*8+in: 8 sources on columns, pins on rows; in*8+out: sources on rows, 8 pins on columns.
        board_layout = board.get("layout")
        _require((board_layout == "out*8+in" and size["inputs"] == 8)
                 or (board_layout == "in*8+out" and size["outputs"] == 8), bid,
                 "layout phải là out*8+in (8 đầu vào) hoặc in*8+out (8 đầu ra)")
        registers = board.get("registers")
        _require(isinstance(registers, list) and len(registers) * 16 >= size["inputs"] * size["outputs"], bid,
                 "Không đủ thanh ghi cho mọi điểm giao")
        _require(board.get("status") in IO_STATUSES, bid, "status không hợp lệ")
        if board["status"] == "unsupported":
            _require(isinstance(board.get("reason"), str) and board["reason"], bid, "Thiếu lý do unsupported")
        inputs, outs = board.get("inputs"), board.get("outputs")
        _require(isinstance(inputs, dict) and isinstance(outs, dict) and outs, bid, "Thiếu inputs/outputs")
        _require(all(k.isdigit() and 1 <= int(k) <= size["inputs"] and v in sources for k, v in inputs.items()), bid,
                 "Đầu vào phải là số 1–N và tên nguồn trong sources")
        _require(sum(bool(sources[v].get("dac")) for v in inputs.values()) <= 1, bid, "Một bo chỉ nối DAC vào một đầu vào")
        for number, sid in outs.items():
            _require(number.isdigit() and 1 <= int(number) <= size["outputs"], bid, "Đầu ra phải là số 1–N")
            _require(sid in signals and sid not in pins and sid not in outputs, bid,
                     f"Chân {sid} không có hoặc đã nối ở nơi khác")
            pins.add(sid)
            if board["status"] == "unsupported":
                continue
            for input_number in inputs:
                if board_layout == "in*8+out":
                    index = (int(input_number) - 1) * size["outputs"] + int(number) - 1
                else:
                    index = (int(number) - 1) * size["inputs"] + int(input_number) - 1
                claim(registers[index // 16], index % 16, sid)
    for sid, entry in outputs.items():
        _require(sid in signals and isinstance(entry, dict), sid, "Output không khớp tín hiệu")
        _require(entry.get("status") in IO_STATUSES, sid, "status không hợp lệ")
        if entry["status"] == "unsupported":
            _require(isinstance(entry.get("reason"), str) and entry["reason"], sid, "Thiếu lý do unsupported")
            continue
        _require(entry.get("kind") == "bit", sid, "Output ngoài bo matrix phải là kind bit")
        bits = entry.get("bits", [entry.get("bit")])
        _require(isinstance(bits, list) and bits and ("bits" not in entry or "bit" not in entry), sid,
                 "Dùng bit (một rơ-le) hoặc bits (danh sách rơ-le đóng cùng nhau)")
        for bit in bits:
            claim(entry.get("register"), bit, sid)
        _require(_number(entry.get("on_value")), sid, "Thiếu on_value")
        _require("off_value" not in entry or (_number(entry["off_value"]) and entry["off_value"] != entry["on_value"]),
                 sid, "off_value phải là số khác on_value")
    for group in io.get("interlocks", []):
        _require(isinstance(group, list) and len(group) >= 2 and all(s in outputs or s in pins for s in group),
                 f"{where}.interlocks", "Nhóm liên động phải gồm ≥ 2 output đã ánh xạ")
    for pair in io.get("selectors", []):
        _require(isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]
                 and all(outputs.get(s, {}).get("kind") == "bit" for s in pair), f"{where}.selectors",
                 "selectors phải là [output chọn, output đóng cắt] kind bit")
    dac_mux = io.get("dac_mux")
    dac_mux_slot = None
    if dac_mux is not None:
        dwhere = f"{where}.dac_mux"
        _require(isinstance(dac_mux, dict) and dac is not None, dwhere, "dac_mux cần khối dac")
        _require(dac_mux.get("register") in mux_registers, dwhere, "register phải là một trong mux_registers")
        _require(_int(dac_mux.get("bank", 0), 0, banks - 1), dwhere, "bank ngoài dải")
        _require(dac_mux.get("status") in IO_STATUSES, dwhere, "status không hợp lệ")
        _require(not any(s.get("dac") for s in sources.values()), dwhere,
                 "DAC qua MUX: không khai báo thêm nguồn dac trên bo matrix")
        dpins = dac_mux.get("pins")
        _require(isinstance(dpins, dict) and dpins, dwhere, "Thiếu pins")
        channels_used = set()
        for sid, channel in dpins.items():
            _require(sid in signals and sid not in outputs, dwhere, f"Chân {sid} không có hoặc là output bit")
            _require(_int(channel, 0, channels - 1) and channel != layout.get("idle_channel", 0)
                     and channel not in channels_used, dwhere, f"{sid}: kênh {channel} sai/trùng/kênh an toàn")
            channels_used.add(channel)
        dac_mux_slot = (dac_mux["register"], dac_mux.get("bank", 0))
    meter_addresses = {}
    read_slots = set()
    for sid, entry in io.get("inputs", {}).items():
        _require(sid in signals and isinstance(entry, dict), sid, "Input không khớp tín hiệu")
        _require(entry.get("status") in IO_STATUSES, sid, "status không hợp lệ")
        if entry["status"] == "unsupported":
            _require(isinstance(entry.get("reason"), str) and entry["reason"], sid, "Thiếu lý do unsupported")
            continue
        kind = entry.get("kind")
        if kind == "manual":
            _require(isinstance(entry.get("ask", True), bool), sid, "ask phải là True/False")
            continue
        if kind in ("link", "meter_link"):
            continue
        if kind == "meter":
            # Meter on the PC's own RS485 bus (hardware.meter_bus), FC03 one register.
            address = entry.get("address")
            _require(_int(address, 1, 247) and address not in meter_addresses, sid,
                     f"address phải 1–247, không trùng ({meter_addresses.get(address)})")
            meter_addresses[address] = sid
            _require(_int(entry.get("register"), 0, 0xFFFF), sid, "register phải 0–65535")
            _require(isinstance(entry.get("signed"), bool), sid, "Thiếu signed")
            _require(_number(entry.get("scale")) and entry["scale"] != 0 and _number(entry.get("offset", 0)), sid,
                     "scale/offset không hợp lệ")
            _require(_number(entry.get("settle_ms", 0)) and entry.get("settle_ms", 0) >= 0, sid, "settle_ms không hợp lệ")
            _require(isinstance(entry.get("installed", True), bool), sid, "installed phải là True/False")
            continue
        _require(kind == "adc" and cpu_map.has_read(entry.get("register"))
                 and entry["register"] != "Null", sid,
                 f"Input phải là adc với register DI hợp lệ ({cpu_map.name})")
        _require(isinstance(entry.get("signed"), bool), sid, "Thiếu signed")
        _require(_number(entry.get("scale")) and entry["scale"] != 0 and _number(entry.get("offset", 0)), sid,
                 "scale/offset không hợp lệ")
        _require(isinstance(entry.get("installed", True), bool), sid, "installed phải là True/False")
        mux, bank = entry.get("mux"), entry.get("mux_bank", 0)
        register = entry.get("mux_register", mux_registers[0])
        _require(register in mux_registers, sid, "mux_register phải là một trong mux_registers")
        _require(mux is None or (_int(mux, 0, channels - 1) and mux != layout.get("idle_channel", 0)), sid,
                 "mux phải là số kênh (khác kênh an toàn) hoặc null")
        _require(_int(bank, 0, banks - 1), sid, "mux_bank ngoài dải")
        _require(mux is None or (register, bank) != dac_mux_slot, sid, "Kênh đo trùng cây MUX của DAC")
        slot = (register, mux, bank, entry["register"])
        _require(slot not in read_slots, sid, "Trùng kênh MUX/ADC")
        read_slots.add(slot)


def _validate_stm32_plan(profile):
    """Every stimulus/measurement is mapped and every step's image encodes."""
    from src.protocol import Stm32IoMap, UnsupportedSignal
    from src.common.stm32 import cpu_map_for
    io = profile.hardware["stm32_io"]
    sequences = profile.target["sequences"]
    io_map = Stm32IoMap(io, cpu_map_for(profile.hardware))
    for name in io_map.mux_registers:
        _require(io["safe_state"][name] == io_map.mux_word(), "hardware.stm32_io.safe_state",
                 f"{name} an toàn phải là {io_map.mux_word()} (mọi bank ở idle_channel)")
    for name, sequence in sequences.items():
        for action in sequence["actions"]:
            _require(action["signal"] in io_map.outputs, f"sequences.{name}", f"Chưa ánh xạ {action['signal']}")
    for test in profile.tests + profile.diagnostics:
        image = io_map.safe_image()
        steps = [("preparation", sequences[test["preparation"]]["actions"])]
        steps += [(step["id"], step["actions"]) for step in test["steps"]]
        for step in test["steps"]:
            for check in step["checks"]:
                _require(check["signal"] in io["inputs"], f"{test['id']}/{step['id']}",
                         f"Chưa ánh xạ tín hiệu đo {check['signal']}")
        for label, actions in steps:
            for action in actions:
                _require(action["signal"] in io_map.outputs, f"{test['id']}/{label}",
                         f"Chưa ánh xạ tín hiệu yêu cầu {action['signal']}")
            try:
                image = io_map.apply(image, actions)
            except UnsupportedSignal:
                break  # Runner marks the test BLOCKED before sending anything.
            except ValueError as error:
                raise ProfileError(f"{test['id']}/{label}: {error}") from error
        try:
            io_map.apply(io_map.safe_image(), sequences[test["cleanup"]]["actions"])
        except ValueError as error:
            raise ProfileError(f"{test['id']}/cleanup: {error}") from error
    timing = profile.fixtures.get("stm32_timing", {})
    _require(isinstance(timing, dict) and _number(timing.get("loop_ms", 0)) and timing.get("loop_ms", 0) >= 0,
             "fixtures.stm32_timing", "loop_ms không hợp lệ")
    cases = profile.fixtures.get("stm32_cases", [])
    _require(isinstance(cases, list), "fixtures.stm32_cases", "Phải là danh sách")
    for index, case in enumerate(cases):
        where = f"fixtures.stm32_cases[{index}]"
        _require(isinstance(case, dict) and isinstance(case.get("when"), dict)
                 and isinstance(case.get("measure"), dict) and case["measure"], where, "Thiếu when/measure")
        _require(all(s in io_map.outputs and _number(v) for s, v in case["when"].items()), where, "when sai")
        _require(all(s in io["inputs"] and _number(v) for s, v in case["measure"].items()), where, "measure sai")
        _require(_number(case.get("after_ms", 0)) and case.get("after_ms", 0) >= 0, where, "after_ms không hợp lệ")


def specification_issues(test):
    return test["issues"] + [issue for step in test["steps"] for issue in step["issues"]]


def stm32_unsupported(profile, test):
    """Reasons the CPU register map cannot run this test (empty = runnable)."""
    actions, signals = _test_io(profile, test)
    return stm32_io_map(profile).unsupported(actions, signals)


def stm32_io_map(profile):
    from src.protocol import Stm32IoMap
    from src.common.stm32 import cpu_map_for
    return Stm32IoMap(profile.hardware["stm32_io"], cpu_map_for(profile.hardware))


def _test_io(profile, test):
    sequences = profile.target["sequences"]
    actions = sequences[test["preparation"]]["actions"] + sequences[test["cleanup"]]["actions"]
    actions += [a for step in test["steps"] for a in step["actions"]]
    signals = [c["signal"] for step in test["steps"] for c in step["checks"]]
    return actions, signals


def stm32_unverified(profile, test):
    """Mapping entries a test uses that were not checked on the bench yet.

    Real-hardware runs are allowed only when this is empty (AGENTS.md)."""
    actions, signals = _test_io(profile, test)
    return stm32_io_map(profile).verification(actions, signals)
