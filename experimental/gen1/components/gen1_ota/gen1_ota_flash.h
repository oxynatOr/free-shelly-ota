#pragma once

#include <cstddef>
#include <cstdint>

// Flash layout defaults (the Shelly 1); the build overrides them (layout.py derives the numbers from the partition CSV).
#ifndef GEN1_CFG
#define GEN1_CFG 0x1000u
#define GEN1_SLOT0 0x8000u
#define GEN1_SLOT1 0x108000u
#define GEN1_STAGE 0x70000u
#define GEN1_STAGE_END 0xFB000u
#define GEN1_DATA_END 0xFE000u     // end of ESPHome's preferences, EEPROM and RF calibration sectors
#define GEN1_STAGE1 0x170000u      // staging area while ESPHome runs from slot 1 (0 = none)
#define GEN1_STAGE1_END 0x1FB000u
#define GEN1_MAX_IMAGE 0x68000u
#define GEN1_RFCAL_SECTOR 0xFDu
#endif

namespace esphome {
namespace gen1_ota {

// Shelly 1 (2 MB, rBoot "big flash"): boot config 0x1000, slot 0 at 0x8000 (ESPHome runs from here), slot 1 at 0x108000 (stock
// firmware, never touched); the new image is staged at 0x70000 up to 0xFA000, where the ESPHome preferences follow.
static const uint32_t CFG = GEN1_CFG;
static const uint32_t SLOT0 = GEN1_SLOT0;
static const uint32_t SLOT1 = GEN1_SLOT1;
static const uint32_t STAGE = GEN1_STAGE;
static const uint32_t STAGE_LIMIT = GEN1_STAGE_END;
static const uint32_t DATA_END = GEN1_DATA_END;
static const uint32_t STAGE1 = GEN1_STAGE1;  // the same for ESPHome running from slot 1 (the stock then sits in slot 0)
static const uint32_t STAGE1_LIMIT = GEN1_STAGE1_END;
static const uint32_t MAX_IMAGE = GEN1_MAX_IMAGE;  // the new image has to fit the staging area and not run into it
static const uint32_t SEC = 4096;
static_assert(STAGE + MAX_IMAGE <= STAGE_LIMIT, "staging area is too small");
static_assert(STAGE1 == 0 || STAGE1 + MAX_IMAGE <= STAGE1_LIMIT, "staging area of slot 1 is too small");

// Shared by the 8267 receiver (gen1_ota.cpp) and the ESPHome OTA backend (gen1_ota_backend.cpp).
uint32_t le32(const uint8_t *p);
// buf: 4 kB, 4-byte aligned. Besides the check, it reads which slot the app runs from (rBoot config byte 3) and selects that
// slot's numbers for everything below (own slot, staging area, the other slot = the stock firmware).
bool layout_ok(uint32_t *buf);
bool slot_can_update();     // false when ESPHome runs from slot 1 and the layout has no staging area for it
uint32_t stage_addr();      // staging area of the running slot
uint32_t slot_addr();       // flash address of the running slot (where an install goes)
// The SDK takes the flash size from the header at address 0 and keeps its parameters in the last 16 kB of that size. If it
// takes the flash for too small, they lie inside the staging area: the app would crash after an install. No update then.
uint32_t sdk_flash_size();
bool sdk_flash_ok();  // after layout_ok: the SDK parameters (last 16 kB of the size it assumes) must lie above the staging area
// rBoot image check of the staged image (STAGE .. STAGE + size); nullptr = fine, else the reason
const char *check_image(uint32_t size, uint32_t *tmp);
// Copies the staged image over slot 0 from IRAM and lets the watchdog reset the chip; never returns
void install(uint32_t len, uint32_t *buf);
// The ESPHome backend has staged and verified an image of this size; the component installs it when the device reboots
void request_install(uint32_t len);

}  // namespace gen1_ota
}  // namespace esphome
