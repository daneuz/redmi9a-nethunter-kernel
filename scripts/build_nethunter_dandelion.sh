#!/usr/bin/env bash
# ==============================================================================
# Automated Kali NetHunter Kernel Builder for Xiaomi Redmi 9A (dandelion)
# Supports:
#   - ROM_TARGET=aosp-4.19  (Default: Android 11–16 64-bit Custom ROMs, 4.19.325)
#   - ROM_TARGET=miui-4.9   (Stock MIUI 12 Android 10, 4.9.y)
# Optional:
#   - ENABLE_KSU=true|false (Integrate backslashxx/KernelSU backport)
#   - ENABLE_RTL8812AU=true|false (Integrate aircrack-ng/rtl8812au v5.6.4.2)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

ROM_TARGET="${ROM_TARGET:-aosp-4.19}"
ENABLE_KSU="${ENABLE_KSU:-false}"
ENABLE_RTL8812AU="${ENABLE_RTL8812AU:-false}"
WORK_DIR="${WORK_DIR:-${HOME}/nh-dandelion-build}"
DIST_DIR="${DIST_DIR:-${ROOT_DIR}/dist}"
JOBS="${JOBS:-$(nproc)}"
DATE_TAG="$(date -u +%Y%m%d-%H%M)"

echo "======================================================================"
echo "  Kali NetHunter Kernel Builder — Xiaomi Redmi 9A (dandelion / MT6765)"
echo "  Profile       : ${ROM_TARGET}"
echo "  KernelSU      : ${ENABLE_KSU}"
echo "  RTL8812AU OOT : ${ENABLE_RTL8812AU}"
echo "  Work Dir (ext4): ${WORK_DIR}"
echo "  Output Dir    : ${DIST_DIR}"
echo "  Parallel Jobs : ${JOBS}"
echo "======================================================================"

# Guard against building inside case-insensitive Windows NTFS (/mnt/c, /mnt/d)
mkdir -p "${WORK_DIR}" "${DIST_DIR}"
probe_a="${WORK_DIR}/.case_probe_UPPER"
probe_b="${WORK_DIR}/.case_probe_upper"
rm -f "${probe_a}" "${probe_b}"
touch "${probe_a}"
if [ -e "${probe_b}" ]; then
  rm -f "${probe_a}"
  echo "[ERROR] WORK_DIR (${WORK_DIR}) is on a case-insensitive filesystem (e.g. NTFS /mnt/c)." >&2
  echo "        Linux netfilter headers (xt_MARK.h vs xt_mark.h) require case-sensitive ext4." >&2
  echo "        Set WORK_DIR=\$HOME/nh-dandelion-build inside Linux/WSL2." >&2
  exit 1
fi
rm -f "${probe_a}"

KSRC_DIR="${WORK_DIR}/kernel-${ROM_TARGET}"
OUT_DIR="${WORK_DIR}/out-${ROM_TARGET}"
TC_DIR="${WORK_DIR}/toolchains"
AK3_DIR="${WORK_DIR}/AnyKernel3"
mkdir -p "${TC_DIR}"

# ------------------------------------------------------------------------------
# 1. Fetch Kernel Source & Toolchain by Profile
# ------------------------------------------------------------------------------
if [[ "${ROM_TARGET}" == "aosp-4.19" ]]; then
  # LineageOS 22.2 (Android 15) MediaTek MT6765/blossom kernel (4.19.275)
  # Preserves MediaTek F2FS FBE v1 inline-crypto IV logic (fscrypt_generate_iv_spec / hie_ext4)
  KERNEL_REPO="https://github.com/duhenduhen/android_kernel_xiaomi_mt6765.git"
  KERNEL_BRANCH="lineage-22.2"
  BASE_DEFCONFIG="blossom_defconfig"
  TARGET_IMAGE="Image.gz"
  LOCALVER="-NetHunter-Dandelion-4.19"

  if [ ! -d "${KSRC_DIR}/.git" ]; then
    echo "[1/6] Cloning LineageOS 22.2 Blossom 4.19.275 source (${KERNEL_BRANCH})..."
    git clone --depth=1 --branch "${KERNEL_BRANCH}" "${KERNEL_REPO}" "${KSRC_DIR}"
  else
    echo "[1/6] Reusing existing kernel source at ${KSRC_DIR}"
  fi

  MAKE_FLAGS=(
    "ARCH=arm64"
    "SUBARCH=arm64"
    "O=${OUT_DIR}"
    "CC=clang"
    "CROSS_COMPILE=aarch64-linux-gnu-"
    "LD=ld.lld"
    "NM=llvm-nm"
    "AR=llvm-ar"
    "OBJCOPY=llvm-objcopy"
    "OBJDUMP=llvm-objdump"
    "STRIP=llvm-strip"
    "HOSTCFLAGS=-fcommon"
  )

elif [[ "${ROM_TARGET}" == "miui-4.9" ]]; then
  KERNEL_REPO="https://github.com/dandelion64-Archives/android_kernel_xiaomi_dandelion.git"
  KERNEL_BRANCH="android-10.0"
  BASE_DEFCONFIG="dandelion_defconfig"
  TARGET_IMAGE="Image.gz-dtb"
  LOCALVER="-NetHunter-Dandelion-MIUI"

  if [ ! -d "${KSRC_DIR}/.git" ]; then
    echo "[1/6] Cloning Redmi 9A Stock MIUI 12 (4.9.y) source (${KERNEL_BRANCH})..."
    git clone --depth=1 --branch "${KERNEL_BRANCH}" "${KERNEL_REPO}" "${KSRC_DIR}"
  else
    echo "[1/6] Reusing existing kernel source at ${KSRC_DIR}"
  fi

  # Fetch Kali's prebuilt Clang 10 + GCC 4.9 Android cross-binutils for legacy 4.9
  if [ ! -d "${TC_DIR}/clang-10" ]; then
    echo "[1b/6] Downloading Kali NetHunter prebuilt Clang 10.0.4 for Linux 4.9..."
    mkdir -p "${TC_DIR}/clang-10"
    curl -fSL "https://kali.download/nethunter-images/toolchains/google_clang-10.0.4.tar.xz" \
      | tar -xJ -C "${TC_DIR}/clang-10" --strip-components=1
  fi
  if [ ! -d "${TC_DIR}/gcc-arm64" ]; then
    echo "[1c/6] Downloading Kali NetHunter prebuilt aarch64-linux-android-4.9..."
    mkdir -p "${TC_DIR}/gcc-arm64"
    curl -fSL "https://kali.download/nethunter-images/toolchains/google_aarch64-4.9.tar.xz" \
      | tar -xJ -C "${TC_DIR}/gcc-arm64" --strip-components=1
  fi
  if [ ! -d "${TC_DIR}/gcc-arm32" ]; then
    echo "[1d/6] Downloading Kali NetHunter prebuilt arm-linux-androideabi-4.9 (compat vDSO)..."
    mkdir -p "${TC_DIR}/gcc-arm32"
    curl -fSL "https://kali.download/nethunter-images/toolchains/google_armhf-4.9.tar.xz" \
      | tar -xJ -C "${TC_DIR}/gcc-arm32" --strip-components=1
  fi

  export PATH="${TC_DIR}/clang-10/bin:${TC_DIR}/gcc-arm64/bin:${TC_DIR}/gcc-arm32/bin:${PATH}"
  export LD_LIBRARY_PATH="${TC_DIR}/clang-10/lib64:${LD_LIBRARY_PATH:-}"

  # Strip hardcoded subdirectory -Werror in legacy MediaTek 4.9 vendor drivers
  find "${KSRC_DIR}/drivers" -name "Makefile*" -type f -exec sed -i 's/-Werror\b/-Wno-error/g' {} +

  MAKE_FLAGS=(
    "ARCH=arm64"
    "SUBARCH=arm64"
    "O=${OUT_DIR}"
    "CC=clang"
    "HOSTCC=gcc"
    "HOSTCXX=g++"
    "CLANG_TRIPLE=aarch64-linux-gnu-"
    "CROSS_COMPILE=aarch64-linux-android-"
    "CROSS_COMPILE_ARM32=arm-linux-androideabi-"
    "HOSTCFLAGS=-fcommon"
  )
else
  echo "[ERROR] Unsupported ROM_TARGET='${ROM_TARGET}'. Choose 'aosp-4.19' or 'miui-4.9'." >&2
  exit 1
fi

# ------------------------------------------------------------------------------
# 2. Optional Integrations: RTL8812AU & KernelSU
# ------------------------------------------------------------------------------
PATCH_EXTRA_ARGS=()
if [[ "${ENABLE_RTL8812AU}" == "true" ]]; then
  RTL_DST="${KSRC_DIR}/drivers/net/wireless/realtek/rtl8812au"
  if [ ! -d "${RTL_DST}" ]; then
    echo "[2a/6] Fetching aircrack-ng/rtl8812au (v5.6.4.2)..."
    git clone --depth=1 --branch v5.6.4.2 https://github.com/aircrack-ng/rtl8812au.git "${RTL_DST}"
    rm -rf "${RTL_DST}/.git"
    # Switch Makefile platform from x86 PC to generic ARM64 little-endian
    sed -i 's/CONFIG_PLATFORM_I386_PC = y/CONFIG_PLATFORM_I386_PC = n/' "${RTL_DST}/Makefile"
    sed -i 's/CONFIG_PLATFORM_ARM_NV_NANO = n/CONFIG_PLATFORM_ARM_NV_NANO = y/' "${RTL_DST}/Makefile" || true
  fi
  PATCH_EXTRA_ARGS+=("--wire-rtl8812au")
fi

if [[ "${ENABLE_KSU}" == "true" ]]; then
  echo "[2b/6] Integrating backslashxx/KernelSU backport..."
  (
    cd "${KSRC_DIR}"
    if [ ! -d "KernelSU" ]; then
      curl -LSs "https://raw.githubusercontent.com/backslashxx/KernelSU/refs/heads/master/kernel/setup.sh" | bash -
    fi
  )
  LOCALVER="${LOCALVER}-KSU"
fi

# ------------------------------------------------------------------------------
# 3. Apply Surgical Kali NetHunter Source Patches
# ------------------------------------------------------------------------------
echo "[3/6] Applying Kali NetHunter injection, monitor-channel & BT patches..."
python3 "${ROOT_DIR}/scripts/apply_nethunter_patches.py" "${KSRC_DIR}" --strict "${PATCH_EXTRA_ARGS[@]}"

# ------------------------------------------------------------------------------
# 4. Generate Base Defconfig & Merge Kali NetHunter Config Fragment
# ------------------------------------------------------------------------------
echo "[4/6] Configuring kernel (${BASE_DEFCONFIG} + nethunter_dandelion.fragment)..."
rm -rf "${OUT_DIR}"
mkdir -p "${OUT_DIR}"

make -C "${KSRC_DIR}" "${MAKE_FLAGS[@]}" "${BASE_DEFCONFIG}"

FRAGMENT_TMP="${WORK_DIR}/nethunter_merged.fragment"
cp "${ROOT_DIR}/configs/nethunter_dandelion.fragment" "${FRAGMENT_TMP}"
if [[ "${ROM_TARGET}" == "aosp-4.19" ]]; then
  # Disable LTO_CLANG / DCE / Polly on Clang 18 to avoid symbol stripping & cmdq miscompilation,
  # and guarantee MediaTek FBE v1 F2FS inline-crypto + Beanpod TEE + F2FS stock version reporting.
  cat >> "${FRAGMENT_TMP}" <<'EOF'
CONFIG_LTO_NONE=y
# CONFIG_LTO_CLANG is not set
# CONFIG_LD_DEAD_CODE_DATA_ELIMINATION is not set
# CONFIG_POLLY_CLANG is not set
# CONFIG_LLVM_POLLY is not set
CONFIG_FS_ENCRYPTION=y
CONFIG_FS_ENCRYPTION_ALGS=y
CONFIG_FS_ENCRYPTION_INLINE_CRYPT=y
CONFIG_F2FS_FS_ENCRYPTION=y
CONFIG_EXT4_FS_ENCRYPTION=y
CONFIG_BLK_INLINE_ENCRYPTION=y
CONFIG_BLK_INLINE_ENCRYPTION_FALLBACK=y
CONFIG_MMC_CRYPTO=y
CONFIG_MMC_CRYPTO_LEGACY=y
CONFIG_DM_DEFAULT_KEY=y
CONFIG_MICROTRUST_TEE_SUPPORT=y
CONFIG_F2FS_REPORT_FAKE_KERNEL_VERSION=y
CONFIG_F2FS_FAKE_KERNEL_RELEASE="4.19.127-perf-g7288046673d5"
CONFIG_F2FS_FAKE_KERNEL_VERSION="#1 SMP PREEMPT Fri Jul 8 19:22:39 CST 2022"
EOF
elif [[ "${ROM_TARGET}" == "miui-4.9" ]]; then
  # Xiaomi's 4.9 u_ether.h omits no_skb_reserve for f_ncm; RNDIS & ECM work cleanly
  sed -i '/^CONFIG_USB_CONFIGFS_NCM=y$/d' "${FRAGMENT_TMP}"
  echo "# CONFIG_USB_CONFIGFS_NCM is not set" >> "${FRAGMENT_TMP}"
fi
echo "CONFIG_LOCALVERSION=\"${LOCALVER}\"" >> "${FRAGMENT_TMP}"
echo "# CONFIG_LOCALVERSION_AUTO is not set" >> "${FRAGMENT_TMP}"

if [[ "${ENABLE_RTL8812AU}" == "true" ]]; then
  cat >> "${FRAGMENT_TMP}" <<'EOF'
CONFIG_88XXAU=y
CONFIG_88XXAU_AP_MODE=y
EOF
fi

if [[ "${ENABLE_KSU}" == "true" ]]; then
  cat >> "${FRAGMENT_TMP}" <<'EOF'
CONFIG_KSU=y
EOF
fi

if [ -x "${KSRC_DIR}/scripts/kconfig/merge_config.sh" ]; then
  (
    cd "${KSRC_DIR}"
    ARCH=arm64 ./scripts/kconfig/merge_config.sh -m -O "${OUT_DIR}" \
      "${OUT_DIR}/.config" "${FRAGMENT_TMP}"
  )
else
  cat "${FRAGMENT_TMP}" >> "${OUT_DIR}/.config"
fi

make -C "${KSRC_DIR}" "${MAKE_FLAGS[@]}" olddefconfig

python3 "${ROOT_DIR}/scripts/verify_nethunter_config.py" \
  "${OUT_DIR}/.config" \
  --report "${DIST_DIR}/nethunter-config-audit-${ROM_TARGET}.txt" \
  --strict

# ------------------------------------------------------------------------------
# 5. Compile Kernel Image (& Modules if enabled)
# ------------------------------------------------------------------------------
echo "[5/6] Compiling ${TARGET_IMAGE} using ${JOBS} threads..."
if [[ "${ROM_TARGET}" == "aosp-4.19" ]]; then
  # Keep implicit-function-declaration as error on 4.19 to prevent 64-bit pointer truncation
  KCFLAGS_EXTRA="-Wno-error -Werror=implicit-function-declaration"
else
  KCFLAGS_EXTRA="-Wno-error -Wno-error=implicit-function-declaration -Wno-error=incompatible-pointer-types"
fi
make -C "${KSRC_DIR}" -j"${JOBS}" "${MAKE_FLAGS[@]}" \
  KCFLAGS="${KCFLAGS_EXTRA}" \
  "${TARGET_IMAGE}"

BUILT_IMAGE="${OUT_DIR}/arch/arm64/boot/${TARGET_IMAGE}"
if [ ! -f "${BUILT_IMAGE}" ]; then
  echo "[ERROR] Expected kernel image was not produced: ${BUILT_IMAGE}" >&2
  exit 1
fi
ls -lh "${BUILT_IMAGE}"

# ------------------------------------------------------------------------------
# 6. Package Flashable AnyKernel3 Archive + Artifacts
# ------------------------------------------------------------------------------
echo "[6/6] Packaging flashable AnyKernel3 ZIP for Redmi 9A (dandelion)..."
rm -rf "${AK3_DIR}"
git clone --depth=1 https://github.com/osm0sis/AnyKernel3.git "${AK3_DIR}"
rm -rf "${AK3_DIR}/.git" "${AK3_DIR}/.github" "${AK3_DIR}/README.md"

cp "${ROOT_DIR}/anykernel3_template/anykernel.sh" "${AK3_DIR}/anykernel.sh"
sed -i 's/\r$//' "${AK3_DIR}/anykernel.sh"
sed -i "s|kernel.string=.*|kernel.string=Kali NetHunter (${ROM_TARGET}) for Xiaomi Redmi 9A (dandelion)|" "${AK3_DIR}/anykernel.sh"

cp "${BUILT_IMAGE}" "${AK3_DIR}/${TARGET_IMAGE}"

ZIP_NAME="Kali-NetHunter-Redmi9A-dandelion-${ROM_TARGET}-${DATE_TAG}.zip"
(
  cd "${AK3_DIR}"
  zip -r9 "${DIST_DIR}/${ZIP_NAME}" . -x "*.git*"
)

cp -f "${BUILT_IMAGE}" "${DIST_DIR}/${TARGET_IMAGE}-${ROM_TARGET}"
cp -f "${OUT_DIR}/.config" "${DIST_DIR}/kernel-config-${ROM_TARGET}.txt"
if [ -f "${KSRC_DIR}/build-tools/pack_boot.py" ]; then
  cp -f "${KSRC_DIR}/build-tools/pack_boot.py" "${DIST_DIR}/pack_boot.py"
fi

(
  cd "${DIST_DIR}"
  sha256sum "${ZIP_NAME}" "${TARGET_IMAGE}-${ROM_TARGET}" > "SHA256SUMS-${ROM_TARGET}.txt"
)

echo "======================================================================"
echo "  BUILD COMPLETE!"
echo "  Flashable ZIP : ${DIST_DIR}/${ZIP_NAME}"
echo "  Raw Kernel    : ${DIST_DIR}/${TARGET_IMAGE}-${ROM_TARGET}"
echo "  Config Audit  : ${DIST_DIR}/nethunter-config-audit-${ROM_TARGET}.txt"
echo "  Checksums     : ${DIST_DIR}/SHA256SUMS-${ROM_TARGET}.txt"
echo "======================================================================"
