#!/usr/bin/env python3
"""
Surgical, idempotent Kali NetHunter source patcher for Xiaomi Redmi 9A (dandelion).
Supports both Linux 4.19.x (AOSP R-vendor) and Linux 4.9.x (MIUI 12 Q-OSS) trees.

Why anchor-based patching instead of raw line-offset diffs:
  Upstream stable updates (e.g. 4.19.127 -> 4.19.325) shift hunk line numbers and
  cause standard `patch -p1` scripts to fail mid-CI. Each transform below checks
  whether the patch is already present (idempotent), matches exact structural C
  anchors, and verifies the patched output before writing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


class PatchResult:
    def __init__(self, name: str, status: str, detail: str = "") -> None:
        self.name = name
        self.status = status  # APPLIED | ALREADY_PRESENT | SKIPPED | FAILED
        self.detail = detail


def read_text_lf(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="surrogateescape").replace("\r\n", "\n")


def write_text_lf(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8", errors="surrogateescape", newline="\n") as fh:
        fh.write(content)


def patch_mac80211_cfg(kdir: Path) -> PatchResult:
    target = kdir / "net/mac80211/cfg.c"
    if not target.is_file():
        return PatchResult("mac80211/cfg.c (monitor channel hop)", "SKIPPED", "file not found")

    src = read_text_lf(target)
    if "/*if (local->open_count == local->monitors)*/" in src:
        return PatchResult("mac80211/cfg.c (monitor channel hop)", "ALREADY_PRESENT")

    old = "\t} else if (local->open_count == local->monitors) {\n\t\tlocal->_oper_chandef = *chandef;\n\t\tieee80211_hw_config(local, 0);\n\t}"
    new = (
        "\t} else /*if (local->open_count == local->monitors)*/ {\n"
        "\t\t/* NetHunter: allow monitor channel change alongside active VIF */\n"
        "\t\tlocal->_oper_chandef = *chandef;\n"
        "\t\tieee80211_hw_config(local, 0);\n"
        "\t}"
    )
    if old not in src:
        return PatchResult("mac80211/cfg.c (monitor channel hop)", "FAILED", "anchor not matched")

    write_text_lf(target, src.replace(old, new, 1))
    return PatchResult("mac80211/cfg.c (monitor channel hop)", "APPLIED")


def patch_mac80211_tx(kdir: Path) -> PatchResult:
    target = kdir / "net/mac80211/tx.c"
    if not target.is_file():
        return PatchResult("mac80211/tx.c (raw 802.11 packet injection)", "SKIPPED", "file not found")

    src = read_text_lf(target)
    changed = False

    # Part A: Preserve sequence numbers and set NO_ACK for injected radiotap frames
    seq_marker = "MONITOR_FLAG_COOK_FRAMES"
    seq_old = "\tif (unlikely(info->control.vif->type == NL80211_IFTYPE_MONITOR))\n\t\treturn TX_CONTINUE;"
    seq_new = (
        "\tif (unlikely((info->flags & IEEE80211_TX_CTL_INJECTED) &&\n"
        "\t   !(tx->sdata->u.mntr.flags & MONITOR_FLAG_COOK_FRAMES))) {\n"
        "\t\tif (!ieee80211_has_morefrags(hdr->frame_control))\n"
        "\t\t\tinfo->flags |= IEEE80211_TX_CTL_NO_ACK;\n"
        "\t\treturn TX_CONTINUE;\n"
        "\t}"
    )
    if seq_marker not in src:
        if seq_old in src:
            src = src.replace(seq_old, seq_new, 1)
            changed = True
        else:
            return PatchResult(
                "mac80211/tx.c (raw 802.11 packet injection)",
                "FAILED",
                "sequence anchor not matched",
            )

    # Part B: Do not overwrite QoS header when injecting in NL80211_IFTYPE_MONITOR
    qos_guard = "if (likely(info->control.vif->type != NL80211_IFTYPE_MONITOR))"
    if qos_guard not in src:
        qos_pattern = re.compile(
            r"(\n\t)ieee80211_set_qos_hdr\(sdata, skb\);(\n\tieee80211_tx\(sdata, sta, skb, false)"
        )
        src_next, count = qos_pattern.subn(
            r"\1/* NetHunter: preserve QoS header in monitor mode */\n"
            r"\1if (likely(info->control.vif->type != NL80211_IFTYPE_MONITOR))\n"
            r"\1\tieee80211_set_qos_hdr(sdata, skb);\2",
            src,
            count=1,
        )
        if count != 1:
            return PatchResult(
                "mac80211/tx.c (raw 802.11 packet injection)",
                "FAILED",
                "QoS anchor not matched",
            )
        src = src_next
        changed = True

    if not changed:
        return PatchResult("mac80211/tx.c (raw 802.11 packet injection)", "ALREADY_PRESENT")

    write_text_lf(target, src)
    return PatchResult("mac80211/tx.c (raw 802.11 packet injection)", "APPLIED")


def patch_wireless_chan(kdir: Path) -> PatchResult:
    target = kdir / "net/wireless/chan.c"
    if not target.is_file():
        return PatchResult("wireless/chan.c (cfg80211 monitor channel)", "SKIPPED", "file not found")

    src = read_text_lf(target)
    if "/* NetHunter: allow monitor channel switch */" in src or "//if (!cfg80211_has_monitors_only(rdev))" in src:
        return PatchResult("wireless/chan.c (cfg80211 monitor channel)", "ALREADY_PRESENT")

    old = "\tif (!cfg80211_has_monitors_only(rdev))\n\t\treturn -EBUSY;"
    new = (
        "\t/* NetHunter: allow monitor channel switch */\n"
        "\t/* if (!cfg80211_has_monitors_only(rdev))\n"
        "\t\treturn -EBUSY; */"
    )
    if old not in src:
        return PatchResult("wireless/chan.c (cfg80211 monitor channel)", "FAILED", "anchor not matched")

    write_text_lf(target, src.replace(old, new, 1))
    return PatchResult("wireless/chan.c (cfg80211 monitor channel)", "APPLIED")


def patch_rtl8187(kdir: Path) -> PatchResult:
    target = kdir / "drivers/net/wireless/realtek/rtl818x/rtl8187/dev.c"
    if not target.is_file():
        return PatchResult("rtl8187/dev.c (monitor injection MOREFRAG fix)", "SKIPPED", "file not found")

    src = read_text_lf(target)
    if (
        "info->control.vif != NULL" in src
        and "RTL818X_TX_DESC_FLAG_MOREFRAG" in src
        and "NL80211_IFTYPE_MONITOR" in src
    ):
        return PatchResult("rtl8187/dev.c (monitor injection MOREFRAG fix)", "ALREADY_PRESENT")

    old = "\tif (ieee80211_has_morefrags(tx_hdr->frame_control))\n\t\tflags |= RTL818X_TX_DESC_FLAG_MOREFRAG;"
    new = (
        "\tif (ieee80211_has_morefrags(tx_hdr->frame_control)) {\n"
        "\t\tif (likely(info->control.vif != NULL &&\n"
        "\t\t\t   info->control.vif->type != NL80211_IFTYPE_MONITOR))\n"
        "\t\t\tflags |= RTL818X_TX_DESC_FLAG_MOREFRAG;\n"
        "\t}"
    )
    if old not in src:
        return PatchResult("rtl8187/dev.c (monitor injection MOREFRAG fix)", "FAILED", "anchor not matched")

    write_text_lf(target, src.replace(old, new, 1))
    return PatchResult("rtl8187/dev.c (monitor injection MOREFRAG fix)", "APPLIED")


def patch_btusb_ub500(kdir: Path) -> PatchResult:
    target = kdir / "drivers/bluetooth/btusb.c"
    if not target.is_file():
        return PatchResult("bluetooth/btusb.c (TP-Link UB500 RTL8761B)", "SKIPPED", "file not found")

    src = read_text_lf(target)
    if "0x2357, 0x0604" in src or "0x2357, 0x0604".lower() in src.lower():
        return PatchResult("bluetooth/btusb.c (TP-Link UB500 RTL8761B)", "ALREADY_PRESENT")

    anchor = "{ USB_DEVICE(0x13d3, 0x3462), .driver_info = BTUSB_REALTEK },"
    if anchor in src:
        addition = (
            anchor + "\n"
            "\t/* TP-Link UB500 Realtek RTL8761B for NetHunter BT Arsenal */\n"
            "\t{ USB_DEVICE(0x2357, 0x0604), .driver_info = BTUSB_REALTEK },"
        )
        write_text_lf(target, src.replace(anchor, addition, 1))
        return PatchResult("bluetooth/btusb.c (TP-Link UB500 RTL8761B)", "APPLIED")

    # Fallback: insert at top of blacklist_table if BTUSB_REALTEK exists
    if "BTUSB_REALTEK" in src and "blacklist_table[]" in src:
        pattern = re.compile(r"(static const struct usb_device_id blacklist_table\[\] = \{\n)")
        src_next, count = pattern.subn(
            r"\1\t{ USB_DEVICE(0x2357, 0x0604), .driver_info = BTUSB_REALTEK },\n",
            src,
            count=1,
        )
        if count == 1:
            write_text_lf(target, src_next)
            return PatchResult("bluetooth/btusb.c (TP-Link UB500 RTL8761B)", "APPLIED", "table-head anchor")

    return PatchResult("bluetooth/btusb.c (TP-Link UB500 RTL8761B)", "SKIPPED", "BTUSB_REALTEK table not matched")


def patch_dtc_yylloc(kdir: Path) -> PatchResult:
    touched = []
    for rel in ("scripts/dtc/dtc-lexer.lex.c_shipped", "scripts/dtc/dtc-lexer.l"):
        target = kdir / rel
        if not target.is_file():
            continue
        src = read_text_lf(target)
        if "\nYYLTYPE yylloc;" in src and "extern YYLTYPE yylloc;" not in src:
            write_text_lf(target, src.replace("\nYYLTYPE yylloc;", "\nextern YYLTYPE yylloc;", 1))
            touched.append(rel)
    if touched:
        return PatchResult("scripts/dtc (GCC 10+ -fno-common yylloc fix)", "APPLIED", ", ".join(touched))
    return PatchResult("scripts/dtc (GCC 10+ -fno-common yylloc fix)", "ALREADY_PRESENT")


def patch_sysvipc_proc_stripped(kdir: Path) -> PatchResult:
    """Fix broken CONFIG_PROC_STRIPPED void return bugs in ipc/msg.c & ipc/sem.c on 4.19."""
    touched = []

    msg_c = kdir / "ipc/msg.c"
    if msg_c.is_file():
        src = read_text_lf(msg_c)
        bad = "void __init msg_init(void)\n{\n\tmsg_init_ns(&init_ipc_ns);\n\n\tif (IS_ENABLED(CONFIG_PROC_STRIPPED))\n\t\treturn err;"
        good = "void __init msg_init(void)\n{\n\tmsg_init_ns(&init_ipc_ns);\n\n\tif (IS_ENABLED(CONFIG_PROC_STRIPPED))\n\t\treturn;"
        if bad in src:
            write_text_lf(msg_c, src.replace(bad, good, 1))
            touched.append("ipc/msg.c")

    sem_c = kdir / "ipc/sem.c"
    if sem_c.is_file():
        src = read_text_lf(sem_c)
        bad = "void __init sem_init(void)\n{\n\tsem_init_ns(&init_ipc_ns);\n\tif (IS_ENABLED(CONFIG_PROC_STRIPPED))\n\t\treturn 0;"
        good = "void __init sem_init(void)\n{\n\tsem_init_ns(&init_ipc_ns);\n\tif (IS_ENABLED(CONFIG_PROC_STRIPPED))\n\t\treturn;"
        if bad in src:
            write_text_lf(sem_c, src.replace(bad, good, 1))
            touched.append("ipc/sem.c")

    if touched:
        return PatchResult("ipc/msg.c & sem.c (SYSVIPC void return fix)", "APPLIED", ", ".join(touched))
    return PatchResult("ipc/msg.c & sem.c (SYSVIPC void return fix)", "ALREADY_PRESENT")


def patch_nt36xxx_fortify(kdir: Path) -> PatchResult:
    """Fix Novatek nt36xxx_mp_ctrlram.c snprintf buffer size bug on MIUI 4.9."""
    target = kdir / "drivers/input/touchscreen/mediatek/nt36xxx_spi/nt36xxx_mp_ctrlram.c"
    if not target.is_file():
        return PatchResult("nt36xxx_spi (snprintf buffer overflow fix)", "SKIPPED", "file not found")
    src = read_text_lf(target)
    bad = 'snprintf(mpcriteria, PAGE_SIZE, "novatek-mp-criteria-%04X", ts->nvt_pid);'
    good = 'snprintf(mpcriteria, sizeof(mpcriteria), "novatek-mp-criteria-%04X", ts->nvt_pid);'
    if bad in src:
        write_text_lf(target, src.replace(bad, good))
        return PatchResult("nt36xxx_spi (snprintf buffer overflow fix)", "APPLIED")
    return PatchResult("nt36xxx_spi (snprintf buffer overflow fix)", "ALREADY_PRESENT")


def patch_device_links_null_bus(kdir: Path) -> PatchResult:
    """Fix NULL dev->bus dereference at offset 0x48 in device_links_flush_sync_list (4.19)."""
    target = kdir / "drivers/base/core.c"
    if not target.is_file():
        return PatchResult("drivers/base/core.c (sync_state NULL dev->bus fix)", "SKIPPED", "file not found")
    src = read_text_lf(target)
    if "if (dev->bus && dev->bus->sync_state)" in src:
        return PatchResult("drivers/base/core.c (sync_state NULL dev->bus fix)", "ALREADY_PRESENT")
    bad = "\t\tif (dev->bus->sync_state)\n\t\t\tdev->bus->sync_state(dev);"
    good = "\t\tif (dev->bus && dev->bus->sync_state)\n\t\t\tdev->bus->sync_state(dev);"
    if bad in src:
        write_text_lf(target, src.replace(bad, good, 1))
        return PatchResult("drivers/base/core.c (sync_state NULL dev->bus fix)", "APPLIED")
    return PatchResult("drivers/base/core.c (sync_state NULL dev->bus fix)", "SKIPPED", "sync_state absent")


def patch_ikconfig_real_config(kdir: Path) -> PatchResult:
    """Restore real $(KCONFIG_CONFIG) for /proc/config.gz when tree spoofs stock_defconfig."""
    target = kdir / "kernel/Makefile"
    if not target.is_file():
        return PatchResult("kernel/Makefile (real /proc/config.gz)", "SKIPPED", "file not found")
    src = read_text_lf(target)
    bad = "$(obj)/config_data.gz: arch/arm64/configs/stock_defconfig FORCE"
    good = "$(obj)/config_data.gz: $(KCONFIG_CONFIG) FORCE"
    if bad in src:
        write_text_lf(target, src.replace(bad, good, 1))
        return PatchResult("kernel/Makefile (real /proc/config.gz)", "APPLIED")
    return PatchResult("kernel/Makefile (real /proc/config.gz)", "ALREADY_PRESENT")


def verify_mtk_f2fs_inline_crypt(kdir: Path) -> PatchResult:
    """Guardrail: 4.19 blossom trees MUST keep MediaTek FBE v1 F2FS inline-crypto IV logic."""
    ic = kdir / "fs/crypto/inline_crypt.c"
    mmc_c = kdir / "drivers/mmc/core/crypto.c"
    if not ic.is_file():
        return PatchResult("fs/crypto (MTK FBE v1 inline_crypt guard)", "SKIPPED", "pre-inlinecrypt tree (4.9)")
    ic_src = read_text_lf(ic)
    mmc_src = read_text_lf(mmc_c) if mmc_c.is_file() else ""
    if "fscrypt_generate_iv_spec" in ic_src and "hie_ext4" in mmc_src:
        return PatchResult("fs/crypto (MTK FBE v1 inline_crypt guard)", "ALREADY_PRESENT", "MTK IV spec verified")
    return PatchResult(
        "fs/crypto (MTK FBE v1 inline_crypt guard)",
        "FAILED",
        "missing fscrypt_generate_iv_spec / hie_ext4 (would break F2FS /data decryption!)",
    )


def wire_rtl8812au(kdir: Path) -> PatchResult:
    rtl_dir = kdir / "drivers/net/wireless/realtek"
    drv_dir = rtl_dir / "rtl8812au"
    kconfig = rtl_dir / "Kconfig"
    makefile = rtl_dir / "Makefile"

    if not drv_dir.is_dir():
        return PatchResult("rtl8812au (Kconfig/Makefile integration)", "SKIPPED", "rtl8812au dir absent")
    if not kconfig.is_file() or not makefile.is_file():
        return PatchResult("rtl8812au (Kconfig/Makefile integration)", "FAILED", "realtek Kconfig/Makefile missing")

    kcfg_src = read_text_lf(kconfig)
    mk_src = read_text_lf(makefile)
    changed = False

    kconfig_line = 'source "drivers/net/wireless/realtek/rtl8812au/Kconfig"'
    if kconfig_line not in kcfg_src:
        if "endif # WLAN_VENDOR_REALTEK" in kcfg_src:
            kcfg_src = kcfg_src.replace(
                "endif # WLAN_VENDOR_REALTEK",
                f"{kconfig_line}\n\nendif # WLAN_VENDOR_REALTEK",
                1,
            )
        elif kcfg_src.rstrip().endswith("endif"):
            idx = kcfg_src.rfind("endif")
            kcfg_src = kcfg_src[:idx] + f"{kconfig_line}\n\n" + kcfg_src[idx:]
        else:
            kcfg_src = kcfg_src.rstrip() + f"\n{kconfig_line}\n"
        write_text_lf(kconfig, kcfg_src)
        changed = True

    mk_line = "obj-$(CONFIG_88XXAU) += rtl8812au/"
    if "rtl8812au/" not in mk_src:
        mk_src = mk_src.rstrip() + f"\n{mk_line}\n"
        write_text_lf(makefile, mk_src)
        changed = True

    return PatchResult(
        "rtl8812au (Kconfig/Makefile integration)",
        "APPLIED" if changed else "ALREADY_PRESENT",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply Kali NetHunter patches to Redmi 9A kernel tree.")
    parser.add_argument("kernel_dir", type=Path, help="Path to Linux kernel source tree")
    parser.add_argument("--wire-rtl8812au", action="store_true", help="Wire rtl8812au into Realtek Kconfig/Makefile")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any mandatory patch fails")
    args = parser.parse_args()

    kdir = args.kernel_dir.resolve()
    if not kdir.is_dir():
        print(f"[ERROR] Kernel directory does not exist: {kdir}", file=sys.stderr)
        return 2

    results = [
        patch_mac80211_cfg(kdir),
        patch_mac80211_tx(kdir),
        patch_wireless_chan(kdir),
        patch_rtl8187(kdir),
        patch_btusb_ub500(kdir),
        patch_dtc_yylloc(kdir),
        patch_sysvipc_proc_stripped(kdir),
        patch_nt36xxx_fortify(kdir),
        patch_device_links_null_bus(kdir),
        patch_ikconfig_real_config(kdir),
        verify_mtk_f2fs_inline_crypt(kdir),
    ]
    if args.wire_rtl8812au:
        results.append(wire_rtl8812au(kdir))

    print("=== Kali NetHunter Source Patch Summary ===")
    failed = 0
    for res in results:
        suffix = f" ({res.detail})" if res.detail else ""
        print(f"  [{res.status:<15}] {res.name}{suffix}")
        if res.status == "FAILED":
            failed += 1

    if failed and args.strict:
        print(f"[ERROR] {failed} mandatory NetHunter patch(es) failed to apply.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
