import time
import network
from umqtt.robust import MQTTClient
import config
import ssl

# 1. 連 Wi-Fi
def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        wlan.config(pm=wlan.PM_NONE)
    except Exception:
        pass

    if wlan.isconnected():
        return wlan

    wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
    deadline = time.ticks_add(time.ticks_ms(), 15000)
    while not wlan.isconnected():
        if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
            wlan.disconnect()
            time.sleep_ms(500)
            wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
            deadline = time.ticks_add(time.ticks_ms(), 15000)
        time.sleep_ms(200)

    try:
        wlan.config(pm=wlan.PM_NONE)
    except Exception:
        pass

    print("Wi-Fi connected:", wlan.ifconfig()[0], "RSSI:", wlan.status("rssi"))
    return wlan

print("connecting Wi-Fi")
connect_wifi()



# Create SSL context (recommended on recent MicroPython)
ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ssl_ctx.verify_mode = ssl.CERT_NONE          # or load CA if you want proper verification

client = MQTTClient(
    client_id=config.MQTT_CLIENT_ID,
    server=config.MQTT_HOST,
    port=8883,                              # TLS port
    user=config.MQTT_USER or None,
    password=config.MQTT_PASSWORD or None,
    keepalive=30,
    ssl=ssl_ctx,                            # ← pass the context (preferred)
)
# Older style that still works on many firmwares:
# ssl=True

client.connect()
print("MQTT connected with TLS!")