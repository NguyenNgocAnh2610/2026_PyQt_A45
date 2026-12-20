"""In kế hoạch thanh ghi của bộ chạy bài cho từng bài trong tests.yaml (chỉ tính, không mở COM, không gửi gì).

Dùng chính các hàm thuần của bộ chạy bài (``Stm32IoMap.apply``/``phases``/``writes``/``groups``/
``mux_select``) nên giá trị in ra trùng với giá trị sẽ ghi xuống CPU. Giải thích từng bước:
docs/03_LUONG_MODBUS_TRONG_CODE.md mục 17.

    conda run -n qt_env python -B -m tests.trace_bench_plan P01 P04 P10 P22
    conda run -n qt_env python -B -m tests.trace_bench_plan --profile benches/a45      # mọi bài

Bài ``power: require`` bắt đầu từ ảnh DO sau khi mọi bài ``power: establish`` đã chạy xong (nguồn đang
giữ). Khung byte, thời gian thật và giá trị đo không in ở đây (xem log khung TX/RX khi chạy).
"""
import argparse
import os
import sys

from src.common.profiles import DEFAULT_PROFILE, load_profile, stm32_io_map

HOLD_POWER = ('establish', 'require')


class Planner:
    def __init__(self, profile):
        self.profile = profile
        self.io = stm32_io_map(profile)
        self.cm = self.io.cpu_map
        self.names = {self.cm.write_index(n): n for n in self.cm.write_names}
        self.sequences = profile.target['sequences']
        self.held = self._held_image()

    def reg(self, address, word):
        return f"{self.names.get(address, '?')}[{address}]=0x{word:04X}"

    def image_text(self, image):
        return ', '.join(self.reg(a, v) for a, v in sorted(image.items()))

    def _held_image(self):
        """DO image once every 'establish' test ran (supplies held), in profile order."""
        image = self.io.safe_image()
        for test in self.profile.target['tests']:
            if test.get('power') != 'establish':
                continue
            image = self.io.apply(self.io.signal_safe_image(image), self.sequences[test['preparation']]['actions'])
            for step in test['steps']:
                image = self.io.apply(image, step['actions'])
        return self.io.signal_safe_image(image)

    def transition(self, old, new, indent='      '):
        """Print the writes Device._bench_step sends to go from ``old`` to ``new``; returns ``new``."""
        lines = []
        wait = self.io.break_wait(old, new)
        name = 'selector_break_ms' if old is not None and wait == self.io.selector_break_ms != self.io.break_ms else 'break_ms'
        for index, phase in enumerate(self.io.phases(old, new)):
            if index:
                lines.append(f'{indent}(chờ {name} = {wait} ms kể từ ACK)')
            for address, words in self.io.writes(old, phase):
                fc = 'FC06' if len(words) == 1 else 'FC16'
                regs = ', '.join(self.reg(address + k, w) for k, w in enumerate(words))
                lines.append(f'{indent}ghi {fc}: {regs}')
            old = phase
        print('\n'.join(lines) if lines else f'{indent}(không có word nào đổi, không ghi)')
        return dict(new)

    def measure(self, image, step):
        io = self.io
        signals = [c['signal'] for c in step['checks']]
        absent = {s: io.nominal_source(s) for s in signals if io.skips_reading(s)}
        manual = [s for s in signals if io.input_kind(s) == 'manual' and s not in absent]
        auto = [s for s in signals if s not in manual and s not in absent]
        why = {'meter-absent': 'mô-đun installed=False', 'manual-fixed': 'nhập tay ask=False'}
        for sid, source in absent.items():
            print(f'    không đọc: {sid} ({why[source]}) → lấy giá trị danh định')
        meters = io.meters(auto)
        cpu = [s for s in auto if s not in meters]
        for mux, group in io.groups(cpu):
            if mux is not None:
                print(f'    đo CPU: chọn {mux[0]} = 0x{mux[1]:04X} cho {", ".join(group)}')
                image = self.transition(image, io.mux_select(image, *mux))
            print(f'      chờ di_update_ms + mux_settle_ms = {io.di_update_ms} + {io.mux_settle_ms} ms '
                  'kể từ ACK ghi cuối → FC03 cả mảng DI')
            for sid in group:
                entry = io.inputs[sid]
                if entry.get('register'):
                    print(f"      {sid} = int16({entry['register']}, DI {self.cm.read_index(entry['register'])})"
                          f" × {entry['scale']} + {entry.get('offset', 0)}"
                          + (' (installed=False: đánh giá bằng giá trị danh định)' if io.nominal_source(sid) else ''))
                else:
                    print(f'      {sid} = 1 khi FC03 hợp lệ')
        if meters:
            options = step.get('meter') or {}
            how = (f"đọc liên tục {options['window_ms']} ms, lấy {options.get('reduce', 'mean')}"
                   if options.get('window_ms') else
                   f"{options.get('rounds', (self.profile.hardware.get('meter_bus') or {}).get('rounds', 3))} vòng, "
                   f"lấy {options.get('reduce', 'mean')}")
            # Same default as Device.bench_measure: di_update_ms + the slowest meter's settle_ms.
            settle = options.get('settle_ms', io.di_update_ms + max(
                (io.inputs[s].get('settle_ms', 0) for s in meters if io.inputs[s]['kind'] == 'meter'), default=0))
            print(f'    đo mô-đun RS485 (COM đo, {how}; chờ {settle} ms kể từ ACK ghi cuối):')
            for sid in meters:
                entry = io.inputs[sid]
                if entry['kind'] == 'meter_link':
                    print(f'      {sid} = 1 khi mọi mô-đun trả lời')
                else:
                    print(f"      {sid}: địa chỉ {entry['address']}, FC03 thanh ghi {entry['register']}"
                          f" → int16 × {entry['scale']}")
            if not cpu:
                print('      rồi FC03 CPU một lần để kiểm BootId/ModeEcho')
        for sid in manual:
            print(f'    nhập tay: {sid} (người vận hành; bỏ trống = danh định)')
        return image

    def trace(self, test):
        io = self.io
        power = test.get('power')
        print(f"\n=== {test['id']} · {test['name']}  (power={power}, preparation={test['preparation']}, "
              f"cleanup={test['cleanup']})")
        start = self.held if power == 'require' else io.safe_image()
        print(f'  Trước bài: {self.image_text(start)}')
        base = io.signal_safe_image(start) if power in HOLD_POWER else io.safe_image()
        print('  Chuẩn bị: FC03 (nhớ BootId) → trạng thái an toàn' + (' (giữ nguồn)' if power in HOLD_POWER else ''))
        image = self.transition(start, base)
        actions = self.sequences[test['preparation']]['actions']
        if actions:
            print(f"  Chuẩn bị: chuỗi {test['preparation']} {self._set_text(actions)}")
            image = self.transition(image, io.apply(image, actions))
        for step in test['steps']:
            print(f"  {step['id']} · {step['title']}")
            if step['actions']:
                print(f"    set {self._set_text(step['actions'])}")
                image = self.transition(image, io.apply(image, step['actions']))
            print(f"    chờ wait_ms = {step['wait_ms']} ms")
            if step['checks']:
                image = self.measure(image, step)
            for check in step['checks']:
                bound = '|giá trị|' if check.get('absolute') else 'giá trị'
                print(f"    so: {check['signal']}: {bound} trong {check['nominal']} ± {check['tolerance']}"
                      f" {check.get('unit') or ''}".rstrip())
        cleanup = self.sequences[test['cleanup']]['actions']
        end = io.signal_safe_image(image) if power in HOLD_POWER else io.safe_image()
        print('  Kết thúc (PASS, bài chưa phải bài cuối): về an toàn' + (' (giữ nguồn)' if power in HOLD_POWER else ''))
        if cleanup:
            image = self.transition(image, io.apply(end, cleanup))
        self.transition(image, end)

    @staticmethod
    def _set_text(actions):
        return '{' + ', '.join(f"{a['signal']}: {a['value']}" for a in actions) + '}'


def main(argv=None):
    parser = argparse.ArgumentParser(description='In kế hoạch thanh ghi của bộ chạy bài (không mở COM).')
    parser.add_argument('tests', nargs='*', help='ID bài (bỏ trống = mọi bài)')
    parser.add_argument('--profile', default=os.fspath(DEFAULT_PROFILE), help='thư mục giá thử')
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    planner = Planner(load_profile(args.profile))
    tests = {t['id']: t for t in planner.profile.target['tests']}
    unknown = [tid for tid in args.tests if tid not in tests]
    if unknown:
        parser.error('Không có bài: ' + ', '.join(unknown))
    print(f'Trạng thái an toàn toàn bộ: {planner.image_text(planner.io.safe_image())}')
    print(f'Nguồn đang giữ (sau các bài power: establish): {planner.image_text(planner.held)}')
    for tid in args.tests or list(tests):
        planner.trace(tests[tid])


if __name__ == '__main__':
    main()
