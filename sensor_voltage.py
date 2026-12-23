"""Voltage acquisition interface for sensor stack testing.

Currently uses manual voltage entry. Replace the implementation of
read_voltage when the sensor stack ADC interface becomes available.
"""
import math


def read_voltage(sensor_id, load_level):
    """Return the measured sensor voltage in volts as a finite float."""
    while True:
        entry = input(
            f"Sensor {sensor_id} | Load level {load_level} | "
            "Enter measured output voltage (V): "
        ).strip()
        try:
            voltage = float(entry)
            if math.isfinite(voltage):
                return voltage
        except ValueError:
            pass
        print("Please enter a valid finite voltage in volts, e.g. 1.25.")


if __name__ == '__main__':
    print('Manual voltage input test (no hardware movement).')
    try:
        voltage = read_voltage(1, 1)
        print(f'Voltage recorded: {voltage:g} V')
    except KeyboardInterrupt:
        print('\nTest cancelled.')
