/**
 * Full Multi-Section Super Mario Bros. Inspired 8-Bit Chiptune Engine + SFX
 * Features 4 NES-style channels (Pulse Lead, Pulse Harmony, Triangle Bass, Noise Percussion)
 * scheduled with precision Web Audio lookahead timing.
 */
(function () {
  const STORAGE_SFX = "mario_sfx_enabled";
  const STORAGE_BGM = "mario_bgm_enabled_v2";

  let ctx = null;
  let masterGain = null;
  let noiseBuffer = null;

  let schedulerTimer = null;
  let nextEventTime = 0;
  let eventIndex = 0;

  let sfxEnabled = localStorage.getItem(STORAGE_SFX) !== "false";
  let bgmEnabled = localStorage.getItem(STORAGE_BGM) !== "false";

  // Accurate equal-temperament note table (Hz)
  const N = {
    R: 0,
    C2: 65.41,
    G2: 98.0, GS2: 103.83, A2: 110.0, AS2: 116.54, B2: 123.47,
    C3: 130.81, CS3: 138.59, D3: 146.83, DS3: 155.56, E3: 164.81, F3: 174.61, FS3: 185.0, G3: 196.0, GS3: 207.65, A3: 220.0, AS3: 233.08, B3: 246.94,
    C4: 261.63, CS4: 277.18, D4: 293.66, DS4: 311.13, E4: 329.63, F4: 349.23, FS4: 369.99, G4: 392.0, GS4: 415.3, A4: 440.0, AS4: 466.16, B4: 493.88,
    C5: 523.25, CS5: 554.37, D5: 587.33, DS5: 622.25, E5: 659.25, F5: 698.46, FS5: 739.99, G5: 783.99, GS5: 830.61, A5: 880.0, AS5: 932.33, B5: 987.77,
    C6: 1046.5, D6: 1174.66, E6: 1318.51, G6: 1567.98,
  };

  function ensureContext() {
    if (!ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      ctx = new AudioCtx();
      masterGain = ctx.createGain();
      masterGain.gain.value = 0.24;
      masterGain.connect(ctx.destination);

      // Pre-build short noise buffer for NES-style hi-hat / snare
      const sampleRate = ctx.sampleRate;
      noiseBuffer = ctx.createBuffer(1, Math.floor(sampleRate * 0.08), sampleRate);
      const data = noiseBuffer.getChannelData(0);
      for (let i = 0; i < data.length; i++) {
        data[i] = Math.random() * 2 - 1;
      }
    }
    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    return ctx;
  }

  function scheduleOsc(freq, startTime, duration, type, volume, staccato = 0.82) {
    if (!freq || !ctx || !masterGain) return;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const playDur = Math.max(0.03, duration * staccato);

    osc.type = type;
    osc.frequency.setValueAtTime(freq, startTime);

    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.linearRampToValueAtTime(volume, startTime + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + playDur);

    osc.connect(gain);
    gain.connect(masterGain);

    osc.start(startTime);
    osc.stop(startTime + playDur + 0.015);
  }

  function scheduleNoiseHit(startTime, volume = 0.04, highpassHz = 4500) {
    if (!ctx || !masterGain || !noiseBuffer) return;
    const src = ctx.createBufferSource();
    src.buffer = noiseBuffer;

    const filter = ctx.createBiquadFilter();
    filter.type = "highpass";
    filter.frequency.value = highpassHz;

    const gain = ctx.createGain();
    gain.gain.setValueAtTime(volume, startTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.045);

    src.connect(filter);
    filter.connect(gain);
    gain.connect(masterGain);

    src.start(startTime);
    src.stop(startTime + 0.05);
  }

  // Event format: [durationSec, leadFreq, harmFreq, bassFreq, hitType]
  // hitType: 0 = none, 1 = light hat, 2 = snare accent
  const E = 0.15; // Eighth-note unit (~100 BPM quarter = 0.30s)
  const Q = 0.30;
  const T = 0.20; // Triplet-quarter (3 notes in 0.60s)

  const INTRO = [
    [E, N.E5, N.FS4, N.D3, 1],
    [E, N.E5, N.FS4, N.D3, 0],
    [E, N.R, N.R, N.R, 1],
    [E, N.E5, N.FS4, N.D3, 2],
    [E, N.R, N.R, N.R, 0],
    [E, N.C5, N.E4, N.D3, 1],
    [Q, N.E5, N.FS4, N.D3, 2],
    [Q, N.G5, N.B4, N.G3, 1],
    [Q, N.R, N.R, N.R, 0],
    [Q, N.G4, N.G4, N.G2, 2],
    [Q, N.R, N.R, N.R, 0],
  ];

  const SEC_A = [
    [Q, N.C5, N.E4, N.G3, 1],
    [E, N.R, N.R, N.R, 0],
    [E, N.G4, N.C4, N.E3, 1],
    [Q, N.R, N.R, N.R, 2],
    [Q, N.E4, N.G3, N.C3, 1],
    [E, N.R, N.R, N.R, 0],
    [Q, N.A4, N.C4, N.F3, 1],
    [Q, N.B4, N.D4, N.G3, 2],
    [E, N.AS4, N.CS4, N.FS3, 0],
    [Q, N.A4, N.C4, N.F3, 1],

    [T, N.G4, N.E4, N.E3, 2],
    [T, N.E5, N.G4, N.C4, 0],
    [T, N.G5, N.B4, N.E4, 1],
    [Q, N.A5, N.C5, N.F3, 2],
    [E, N.F5, N.A4, N.D3, 0],
    [E, N.G5, N.B4, N.E3, 1],
    [E, N.R, N.R, N.R, 0],
    [Q, N.E5, N.C5, N.C3, 2],
    [E, N.C5, N.E4, N.A2, 0],
    [E, N.D5, N.F4, N.B2, 1],
    [Q, N.B4, N.D4, N.G2, 2],
    [E, N.R, N.R, N.R, 0],
  ];

  const SEC_B_BAR1 = [
    [Q, N.R, N.R, N.C3, 1],
    [E, N.G5, N.E5, N.R, 0],
    [E, N.FS5, N.DS5, N.G3, 2],
    [E, N.F5, N.D5, N.R, 0],
    [Q, N.DS5, N.B4, N.C4, 1],
    [E, N.E5, N.C5, N.R, 2],
    [E, N.R, N.R, N.F3, 0],
    [E, N.GS4, N.E4, N.R, 1],
    [E, N.A4, N.F4, N.C4, 0],
    [E, N.C5, N.A4, N.R, 2],
    [E, N.R, N.R, N.C3, 0],
    [E, N.A4, N.C4, N.A3, 1],
    [E, N.C5, N.E4, N.F3, 0],
    [E, N.D5, N.F4, N.G3, 2],
  ];

  const SEC_B_END1 = [
    [Q, N.R, N.R, N.C3, 1],
    [E, N.G5, N.E5, N.R, 0],
    [E, N.FS5, N.DS5, N.G3, 2],
    [E, N.F5, N.D5, N.R, 0],
    [Q, N.DS5, N.B4, N.C4, 1],
    [E, N.E5, N.C5, N.R, 2],
    [E, N.R, N.R, N.G3, 0],
    [Q, N.C6, N.G5, N.C4, 1],
    [E, N.C6, N.G5, N.G3, 0],
    [Q + E, N.C6, N.G5, N.C3, 2],
    [E, N.R, N.R, N.R, 0],
  ];

  const SEC_B_END2 = [
    [Q, N.R, N.R, N.C3, 1],
    [Q + E, N.DS5, N.GS4, N.GS3, 2],
    [Q + E, N.D5, N.F4, N.AS3, 1],
    [Q * 2, N.C5, N.E4, N.C4, 2],
    [Q * 2, N.R, N.R, N.G3, 1],
  ];

  const SEC_C_PHRASE = [
    [E, N.C5, N.GS4, N.GS2, 1],
    [E, N.C5, N.GS4, N.GS2, 0],
    [E, N.R, N.R, N.R, 1],
    [E, N.C5, N.GS4, N.GS2, 2],
    [E, N.R, N.R, N.R, 0],
    [E, N.C5, N.GS4, N.GS2, 1],
    [Q, N.D5, N.AS4, N.AS2, 2],
    [E, N.E5, N.G4, N.C3, 1],
    [E, N.C5, N.E4, N.R, 0],
    [E, N.R, N.R, N.G2, 1],
    [E, N.A4, N.C4, N.R, 0],
    [Q * 2, N.G4, N.B3, N.C3, 2],
  ];

  const SEC_C_MIDDLE = [
    [E, N.C5, N.GS4, N.GS2, 1],
    [E, N.C5, N.GS4, N.GS2, 0],
    [E, N.R, N.R, N.R, 1],
    [E, N.C5, N.GS4, N.GS2, 2],
    [E, N.R, N.R, N.R, 0],
    [E, N.C5, N.GS4, N.GS2, 1],
    [E, N.D5, N.AS4, N.AS2, 0],
    [Q + E, N.E5, N.G4, N.C3, 2],
    [Q * 3, N.R, N.R, N.G2, 1],
  ];

  const SEC_D_PHRASE1 = [
    [E, N.E5, N.C5, N.C3, 1],
    [E, N.C5, N.G4, N.R, 0],
    [E, N.R, N.R, N.G3, 1],
    [Q, N.G4, N.E4, N.E3, 2],
    [E, N.R, N.R, N.R, 0],
    [Q, N.GS4, N.E4, N.GS2, 1],
    [E, N.A4, N.F4, N.A2, 0],
    [Q, N.F5, N.C5, N.F3, 2],
    [E, N.F5, N.C5, N.C3, 1],
    [Q + E, N.A4, N.F4, N.F2, 2],
  ];

  const SEC_D_PHRASE2 = [
    [T, N.B4, N.G4, N.G2, 1],
    [T, N.A5, N.F5, N.D3, 0],
    [T, N.A5, N.F5, N.G3, 2],
    [T, N.A5, N.F5, N.G3, 1],
    [T, N.G5, N.E5, N.F3, 0],
    [T, N.F5, N.D5, N.D3, 2],
    [E, N.E5, N.C5, N.C3, 1],
    [Q, N.C5, N.G4, N.E3, 0],
    [E, N.A4, N.F4, N.A2, 1],
    [Q * 2, N.G4, N.E4, N.G2, 2],
  ];

  const SEC_D_ENDING = [
    [E, N.B4, N.G4, N.G2, 1],
    [Q, N.F5, N.D5, N.G3, 2],
    [E, N.F5, N.D5, N.B2, 0],
    [T, N.F5, N.D5, N.G3, 1],
    [T, N.E5, N.C5, N.F3, 0],
    [T, N.D5, N.B4, N.D3, 2],
    [E, N.C5, N.G4, N.C3, 1],
    [Q, N.E4, N.C4, N.G2, 0],
    [E, N.E4, N.C4, N.G2, 1],
    [Q * 2, N.C4, N.G3, N.C2 || N.C3, 2],
  ];

  // Full song arrangement (~55 seconds before seamless loop from Section A)
  const INTRO_INDEX_END = INTRO.length;
  const FULL_SONG = [
    ...INTRO,
    ...SEC_A,
    ...SEC_A,
    ...SEC_B_BAR1,
    ...SEC_B_END1,
    ...SEC_B_BAR1,
    ...SEC_B_END2,
    ...SEC_B_BAR1,
    ...SEC_B_END1,
    ...SEC_B_BAR1,
    ...SEC_B_END2,
    ...SEC_C_PHRASE,
    ...SEC_C_MIDDLE,
    ...SEC_C_PHRASE,
    ...INTRO,
    ...SEC_A,
    ...SEC_A,
    ...SEC_D_PHRASE1,
    ...SEC_D_PHRASE2,
    ...SEC_D_PHRASE1,
    ...SEC_D_ENDING,
  ];

  function schedulerTick() {
    if (!bgmEnabled || !ctx) return;
    const lookAhead = 0.25;
    while (nextEventTime < ctx.currentTime + lookAhead) {
      const ev = FULL_SONG[eventIndex];
      const [dur, lead, harm, bass, hit] = ev;

      if (lead > 0) scheduleOsc(lead, nextEventTime, dur, "square", 0.075, 0.80);
      if (harm > 0) scheduleOsc(harm, nextEventTime, dur, "square", 0.042, 0.78);
      if (bass > 0) scheduleOsc(bass, nextEventTime, dur, "triangle", 0.125, 0.88);
      if (hit === 1) scheduleNoiseHit(nextEventTime, 0.024, 5500);
      else if (hit === 2) scheduleNoiseHit(nextEventTime, 0.045, 2200);

      nextEventTime += dur;
      eventIndex += 1;
      if (eventIndex >= FULL_SONG.length) {
        // Seamless loop back to Section A after initial Intro
        eventIndex = INTRO_INDEX_END;
      }
    }
  }

  function startBgm() {
    if (schedulerTimer || !bgmEnabled) return;
    const audio = ensureContext();
    if (!audio) return;
    nextEventTime = audio.currentTime + 0.05;
    schedulerTick();
    schedulerTimer = window.setInterval(schedulerTick, 50);
  }

  function stopBgm() {
    if (schedulerTimer) {
      clearInterval(schedulerTimer);
      schedulerTimer = null;
    }
  }

  function playSfxTone(freq, duration, type = "square", delay = 0, volume = 0.2, slideTo = null) {
    const audio = ensureContext();
    if (!audio || !masterGain) return;
    const now = audio.currentTime + delay;
    const osc = audio.createOscillator();
    const gain = audio.createGain();

    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    if (slideTo) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, slideTo), now + duration);
    }

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(volume, now + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);

    osc.connect(gain);
    gain.connect(masterGain);

    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  const sfx = {
    click() {
      if (!sfxEnabled) return;
      playSfxTone(620, 0.055, "square", 0, 0.11, 840);
    },
    clear() {
      if (!sfxEnabled) return;
      playSfxTone(420, 0.09, "triangle", 0, 0.16, 170);
      playSfxTone(260, 0.09, "square", 0.04, 0.09, 130);
    },
    coin() {
      if (!sfxEnabled) return;
      playSfxTone(987.77, 0.085, "square", 0, 0.19);
      playSfxTone(1318.51, 0.27, "square", 0.08, 0.21);
    },
    bonusCoin() {
      if (!sfxEnabled) return;
      playSfxTone(987.77, 0.08, "square", 0, 0.19);
      playSfxTone(1318.51, 0.14, "square", 0.075, 0.21);
      playSfxTone(1567.98, 0.27, "square", 0.18, 0.21);
    },
    error() {
      if (!sfxEnabled) return;
      playSfxTone(196, 0.14, "sawtooth", 0, 0.17, 130);
      playSfxTone(146, 0.2, "sawtooth", 0.12, 0.17, 98);
    },
    powerup() {
      if (!sfxEnabled) return;
      const notes = [523, 659, 784, 1046, 1318];
      notes.forEach((n, idx) => playSfxTone(n, 0.09, "square", idx * 0.065, 0.17));
    },
    fanfare() {
      if (!sfxEnabled) return;
      const seq = [
        [523, 0.09, 0.0],
        [659, 0.09, 0.09],
        [784, 0.09, 0.18],
        [1046, 0.14, 0.27],
        [784, 0.09, 0.42],
        [1046, 0.36, 0.52],
      ];
      seq.forEach(([f, d, t]) => playSfxTone(f, d, "square", t, 0.19));
    },
  };

  // Auto-unlock Web Audio on the very first user gesture so BGM starts automatically
  function bindFirstGestureUnlock() {
    const unlock = () => {
      if (bgmEnabled) {
        startBgm();
      }
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
    window.addEventListener("pointerdown", unlock, { passive: true });
    window.addEventListener("keydown", unlock, { passive: true });
  }
  bindFirstGestureUnlock();

  window.MarioAudio = {
    sfx,
    isSfxEnabled: () => sfxEnabled,
    isBgmEnabled: () => bgmEnabled,
    toggleSfx() {
      sfxEnabled = !sfxEnabled;
      localStorage.setItem(STORAGE_SFX, String(sfxEnabled));
      if (sfxEnabled) sfx.click();
      return sfxEnabled;
    },
    toggleBgm() {
      bgmEnabled = !bgmEnabled;
      localStorage.setItem(STORAGE_BGM, String(bgmEnabled));
      if (bgmEnabled) {
        eventIndex = 0;
        startBgm();
      } else {
        stopBgm();
      }
      return bgmEnabled;
    },
    unlockIfNeeded() {
      if (bgmEnabled && !schedulerTimer) {
        startBgm();
      }
    },
  };
})();
