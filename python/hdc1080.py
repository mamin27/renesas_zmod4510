"""Optional HDC1080 temperature and humidity sensor support."""

import time


class HDC1080:
    ADDRESS = 0x40
    MANUFACTURER_ID_REGISTER = 0xFE
    DEVICE_ID_REGISTER = 0xFF
    MANUFACTURER_ID = 0x5449
    DEVICE_ID = 0x1050
    TEMPERATURE_REGISTER = 0x00
    HUMIDITY_REGISTER = 0x01

    def __init__(self, busnum, address=ADDRESS):
        from smbus2 import SMBus, i2c_msg

        self._bus = SMBus(busnum)
        self._i2c_msg = i2c_msg
        self.address = address

    def _read_register(self, register, length=2, conversion_time=0):
        self._bus.write_byte(self.address, register)
        if conversion_time:
            time.sleep(conversion_time)
        message = self._i2c_msg.read(self.address, length)
        self._bus.i2c_rdwr(message)
        return bytes(message)

    @classmethod
    def detect(cls, busnum, address=ADDRESS):
        try:
            sensor = cls(busnum, address)
        except ImportError:
            raise
        except OSError:
            return None

        try:
            manufacturer = int.from_bytes(
                sensor._read_register(cls.MANUFACTURER_ID_REGISTER), "big"
            )
            device = int.from_bytes(
                sensor._read_register(cls.DEVICE_ID_REGISTER), "big"
            )
            if manufacturer == cls.MANUFACTURER_ID and device == cls.DEVICE_ID:
                return sensor
        except OSError:
            pass

        sensor.close()
        return None

    def read(self):
        temperature_raw = int.from_bytes(
            self._read_register(self.TEMPERATURE_REGISTER, conversion_time=0.015),
            "big",
        )
        humidity_raw = int.from_bytes(
            self._read_register(self.HUMIDITY_REGISTER, conversion_time=0.015),
            "big",
        )
        temperature_celsius = temperature_raw / 65536.0 * 165.0 - 40.0
        relative_humidity = humidity_raw / 65536.0 * 100.0
        return temperature_celsius, min(relative_humidity, 100.0)

    def close(self):
        self._bus.close()
