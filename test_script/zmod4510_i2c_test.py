#!/usr/bin/env python3

import sys
import logging
from zmod4510 import zmod4510, ZMODStatus

# Vendor sample: concentrations are not valid until 50 measurement cycles
# have completed. Each get_data() call already waits one sample inside the
# library (about 6 s). Do not add another delay here.
WARMUP_CYCLES = 50
# OK samples taken after warm-up. Stop when the last five readings differ
# by at most 5 percent, then average those five readings.
STABILITY_WINDOW = 5
STABILITY_TOLERANCE = 0.05

print(sys.version)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)-12s %(levelname)-8s %(message)s",
    datefmt="%m-%d %H:%M:%S",
    filename="zmod4510.log",
    filemode="w",
)

# Bus comes from ~/.comet/config.yaml key i2c.smb inside ZMOD4510.
# Do not pass busnum; that argument is discarded when the file loads.
sensor = zmod4510.ZMOD4510(log_level=logging.INFO)
sensor.logger = logging.getLogger("zmod4510.zmod4510")


def report(message):
    sensor.logger.info(message)
    print(message)


def fail(message):
    sensor.logger.error(message)
    print(message, file=sys.stderr)


def is_stable(samples):
    if len(samples) < STABILITY_WINDOW:
        return False

    window = samples[-STABILITY_WINDOW:]
    fields = (
        lambda sample: sample.o3_ppb,
        lambda sample: sample.no2_ppb,
        lambda sample: sample.fast_aqi,
        lambda sample: sample.epa_aqi,
    )
    for get_value in fields:
        values = [get_value(sample) for sample in window]
        mean = sum(values) / len(values)
        if mean == 0:
            if max(values) != 0 or min(values) != 0:
                return False
        elif (max(values) - min(values)) / abs(mean) > STABILITY_TOLERANCE:
            return False
    return True


exit_code = 1
try:
    report("Start logging ...")
    report(f"I2C bus {sensor.busnum} from ~/.comet/config.yaml, sensor address 0x33")
    if not sensor.start():
        raise RuntimeError(f"Failed to start sensor on bus {sensor.busnum}.")
    report(
        f"Sensor started. Warm-up is {WARMUP_CYCLES} samples, "
        f"then readings until the last {STABILITY_WINDOW} differ by at most "
        f"{STABILITY_TOLERANCE:.0%}, followed by their average."
    )

    samples = []
    for cycle in range(1, WARMUP_CYCLES + 1):
        data = sensor.get_data()
        if data.status == ZMODStatus.DAMAGE:
            fail(f"Damaged during warm-up {cycle}/{WARMUP_CYCLES}.")
            break
        if data.status not in (ZMODStatus.STABILIZATION, ZMODStatus.OK):
            fail(f"Unknown status {data.status} during warm-up {cycle}/{WARMUP_CYCLES}.")
            break
        # An early OK is still inside the 50-cycle window. Do not keep it.
        report(f"Warm-up {cycle}/{WARMUP_CYCLES}")
    else:
        index = 0
        while True:
            index += 1
            data = sensor.get_data()
            if data.status != ZMODStatus.OK:
                name = data.status
                try:
                    name = ZMODStatus(data.status).name
                except ValueError:
                    pass
                fail(f"Sample {index} is {name}, not OK.")
                break
            samples.append(data)
            report(
                f"Sample {index}  O3: {data.o3_ppb:.2f} ppb | "
                f"NO2: {data.no2_ppb:.2f} ppb | "
                f"Fast AQI: {data.fast_aqi} | EPA AQI: {data.epa_aqi}"
            )
            if is_stable(samples):
                report(
                    f"Stable after {index} readings "
                    f"(last {STABILITY_WINDOW} differ by at most "
                    f"{STABILITY_TOLERANCE:.0%})."
                )
                break

        if is_stable(samples):
            stable_samples = samples[-STABILITY_WINDOW:]
            n = float(len(stable_samples))
            report(
                "Average  "
                f"O3: {sum(s.o3_ppb for s in stable_samples) / n:.2f} ppb | "
                f"NO2: {sum(s.no2_ppb for s in stable_samples) / n:.2f} ppb | "
                f"Fast AQI: {sum(s.fast_aqi for s in stable_samples) / n:.2f} | "
                f"EPA AQI: {sum(s.epa_aqi for s in stable_samples) / n:.2f}"
            )
            exit_code = 0

except KeyboardInterrupt:
    fail("Stopped.")
except RuntimeError as exc:
    fail(str(exc))
finally:
    sensor.stop()

sys.exit(exit_code)
