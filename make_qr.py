#!/usr/bin/env python3
"""
產生 QR code 圖片。

用法:

    python make_qr.py https://fclu21.github.io/karaoke/
    python make_qr.py https://fclu21.github.io/karaoke/ -o qr.png

安裝:  pip install "qrcode[pil]"
"""
import argparse
import sys

try:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M
except ImportError:
    sys.exit('請先安裝: pip install "qrcode[pil]"')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("-o", "--output", default="qr.png")
    args = ap.parse_args()

    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=20, border=4)
    qr.add_data(args.url)
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(args.output)
    print(f"完成: {args.output} → {args.url}")


if __name__ == "__main__":
    main()
