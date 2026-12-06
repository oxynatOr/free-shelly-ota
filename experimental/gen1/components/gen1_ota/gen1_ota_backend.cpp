// SPDX-License-Identifier: GPL-3.0-or-later
// This file is derived in part from ESPHome's esphome/components/ota/ota_backend_esp8266.cpp (GPL-3.0, Copyright the ESPHome
// authors) and therefore carries that licence, not the Apache 2.0 licence of the rest of this repository. It is only compiled into
// a firmware when `gen1_ota: esphome_ota: true`; the firmware you build with it is then GPL-3.0-or-later as ESPHome's C++ is.
// OTA backend for ESPHome's own OTA ("ota: platform: esphome") on a Shelly Gen1 (rBoot layout).
//
// It replaces core/components/ota/ota_backend_esp8266.cpp (the build leaves that file out, see __init__.py) and implements the
// same class, ESP8266OTABackend. Instead of eboot's COPY_RAW it
//   - takes the uploaded image (ESPHome's firmware.bin: eboot 4 kB + sketch, or a bare sketch),
//   - converts it on the fly into the rBoot image (0xEA 0x04 + irom segment + 0xE9 image, same as convert() in tools/gen1_ota.py),
//   - writes the result to the staging area (never touches the running slot),
//   - verifies MD5 (of the upload, as ESPHome's client sends it) and the rBoot image structure (check_image),
//   - and asks the component to install it when ESPHome reboots (Gen1OTAComponent::on_safe_shutdown -> install()).
// The upload arrives uncompressed: supports_compression() is false and the build defines USE_OTA_DEFLATE, so ESPHome's receiver
// inflates a deflate stream while it comes in (otherwise it would be a gzip file that only eboot can unpack at the next boot).
#if defined(USE_ESP8266) && defined(GEN1_OTA_ESPHOME_BACKEND)
#include "gen1_ota_backend.h"

#include "esphome/components/esp8266/preferences.h"
#include "esphome/core/application.h"
#include "esphome/core/log.h"

#include <Esp.h>

#include <algorithm>
#include <cstring>
#include <new>

extern "C" {
#include <c_types.h>
#include <spi_flash.h>
#include <user_interface.h>
}

#include "gen1_ota_flash.h"

namespace esphome::ota {

static const char *const TAG = "gen1_ota.backend";

namespace {
// parser phases over the incoming (raw) stream
enum Phase : uint8_t { P_SNIFF, P_SKIP, P_HDR, P_SEGHDR, P_SEGDATA, P_TAIL };

// State of the conversion; kept outside the class because the class declaration (core header) has no room for it.
struct Conv {
  Phase phase{P_SNIFF};
  uint8_t acc[16];  // header bytes collected so far
  uint8_t acc_len{0};
  uint32_t skip{0};       // eboot bytes still to drop
  uint32_t entry{0};
  uint8_t count{0};       // segments in the sketch
  uint8_t seg{0};         // current segment
  uint32_t remaining{0};  // raw bytes of the current segment still to come
  uint32_t pad{0};        // zero bytes to append after the current segment (4-byte multiple for rBoot's loader)
  uint32_t out{0};        // converted bytes produced so far
  uint32_t flushed{0};    // converted bytes already in flash
  uint8_t xsum{0xEF};
  OTAResponseTypes err{OTA_RESPONSE_OK};
};
Conv *conv = nullptr;
}  // namespace

std::unique_ptr<ESP8266OTABackend> make_ota_backend() { return make_unique<ESP8266OTABackend>(); }

static void flush_sector(uint8_t *buf, uint32_t at) {
  App.feed_wdt();
  int er = spi_flash_erase_sector((gen1_ota::stage_addr() + at) / gen1_ota::SEC);
  int wr = er == SPI_FLASH_RESULT_OK
               ? spi_flash_write(gen1_ota::stage_addr() + at, reinterpret_cast<uint32_t *>(buf), gen1_ota::SEC)
               : -1;
  if (er != SPI_FLASH_RESULT_OK || wr != SPI_FLASH_RESULT_OK) {
    ESP_LOGE(TAG, "staging write failed at 0x%08x (erase %d, write %d)", (unsigned) (gen1_ota::stage_addr() + at), er, wr);
    conv->err = OTA_RESPONSE_ERROR_WRITING_FLASH;
  }
}

// append converted bytes to the staging area through the sector buffer; d == nullptr appends zeros
static void emit(uint8_t *buf, size_t &fill, const uint8_t *d, uint32_t n, bool sum) {
  for (uint32_t i = 0; i < n && conv->err == OTA_RESPONSE_OK; i++) {
    if (conv->out >= gen1_ota::MAX_IMAGE) {
      conv->err = OTA_RESPONSE_ERROR_ESP8266_NOT_ENOUGH_SPACE;
      return;
    }
    uint8_t b = d != nullptr ? d[i] : 0;
    buf[fill++] = b;
    if (sum) conv->xsum ^= b;
    conv->out++;
    if (fill == gen1_ota::SEC) {
      flush_sector(buf, conv->flushed);
      conv->flushed += gen1_ota::SEC;
      fill = 0;
    }
  }
}

OTAResponseTypes ESP8266OTABackend::begin(size_t image_size, OTAType ota_type) {
  if (ota_type != OTA_TYPE_UPDATE_APP) return OTA_RESPONSE_ERROR_UNSUPPORTED_OTA_TYPE;
  if (image_size != 0 && image_size > gen1_ota::MAX_IMAGE + 0x1000 + 64) return OTA_RESPONSE_ERROR_ESP8266_NOT_ENOUGH_SPACE;
  delete conv;
  this->buffer_ = make_unique<uint8_t[]>(gen1_ota::SEC);
  conv = new (std::nothrow) Conv();
  if (!this->buffer_ || !conv) {
    this->abort();
    return OTA_RESPONSE_ERROR_UNKNOWN;
  }
  // Only on a device whose boot config shows exactly the layout this build was made for (else the install would hit foreign flash)
  if (!gen1_ota::layout_ok(reinterpret_cast<uint32_t *>(this->buffer_.get()))) {
    ESP_LOGE(TAG, "boot config does not match the layout of this build");
    this->abort();
    return OTA_RESPONSE_ERROR_WRONG_CURRENT_FLASH_CONFIG;
  }
  if (!gen1_ota::slot_can_update()) {
    ESP_LOGE(TAG, "running from slot 1, but the layout has no staging area for it");
    this->abort();
    return OTA_RESPONSE_ERROR_WRONG_CURRENT_FLASH_CONFIG;
  }
  if (!gen1_ota::sdk_flash_ok()) {
    ESP_LOGE(TAG, "the SDK takes the flash for %u bytes (header at address 0), too small for the staging area",
             (unsigned) gen1_ota::sdk_flash_size());
    this->abort();
    return OTA_RESPONSE_ERROR_WRONG_CURRENT_FLASH_CONFIG;
  }
  this->bytes_received_ = 0;
  this->buffer_len_ = 0;  // fill level of the staging sector buffer
  this->md5_set_ = false;
  wifi_set_sleep_type(NONE_SLEEP_T);
  esp8266::preferences_prevent_write(true);
  this->md5_.init();
  ESP_LOGD(TAG, "OTA begin: %u bytes, staging at 0x%08x, free heap %u, largest block %u", (unsigned) image_size,
           (unsigned) gen1_ota::stage_addr(), (unsigned) ESP.getFreeHeap(), (unsigned) ESP.getMaxFreeBlockSize());
  return OTA_RESPONSE_OK;
}

void ESP8266OTABackend::set_update_md5(const char *md5) {
  if (parse_hex(md5, this->expected_md5_, 16)) this->md5_set_ = true;
}

static void parse(uint8_t *buf, size_t &fill, const uint8_t *d, size_t n) {
  while (n > 0 && conv->err == OTA_RESPONSE_OK) {
    switch (conv->phase) {
      case P_SNIFF: {  // first 16 bytes decide: eboot in front (first segment below the irom window) or a bare sketch
        size_t c = std::min<size_t>(16 - conv->acc_len, n);
        memcpy(conv->acc + conv->acc_len, d, c);
        conv->acc_len += c;
        d += c;
        n -= c;
        if (conv->acc_len < 16) return;
        if (conv->acc[0] != 0xE9) {
          conv->err = OTA_RESPONSE_ERROR_UPDATE_END;
          ESP_LOGE(TAG, "not an ESP8266 image (0x%02x)", conv->acc[0]);
          return;
        }
        if (gen1_ota::le32(conv->acc + 8) < 0x40200000u) {  // eboot: the sketch starts at 0x1000
          conv->skip = 0x1000 - 16;
          conv->phase = P_SKIP;
        } else {
          uint8_t head[16];
          memcpy(head, conv->acc, 16);
          conv->acc_len = 0;
          conv->phase = P_HDR;
          parse(buf, fill, head, 16);  // replay
        }
        break;
      }
      case P_SKIP: {
        size_t c = std::min<size_t>(conv->skip, n);
        conv->skip -= c;
        d += c;
        n -= c;
        if (conv->skip == 0) {
          conv->acc_len = 0;
          conv->phase = P_HDR;
        }
        break;
      }
      case P_HDR:
      case P_SEGHDR: {
        size_t c = std::min<size_t>(8 - conv->acc_len, n);
        memcpy(conv->acc + conv->acc_len, d, c);
        conv->acc_len += c;
        d += c;
        n -= c;
        if (conv->acc_len < 8) return;
        conv->acc_len = 0;
        if (conv->phase == P_HDR) {
          if (conv->acc[0] != 0xE9 || conv->acc[1] < 2 || conv->acc[1] > 9) {
            conv->err = OTA_RESPONSE_ERROR_UPDATE_END;
            ESP_LOGE(TAG, "not a sketch image");
            return;
          }
          conv->count = conv->acc[1];
          conv->entry = gen1_ota::le32(conv->acc + 4);
          conv->seg = 0;
          conv->phase = P_SEGHDR;
          break;
        }
        uint32_t addr = gen1_ota::le32(conv->acc), len = gen1_ota::le32(conv->acc + 4);
        if (conv->seg == 0) {
          if (addr < 0x40200000u) {
            conv->err = OTA_RESPONSE_ERROR_UPDATE_END;
            ESP_LOGE(TAG, "first segment is not the irom one");
            return;
          }
          uint8_t h[16] = {0xEA, 0x04, 0xFF, 0xF0};
          memcpy(h + 4, &conv->entry, 4);
          memset(h + 8, 0, 4);  // irom segment at address 0
          memcpy(h + 12, &len, 4);
          emit(buf, fill, h, 16, false);
          conv->pad = 0;
        } else {
          conv->pad = (4 - (len & 3)) & 3;
          uint32_t plen = len + conv->pad;
          uint8_t h[8];
          memcpy(h, &addr, 4);
          memcpy(h + 4, &plen, 4);
          emit(buf, fill, h, 8, false);
        }
        conv->remaining = len;
        conv->phase = P_SEGDATA;
        break;
      }
      case P_SEGDATA: {
        size_t c = std::min<size_t>(conv->remaining, n);
        emit(buf, fill, d, c, conv->seg != 0);
        conv->remaining -= c;
        d += c;
        n -= c;
        if (conv->remaining == 0) {
          if (conv->pad) emit(buf, fill, nullptr, conv->pad, true);
          if (conv->seg == 0) {  // irom done: the inner image starts here
            uint8_t h[8] = {0xE9, (uint8_t) (conv->count - 1), 0xFF, 0xF0};
            memcpy(h + 4, &conv->entry, 4);
            emit(buf, fill, h, 8, false);
          }
          conv->seg++;
          conv->phase = conv->seg >= conv->count ? P_TAIL : P_SEGHDR;
        }
        break;
      }
      case P_TAIL:  // padding and checksum of the sketch image: rBoot's own are made at the end
        return;
    }
  }
}

OTAResponseTypes ESP8266OTABackend::write(uint8_t *data, size_t len) {
  if (!this->buffer_ || !conv) return OTA_RESPONSE_ERROR_UNKNOWN;
  this->md5_.add(data, len);
  this->bytes_received_ += len;
  parse(this->buffer_.get(), this->buffer_len_, data, len);
  return conv->err;
}

OTAResponseTypes ESP8266OTABackend::end() {
  if (!this->buffer_ || !conv) return OTA_RESPONSE_ERROR_UNKNOWN;
  if (this->bytes_received_ == 0 || conv->phase != P_TAIL) {
    ESP_LOGE(TAG, "the upload ended before the last segment (phase %u)", (unsigned) conv->phase);
    this->abort();
    return OTA_RESPONSE_ERROR_UPDATE_END;
  }
  if (this->md5_set_) {
    this->md5_.calculate();
    if (!this->md5_.equals_bytes(this->expected_md5_)) {
      ESP_LOGE(TAG, "MD5 mismatch");
      this->abort();
      return OTA_RESPONSE_ERROR_MD5_MISMATCH;
    }
  }
  // zero padding to the 16-byte boundary, then rBoot's XOR checksum as the last byte
  uint8_t *buf = this->buffer_.get();
  size_t &fill = this->buffer_len_;
  uint32_t padn = (16 - ((conv->out + 1) % 16)) % 16;
  emit(buf, fill, nullptr, padn, false);
  uint8_t cs = conv->xsum;
  emit(buf, fill, &cs, 1, false);
  if (conv->err == OTA_RESPONSE_OK && fill > 0) {  // last, partial sector
    memset(buf + fill, 0xFF, gen1_ota::SEC - fill);
    flush_sector(buf, conv->flushed);
  }
  if (conv->err != OTA_RESPONSE_OK) {
    OTAResponseTypes e = conv->err;
    this->abort();
    return e;
  }
  uint32_t size = conv->out;
  const char *bad = gen1_ota::check_image(size, reinterpret_cast<uint32_t *>(buf));  // reads the flash, not what was sent
  if (bad != nullptr) {
    ESP_LOGE(TAG, "staged image check failed: %s", bad);
    this->abort();
    return OTA_RESPONSE_ERROR_UPDATE_END;
  }
  ESP_LOGI(TAG, "staged and verified: %u bytes (upload %u), installed at the reboot; free heap %u", (unsigned) size,
           (unsigned) this->bytes_received_, (unsigned) ESP.getFreeHeap());
  gen1_ota::request_install(size);
  this->buffer_.reset();
  delete conv;
  conv = nullptr;
  esp8266::preferences_prevent_write(false);
  return OTA_RESPONSE_OK;
}

void ESP8266OTABackend::abort() {
  this->buffer_.reset();
  this->buffer_len_ = 0;
  this->bytes_received_ = 0;
  delete conv;
  conv = nullptr;
  esp8266::preferences_prevent_write(false);
}

}  // namespace esphome::ota
#endif  // USE_ESP8266
