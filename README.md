# Kali NetHunter Kernel Builder — Xiaomi Redmi 9A (`dandelion` / MT6765)

Готовый автоматизированный проект сборки кастомного ядра **Kali NetHunter** и упаковки в прошиваемый архив **AnyKernel3 (`.zip`)** специально под **Xiaomi Redmi 9A / 9AT / 9i** (кодовое имя **`dandelion`** / семейство `blossom`, процессор **MediaTek Helio G25 / MT6765**).

> **Готовые скомпилированные прошиваемые архивы `.zip` уже лежат в папке [`./dist/`](./dist/)!**
> - `Kali-NetHunter-Redmi9A-dandelion-aosp-4.19-*.zip` — для кастомных 64-битных прошивок Android 11–16 (LineageOS, crDroid, EvolutionX и др.).
> - `Kali-NetHunter-Redmi9A-dandelion-miui-4.9-*.zip` — для заводской стоковой MIUI 12 (Android 10).

---

## Что уже пропатчено и включено в ядро

1. **Ядро Kali Chroot & Metasploit IPC:**
   - `CONFIG_SYSVIPC=y` и `CONFIG_POSIX_MQUEUE=y` — без них падает PostgreSQL и база `msfdb` в Kali NetHunter.
2. **Патчи `mac80211` / `cfg80211` на инъекцию пакетов и смену каналов:**
   - Сырая инъекция 802.11 фреймов (`IEEE80211_TX_CTL_INJECTED` + `NO_ACK`, сохранение QoS-заголовков в `NL80211_IFTYPE_MONITOR`).
   - Разблокировка переключения каналов в режиме мониторинга (`airodump-ng` / `airmon-ng` / `wifite`) при поднятом основном интерфейсе.
   - Включён программный алгоритм контроля скорости `CONFIG_MAC80211_RC_MINSTREL=y` (отключён в стоковых MTK-конфигах, из-за чего внешние USB-свистки не передают пакеты).
3. **Драйверы внешних OTG USB Wi-Fi адаптеров (Monitor Mode + Frame Injection):**
   - *Внимание:* встроенный Wi-Fi чип MediaTek на Redmi 9A аппаратно не поддерживает режим мониторинга — для взлома/аудита Wi-Fi подключается внешний свисток через OTG-переходник:
     - **Atheros:** `ATH9K_HTC`, `CARL9170` (TP-Link TL-WN722N v1, Alfa AWUS036NHA)
     - **MediaTek:** `MT7601U`, `MT76x0U`, `MT76x2U` (народные свистки на MT7601U и двухдиапазонная Alfa AWUS036ACM)
     - **Ralink:** `RT2800USB` (`RT3070`, `RT33XX`, `RT35XX`, `RT5370`, `RT55XX`), `RT73USB`
     - **Realtek:** `RTL8187` (с фиксом `MOREFRAG`), `RTL8192CU`, `RTL8XXXU`, плюс опционально внешний 5 ГГц драйвер `RTL8812AU/8821AU` (`ENABLE_RTL8812AU=true`)
4. **USB Arsenal / BadUSB (HID-атаки и сетевые гаджеты):**
   - `CONFIG_USB_CONFIGFS_F_HID=y` (эмуляция клавиатуры/мыши DuckyScript), `RNDIS`, `ECM`, `NCM`, `Mass Storage`, `ACM`.
5. **Bluetooth Arsenal и SDR/Hardware-хакерская периферия:**
   - `CONFIG_BT_HCIBTUSB=y` + патч под популярный свисток **TP-Link UB500 (Realtek RTL8761B `2357:0604`)**.
   - `CDC-ACM` и USB-UART мосты (`CH341`, `CP210x`, `FTDI`, `PL2303`) под Proxmark3 / Chameleon / ESP32 / Arduino + USB-Ethernet (`RTL8152`, `ASIX`).

---

## Какой профиль выбрать под твою прошивку (ВАЖНО, чтобы не словить bootloop!)

| Профиль (`rom_target`) | Для каких прошивок на Redmi 9A (`dandelion`) | Версия Linux | Выходной образ |
| :--- | :--- | :--- | :--- |
| **`aosp-4.19`** *(по умолчанию)* | **Любые 64-битные кастомные прошивки Android 11–16** (LineageOS, crDroid, EvolutionX, PixelExperience, ArrowOS на R-vendor). Основан на чистом дереве `Dandelion Pure 4.19.325` — рабочий Deep Sleep (нет жора 40% за ночь) и адекватная термозащита. | `4.19.325` | `Image.gz` + `AnyKernel3.zip` |
| **`miui-4.9`** | **Заводская стоковая MIUI 12 (Android 10)**, если на телефоне не менялась прошивка с завода. *(На MIUI 12.5 Android 11 не шить!)* | `4.9.y` | `Image.gz-dtb` + `AnyKernel3.zip` |

---

## Способ 1 (Рекомендуемый, без установки Linux на ПК): Облачная сборка через GitHub Actions за ~12 минут

Так как на твоём Windows сейчас не установлен WSL/Linux, самый быстрый и чистый способ получить готовый `.zip` — бесплатный сервер GitHub:

1. Создай пустой репозиторий на GitHub (например, `redmi9a-nethunter-kernel`).
2. Открой терминал в этой папке и отправь файлы:
   ```powershell
   git init
   git branch -M main
   git add .
   git commit -m "Initial Redmi 9A Kali NetHunter builder"
   git remote add origin https://github.com/<ТВОЙ_НИК>/redmi9a-nethunter-kernel.git
   git push -u origin main
   ```
3. На GitHub открой вкладку **Actions** → **Build Kali NetHunter Kernel — Redmi 9A (dandelion)** → нажми **Run workflow**:
   - Выбери `rom_target` (`aosp-4.19` или `miui-4.9`),
   - При желании включи `enable_ksu` (KernelSU) и `enable_rtl8812au`.
4. Через ~12 минут скачай готовый архив `Kali-NetHunter-Redmi9A-dandelion-*.zip` из блока **Artifacts** внизу страницы сборки!

---

## Способ 2: Локальная сборка прямо на твоём ПК через WSL2

1. Открой PowerShell **от имени Администратора** и одной командой поставь Ubuntu для WSL2:
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
2. Перезагрузи ПК, задай логин/пароль в открывшемся окне Ubuntu и запусти сборщик из этой папки:
   ```powershell
   # Для кастомных прошивок Android 11–16 (Linux 4.19.325):
   .\run_wsl_build.ps1 -RomTarget aosp-4.19

   # Или для заводской MIUI 12 Android 10 (Linux 4.9):
   .\run_wsl_build.ps1 -RomTarget miui-4.9
   ```
3. Готовый прошиваемый `.zip` и отчёт проверки всех флагов появятся в папке `.\dist\`.

---

## Как безопасно прошить на Redmi 9A (`dandelion`) и поставить Kali NetHunter

> **Перед прошивкой обязательно сделай бэкап раздела `Boot` в TWRP / OrangeFox!** Если перепутать профиль ядра, возврат родного `boot.img` за 5 секунд поднимает телефон.

1. **Разблокированный загрузчик + отключённый `dm-verity` на MediaTek:**
   Если шьёшь кастомное ядро впервые на стоковый `vbmeta`, выполни в `fastboot`:
   ```powershell
   fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img
   ```
2. **Прошивка ядра через OrangeFox / TWRP:**
   - Скопируй `Kali-NetHunter-Redmi9A-dandelion-*.zip` на телефон или SD-карту.
   - В Recovery нажми **Install** → выбери `.zip` → свайп для прошивки.
   - Если используешь **Magisk** (а не KernelSU), сразу следом прошей `Magisk.zip`, затем **Reboot System**.
3. **Установка оболочки Kali NetHunter:**
   - Установи официальный **NetHunter Store APK** с [store.nethunter.com](https://store.nethunter.com/), а из него — **NetHunter** и **NetHunter Terminal**.
   - Открой приложение **NetHunter** → выдай права Root → открой меню **Kali Chroot Manager** → нажми **Install Kali Chroot** → **Download Latest** (`kalifs-arm64-full.tar.xz` или `minimal`, если свободно меньше 8 ГБ памяти).

---

## Структура проекта

- [`.github/workflows/build-nethunter-dandelion.yml`](.github/workflows/build-nethunter-dandelion.yml) — облачный пайплайн сборки GitHub Actions.
- [`configs/nethunter_dandelion.fragment`](configs/nethunter_dandelion.fragment) — выверенный фрагмент конфигурации ядра Kali NetHunter под MT6765.
- [`scripts/apply_nethunter_patches.py`](scripts/apply_nethunter_patches.py) — идемпотентный патчер исходников ядра (инъекция `mac80211`, смена каналов, `rtl8187`, `btusb` UB500, `dtc`).
- [`scripts/verify_nethunter_config.py`](scripts/verify_nethunter_config.py) — автоматический аудитор итогового `.config` после `olddefconfig`.
- [`scripts/build_nethunter_dandelion.sh`](scripts/build_nethunter_dandelion.sh) — главный Linux/WSL/CI-скрипт компиляции и сборки `AnyKernel3`.
- [`anykernel3_template/anykernel.sh`](anykernel3_template/anykernel.sh) — установочный скрипт AnyKernel3 с проверкой `dandelion` / `blossom` и `PATCH_VBMETA_FLAG=auto`.
- [`run_wsl_build.ps1`](run_wsl_build.ps1) — лаунчер локальной сборки на Windows через WSL2.
