#pragma once
#include <stdint.h>
#include "m5_compat.h"

struct Palette {
  uint16_t body, bg, text, textDim, ink;
};

// Call after M5.begin() and spr.createSprite(). Mounts LittleFS, reads
// /characters/<name>/manifest.json, parses colors, caches GIF paths.
bool characterInit(const char* name);
bool characterLoaded();

// 0..6: sleep, idle, busy, attention, celebrate, dizzy, heart.
// Closes current GIF, opens the one for this state. No-op if same state.
void characterSetState(uint8_t state);

// Advances timing; if it's time for the next frame, decodes it into the
// sprite. Call every loop iteration. Does nothing if not loaded.
void characterTick();
void characterInvalidate();

// Plays the next GIF from the manifest's optional "tricks" list once, then
// the current state's animation resumes. A state change cuts it short.
// Returns false if the pack has no tricks (or the GIF cannot be opened).
bool characterPlayTrick();
void characterClose();   // close GIF + clear loaded flag; FS stays mounted   // full clear + reopen current — call when an overlay closes

// Peek mode renders the GIF at half scale, centered in the info-panel
// header strip; off renders full-size centered in the upper home area.
// Adaptive to actual canvas height — no padding required in source art.
void characterSetPeek(bool peek);
void characterRenderTo(TFT_eSPI* tgt, int cx, int cy);

// Clock face: while on, peek-mode rendering (and characterRenderTo) draws at
// three-quarter scale instead of half, so the pet is not tiny next to the
// time. In portrait it fills rows 0..CHAR_CLOCK_TOP-1 of the sprite; the
// clock text has to stay below that.
static const int CHAR_CLOCK_TOP = 104;
void characterSetClockScale(bool on);

const Palette& characterPalette();
