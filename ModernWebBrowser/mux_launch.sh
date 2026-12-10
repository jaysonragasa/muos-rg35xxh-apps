#!/bin/sh
# HELP: Modern WebKit HTML5 Web Browser
# ICON: muxplore

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
CONTAINER_DIR="/opt/rootfs"
RO_DIR="/tmp/browser_squash_ro"
RW_DIR="/tmp/browser_overlay_rw"
WORK_DIR="/tmp/browser_overlay_work"
CONTAINER_MOUNTED=0

# 1. Enable swap (ensures WebKit2 has plenty of virtual memory)
if [ -f /mnt/mmc/swapfile ]; then
    swapon /mnt/mmc/swapfile 2>/dev/null
elif [ -f /swapfile ]; then
    swapon /swapfile 2>/dev/null
else
    # Automatically allocate 512MB swap on SD card if missing
    dd if=/dev/zero of=/mnt/mmc/swapfile bs=1M count=512 2>/dev/null
    chmod 600 /mnt/mmc/swapfile 2>/dev/null
    mkswap /mnt/mmc/swapfile 2>/dev/null
    swapon /mnt/mmc/swapfile 2>/dev/null
fi

# 2. Check if container rootfs is present; if not, mount squashfs image from SD card
if [ ! -f "$CONTAINER_DIR/usr/local/bin/browser.py" ]; then
    if [ -f "$APP_DIR/browser_runtime.squashfs" ]; then
        mkdir -p "$RO_DIR" "$RW_DIR" "$WORK_DIR" "$CONTAINER_DIR"
        mount -t squashfs "$APP_DIR/browser_runtime.squashfs" "$RO_DIR"
        mount -t overlay overlay -o lowerdir="$RO_DIR",upperdir="$RW_DIR",workdir="$WORK_DIR" "$CONTAINER_DIR"
        CONTAINER_MOUNTED=1
    fi
fi

# If files in APP_DIR are newer, sync them into container
if [ -f "$APP_DIR/browser.py" ]; then
    cp -f "$APP_DIR/browser.py" "$CONTAINER_DIR/usr/local/bin/browser.py" 2>/dev/null
fi
if [ -d "$APP_DIR/browser_core" ]; then
    rm -rf "$CONTAINER_DIR/usr/local/bin/browser_core"
    cp -rf "$APP_DIR/browser_core" "$CONTAINER_DIR/usr/local/bin/browser_core" 2>/dev/null
fi
if [ -f "$APP_DIR/home.html" ]; then
    mkdir -p "$CONTAINER_DIR/usr/local/share/browser"
    cp -f "$APP_DIR/home.html" "$CONTAINER_DIR/usr/local/share/browser/home.html" 2>/dev/null
fi
if [ -f "$APP_DIR/pipes.html" ]; then
    mkdir -p "$CONTAINER_DIR/usr/local/share/browser"
    cp -f "$APP_DIR/pipes.html" "$CONTAINER_DIR/usr/local/share/browser/pipes.html" 2>/dev/null
fi
if [ -f "$APP_DIR/weather.html" ]; then
    mkdir -p "$CONTAINER_DIR/usr/local/share/browser"
    cp -f "$APP_DIR/weather.html" "$CONTAINER_DIR/usr/local/share/browser/weather.html" 2>/dev/null
fi
if [ -f "$APP_DIR/browser.gptk" ]; then
    mkdir -p /mnt/mmc/MUOS/PortMaster
    cp -f "$APP_DIR/browser.gptk" /mnt/mmc/MUOS/PortMaster/browser.gptk 2>/dev/null
fi

# 3. Mount essential pseudo-filesystems
for m in proc sys dev dev/pts dev/shm; do
    if ! mountpoint -q "$CONTAINER_DIR/$m"; then
        mount --bind "/$m" "$CONTAINER_DIR/$m"
    fi
done

cp -f /etc/resolv.conf "$CONTAINER_DIR/etc/resolv.conf" 2>/dev/null

# Symlink python3 to web_browser
if [ ! -f "$CONTAINER_DIR/usr/local/bin/web_browser" ]; then
    ln -sf /usr/bin/python3 "$CONTAINER_DIR/usr/local/bin/web_browser"
fi

# Stop any lingering browser/Xorg processes
pkill -9 -f "web_browser.*/browser.py" 2>/dev/null
pkill -9 -f "matchbox-window-manager" 2>/dev/null
pkill -9 -f "Xorg.*:0" 2>/dev/null
sleep 0.5

# 4. Start Xorg FBDEV server inside container
chroot "$CONTAINER_DIR" /bin/bash -c "Xorg :0 vt1 -config /etc/X11/xorg.conf -noreset >/tmp/xorg.log 2>&1 &"

for i in $(seq 1 30); do
    if [ -S "$CONTAINER_DIR/tmp/.X11-unix/X0" ]; then
        break
    fi
    sleep 0.1
done

# 5. Start Matchbox Window Manager & cursor
chroot "$CONTAINER_DIR" /bin/bash -c "DISPLAY=:0 matchbox-window-manager -use_titlebar no >/dev/null 2>&1 &"
chroot "$CONTAINER_DIR" /bin/bash -c "DISPLAY=:0 xsetroot -cursor_name left_ptr >/dev/null 2>&1 &"

# 6. Launch Modern Web Browser
TARGET_URL="$1"
if [ -n "$TARGET_URL" ]; then
    chroot "$CONTAINER_DIR" /bin/bash -c "DISPLAY=:0 /usr/local/bin/web_browser /usr/local/bin/browser.py '$TARGET_URL'"
else
    chroot "$CONTAINER_DIR" /bin/bash -c "DISPLAY=:0 /usr/local/bin/web_browser /usr/local/bin/browser.py"
fi

# 7. Cleanup on exit
pkill -9 -f "matchbox-window-manager" 2>/dev/null
pkill -9 -f "Xorg.*:0" 2>/dev/null

for m in dev/shm dev/pts dev proc sys; do
    umount -l "$CONTAINER_DIR/$m" 2>/dev/null || true
done

if [ "$CONTAINER_MOUNTED" -eq 1 ]; then
    umount -l "$CONTAINER_DIR" 2>/dev/null || true
    umount -l "$RO_DIR" 2>/dev/null || true
    rm -rf "$RO_DIR" "$RW_DIR" "$WORK_DIR" 2>/dev/null || true
fi
