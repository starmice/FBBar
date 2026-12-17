#!/usr/bin/env python3

import ctypes
import mmap
import os
import signal
import socket
import sys
import time
import subprocess
import psutil
from fcntl import ioctl
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


FBIOGET_VSCREENINFO = 0x4600
FBIOGET_FSCREENINFO = 0x4602

FB_DEVICE = os.environ.get("FRAMEBUFFER", "/dev/fb0")
BAR_HEIGHT = 13
UPDATE_INTERVAL = 10.0
REDRAW_INTERVAL = 1.0

#BACKGROUND = (0, 0, 0)
#FOREGROUND = (255, 255, 255)

#Light Theme
#BACKGROUND = (154, 159, 183)
#FOREGROUND = (20, 15, 48)
#WARNING = (241, 181, 51)
#CRITICAL = (204, 77, 102)
#ACCENT = (102, 204, 77)

#Dark Theme
FOREGROUND = (197, 214, 247)
BACKGROUND = (0, 22, 82)
WARNING =  (206, 143, 40)
CRITICAL = (157, 42, 36)
ACCENT = (59, 44, 107)


def get_wifi_status():
    try:
        output = subprocess.check_output(
            ["nmcli", "-t", "-f", "IN-USE,SIGNAL", "device", "wifi"],
            text=True,
            stderr=subprocess.DEVNULL,
        )

        for line in output.splitlines():
            if line.startswith("*:"):
                return True, (line.split(":", 1)[1])

    except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
        pass

    return False, None

def signal_to_level(signal_percent):
    if signal_percent is None:
        return "󰖪"

    signal_percent = int(signal_percent)

    if signal_percent < 20:
        return "󰤯"
    elif signal_percent < 40:
        return "󰤟"
    elif signal_percent < 60:
        return "󰤢"
    elif signal_percent < 80:
        return "󰤥"
    else:
        return "󰤨"


def get_active_tty():
    try:
        tty = Path("/sys/class/tty/tty0/active").read_text().strip()
        return f"{tty}"
    except OSError:
        return None

def get_cpu_usage():
    return psutil.cpu_percent(interval=0.2)


def cpu_to_level(cpu_percent):
    if cpu_percent < 20:
        return "\uee00\uee01\uee02"
    elif cpu_percent < 40:
        return "\uee03\uee01\uee02"
    elif cpu_percent < 70:
        return "\uee03\uee04\uee02"
    else:
        return "\uee03\uee04\uee05"



def read_pi_warning():
    try:
        result = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            timeout=1,
            check=True,
        )

        value = int(result.stdout.strip().split("=")[1], 16)

    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None

    current_warnings = []

    if value & (1 << 0):
        current_warnings.append("UNDER-VOLTAGE")

    if value & (1 << 1):
        current_warnings.append("CPU FREQUENCY CAPPED")

    if value & (1 << 2):
        current_warnings.append("CPU THROTTLED")

    if value & (1 << 3):
        current_warnings.append("TEMPERATURE LIMIT")

    if current_warnings:
        return " | ".join(current_warnings)

    return None
    #return "TEST WARNING"


class FbBitField(ctypes.Structure):
    _fields_ = [
        ("offset", ctypes.c_uint32),
        ("length", ctypes.c_uint32),
        ("msb_right", ctypes.c_uint32),
    ]


class FbVarScreenInfo(ctypes.Structure):
    _fields_ = [
        ("xres", ctypes.c_uint32),
        ("yres", ctypes.c_uint32),
        ("xres_virtual", ctypes.c_uint32),
        ("yres_virtual", ctypes.c_uint32),
        ("xoffset", ctypes.c_uint32),
        ("yoffset", ctypes.c_uint32),
        ("bits_per_pixel", ctypes.c_uint32),
        ("grayscale", ctypes.c_uint32),

        ("red", FbBitField),
        ("green", FbBitField),
        ("blue", FbBitField),
        ("transp", FbBitField),

        ("nonstd", ctypes.c_uint32),
        ("activate", ctypes.c_uint32),

        ("height", ctypes.c_uint32),
        ("width", ctypes.c_uint32),

        ("accel_flags", ctypes.c_uint32),

        ("pixclock", ctypes.c_uint32),
        ("left_margin", ctypes.c_uint32),
        ("right_margin", ctypes.c_uint32),
        ("upper_margin", ctypes.c_uint32),
        ("lower_margin", ctypes.c_uint32),
        ("hsync_len", ctypes.c_uint32),
        ("vsync_len", ctypes.c_uint32),

        ("sync", ctypes.c_uint32),
        ("vmode", ctypes.c_uint32),
        ("rotate", ctypes.c_uint32),
        ("colorspace", ctypes.c_uint32),

        ("reserved", ctypes.c_uint32 * 4),
    ]


class FbFixScreenInfo(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_char * 16),
        ("smem_start", ctypes.c_ulong),
        ("smem_len", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("type_aux", ctypes.c_uint32),
        ("visual", ctypes.c_uint32),
        ("xpanstep", ctypes.c_uint16),
        ("ypanstep", ctypes.c_uint16),
        ("ywrapstep", ctypes.c_uint16),
        ("line_length", ctypes.c_uint32),
        ("mmio_start", ctypes.c_ulong),
        ("mmio_len", ctypes.c_uint32),
        ("accel", ctypes.c_uint32),
        ("capabilities", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16 * 2),
    ]


def load_font():
    candidates = [
        "/usr/local/share/fonts/Nerdfonts/AnonymiceProNerdFontPropo-Regular.ttf",
        #"/usr/local/share/fonts/Nerdfonts/AnonymiceProNerdFontMono-Bold.ttf",
        #"/usr/local/share/fonts/Nerdfonts/IosevkaTermNerdFontMono-Regular.ttf",
        #"/usr/local/share/fonts/Nerdfonts/TerminessNerdFontMono-Regular.ttf",
    ]

    for font_path in candidates:
        if Path(font_path).exists():
            return ImageFont.truetype(font_path, 13)

    return ImageFont.load_default()


def read_cpu_temperature():
    temperature_file = Path("/sys/class/thermal/thermal_zone0/temp")

    try:
        temperature = int(temperature_file.read_text().strip()) / 1000
        #return f"{temperature:.1f}°C"
        return temperature
    except (OSError, ValueError):
        return "n/a"


def read_load():
    try:
        load_1min, _, _ = os.getloadavg()
        return f"{load_1min:.2f}"
    except OSError:
        return "n/a"


def scale_channel(value, length):
    """Scale an 8-bit colour value to the framebuffer channel size."""
    if length == 0:
        return 0

    maximum = (1 << length) - 1
    return round((value / 255) * maximum)


def encode_pixel(red, green, blue, alpha, var_info):
    value = 0

    value |= scale_channel(red, var_info.red.length) << var_info.red.offset
    value |= scale_channel(green, var_info.green.length) << var_info.green.offset
    value |= scale_channel(blue, var_info.blue.length) << var_info.blue.offset

    if var_info.transp.length:
        value |= (
            scale_channel(alpha, var_info.transp.length)
            << var_info.transp.offset
        )

    bytes_per_pixel = (var_info.bits_per_pixel + 7) // 8

    return value.to_bytes(
        bytes_per_pixel,
        byteorder=sys.byteorder,
        signed=False,
    )


class FramebufferStatusBar:
    def __init__(self, device):
        self.device = device
        self.file = open(device, "r+b", buffering=0)

        self.var_info = FbVarScreenInfo()
        self.fix_info = FbFixScreenInfo()

        ioctl(
            self.file.fileno(),
            FBIOGET_VSCREENINFO,
            self.var_info,
        )

        ioctl(
            self.file.fileno(),
            FBIOGET_FSCREENINFO,
            self.fix_info,
        )

        self.width = self.var_info.xres
        self.height = self.var_info.yres
        self.bits_per_pixel = self.var_info.bits_per_pixel
        self.bytes_per_pixel = (self.bits_per_pixel + 7) // 8
        self.line_length = self.fix_info.line_length

        if self.bits_per_pixel not in (16, 24, 32):
            raise RuntimeError(
                f"Unsupported framebuffer depth: "
                f"{self.bits_per_pixel} bits per pixel"
            )

        if BAR_HEIGHT > self.height:
            raise RuntimeError("Status bar is taller than the display")

        self.memory = mmap.mmap(
            self.file.fileno(),
            self.fix_info.smem_len,
            mmap.MAP_SHARED,
            mmap.PROT_READ | mmap.PROT_WRITE,
        )

        self.font = load_font()
        self.running = True

    def close(self):
        if getattr(self, "memory", None):
            self.memory.flush()
            self.memory.close()

        if getattr(self, "file", None):
            self.file.close()

    def write_image(self, image):
        start_y = self.height - BAR_HEIGHT
        source = image.load()

        row_data = bytearray(self.width * self.bytes_per_pixel)

        for y in range(BAR_HEIGHT):
            row_position = 0

            for x in range(self.width):
                red, green, blue, alpha = source[x, y]

                encoded = encode_pixel(
                    red,
                    green,
                    blue,
                    alpha,
                    self.var_info,
                )

                row_data[
                    row_position:
                    row_position + self.bytes_per_pixel
                ] = encoded

                row_position += self.bytes_per_pixel

            framebuffer_y = start_y + y + self.var_info.yoffset
            framebuffer_x = self.var_info.xoffset

            destination = (
                framebuffer_y * self.line_length
                + framebuffer_x * self.bytes_per_pixel
            )

            self.memory[
                destination:
                destination + len(row_data)
            ] = row_data

        self.memory.flush()

    def create_status_image(self):
        image = Image.new(
            "RGBA",
            (self.width, BAR_HEIGHT),
            BACKGROUND + (255,),
        )

        draw = ImageDraw.Draw(image)

        # Separator along the top.
        draw.line(
            (0, 0, self.width - 1, 0),
            fill=ACCENT + (255,),
        )

        hostname = socket.gethostname()
        temperature = read_cpu_temperature()
        load = read_load()
        current_time = time.strftime("%a %d %b %Y %H:%M")
        #active_tty = get_active_tty()[-1]
        active_tty = get_active_tty()
        wifi_connected, signal_percent = get_wifi_status()
        cpu_useage = cpu_to_level(int(get_cpu_usage()))
        #wifi icons: 󰖪󰤭󰤯󰤟󰤢󰤥󰤨

        #wifi_conn_icon = "󰖪"
        #if wifi_connected:
        #    wifi_conn_icon = "󰤥"
        wifi_icon = signal_to_level(signal_percent)

        #left_text = f"{hostname} | CPU {temperature}°C | Load {load}"
        left_text = f"CPU {temperature:.1f}°C {cpu_useage} {get_cpu_usage()} Load {load}"
        right_text = f"{active_tty} {wifi_icon} {current_time}"

        #Warnings
        warning = read_pi_warning()

        if warning:
            draw.rectangle(
                 (0, 0, self.width - 1, BAR_HEIGHT),
                 fill=WARNING + (255,),
            )
            left_text = f"WARNING:  {warning}"
            right_text = ""

        #Give a little optical warning when the temperature is getting high
        if temperature >= 60:
            draw.rectangle((0, 0, 72, BAR_HEIGHT), fill=WARNING + (255,))
        if temperature >= 70:
            draw.rectangle((0, 0, 72, BAR_HEIGHT), fill=CRITICAL + (255,))


        # Position slightly above the normal baseline to fit in 12 pixels.
        text_y = 0

        draw.text(
            (1, text_y),
            left_text,
            font=self.font,
            fill=FOREGROUND + (255,),
        )

        right_box = draw.textbbox(
            (0, 0),
            right_text,
            font=self.font,
        )

        right_width = right_box[2] - right_box[0]

        draw.text(
            (self.width - right_width - 1, text_y),
            right_text,
            font=self.font,
            fill=FOREGROUND + (255,),
        )

        return image

    def run(self):
        print(
            f"Framebuffer: {self.device}\n"
            f"Resolution: {self.width} x {self.height}\n"
            f"Depth: {self.bits_per_pixel} bpp\n"
            f"Stride: {self.line_length} bytes\n"
            f"Status area: y={self.height - BAR_HEIGHT}"
            f"..{self.height - 1}"
        )

        last_call = 0

        while self.running:
            #if time.time() - last_call > UPDATE_INTERVAL: #little bit optimisation, dont recreate the image every second, but keep putting it on screen
            #    last_call = time.time()
            #    #print(f"Updateing {time.time()}", flush=True)
            image = self.create_status_image()
            ##print("Drawing", flush=True)
            self.write_image(image)
            time.sleep(REDRAW_INTERVAL)


def main():
    print("Starting framebuffer status bar...", flush=True)
    print(f"Opening {FB_DEVICE}...", flush=True)

    status_bar = None

    def stop_handler(signum, frame):
        print(f"Received signal {signum}; stopping.", flush=True)

        if status_bar:
            status_bar.running = False

    signal.signal(signal.SIGINT, stop_handler)
    signal.signal(signal.SIGTERM, stop_handler)

    try:
        status_bar = FramebufferStatusBar(FB_DEVICE)

        print(
            f"Framebuffer opened successfully\n"
            f"Resolution: {status_bar.width} x {status_bar.height}\n"
            f"Depth: {status_bar.bits_per_pixel} bpp\n"
            f"Stride: {status_bar.line_length} bytes\n"
            f"Memory size: {status_bar.fix_info.smem_len} bytes",
            flush=True,
        )

        status_bar.run()

    except BaseException:
        import traceback

        print("\nFramebuffer status bar failed:", file=sys.stderr, flush=True)
        traceback.print_exc()
        return 1

    finally:
        if status_bar:
            status_bar.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
