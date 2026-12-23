"""Phân tích file bắt gói USB (.pcapng) lúc driver AULA upload ảnh/GIF.

Cách dùng:
  python tools/analyze_capture.py capture.pcapng [--gif anh_da_upload.gif] [--vid 0C45]

Cần cài Wireshark (có tshark.exe) + USBPcap. Kết quả lưu ra <capture>_report.txt;
gửi file report đó để điền giao thức vào aula_gif/protocol_s75.py.
"""

from __future__ import annotations

import argparse
import collections
import shutil
import subprocess
import sys
from pathlib import Path

TSHARK_PATHS = [r"C:\Program Files\Wireshark\tshark.exe", r"C:\Program Files (x86)\Wireshark\tshark.exe"]
FIELDS = ["frame.number", "frame.time_relative", "usb.src", "usb.dst", "usb.transfer_type",
          "usb.endpoint_address", "usb.setup.bRequest", "usb.setup.wValue",
          "usbhid.data", "usb.capdata", "usb.data_fragment"]


def find_tshark() -> str:
    exe = shutil.which("tshark") or next((p for p in TSHARK_PATHS if Path(p).exists()), None)
    if not exe:
        sys.exit("Không tìm thấy tshark.exe. Hãy cài Wireshark (chọn kèm USBPcap).")
    return exe


def read_packets(pcap: Path) -> list[dict]:
    cmd = [find_tshark(), "-r", str(pcap), "-T", "fields", "-E", "separator=\t", "-E", "occurrence=f"]
    for f in FIELDS:
        cmd += ["-e", f]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    pkts = []
    for line in out.splitlines():
        cols = (line.split("\t") + [""] * len(FIELDS))[:len(FIELDS)]
        row = dict(zip(FIELDS, cols))
        hexdata = row["usbhid.data"] or row["usb.capdata"] or row["usb.data_fragment"]
        if not hexdata:
            continue
        row["data"] = bytes.fromhex(hexdata.replace(":", ""))
        row["out"] = row["usb.src"] == "host"
        pkts.append(row)
    return pkts


def hexs(b: bytes, n: int = 32) -> str:
    s = b[:n].hex(" ")
    return s + (" ..." if len(b) > n else "")


def analyze(pkts: list[dict], gif: Path | None, vid_hint: str | None) -> str:
    rep: list[str] = []
    outs = [p for p in pkts if p["out"]]
    ins = [p for p in pkts if not p["out"]]
    rep.append(f"Tổng gói có dữ liệu: {len(pkts)} (host->phím: {len(outs)}, phím->host: {len(ins)})")

    by_dev = collections.Counter(p["usb.dst"] for p in outs)
    rep.append("\nGói gửi đi theo thiết bị đích (thiết bị nhận nhiều nhất thường là bàn phím):")
    for dev, n in by_dev.most_common(8):
        rep.append(f"  {dev}: {n} gói")
    if not by_dev:
        return "\n".join(rep + ["\nKhông có gói host->thiết bị. Kiểm tra lại đã chọn đúng USBPcap interface."])
    target = by_dev.most_common(1)[0][0]
    outs = [p for p in outs if p["usb.dst"] == target]
    ins = [p for p in ins if p["usb.src"] == target]

    kinds = collections.Counter(
        (p["usb.transfer_type"], p["usb.endpoint_address"], p["usb.setup.bRequest"], len(p["data"]))
        for p in outs)
    rep.append(f"\nThiết bị {target} - loại gói gửi đi (transfer_type, endpoint, bRequest, độ dài): số lượng")
    for k, n in kinds.most_common(10):
        rep.append(f"  {k}: {n}")
    rep.append("  (transfer_type 0x02 = control/SET_REPORT, 0x01 = interrupt)")

    # header lặp lại
    lens = collections.Counter(len(p["data"]) for p in outs)
    main_len = lens.most_common(1)[0][0]
    bulk = [p["data"] for p in outs if len(p["data"]) == main_len]
    rep.append(f"\nĐộ dài gói phổ biến nhất: {main_len} byte ({len(bulk)} gói)")
    const = []
    for i in range(min(16, main_len)):
        vals = {b[i] for b in bulk}
        const.append(f"{bulk[0][i]:02x}" if len(vals) == 1 else "??")
    rep.append(f"Byte cố định ở 16 byte đầu (?? = thay đổi): {' '.join(const)}")

    # tìm bộ đếm tăng dần
    for i in range(min(12, main_len - 1)):
        seq8 = [b[i] for b in bulk[:50]]
        seq16 = [b[i] | (b[i + 1] << 8) for b in bulk[:50]]
        if len(set(seq8)) > 5 and all((y - x) % 256 == 1 for x, y in zip(seq8, seq8[1:])):
            rep.append(f"Bộ đếm 8-bit tăng dần ở byte {i}")
        elif len(set(seq16)) > 5 and all(y - x == 1 for x, y in zip(seq16, seq16[1:])):
            rep.append(f"Bộ đếm 16-bit LE tăng dần ở byte {i}-{i + 1}")

    total = sum(len(p["data"]) for p in outs)
    rep.append(f"\nTổng dữ liệu gửi xuống: {total} byte ({total / 1024:.1f} KB)")
    if len(outs) > 1:
        t0, t1 = float(outs[0]["frame.time_relative"]), float(outs[-1]["frame.time_relative"])
        if t1 > t0:
            rep.append(f"Thời gian upload: {t1 - t0:.2f} s  (~{total / 1024 / (t1 - t0):.1f} KB/s)")

    blob = b"".join(p["data"] for p in outs)
    pos = blob.find(b"GIF8")
    rep.append("\nTìm chữ ký GIF trong dữ liệu: " + (
        f"CÓ ở offset {pos} -> driver gửi NGUYÊN FILE GIF" if pos >= 0 else
        "không có -> driver nhiều khả năng gửi khung hình thô (RGB565?)"))
    if gif and gif.exists():
        from PIL import Image
        with Image.open(gif) as im:
            n = getattr(im, "n_frames", 1)
            w, h = im.size
        raw = w * h * 2 * n
        rep.append(f"GIF tham chiếu: {w}x{h}, {n} khung, {gif.stat().st_size} byte. "
                   f"Nếu là RGB565 thô sẽ cần ~{raw} byte; dữ liệu thực tế {total} byte "
                   f"(tỉ lệ {total / raw:.2f}).")
        if gif.read_bytes()[:64] in blob:
            rep.append("64 byte đầu của file GIF xuất hiện nguyên vẹn trong dữ liệu gửi đi.")

    rep.append("\n30 gói gửi đi đầu tiên:")
    for p in outs[:30]:
        rep.append(f"  #{p['frame.number']:>6} t={float(p['frame.time_relative']):8.3f} "
                   f"type={p['usb.transfer_type']} ep={p['usb.endpoint_address']} "
                   f"len={len(p['data']):4} | {hexs(p['data'])}")
    rep.append("\n10 gói gửi đi cuối cùng:")
    for p in outs[-10:]:
        rep.append(f"  #{p['frame.number']:>6} len={len(p['data']):4} | {hexs(p['data'])}")
    rep.append("\n15 gói phản hồi từ phím đầu tiên:")
    for p in ins[:15]:
        rep.append(f"  #{p['frame.number']:>6} len={len(p['data']):4} | {hexs(p['data'])}")
    if vid_hint:
        rep.append(f"\n(VID gợi ý: {vid_hint})")
    return "\n".join(rep)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pcap", type=Path)
    ap.add_argument("--gif", type=Path, help="file GIF/ảnh đã upload bằng driver lúc bắt gói")
    ap.add_argument("--vid", help="VID bàn phím (hex), chỉ để ghi chú")
    args = ap.parse_args()
    report = analyze(read_packets(args.pcap), args.gif, args.vid)
    out = args.pcap.with_name(args.pcap.stem + "_report.txt")
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n=> Đã lưu báo cáo: {out}")


if __name__ == "__main__":
    main()
