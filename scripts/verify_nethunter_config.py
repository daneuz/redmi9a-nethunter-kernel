#!/usr/bin/env python3
"""
Post-olddefconfig Kali NetHunter Kernel Config Auditor for Xiaomi Redmi 9A (dandelion).
Ensures critical NetHunter symbols were not silently dropped by Kconfig dependency resolution.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CRITICAL_SYMBOLS: list[tuple[str, str]] = [
    ("CONFIG_SYSVIPC", "PostgreSQL / Metasploit IPC in Kali chroot"),
    ("CONFIG_POSIX_MQUEUE", "POSIX message queues for Kali services"),
    ("CONFIG_CFG80211", "Linux wireless configuration API"),
    ("CONFIG_MAC80211", "Generic IEEE 802.11 stack for external Wi-Fi"),
    ("CONFIG_MAC80211_RC_MINSTREL", "Software TX rate control for USB Wi-Fi injection"),
    ("CONFIG_USB_CONFIGFS_F_HID", "USB Arsenal BadUSB / HID Keyboard & Mouse"),
    ("CONFIG_USB_CONFIGFS_RNDIS", "USB Arsenal RNDIS Network Gadget"),
    ("CONFIG_HIDRAW", "Raw HID device access"),
    ("CONFIG_NETFILTER", "Netfilter firewall/NAT packet mangling"),
]

CRITICAL_AOSP419_STORAGE_SYMBOLS: list[tuple[str, str]] = [
    ("CONFIG_IKCONFIG_PROC", "Expose real /proc/config.gz"),
    ("CONFIG_F2FS_FS_ENCRYPTION", "F2FS file-based encryption for /data"),
    ("CONFIG_FS_ENCRYPTION_INLINE_CRYPT", "Inline encryption for Android FBE"),
    ("CONFIG_BLK_INLINE_ENCRYPTION", "Block-layer inline crypto"),
    ("CONFIG_BLK_INLINE_ENCRYPTION_FALLBACK", "Crypto API fallback for inline crypto"),
    ("CONFIG_MMC_CRYPTO", "MediaTek eMMC inline crypto"),
    ("CONFIG_MMC_CRYPTO_LEGACY", "MediaTek legacy 512B/FBE v1 eMMC crypto"),
    ("CONFIG_MICROTRUST_TEE_SUPPORT", "Beanpod Microtrust TEE for keymaster 4.0"),
    ("CONFIG_ANDROID_BINDERFS", "Android 15 BinderFS"),
    ("CONFIG_BPF_SYSCALL", "Android 15 eBPF / netd"),
]

FORBIDDEN_SYMBOLS: list[tuple[str, str]] = [
    ("CONFIG_MAC80211_HWSIM", "Built-in hwsim steals wlan0/wlan1 from real MTK Wi-Fi"),
]

RECOMMENDED_DRIVERS: list[tuple[str, str]] = [
    ("CONFIG_CFG80211_WEXT", "Wireless Extensions (iwconfig / older aircrack tools)"),
    ("CONFIG_ATH9K_HTC", "Atheros AR9271 USB Wi-Fi (TL-WN722N v1 / Alfa NHA)"),
    ("CONFIG_MT7601U", "MediaTek MT7601U USB Wi-Fi"),
    ("CONFIG_RT2800USB", "Ralink RT2800/RT3070/RT5370 USB Wi-Fi"),
    ("CONFIG_RT2800USB_RT53XX", "Ralink RT5370 sub-driver"),
    ("CONFIG_RTL8187", "Realtek RTL8187 USB Wi-Fi (Alfa AWUS036H)"),
    ("CONFIG_RTL8XXXU", "Realtek RTL8188EU/8192EU USB Wi-Fi"),
    ("CONFIG_88XXAU", "Realtek RTL8812AU/8821AU 5GHz Injection Driver"),
    ("CONFIG_BT_HCIBTUSB", "Bluetooth Arsenal External USB HCI Adapter"),
    ("CONFIG_USB_ACM", "CDC-ACM Serial (Proxmark3 / Chameleon / SDR)"),
    ("CONFIG_USB_SERIAL_CH341", "CH340/CH341 UART Bridge"),
    ("CONFIG_USB_SERIAL_CP210X", "CP210x UART Bridge"),
    ("CONFIG_USB_RTL8152", "Realtek RTL8152/8153 USB Ethernet"),
]


def parse_dot_config(config_path: Path) -> dict[str, str]:
    enabled: dict[str, str] = {}
    for raw_line in config_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            enabled[key.strip()] = val.strip()
    return enabled


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify NetHunter symbols in resolved Linux .config")
    parser.add_argument("config_file", type=Path, help="Path to resolved out/.config")
    parser.add_argument("--report", type=Path, default=None, help="Optional path to save audit report")
    parser.add_argument("--strict", action="store_true", help="Fail if any CRITICAL_SYMBOLS are missing")
    args = parser.parse_args()

    if not args.config_file.is_file():
        print(f"[ERROR] .config file not found: {args.config_file}", file=sys.stderr)
        return 2

    cfg = parse_dot_config(args.config_file)
    lines: list[str] = []
    lines.append("======================================================================")
    lines.append("  Kali NetHunter Kernel Configuration Audit — Redmi 9A (dandelion)")
    lines.append("======================================================================")
    lines.append(f"Config path : {args.config_file}")
    lines.append(f"Localversion: {cfg.get('CONFIG_LOCALVERSION', '<unset>')}")
    lines.append(f"Platform    : {cfg.get('CONFIG_MTK_PLATFORM', '<unset>')} / {cfg.get('CONFIG_ARCH_MTK_PROJECT', '<unset>')}")
    lines.append("")

    missing_critical = 0
    critical_list = list(CRITICAL_SYMBOLS)
    if "4.19" in cfg.get("CONFIG_LOCALVERSION", ""):
        critical_list.extend(CRITICAL_AOSP419_STORAGE_SYMBOLS)

    lines.append("[1] Mandatory Core NetHunter & Platform Subsystems:")
    for sym, desc in critical_list:
        val = cfg.get(sym)
        ok = val in ("y", "m")
        tag = f"OK ({val})" if ok else "MISSING"
        if not ok:
            missing_critical += 1
        lines.append(f"  [{tag:<8}] {sym:<36} — {desc}")

    for sym, desc in FORBIDDEN_SYMBOLS:
        val = cfg.get(sym)
        bad = val in ("y", "m")
        tag = "OK (off)" if not bad else f"BAD ({val})"
        if bad:
            missing_critical += 1
        lines.append(f"  [{tag:<8}] {sym:<36} — FORBIDDEN: {desc}")

    lines.append("")
    lines.append("[2] External Pentest Hardware Drivers (Wi-Fi / BT / SDR / LAN):")
    present_recommended = 0
    for sym, desc in RECOMMENDED_DRIVERS:
        val = cfg.get(sym)
        ok = val in ("y", "m")
        if ok:
            present_recommended += 1
        tag = f"OK ({val})" if ok else "OFF"
        lines.append(f"  [{tag:<8}] {sym:<36} — {desc}")

    lines.append("")
    lines.append(
        f"Summary: {len(critical_list) - missing_critical}/{len(critical_list)} critical enabled, "
        f"{present_recommended}/{len(RECOMMENDED_DRIVERS)} hardware drivers enabled."
    )

    report_text = "\n".join(lines) + "\n"
    print(report_text)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report_text, encoding="utf-8", newline="\n")

    if missing_critical and args.strict:
        print(
            f"[ERROR] {missing_critical} critical Kali NetHunter kernel option(s) missing after olddefconfig!",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
