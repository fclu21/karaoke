# ESP32-C3 Super Mini - subscribe EMQX, queue song IDs, and transmit IR digits + Enter.
# MicroPython. GPIO4 -> IR TX (via driver transistor / resistor as wired)
import json
import ssl
import time
import network
from machine import Pin
import esp32
from umqtt.simple import MQTTClient

import config

INTER_SONG_DELAY_MS = 600  # 兩首之間間隔 (ms)
POLL_INTERVAL_MS = 50      # 主迴圈輪詢間隔 (ms)

# ====== 按鍵速度 (收不穩就調大) ======
KEY_GAP_MS = 80           # 每個按鍵發射完後的間隔 (ms)

# ====== 連線穩定性 ======
WIFI_TXPOWER_DBM = 8.5     # C3 Super Mini 降功率通常較穩
WIFI_TIMEOUT_SEC = 15
MQTT_KEEPALIVE_SEC = 60
MQTT_PING_MS = 20000       # 定期 ping,避免被 broker 踢線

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
    send_nec(ADDR, KEYS[key])  # 只送一次完整 frame,不送 repeat
    time.sleep_ms(KEY_GAP_MS)


def type_digits(digits):
    for key in digits + "E":
        print("press", "Enter" if key == "E" else key)
        press(key)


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


def setup_wlan():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    # 不同韌體版本支援的參數不同,逐一嘗試
    try:
        wlan.config(txpower=WIFI_TXPOWER_DBM)
    except Exception as e:
        print("txpower not set:", e)
    try:
        wlan.config(pm=network.WLAN.PM_NONE)  # 關閉 Wi-Fi 省電模式
    except Exception as e:
        print("power save not disabled:", e)
    return wlan


def connect_wifi():
    """已連線就直接返回;斷線則重試到成功為止。"""
    wlan = network.WLAN(network.STA_IF)
    if wlan.isconnected():
        return wlan

    drop_mqtt()  # Wi-Fi 斷過,舊的 MQTT socket 一定要丟掉
    delay = 1
    while not wlan.isconnected():
        print("Connecting to", config.WIFI_SSID)
        try:
            wlan.active(False)  # 重啟介面,清掉卡住的狀態
            time.sleep_ms(500)
            wlan = setup_wlan()
            wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
            start = time.ticks_ms()
            while not wlan.isconnected():
                if time.ticks_diff(time.ticks_ms(), start) > WIFI_TIMEOUT_SEC * 1000:
                    break
                time.sleep_ms(200)
        except OSError as e:
            print("Wi-Fi error:", e)

        if not wlan.isconnected():
            print("Wi-Fi failed, status:", wlan.status(), "- retry in", delay, "s")
            time.sleep(delay)
            delay = min(delay * 2, 30)

    print("Wi-Fi connected:", wlan.ifconfig()[0], "RSSI:", wlan.status("rssi"), "dBm")
    return wlan


def drop_mqtt():
    global mqtt_client, mqtt_ready
    mqtt_ready = False
    if mqtt_client:
        try:
            mqtt_client.sock.close()  # 直接關閉,不在死掉的連線上送資料
        except Exception:
            pass
    mqtt_client = None


def connect_mqtt():
    global mqtt_client, mqtt_ready
    drop_mqtt()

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
        keepalive=MQTT_KEEPALIVE_SEC,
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
    global mqtt_ready
    setup_wlan()
    last_ping = time.ticks_ms()

    while True:
        try:
            connect_wifi()

            if mqtt_client is None or not mqtt_ready:
                connect_mqtt()
                last_ping = time.ticks_ms()

            mqtt_client.check_msg()

            if time.ticks_diff(time.ticks_ms(), last_ping) > MQTT_PING_MS:
                mqtt_client.ping()
                last_ping = time.ticks_ms()

            if song_queue:
                current_song = song_queue.pop(0)
                print("Transmitting song:", current_song)
                publish_status("transmitting", current_song)
                type_digits(current_song)
                publish_status("idle", current_song)
                time.sleep_ms(INTER_SONG_DELAY_MS)
            else:
                time.sleep_ms(POLL_INTERVAL_MS)

        except Exception as e:  # 包含 MQTTException 等,避免程式直接停掉
            print("Network/MQTT error:", repr(e), "- reconnecting...")
            drop_mqtt()
            time.sleep_ms(1500)


if __name__ == "__main__":
    main()