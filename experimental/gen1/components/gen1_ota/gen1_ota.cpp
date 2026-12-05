#include "gen1_ota.h"

#include <Arduino.h>
#include <ESP8266WiFi.h>

#include <cstdint>
#include <cstring>
#include <new>

#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include "gen1_ota_flash.h"

extern "C" {
#include <spi_flash.h>
// ROM routines, bound under private names so they cannot clash with SDK/core declarations
int gen1_rom_spi_read(uint32_t addr, void *dst, uint32_t size) __asm__("SPIRead");
int gen1_rom_spi_write(uint32_t addr, void *src, uint32_t size) __asm__("SPIWrite");
int gen1_rom_spi_erase(uint32_t sector) __asm__("SPIEraseSector");
int gen1_rom_spi_unlock(void) __asm__("SPIUnlock");
void gen1_rom_cache_off(void) __asm__("Cache_Read_Disable");
// ROM variable: pointer to the SDK's SpiFlashChip { deviceId, chip_size, ... }, bound under a private name
extern uint32_t *gen1_flashchip __asm__("flashchip");

// SDK 2.2.x of the Arduino core puts the RF calibration at flash size - 0x4000 = 0x1FC000, which is where the stock firmware
// keeps its RF init data: after the first ESPHome boot the stock would boot-loop. The component adds
// -Wl,--wrap=user_rf_cal_sector_set; the core's function still runs (it arms the init data spoofing) but the calibration
// goes to GEN1_RFCAL_SECTOR (0xFD for the Shelly 1), in flash that the layout leaves unused.
uint32_t __real_user_rf_cal_sector_set(void);
uint32_t __wrap_user_rf_cal_sector_set(void) {
  __real_user_rf_cal_sector_set();
  return GEN1_RFCAL_SECTOR;
}

// Running from the second MB of the flash (slot 1 at 0x108000): rBoot maps only the 1 MB block of the slot it starts, but the
// SDK (Cache_Read_Enable_New, at start and after every flash write) and the core (mmu_wrap_irom_fn) call the ROM function
// Cache_Read_Enable with a map taken from a byte that only Espressif's bootloader sets, which maps MB 0 again and runs the
// code of slot 0. The component adds -Wl,--wrap=Cache_Read_Enable; the wrapper reads the rBoot config once (the cache is
// off at the first call, so the ROM SPIRead is safe), takes the MB of the current slot and passes it on. As in rBoot's
// rboot-bigflash.c. Idea, analysis and code by andrewagner86 (issue #47), tested on a Shelly 2.5 with Arduino firmware.
void __real_Cache_Read_Enable(uint8_t map, uint8_t p, uint8_t v);
static uint8_t gen1_slot_mb = 0xFF;  // .data, not .bss: the SDK clears only .bss
void IRAM_ATTR __wrap_Cache_Read_Enable(uint8_t map, uint8_t p, uint8_t v) {
  (void) map;
  (void) p;
  if (gen1_slot_mb == 0xFF) {
    uint32_t w[5];  // config bytes 0x00..0x13
    uint8_t mb = 0;
    if (gen1_rom_spi_read(GEN1_CFG, w, sizeof(w)) == 0 && (w[0] & 0xFFFF) == 0x01E1) {
      uint32_t cur = (w[0] >> 24) & 0xFF;  // byte 3: current rom
      if (cur < 2) mb = w[3 + cur] >> 20;  // rom addresses at 0x0c and 0x10
    }
    gen1_slot_mb = mb;
  }
  __real_Cache_Read_Enable(gen1_slot_mb & 1, gen1_slot_mb >> 1, v);
}
}

namespace esphome {
namespace gen1_ota {

static const char *const TAG = "gen1_ota";

static const uint32_t MAX_SLOT = 0xB3000;  // size of an app slot in the Gen1 layouts (the stock image has to fit in it)

static uint32_t crc32_update(uint32_t crc, const uint8_t *p, size_t n) {
  crc = ~crc;
  while (n--) {
    crc ^= *p++;
    for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
  }
  return ~crc;
}

uint32_t le32(const uint8_t *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t) p[3] << 24); }

uint32_t sdk_flash_size() { return gen1_flashchip != nullptr ? gen1_flashchip[1] : 0; }

// The numbers of the slot the app runs from, set by layout_ok() from the rBoot config (byte 3). Slot 0 is the default.
// ESPHome runs from one slot, the stock firmware sits in the other; the update goes over the running slot, staged in the free
// end of that slot and of its file system (STAGE / STAGE1), with the stock slot as the fallback while it is rewritten.
static uint8_t g_cur = 0;
static uint32_t g_own = SLOT0, g_other = SLOT1, g_stage = STAGE, g_limit = STAGE_LIMIT;
bool slot_can_update() { return g_cur == 0 || STAGE1 != 0; }
uint32_t stage_addr() { return g_stage; }
uint32_t slot_addr() { return g_own; }
// The SDK keeps its parameters in the last 16 kB of the size it assumes (from the header at address 0): they must lie above the
// staging area and above ESPHome's own sectors (preferences, EEPROM, RF calibration), which means a 2 MB header on a Shelly 1.
bool sdk_flash_ok() { return sdk_flash_size() >= (g_limit > DATA_END ? g_limit : DATA_END) + 0x4000; }

// rBoot config sector: [0]=0xE1 magic, [1]=version, [3]=current rom, [5]=rom count, [6]=previous rom, [7]=unconfirmed flag,
// [9]=set to 1 by the stock's updater (found on a real plug; the stock does not write a new package while it is 1; `revert` clears it),
// [8]=boot attempts, rom addresses at 0x0c and 0x10.
bool layout_ok(uint32_t *buf) {
  const uint8_t *b = reinterpret_cast<const uint8_t *>(buf);
  if (spi_flash_read(CFG, buf, SEC) != SPI_FLASH_RESULT_OK) return false;
  if (!(b[0] == 0xE1 && b[1] == 0x01 && b[5] == 2 && le32(b + 0x0c) == SLOT0 && le32(b + 0x10) == SLOT1)) return false;
  if (b[3] > 1) return false;
  g_cur = b[3];
  g_own = g_cur == 0 ? SLOT0 : SLOT1;
  g_other = g_cur == 0 ? SLOT1 : SLOT0;
  g_stage = g_cur == 0 || STAGE1 == 0 ? STAGE : STAGE1;
  g_limit = g_cur == 0 || STAGE1 == 0 ? STAGE_LIMIT : STAGE1_LIMIT;
  return true;
}

// Returns true when this boot was still unconfirmed, i.e. the first start after an install (or a UART flash with the flag set).
static bool confirm_boot(uint32_t *buf) {
  uint8_t *b = reinterpret_cast<uint8_t *>(buf);
  if (!layout_ok(buf)) return false;
  if (b[7] == 0 && b[8] == 0) return false;  // already confirmed
  b[7] = 0;
  b[8] = 0;
  if (spi_flash_erase_sector(CFG / SEC) != SPI_FLASH_RESULT_OK) return false;
  spi_flash_write(CFG, buf, SEC);
  return true;
}

// Reads n bytes at a flash offset through the 4 kB buffer (spi_flash_read needs aligned words).
bool flash_read(uint32_t addr, uint8_t *dst, uint32_t n, uint32_t *tmp) {
  uint8_t *t = reinterpret_cast<uint8_t *>(tmp);
  while (n) {
    uint32_t sec = addr / SEC * SEC, off = addr - sec;
    if (spi_flash_read(sec, tmp, SEC) != SPI_FLASH_RESULT_OK) return false;
    uint32_t c = SEC - off < n ? SEC - off : n;
    memcpy(dst, t + off, c);
    dst += c;
    addr += c;
    n -= c;
  }
  return true;
}

// An image in flash (at `base`, at most `limit` bytes) must be what rBoot expects: 0xEA 0x04 header, one irom segment, then a
// 0xE9 image whose segments are 4-byte multiples, ending with the XOR checksum (seed 0xEF) at the 16-byte boundary. *end gets the
// image size (the offset after the checksum byte).
static const char *walk_image(uint32_t base, uint32_t limit, uint32_t *tmp, uint32_t *end) {
  uint8_t h[8];
  uint8_t *t = reinterpret_cast<uint8_t *>(tmp);
  if (!flash_read(base, h, 8, tmp) || h[0] != 0xEA || h[1] != 0x04) return "not an rboot image";
  if (!flash_read(base + 8, h, 8, tmp)) return "read";
  uint32_t off = 16 + le32(h + 4);  // irom segment
  if (off + 8 > limit) return "irom segment";
  if (!flash_read(base + off, h, 8, tmp) || h[0] != 0xE9 || h[1] == 0 || h[1] > 8) return "no inner image";
  uint32_t count = h[1];
  off += 8;
  uint8_t cs = 0xEF;
  for (uint32_t i = 0; i < count; i++) {
    if (off + 8 > limit || !flash_read(base + off, h, 8, tmp)) return "segment header";
    uint32_t len = le32(h + 4);
    off += 8;
    if ((len & 3) || off + len > limit) return "segment length";
    for (uint32_t done = 0; done < len;) {  // XOR over the segment, one sector at a time
      uint32_t a = base + off + done, sec = a / SEC * SEC;
      if (spi_flash_read(sec, tmp, SEC) != SPI_FLASH_RESULT_OK) return "read";
      uint32_t from = a - sec, c = SEC - from < len - done ? SEC - from : len - done;
      for (uint32_t k = 0; k < c; k++) cs ^= t[from + k];
      done += c;
    }
    off += len;
  }
  uint32_t pos = off + (16 - ((off + 1) % 16)) % 16;
  uint8_t last;
  if (pos + 1 > limit || !flash_read(base + pos, &last, 1, tmp) || last != cs) return "checksum";
  *end = pos + 1;
  return nullptr;
}

// The staged image must be exactly the size that was announced, and nothing may follow the checksum.
const char *check_image(uint32_t size, uint32_t *tmp) {
  uint32_t end = 0;
  const char *bad = walk_image(g_stage, size, tmp, &end);
  if (!bad && end != size) return "checksum";
  return bad;
}

// Way back to the stock firmware without UART: point the rBoot config at slot 1 (the stock). The config sector is not part of the
// running image, so this can use the normal flash calls. The stock image in slot 1 is walked first (structure and checksum), so an
// empty or damaged slot is never booted. The unconfirmed flag stays 0 on purpose: the stock reads a set flag as "I was just updated",
// tries to take over the old file system of the other slot (which holds nothing of the stock) and reverts to this app. So there is
// no automatic fallback; the slot check above is the protection.
static const char *revert_to_stock(uint32_t *buf) {
  uint8_t *b = reinterpret_cast<uint8_t *>(buf);
  uint32_t end = 0;
  if (!layout_ok(buf)) return "ERR layout (not a Shelly Gen1 rBoot layout)\n";
  const char *bad = walk_image(g_other, MAX_SLOT, buf, &end);
  if (bad) {
    ESP_LOGE(TAG, "the other slot holds no valid image: %s", bad);
    return "ERR stock (no valid image in the other slot)\n";
  }
  if (!layout_ok(buf)) return "ERR layout (not a Shelly Gen1 rBoot layout)\n";  // walk_image reused the buffer
  b[3] = g_cur == 0 ? 1 : 0;
  b[6] = 0;
  b[7] = 0;
  b[8] = 0;
  b[9] = 0;  // the stock sets this byte when it installs an update; while it is 1 the stock downloads a new package but does not write it
  if (spi_flash_erase_sector(CFG / SEC) != SPI_FLASH_RESULT_OK) return "ERR flash\n";
  if (spi_flash_write(CFG, buf, SEC) != SPI_FLASH_RESULT_OK) return "ERR flash\n";
  return nullptr;
}

// Runs from IRAM only: the flash (and with it the running image) is overwritten, so nothing in here may call into flash code.
void __attribute__((section(".iram.text"), noinline, used)) install(uint32_t len, uint32_t *buf) {
  uint8_t *b = reinterpret_cast<uint8_t *>(buf);
  noInterrupts();
  gen1_rom_cache_off();
  gen1_rom_spi_unlock();
  // power-loss safety: boot the stock slot while slot 0 is being rewritten
  gen1_rom_spi_read(CFG, buf, SEC);
  const uint8_t own = g_cur, other = g_cur == 0 ? 1 : 0;
  b[3] = other;
  b[7] = 0;
  b[8] = 0;
  gen1_rom_spi_erase(CFG / SEC);
  gen1_rom_spi_write(CFG, buf, SEC);
  for (uint32_t off = 0; off < len; off += SEC) {
    *reinterpret_cast<volatile uint32_t *>(0x60000914) = 0x73;  // feed the hardware watchdog
    gen1_rom_spi_read(g_stage + off, buf, SEC);
    gen1_rom_spi_erase((g_own + off) / SEC);
    gen1_rom_spi_write(g_own + off, buf, SEC);
  }
  // new app: the same slot, previous = the other one (stock), unconfirmed (it has to confirm itself, see confirm_boot)
  gen1_rom_spi_read(CFG, buf, SEC);
  b[3] = own;
  b[6] = other;
  b[7] = 1;
  b[8] = 0;
  gen1_rom_spi_erase(CFG / SEC);
  gen1_rom_spi_write(CFG, buf, SEC);
  for (;;) {
  }  // the hardware watchdog resets the chip (the "crash detected / Hardware WDT" line afterwards is expected, see README)
}

static uint32_t g_pending_install = 0;
void request_install(uint32_t len) { g_pending_install = len; }

// The ESPHome OTA ("ota: platform: esphome") acknowledges the upload and then calls App.safe_reboot(); the image was staged and
// verified by the backend, installing it here replaces the reboot (the install ends with the hardware watchdog reset).
void Gen1OTAComponent::on_safe_shutdown() {
  if (g_pending_install == 0) return;
  uint32_t *buf = new (std::nothrow) uint32_t[SEC / 4];
  if (!buf) return;  // the normal reboot follows, the old app keeps running
  ESP_LOGI(TAG, "installing the staged image");
  install(g_pending_install, buf);
}

void Gen1OTAComponent::setup() {
  if (this->legacy_ && this->password_.empty()) this->mark_failed();
  {
    uint32_t *tmp = new (std::nothrow) uint32_t[SEC / 4];
    if (tmp) {
      if (layout_ok(tmp)) ESP_LOGI(TAG, "running from slot %u (0x%06x)", (unsigned) g_cur, (unsigned) g_own);
      delete[] tmp;
    }
  }
  if (!slot_can_update()) ESP_LOGE(TAG, "running from slot 1, but the layout has no staging area for it: updates are refused");
  if (!sdk_flash_ok())
    ESP_LOGE(TAG, "the SDK takes the flash for %u bytes (header at address 0): updates are refused", (unsigned) sdk_flash_size());
  // Diagnosis only, no influence on the boot: why did the chip start? After an install it is always the hardware watchdog (the
  // installer waits for it), a power cut by a co-processor shows as "Power on" / "External System".
  const rst_info *ri = ESP.getResetInfoPtr();
  ESP_LOGI(TAG, "reset reason: %s (%u)", ESP.getResetReason().c_str(), (unsigned) (ri != nullptr ? ri->reason : 0));
  if (ri != nullptr && ri->reason == REASON_EXCEPTION_RST)
    ESP_LOGW(TAG, "the previous run crashed (exception %u at 0x%08x)", (unsigned) ri->exccause, (unsigned) ri->epc1);
}

void Gen1OTAComponent::dump_config() {
  ESP_LOGCONFIG(TAG, "Gen1 OTA:");
  if (this->legacy_)
    ESP_LOGCONFIG(TAG, "  Port: %u", this->port_);
  else
    ESP_LOGCONFIG(TAG, "  Own protocol: off (ESPHome OTA backend only)");
  ESP_LOGCONFIG(TAG, "  Boot confirmation after: %u ms", this->confirm_after_ms_);
}

void Gen1OTAComponent::loop() {
  uint32_t now = millis();
  if (!this->confirmed_ && now >= this->confirm_after_ms_) {
    this->confirmed_ = true;
    uint32_t *buf = new (std::nothrow) uint32_t[SEC / 4];
    if (buf) {
      if (confirm_boot(buf)) {
        const rst_info *ri = ESP.getResetInfoPtr();
        if (ri != nullptr && ri->reason == REASON_WDT_RST)
          ESP_LOGI(TAG, "first boot after an install, boot confirmed: the \"crash detected / Hardware WDT\" message above is the planned "
                        "restart at the end of the install, not a crash");
        else
          ESP_LOGI(TAG, "first boot of this image, boot confirmed");
      }
      delete[] buf;
    }
  }
  if (!this->server_) {
    if (!this->legacy_ || now < 5000) return;
    this->server_ = new WiFiServer(this->port_);
    this->server_->begin();
    ESP_LOGI(TAG, "listening on %u", this->port_);
    return;
  }
  WiFiClient c = this->server_->accept();
  if (!c) return;
  this->handle_(c);
  c.stop();
}

static bool read_exact(WiFiClient &c, uint8_t *dst, size_t n) { return c.readBytes(dst, n) == n; }

// Protocol: the device sends a 16-byte random nonce; the client answers with "G1OT", u32 size, u32 crc32 (zlib) and
// HMAC-SHA256(password, nonce + those 12 header bytes). The device replies "READY\n" (or "ERR ...\n" and closes), the client
// then sends the image, the final reply is "OK\n" (installing, the device resets itself) or "ERR ...\n".
// Way back: the same handshake with "G1RV" (size and crc 0) instead of "G1OT"; the reply is "OK\n" (the device boots the
// stock firmware from the other slot) or "ERR ...\n", no image follows.
void Gen1OTAComponent::handle_(WiFiClient &c) {
  c.setTimeout(5000);
  uint8_t nonce[16], hdr[12], mac[32], want[32];
  for (int i = 0; i < 4; i++) {
    uint32_t r = ESP.random();
    memcpy(nonce + 4 * i, &r, 4);
  }
  c.write(nonce, sizeof(nonce));
  c.flush();
  if (!read_exact(c, hdr, sizeof(hdr)) || !read_exact(c, mac, sizeof(mac))) {
    c.print("ERR header\n");
    return;
  }
  br_hmac_key_context kc;
  br_hmac_context hc;
  br_hmac_key_init(&kc, &br_sha256_vtable, this->password_.data(), this->password_.size());
  br_hmac_init(&hc, &kc, 0);
  br_hmac_update(&hc, nonce, sizeof(nonce));
  br_hmac_update(&hc, hdr, sizeof(hdr));
  br_hmac_out(&hc, want);
  uint8_t diff = 0;
  for (int i = 0; i < 32; i++) diff |= mac[i] ^ want[i];
  if (diff != 0) {
    ESP_LOGW(TAG, "authentication failed");
    c.print("ERR auth\n");
    delay(1000);  // slow down guessing
    return;
  }
  if (memcmp(hdr, "G1RV", 4) == 0) {
    uint32_t *rb = new (std::nothrow) uint32_t[SEC / 4];
    if (!rb) {
      c.print("ERR memory\n");
      return;
    }
    const char *e = revert_to_stock(rb);
    delete[] rb;
    if (e) {
      ESP_LOGE(TAG, "revert rejected");
      c.print(e);
      return;
    }
    ESP_LOGW(TAG, "reverting to the stock firmware");
    c.print("OK\n");
    c.flush();
    delay(300);
    ESP.restart();
    return;
  }
  if (memcmp(hdr, "G1OT", 4) != 0) {
    c.print("ERR header\n");
    return;
  }
  uint32_t size = le32(hdr + 4), want_crc = le32(hdr + 8);
  if (size < 1024 || size > MAX_IMAGE) {
    c.print("ERR size\n");
    return;
  }
  uint32_t *buf = new (std::nothrow) uint32_t[SEC / 4];
  if (!buf) {
    c.print("ERR memory\n");
    return;
  }
  uint8_t *b = reinterpret_cast<uint8_t *>(buf);
  const char *err = nullptr;
  if (!layout_ok(buf)) err = "ERR layout (not a Shelly Gen1 rBoot layout)\n";
  if (!err && !slot_can_update()) err = "ERR state (running from slot 1 and the layout has no staging area for it)\n";
  if (!err && !sdk_flash_ok()) err = "ERR flashsize (the SDK takes the flash for too small, see the README)\n";
  if (!err) {  // header, password and layout are fine: the client may send the image now
    c.print("READY\n");
    c.flush();
  }
  if (!err) {
    ESP_LOGI(TAG, "receiving %u bytes", size);
    uint32_t crc = 0;
    for (uint32_t off = 0; off < size && !err; off += SEC) {
      uint32_t n = size - off < SEC ? size - off : SEC;
      memset(b, 0xFF, SEC);
      if (!read_exact(c, b, n)) {
        err = "ERR receive\n";
        break;
      }
      crc = crc32_update(crc, b, n);
      if (spi_flash_erase_sector((g_stage + off) / SEC) != SPI_FLASH_RESULT_OK ||
          spi_flash_write(g_stage + off, buf, SEC) != SPI_FLASH_RESULT_OK)
        err = "ERR flash\n";
    }
    if (!err && crc != want_crc) err = "ERR crc\n";
  }
  if (!err) {  // read back what the flash holds, not what was sent
    uint32_t back = 0;
    for (uint32_t off = 0; off < size; off += SEC) {
      uint32_t n = size - off < SEC ? size - off : SEC;
      spi_flash_read(g_stage + off, buf, SEC);
      back = crc32_update(back, b, n);
    }
    if (back != want_crc) err = "ERR verify\n";
  }
  if (!err) {
    const char *bad = check_image(size, buf);
    if (bad) ESP_LOGE(TAG, "image check failed: %s", bad);
    if (bad) err = "ERR image\n";
  }
  if (err) {
    ESP_LOGE(TAG, "update rejected");
    c.print(err);
    delete[] buf;
    return;
  }
  ESP_LOGI(TAG, "staged and verified, installing");
  c.print("OK\n");
  c.flush();
  delay(300);
  install(size, buf);
}

}  // namespace gen1_ota
}  // namespace esphome
