# ESP32-C3 Super Mini - type digits, send them by IR, then Enter.
# Standalone (MicroPython). GPIO2 -> 1k -> 2N2222 base -> IR LED
import time
import random
from machine import Pin
import esp32

IR_TX_PIN = 4

# clock_div=80 -> 1 tick = 1us, 38kHz carrier, 33% duty
tx = esp32.RMT(0, pin=Pin(IR_TX_PIN, Pin.OUT, value=0), clock_div=80,
               idle_level=False, tx_carrier=(38000, 33, 1))

ADDR = 0x7A05
KEYS = {
    "1": 0x13,
    "2": 0x14,
    "3": 0x15,
    "4": 0x16,
    "5": 0x17,
    "6": 0x18,
    "7": 0x19,
    "8": 0x1A,
    "9": 0x1B,
    "0": 0x1D,
    "E": 0x04,          # Enter
}


def send_pulses(pulses):
    """pulses = [mark, space, mark, ...] in microseconds."""
    tx.write_pulses(pulses, 1)             # starts with a mark
    tx.wait_done(timeout=200)


def send_nec(address, command):
    value = address | (command << 16) | ((command ^ 0xFF) << 24)
    pulses = [9000, 4500]
    for i in range(32):                    # LSB first
        pulses.append(560)
        pulses.append(1690 if (value >> i) & 1 else 560)
    pulses.append(560)
    send_pulses(pulses)


def press(key):
    send_nec(ADDR, KEYS[key])
    time.sleep_ms(40)
    for _ in range(random.randint(0, 1)):  # finger held a bit longer
        send_pulses([9000, 2250, 560])     # NEC repeat frame
        time.sleep_ms(96)


def type_digits(digits):
    for key in digits + "E":
        print("press", "Enter" if key == "E" else key)
        press(key)
        time.sleep_ms( 300)


def main():
    print("Type digits (e.g. 3125), 'q' to quit")
    while True:
        text = input("digits> ").strip()
        if text == "q":
            break
        elif text and all(c in "0123456789" for c in text):
            type_digits(text)
        else:
            print("Digits only")


if __name__ == "__main__":
    main()