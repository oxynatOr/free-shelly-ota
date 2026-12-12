// SPDX-License-Identifier: GPL-3.0-or-later
// This file is derived in part from ESPHome's esphome/components/ota/ota_backend_esp8266.h (GPL-3.0, Copyright the ESPHome
// authors) and therefore carries that licence, not the Apache 2.0 licence of the rest of this repository. It is only compiled into
// a firmware when `gen1_ota: esphome_ota: true`; the firmware you build with it is then GPL-3.0-or-later as ESPHome's C++ is.
#pragma once
// Stands in for core/components/ota/ota_backend_esp8266.h when `gen1_ota: esphome_ota: true`: the build leaves the core file out and
// generates a one-line ota_backend_esp8266.h that includes this one (see __init__.py), because the core includes it both by its
// full path (ota_esphome.cpp) and by its bare name (ota_backend_factory.h). The implementation is gen1_ota_backend.cpp.
#if defined(USE_ESP8266) && defined(GEN1_OTA_ESPHOME_BACKEND)
#include "esphome/components/md5/md5.h"
#include "esphome/components/ota/ota_backend.h"
#include "esphome/core/defines.h"

#include <memory>

namespace esphome::ota {

class ESP8266OTABackend final {
 public:
  OTAResponseTypes begin(size_t image_size, OTAType ota_type = OTA_TYPE_UPDATE_APP);
  void set_update_md5(const char *md5);
  OTAResponseTypes write(uint8_t *data, size_t len);
  OTAResponseTypes end();
  void abort();
  // The upload is not stored as a gzip file for eboot to unpack: ESPHome's receiver inflates the deflate stream (USE_OTA_DEFLATE)
  static constexpr bool supports_compression() { return false; }

 protected:
  std::unique_ptr<uint8_t[]> buffer_;  // one flash sector of the converted image
  size_t buffer_len_{0};               // fill level of buffer_
  size_t bytes_received_{0};
  md5::MD5Digest md5_{};
  uint8_t expected_md5_[16];
  bool md5_set_{false};
};

std::unique_ptr<ESP8266OTABackend> make_ota_backend();

}  // namespace esphome::ota
#endif
