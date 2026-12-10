"""Single-owner asynchronous Modbus RTU connection (real or virtual COM port).

Qt serial I/O uses its event loop; no blocking waits, polling loops or retries.
"""
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtSerialPort import QSerialPort
from PySide6.QtSerialBus import QModbusDevice, QModbusRtuSerialClient, QModbusDataUnit

from src.common.serial import SerialSettings
from src.protocol import make_read_unit, register_words, validate_write_ack, rtu_adu, rtu_request_pdu


class SerialConnection(QObject):
    status_changed = Signal(str, str)
    read_finished = Signal(object, str)
    write_finished = Signal(object, str)
    # ('TX'|'RX', RTU frame). Rebuilt from the PDU + CRC: QModbusRtuSerialClient
    # does not expose raw bytes, so the real and the virtual port log alike.
    frame_logged = Signal(str, bytes)

    def __init__(self, parent=None, rtu_factory=QModbusRtuSerialClient):
        super().__init__(parent)
        self._rtu_factory = rtu_factory
        self.client = None
        self.reply = None
        self.settings = None
        self.state = 'disconnected'
        self._request = None
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self._deadline_expired)

    def _status(self, state, detail=''):
        self.state = state
        self.status_changed.emit(state, detail)

    def open(self, settings):
        if not isinstance(settings, SerialSettings):
            raise ValueError('Cấu hình serial không hợp lệ.')
        self.close()
        self.settings = settings
        self._status('connecting')
        parity = {'N': QSerialPort.NoParity, 'E': QSerialPort.EvenParity,
                  'O': QSerialPort.OddParity}[settings.parity]
        bits = QSerialPort.DataBits(settings.data_bits)
        stops = QSerialPort.StopBits(settings.stop_bits)
        client = self._rtu_factory(self)
        self.client = client
        for key, value in (
            (QModbusDevice.SerialPortNameParameter, settings.port),
            (QModbusDevice.SerialBaudRateParameter, settings.baudrate),
            (QModbusDevice.SerialDataBitsParameter, bits),
            (QModbusDevice.SerialParityParameter, parity),
            (QModbusDevice.SerialStopBitsParameter, stops),
        ):
            client.setConnectionParameter(key, value)
        client.setTimeout(settings.timeout_ms)
        client.setNumberOfRetries(0)
        client.stateChanged.connect(lambda state: self._rtu_state(client, state))
        client.errorOccurred.connect(lambda error: self._rtu_error(client, error))
        self.deadline.start(settings.timeout_ms)
        if not client.connectDevice() and self.client is client:
            self._fail(client.errorString())

    def _rtu_state(self, client, state):
        if self.client is not client:
            return
        if state == QModbusDevice.ConnectedState:
            self.deadline.stop()
            self._status('open')
        elif state == QModbusDevice.UnconnectedState:
            self._fail(client.errorString() or 'Cổng serial đã đóng.')

    def _rtu_error(self, client, error):
        if self.client is client and error in (
            QModbusDevice.ConnectionError, QModbusDevice.ConfigurationError,
        ):
            self._fail(client.errorString())

    def read_registers(self, slave, function, address, count):
        unit = make_read_unit(slave, function, address, count)
        if self.state != 'open' or not self.client:
            raise ValueError('Hãy mở kết nối Modbus RTU trước khi đọc.')
        if self.reply is not None:
            raise ValueError('Đang chờ phản hồi giao dịch trước.')
        client = self.client
        self._request = dict(slave=slave, function=function, address=address, count=count)
        reply = client.sendReadRequest(unit, slave)
        if reply is None:
            self._request = None
            self.read_finished.emit(None, client.errorString() or 'Không gửi được yêu cầu đọc.')
            return
        if self.client is not client:
            reply.deleteLater()
            return
        self.reply = reply
        self.frame_logged.emit('TX', rtu_adu(slave, rtu_request_pdu(function, address, count=count)))
        reply.finished.connect(lambda: self._read_done(client, reply))
        # A bounded guard also covers a stalled/misbehaving client. Close on this
        # guard so a late RTU response cannot be consumed by a new transaction.
        self.deadline.start(self.settings.timeout_ms + 1000)
        if reply.isFinished():
            self._read_done(client, reply)

    def _read_done(self, client, reply):
        if self.client is not client or self.reply is not reply:
            return
        self.deadline.stop()
        request, self._request = self._request, None
        self.reply = None
        error = reply.error()
        result = None
        message = ''
        if error != QModbusDevice.NoError:
            message = reply.errorString() or 'Phản hồi Modbus không hợp lệ.'
            if error == QModbusDevice.TimeoutError:
                message = 'Timeout: không có phản hồi Modbus hợp lệ; không tự gửi lại.'
            elif error == QModbusDevice.ProtocolError:
                code = reply.rawResult().exceptionCode().value
                self._log_exception(request['slave'], request['function'], code)
                message = f'Lỗi Modbus exception {code}: {message}'
        else:
            unit = reply.result()
            expected = make_read_unit(**request)
            if (reply.serverAddress() != request['slave'] or not unit.isValid()
                    or unit.registerType() != expected.registerType()
                    or unit.startAddress() != request['address']
                    or unit.valueCount() != request['count']):
                message = 'Phản hồi không khớp slave/loại/địa chỉ/số thanh ghi yêu cầu.'
            else:
                values = list(unit.values())
                self.frame_logged.emit('RX', rtu_adu(request['slave'], bytes([request['function'], 2 * len(values)])
                                                     + b''.join(v.to_bytes(2, 'big') for v in values)))
                result = dict(request, values=values, timestamp=time.monotonic())
        reply.deleteLater()
        if error in (QModbusDevice.TimeoutError, QModbusDevice.InvalidResponseError):
            # RTU has no transaction ID. Require a fresh connection after an
            # ambiguous exchange instead of accepting a late frame for a new read.
            message += ' Đã đóng COM; kết nối lại trước khi đọc tiếp.'
            self._fail(message)
        self.read_finished.emit(result, message)

    def write_registers(self, slave, address, values):
        values = register_words(values)
        make_read_unit(slave, 3, address, len(values))
        if len(values) > 123:
            raise ValueError('FC16 cho phép tối đa 123 thanh ghi.')
        if self.state != 'open' or not self.client:
            raise ValueError('Hãy mở kết nối Modbus RTU trước khi ghi.')
        if self.reply is not None:
            raise ValueError('Đang chờ phản hồi giao dịch trước.')
        client = self.client
        self._request = dict(slave=slave, function=6 if len(values) == 1 else 16,
                             address=address, values=values)
        unit = QModbusDataUnit(QModbusDataUnit.HoldingRegisters, address, values)
        reply = client.sendWriteRequest(unit, slave)
        if self.client is not client:
            if reply is not None:
                reply.deleteLater()
            return
        if reply is None:
            self._request = None
            self.write_finished.emit(None, client.errorString() or 'Không gửi được yêu cầu ghi.')
            return
        self.reply = reply
        self.frame_logged.emit('TX', rtu_adu(slave, rtu_request_pdu(self._request['function'], address, values)))
        reply.finished.connect(lambda: self._write_done(client, reply))
        self.deadline.start(self.settings.timeout_ms + 1000)
        if reply.isFinished():
            self._write_done(client, reply)

    def _write_done(self, client, reply):
        if self.client is not client or self.reply is not reply:
            return
        request = self._request
        error = reply.error()
        if error != QModbusDevice.NoError:
            message = reply.errorString() or 'Lỗi ghi Modbus.'
            if error == QModbusDevice.ProtocolError:
                code = reply.rawResult().exceptionCode().value
                self._log_exception(request['slave'], request['function'], code)
                message = f'Modbus exception {code}: {message}'
            else:
                self._fail(message + ' Chưa biết lệnh đã thực thi hay chưa; không tự gửi lại.')
                return
        elif (reply.serverAddress() != request['slave']
              or not validate_write_ack(reply.rawResult(), request['address'], request['values'])):
            self._fail('ACK ghi không khớp yêu cầu. Chưa biết kết quả; không tự gửi lại.')
            return
        else:
            message = ''
            raw = reply.rawResult()
            self.frame_logged.emit('RX', rtu_adu(request['slave'], bytes([request['function']]) + bytes(raw.data())))
        self.deadline.stop()
        self.reply = None
        self._request = None
        reply.deleteLater()
        self.write_finished.emit(None if message else dict(request, timestamp=time.monotonic()), message)

    def _log_exception(self, slave, function, code):
        if isinstance(code, int) and 0 <= code <= 255:
            self.frame_logged.emit('RX', rtu_adu(slave, bytes([function | 0x80, code])))

    def _deadline_expired(self):
        self._fail('Timeout mở cổng/giao dịch. Đã đóng COM; hãy kết nối lại.')

    def _fail(self, detail):
        pending = self.reply is not None
        writing = self._request is not None and 'values' in self._request
        self.close(notify=False)
        self._status('error', detail or 'Không mở được cổng serial.')
        if pending:
            (self.write_finished if writing else self.read_finished).emit(None, detail)

    def close(self, notify=True):
        self.deadline.stop()
        client, self.client = self.client, None
        reply, self.reply = self.reply, None
        self._request = None
        if client is not None:
            client.disconnectDevice()
            client.deleteLater()
        if reply is not None:
            reply.deleteLater()
        self.state = 'disconnected'
        if notify:
            self._status('disconnected')


def available_serial_ports():
    """Discover names/descriptions without opening or probing any device."""
    from PySide6.QtSerialPort import QSerialPortInfo
    return sorted((port.portName(), port.description())
                  for port in QSerialPortInfo.availablePorts())

