# ESP32-C3 Super Mini - subscribe EMQX, queue song IDs, and transmit IR digits + Enter.
# MicroPython. GPIO4 -> IR TX (via driver transistor / resistor as wired)
import json
import random
import ssl
import time
import network
from machine import Pin
import esp32
from umqtt.simple import MQTTClient

import config

INTER_SONG_DELAY_MS = 600  # 兩首之間間隔 (ms)
POLL_INTERVAL_MS = 50      # 主迴圈輪詢間隔 (ms)
MQTT_SOCK_TIMEOUT_SEC = 3.0

# ====== 紅外線發射設定 ======
IR_TX_PIN = 4

# clock_div=80 -> 1 tick = 1us, 38kHz carrier, 33% duty
tx = esp32.RMT(
    0,
    pin=Pin(IR_TX_PIN, Pin.OUT, value=0),
    clock_div=80,
    idle_level=False,
    tx_carrier=(38000, 33, 1),
)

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
    "E": 0x04,  # Enter
}

song_queue = []
mqtt_client = None
mqtt_ready = False


def send_pulses(pulses):
    """pulses = [mark, space, mark, ...] in microseconds."""
    tx.write_pulses(pulses, 1)
    tx.wait_done(timeout=200)


def send_nec(address, command):
    value = address | (command << 16) | ((command ^ 0xFF) << 24)
    pulses = [9000, 4500]
    for i in range(32):  # LSB first
        pulses.append(560)
        pulses.append(1690 if (value >> i) & 1 else 560)
    pulses.append(560)
    send_pulses(pulses)


def press(key):
    send_nec(ADDR, KEYS[key])
    time.sleep_ms(40)
    for _ in range(random.randint(0, 1)):  # finger held a bit longer
        send_pulses([9000, 2250, 560])  # NEC repeat frame
        time.sleep_ms(96)


def type_digits(digits):
    for key in digits + "E":
        print("press", "Enter" if key == "E" else key)
        press(key)
        time.sleep_ms(300)


def extract_digits(raw_bytes):
    """支援 JSON {"id":"3125"} 或純文字 "3125"，只回傳純數字字串或 None。"""
    try:
        text = raw_bytes.decode("utf-8").strip()
    except Exception:
        return None
    if not text:
        return None

    candidate = text
    if text.startswith("{"):
        try:
            data = json.loads(text)
            if isinstance(data, dict) and "id" in data:
                candidate = str(data["id"]).strip()
        except Exception:
            return None

    if candidate and all(c in "0123456789" for c in candidate):
        return candidate
    return None


def on_mqtt_msg(topic, msg):
    digits = extract_digits(msg)
    if digits:
        song_queue.append(digits)
        print("Queued song:", digits, "| queue len:", len(song_queue))
        publish_status("queued", digits)
    else:
        print("Ignored invalid payload:", msg)


def publish_status(state, song_id=""):
    global mqtt_ready
    if not mqtt_client or not mqtt_ready:
        return
    try:
        payload = json.dumps({
            "state": state,
            "song_id": song_id,
            "queue_len": len(song_queue),
        })
        mqtt_client.publish(config.MQTT_STATUS_TOPIC, payload.encode("utf-8"), qos=0)
    except Exception as e:
        print("Status publish failed:", e)
        mqtt_ready = False


def connect_wifi():
    TIMEOUT_SEC = 15
    SSID = config.WIFI_SSID
    PASSWORD = config.WIFI_PASSWORD
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if wlan.isconnected():
        return wlan

    print("Scanning for Wi-Fi networks...")
    networks = wlan.scan()
    found_ssids = [net[0].decode("utf-8") for net in networks if net[0]]
    print(f"Found {len(found_ssids)} networks: {found_ssids}")

    if SSID not in found_ssids:
        print(f"Warning: '{SSID}' not seen in scan (check 2.4GHz or signal range).")

    while not wlan.isconnected():
        print(f"\nConnecting to '{SSID}'...")
        wlan.connect(SSID, PASSWORD)
        start = time.time()
        while not wlan.isconnected():
            if time.time() - start > TIMEOUT_SEC:
                print("\nConnection timed out! Retrying...")
                print(f"Status code: {wlan.status()}")
                wlan.disconnect()
                time.sleep(1)
                break
            print(".", end="")
            time.sleep(0.5)

    print("\n\nConnected successfully!")
    ip, subnet, gateway, dns = wlan.ifconfig()
    print(f"IP Address : {ip}")
    print(f"Subnet Mask: {subnet}")
    print(f"Gateway    : {gateway}")
    print(f"DNS        : {dns}")
    print(f"Signal RSSI: {wlan.status('rssi')} dBm")
    return wlan


def connect_mqtt():
    global mqtt_client, mqtt_ready
    mqtt_ready = False

    print("Creating SSL context...")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.verify_mode = ssl.CERT_NONE

    print("Connecting to", config.MQTT_HOST, "port", config.MQTT_PORT)

    client = MQTTClient(
        client_id=config.MQTT_CLIENT_ID,
        server=config.MQTT_HOST,
        port=config.MQTT_PORT,
        user=config.MQTT_USER or None,
        password=config.MQTT_PASSWORD or None,
        keepalive=60,
        ssl=context,
    )

    client.set_callback(on_mqtt_msg)
    client.connect()
    print("MQTT + TLS connected successfully!")

    client.subscribe(config.MQTT_CMD_TOPIC, qos=0)
    mqtt_client = client
    mqtt_ready = True
    print("Subscribed to", config.MQTT_CMD_TOPIC)
    publish_status("online")
    return client

def main():
    global mqtt_client, mqtt_ready
    connect_wifi()
    try:
        connect_mqtt()
    except OSError as e:
        print("Initial MQTT connect failed:", e)
        mqtt_ready = False
        mqtt_client = None

    while True:
        try:
            wlan = connect_wifi()
            if not wlan.isconnected():
                mqtt_ready = False
                time.sleep_ms(1000)
                continue

            if mqtt_client is None or not mqtt_ready:
                connect_mqtt()

            mqtt_client.check_msg()
            mqtt_ready = True

            if song_queue:
                current_song = song_queue.pop(0)
                print("Transmitting song:", current_song)
                publish_status("transmitting", current_song)
                type_digits(current_song)
                publish_status("idle", current_song)
                time.sleep_ms(INTER_SONG_DELAY_MS)
            else:
                time.sleep_ms(POLL_INTERVAL_MS)

        except OSError as e:
            print("Network/MQTT error or blocked:", e, "- reconnecting...")
            mqtt_ready = False
            try:
                if mqtt_client:
                    mqtt_client.disconnect()
            except Exception:
                pass
            mqtt_client = None
            time.sleep_ms(1500)


if __name__ == "__main__":
    main()