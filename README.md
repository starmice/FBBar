# FBBar

FBBar draws a 13-pixel status bar at the bottom of a Linux framebuffer. It
shows CPU temperature and usage, system load, active TTY, Wi-Fi signal, and
the current date and time. On Raspberry Pi systems, it also displays current
throttling warnings and highlights high temperatures.

## Screenshot

![FBBar running in a framebuffer console](FBBar.png)

# Why
I noticed when using a size 14 console font on a 7" display (800x640) the
last 12 horizontal pixel lines were unused and decided to put them to
productive use. Hence a simple system bar for the console! It is very
specific and won't work if you have a different font or resolution of
display else it will overlap the text. One pixel line does overlap and
sometimes gives small artifacts, but I still felt it improved the look.

## Versions

- `fbsysbar_v2.py` is the current version. It samples CPU usage once per
  redraw and displays `n/a` if the CPU temperature cannot be read. V2 was optimised by AI.
- `fbsysbar.py` is the original version.

## Requirements

- Linux with a framebuffer device, normally `/dev/fb0`.
- Python 3, with `psutil` and Pillow installed.
- Permission to open the framebuffer device for reading and writing.
- `nmcli` for Wi-Fi status and, on Raspberry Pi, `vcgencmd` for throttling
  warnings. These utilities are optional; their indicators are unavailable
  when the commands cannot be run.
- The configured Nerd Font is used for the status icons when installed;
  otherwise Pillow's default font is used.

The script reads CPU temperature from
`/sys/class/thermal/thermal_zone0/temp`. It supports framebuffer depths of
16, 24, or 32 bits per pixel.

## Run

From this directory:

```sh
python3 fbsysbar_v2.py
```

The default framebuffer is `/dev/fb0`. To use another device, set
`FRAMEBUFFER`:

```sh
FRAMEBUFFER=/dev/fb1 python3 fbsysbar_v2.py
```

Stop the program with `Ctrl-C` or send it `SIGTERM`.

## Optional systemd service

`fbstatbar.service` is an example system service that starts FBBar at boot and
restarts it if it exits. The example expects the files to be installed in
`/opt/fbbar`; edit `WorkingDirectory` and `ExecStart` in the unit if you use a
different location.

After placing the FBBar files in `/opt/fbbar`, install and start the service:

```sh
sudo cp fbstatbar.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now fbstatbar.service
```

Check or stop it with:

```sh
sudo systemctl status fbstatbar.service
sudo systemctl stop fbstatbar.service
```

The example omits `User=`, so systemd runs it as root by default. This permits
direct framebuffer access; if configuring it to run as another user, ensure
that user has permission to access the framebuffer device.

## Display behavior

- Temperature warnings begin at 60 °C; the critical color is used at 70 °C.
- Raspberry Pi current throttling conditions are shown as a warning banner.
- The bar redraws once per second.
