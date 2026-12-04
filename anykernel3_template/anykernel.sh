# AnyKernel3 Ramdisk Mod Script
# osm0sis @ xda-developers
# Configured for Kali NetHunter on Xiaomi Redmi 9A (dandelion / blossom, MT6765)

### AnyKernel setup
# global properties
properties() { '
kernel.string=Kali NetHunter Kernel for Xiaomi Redmi 9A (dandelion)
do.devicecheck=1
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=0
device.name1=dandelion
device.name2=dandelion_id2
device.name3=blossom
device.name4=angelica
device.name5=angelican
device.name6=dandelion_global
supported.versions=
supported.patchlevels=
'; } # end properties

### AnyKernel install
## boot files attributes
boot_attributes() {
  set_perm_recursive 0 0 755 644 $RAMDISK/*;
  set_perm_recursive 0 0 750 750 $RAMDISK/init* $RAMDISK/sbin;
} # end attributes

# boot shell variables (Redmi 9A uses non-A/B MediaTek boot partition)
BLOCK=/dev/block/by-name/boot;
if [ ! -e "$BLOCK" ] && [ -e "/dev/block/platform/bootdevice/by-name/boot" ]; then
  BLOCK=/dev/block/platform/bootdevice/by-name/boot;
elif [ ! -e "$BLOCK" ]; then
  BLOCK=auto;
fi
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;
PATCH_VBMETA_FLAG=auto;

# import functions/variables and setup patching - see for reference (DO NOT REMOVE)
. tools/ak3-core.sh;

# boot install (split_boot + flash_boot preserves Magisk ramdisk & existing DTB)
split_boot;
flash_boot;
## end boot install
