import serial
import time

from fixture_config import ARDUINO_PORT, BAUD_RATE

arduino = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=2)

print("Connecting to ESP32...")
time.sleep(2)
arduino.reset_input_buffer()

print("\nLive load cell readings (Ctrl+C to stop):\n")

try:
    while True:
        line = arduino.readline().decode("utf-8", errors="ignore").strip()

        if line:
            try:
                reading = int(line)
                print(f"Load cell reading: {reading}")
            except ValueError:
                print(f"ESP32 output: {line}")

finally:
    arduino.close()
    print("\nSerial connection closed.")