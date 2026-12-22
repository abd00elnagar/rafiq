"""Build the sketch with the Arduino tools in ../../.arduino, screen pins as in docs/HARDWARE.md.
  python build.py          # for the real robot
  python build.py --sim    # test mode (no mic/speaker) for Wokwi
Prints flash and fixed RAM use. The result is in build/."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / ".arduino"
SCREEN = ("USER_SETUP_LOADED ILI9341_DRIVER TFT_MISO=19 TFT_MOSI=23 TFT_SCLK=18 TFT_CS=15 TFT_DC=2 TFT_RST=4 "
          "TOUCH_CS=21 LOAD_GLCD LOAD_FONT2 LOAD_FONT4 SPI_FREQUENCY=40000000 SPI_TOUCH_FREQUENCY=2500000")
flags = [f"-D{d}" for d in SCREEN.split()] + (["-DSIM_AUDIO=1"] if "--sim" in sys.argv else [])
env = dict(os.environ, ARDUINO_DIRECTORIES_DATA=str(TOOLS / "data"), ARDUINO_DIRECTORIES_USER=str(TOOLS / "user"),
           ARDUINO_DIRECTORIES_DOWNLOADS=str(TOOLS / "downloads"))
extra = " ".join(flags)
code = (subprocess.run([str(TOOLS / "arduino-cli.exe"), "compile", "--fqbn", "esp32:esp32:esp32", "--warnings", "default",
                         "--build-property", f"compiler.cpp.extra_flags={extra}",
                         "--build-property", f"compiler.c.extra_flags={extra}",
                         "--output-dir", str(HERE / "build"), str(HERE)], env=env).returncode)
if code:
    sys.exit(code)
# one file with bootloader, partition table and app, which is what Wokwi loads
core = TOOLS / "data" / "packages" / "esp32"
esptool = next((core / "tools" / "esptool_py").glob("*/esptool.exe"))
boot_app0 = next((core / "hardware" / "esp32").glob("*/tools/partitions/boot_app0.bin"))
b = HERE / "build"
sys.exit(subprocess.run([str(esptool), "--chip", "esp32", "merge_bin", "-o", str(b / "rafiq_live.ino.merged.bin"),
                         "--flash_mode", "dio", "--flash_size", "4MB",
                         "0x1000", str(b / "rafiq_live.ino.bootloader.bin"), "0x8000", str(b / "rafiq_live.ino.partitions.bin"),
                         "0xe000", str(boot_app0), "0x10000", str(b / "rafiq_live.ino.bin")]).returncode)
