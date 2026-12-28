# Custos-Touch: SeedSigner-Touch (same board, same firmware) + SeedKeeper import over the SEC1210
# smart card reader (lib/sk). ssapp picks the product from custos_product.py.
include("$(MPY_DIR)/../../firmware/boards/WAVESHARE_RP2350_TOUCH_LCD_3_5/manifest.py")
package("sk", base_path="$(MPY_DIR)/../../lib")
module("custos_product.py")
module("custos_logo.py", opt=3)
module("custos_splash.py")
