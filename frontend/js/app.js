/**
 * Super Mario Digit Quest — Main SPA Controller & Views
 */
(function () {
  const { MarioAPI, MarioSprites, MarioAudio, DigitCanvas } = window;

  const state = {
    route: "landing",
    player: null,
    isAdmin: false,
    currentTarget: null,
    activeCanvas: null,
    lastPreviewUrl: null,
    lastSubmittedDigit: null,
    submitting: false,
    adminFilters: {
      digit: "all",
      participant_id: "all",
      status: "valid",
    },
  };

  const root = document.getElementById("app-root");
  const toastLayer = document.getElementById("toast-layer");
  const celebrationOverlay = document.getElementById("celebration-overlay");

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showToast(title, body, iconName = "coin") {
    const el = document.createElement("div");
    el.className = "toast-item";
    el.innerHTML = `
      <div style="width:28px;height:28px;flex-shrink:0;">${MarioSprites.icon(iconName)}</div>
      <div>
        <div style="font-weight:900;font-size:13px;color:#FBD000;">${esc(title)}</div>
        <div style="font-size:12px;color:#E2E8F0;">${esc(body)}</div>
      </div>
    `;
    toastLayer.appendChild(el);
    window.setTimeout(() => {
      el.remove();
    }, 3600);
  }

  function showCelebration(events) {
    const lines = [];
    if (events.leveledUp && state.player) {
      const lvl = state.player.level_info;
      lines.push(`
        <div style="margin:10px 0;padding:10px;background:#DBEAFE;border:2px solid #1D4ED8;border-radius:12px;">
          <strong style="color:#1E3A8A;">LEVEL UP! ${esc(lvl.world)} — ${esc(lvl.world_name)}</strong>
          <div style="font-size:13px;">New Rank: ${esc(lvl.rank)}</div>
        </div>
      `);
    }
    (events.challenges || []).forEach((ch) => {
      lines.push(`
        <div style="margin:8px 0;padding:10px;background:#DCFCE7;border:2px solid #16A34A;border-radius:12px;">
          <strong style="color:#14532D;">Challenge Clear: ${esc(ch.title)}</strong>
          <div style="font-size:13px;">+${ch.reward_score} pts &amp; +${ch.reward_coins} coins!</div>
        </div>
      `);
    });
    (events.achievements || []).forEach((ach) => {
      lines.push(`
        <div style="margin:8px 0;padding:10px;background:#FEF9C3;border:2px solid #CA8A04;border-radius:12px;">
          <strong style="color:#854D0E;">Badge Unlocked: ${esc(ach.title)}</strong>
          <div style="font-size:13px;">${esc(ach.description)}</div>
        </div>
      `);
    });

    if (lines.length === 0) return;

    celebrationOverlay.innerHTML = `
      <div class="celebration-modal">
        <div style="width:54px;height:54px;margin:0 auto 10px;">${MarioSprites.icon("star")}</div>
        <h2 style="margin:0 0 8px;font-size:26px;">COURSE CLEAR!</h2>
        <p style="margin:0 0 12px;font-size:14px;color:#4B5563;">Amazing contribution to the digit dataset!</p>
        ${lines.join("")}
        <button id="close-celebration-btn" class="btn-arcade btn-red" style="margin-top:14px;width:100%;">
          KEEP COLLECTING!
        </button>
      </div>
    `;
    celebrationOverlay.classList.remove("hidden");
    document.getElementById("close-celebration-btn").addEventListener("click", () => {
      MarioAudio.sfx.click();
      celebrationOverlay.classList.add("hidden");
    });
  }

  function updateHud() {
    const statsEl = document.getElementById("hud-player-stats");

    document.querySelectorAll(".nav-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.route === state.route);
    });

    if (state.player) {
      statsEl.classList.remove("hidden");
      document.getElementById("hud-coins").textContent = `x${state.player.coins}`;
      document.getElementById("hud-score").textContent = String(state.player.score).padStart(6, "0");
      document.getElementById("hud-world").textContent = `Lv.${state.player.level_info.level} ${state.player.level_info.world.replace("World ", "W")}`;
      document.getElementById("hud-username").textContent = state.player.username;
      document.getElementById("hud-avatar-icon").innerHTML = MarioSprites.avatar(state.player.avatar);
    } else {
      statsEl.classList.add("hidden");
    }

    const bgmBtn = document.getElementById("toggle-bgm-btn");
    const sfxBtn = document.getElementById("toggle-sfx-btn");
    bgmBtn.classList.toggle("active", MarioAudio.isBgmEnabled());
    bgmBtn.querySelector(".audio-label").textContent = MarioAudio.isBgmEnabled() ? "BGM ON" : "BGM OFF";
    sfxBtn.classList.toggle("active", MarioAudio.isSfxEnabled());
    sfxBtn.querySelector(".audio-label").textContent = MarioAudio.isSfxEnabled() ? "SFX ON" : "SFX OFF";
  }

  async function ensurePlayer() {
    if (state.player) return state.player;
    const res = await MarioAPI.quickStart({});
    MarioAPI.setToken(res.token);
    state.player = res.player;
    updateHud();
    return state.player;
  }

  function navigate(route) {
    const valid = ["landing", "play", "dashboard", "leaderboard", "admin"];
    if (!valid.includes(route)) route = "landing";
    state.route = route;
    if (window.location.hash !== `#${route}`) {
      window.history.replaceState(null, "", `#${route}`);
    }
    updateHud();
    renderRoute();
  }

  function renderDigitDistributionChart(digitCounts, targetPerDigit, underrepresented = []) {
    const counts = Array.from({ length: 10 }, (_, d) => Number(digitCounts[String(d)] || 0));
    const maxVal = Math.max(targetPerDigit || 10, ...counts, 1);
    const lowSet = new Set((underrepresented || []).map(Number));

    return `
      <div class="digit-chart-grid">
        ${counts
          .map((cnt, d) => {
            const pct = Math.min(100, Math.round((cnt / maxVal) * 100));
            const isLow = lowSet.has(d);
            return `
              <div class="digit-pipe-col" title="Digit ${d}: ${cnt} samples">
                <span class="digit-count-lbl">${cnt}</span>
                <div class="pipe-meter-outer">
                  <div class="pipe-meter-fill ${isLow ? "low" : ""}" style="height:${pct}%"></div>
                </div>
                <span class="digit-badge">${d}</span>
              </div>
            `;
          })
          .join("")}
      </div>
    `;
  }

  /* ========================================================================
     A. LANDING PAGE
     ======================================================================== */
  async function renderLanding() {
    root.innerHTML = `<div class="game-card loading-card"><div class="q-block-mini bounce">?</div><p>Loading World Stats...</p></div>`;
    let data = {
      dataset_stats: {
        total_valid_samples: 0,
        active_contributors: 0,
        balance_score: 100,
        digit_counts: Object.fromEntries(Array.from({ length: 10 }, (_, i) => [String(i), 0])),
        underrepresented_digits: [],
        target_per_digit: 50,
      },
      top_players: [],
    };
    try {
      data = await MarioAPI.publicStats();
    } catch (_) {}

    const ds = data.dataset_stats;
    root.innerHTML = `
      <section class="game-card hero-banner">
        <div>
          <div class="hero-badge">⭐ DEEP LEARNING HANDWRITTEN DIGIT DATASET (0–9)</div>
          <h1 class="hero-title">Power Up AI by Drawing <span>Digits 0–9</span>!</h1>
          <p class="hero-copy">
            Welcome to <strong>Super Mario Digit Quest</strong>! Every handwritten digit you sketch on the Mushroom
            Kingdom pad becomes a clean, MNIST-ready <strong>28×28</strong> sample for training Convolutional Neural
            Networks. Collect coins, beat balanced-dataset challenges, unlock badges, and climb the leaderboard!
          </p>
          <div class="hero-actions">
            <button id="landing-start-btn" class="btn-arcade btn-red btn-lg">
              ▶ ${state.player ? "CONTINUE QUEST!" : "START GAME!"}
            </button>
            <button id="landing-board-btn" class="btn-arcade btn-gold btn-lg">
              🏆 LEADERBOARD
            </button>
          </div>
        </div>

        <div class="hero-stage">
          <div class="floating-coin">${MarioSprites.icon("coin")}</div>
          <div class="hero-blocks-row">
            <div class="brick-block"></div>
            <button id="hero-q-block" class="q-block" title="Tap the Question Block!" style="cursor:pointer;">?</button>
            <div class="brick-block"></div>
          </div>
          <div style="background:rgba(15,23,42,0.86);color:#fff;padding:8px 14px;border-radius:10px;border:2px solid #000;font-size:13px;font-weight:800;">
            Tap ? Block · Draw 0–9 · Earn Coins &amp; Train CNNs
          </div>
        </div>
      </section>

      <section class="landing-grid">
        <div class="kpi-tile">
          <div class="kpi-label">Valid Digits Collected</div>
          <div class="kpi-value">${ds.total_valid_samples}</div>
          <div class="kpi-sub">Original + 28×28 MNIST-normalized</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">Active Contributors</div>
          <div class="kpi-value">${ds.active_contributors}</div>
          <div class="kpi-sub">Unique writers for style diversity</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">Dataset Balance Score</div>
          <div class="kpi-value">${ds.balance_score}%</div>
          <div class="kpi-sub">Uniformity across digits 0–9</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">Focus Digits Needed</div>
          <div class="kpi-value" style="font-size:22px;">
            ${ds.underrepresented_digits.length ? ds.underrepresented_digits.join(", ") : "Balanced!"}
          </div>
          <div class="kpi-sub">Auto-prioritized for bonus coins</div>
        </div>
      </section>

      <section class="landing-split">
        <div class="game-card">
          <div class="card-header-bar">
            <div>
              <h2 class="section-title">Live Global Digit Distribution (0–9)</h2>
              <p class="sub-muted">Gold meters highlight underrepresented digits that earn 2× bonus coins.</p>
            </div>
          </div>
          ${renderDigitDistributionChart(ds.digit_counts, ds.target_per_digit, ds.underrepresented_digits)}
        </div>

        <div class="game-card">
          <div class="card-header-bar">
            <h2 class="section-title">Top Heroes</h2>
            <button class="btn-arcade btn-slate btn-sm" data-goto="leaderboard">Full Board</button>
          </div>
          ${
            data.top_players.length === 0
              ? `<p class="sub-muted">No players yet — be the first hero to start collecting!</p>`
              : `<div class="challenges-list">
                  ${data.top_players
                    .map(
                      (p) => `
                    <div class="challenge-item">
                      <strong style="font-family:var(--font-mono);width:26px;">#${p.rank}</strong>
                      <div style="width:28px;height:28px;">${MarioSprites.avatar(p.avatar)}</div>
                      <div class="challenge-body">
                        <div class="challenge-top">
                          <span>${esc(p.username)}</span>
                          <span>${p.score} pts</span>
                        </div>
                        <div class="challenge-desc">${p.valid_samples} digits · ${esc(p.world)}</div>
                      </div>
                    </div>
                  `
                    )
                    .join("")}
                </div>`
          }
        </div>
      </section>
    `;

    document.getElementById("landing-start-btn").addEventListener("click", () => {
      MarioAudio.sfx.powerup();
      navigate("play");
    });
    document.getElementById("landing-board-btn").addEventListener("click", () => {
      MarioAudio.sfx.click();
      navigate("leaderboard");
    });
    const qBlock = document.getElementById("hero-q-block");
    qBlock.addEventListener("click", () => {
      MarioAudio.sfx.coin();
      qBlock.classList.remove("bump");
      void qBlock.offsetWidth;
      qBlock.classList.add("bump");
      showToast("+100 Bonus Vibe!", "Hit Start Game to collect real digits!", "coin");
    });
    root.querySelectorAll("[data-goto]").forEach((el) =>
      el.addEventListener("click", () => {
        MarioAudio.sfx.click();
        navigate(el.dataset.goto);
      })
    );
  }

  /* ========================================================================
     C. CORE GAMEPLAY INTERFACE (Instant Play — No Login/Password)
     ======================================================================== */
  async function renderPlay() {
    root.innerHTML = `<div class="game-card loading-card"><div class="q-block-mini bounce">?</div><p>Entering Mushroom Kingdom...</p></div>`;

    let dashData = null;
    try {
      await ensurePlayer();
      const [nextTarget, dash] = await Promise.all([
        state.currentTarget ? Promise.resolve(state.currentTarget) : MarioAPI.nextDigit(),
        MarioAPI.dashboard(),
      ]);
      state.currentTarget = nextTarget;
      state.player = dash.player;
      dashData = dash;
      updateHud();
    } catch (err) {
      root.innerHTML = `<div class="game-card"><p class="form-error">${esc(err.message)}</p></div>`;
      return;
    }

    const tgt = state.currentTarget;
    const lvl = state.player.level_info;
    const activeChallenges = (dashData.challenges || []).filter((c) => !c.completed).slice(0, 3);

    root.innerHTML = `
      <div class="play-layout">
        <!-- Left: Primary Handwriting Stage -->
        <section class="game-card canvas-stage-card">
          <div class="target-prompt-bar">
            <div id="target-q-block" class="q-block target-q-box">${tgt.digit}</div>
            <div class="target-copy">
              <div class="prompt-eyebrow">TARGET DIGIT (0–9 ONLY)</div>
              <h2 id="target-heading">Draw the digit <span style="color:#FBD000;">${tgt.digit}</span></h2>
              <div id="bonus-need-badge" class="${tgt.is_bonus_need ? "" : "hidden"}">
                <span class="bonus-need-pill">⭐ 2× COINS · BONUS NEED (+50 PTS)</span>
              </div>
              <div id="normal-need-note" class="${tgt.is_bonus_need ? "hidden" : ""}" style="font-size:12px;color:#CBD5E1;">
                Write naturally in the center of the pad
              </div>
            </div>
          </div>

          <div id="canvas-frame" class="canvas-frame">
            <canvas id="digit-canvas" class="digit-canvas" aria-label="Handwriting digit drawing canvas"></canvas>
            <div class="canvas-guide-corners"></div>
          </div>

          <div class="canvas-controls">
            <button id="btn-clear-canvas" type="button" class="btn-arcade btn-slate">
              ✕ CLEAR
            </button>
            <button id="btn-undo-canvas" type="button" class="btn-arcade btn-gold" disabled>
              ↩ UNDO
            </button>
            <button id="btn-submit-digit" type="button" class="btn-arcade btn-green btn-lg" disabled>
              ✔ SUBMIT DIGIT
            </button>
          </div>

          <div id="play-feedback" class="feedback-banner hidden"></div>
        </section>

        <!-- Right: Live Progress, Streak, 28x28 Preview & Active Challenges -->
        <aside class="side-hud-stack">
          <div class="game-card">
            <div class="card-header-bar" style="margin-bottom:8px;">
              <div>
                <strong style="font-size:16px;">${esc(lvl.world)}: ${esc(lvl.world_name)}</strong>
                <div style="font-size:12px;color:#64748B;">Rank: ${esc(lvl.rank)}</div>
              </div>
              <span class="pill-tag">Level ${lvl.level}</span>
            </div>
            <div class="level-progress-wrap">
              <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:800;margin-bottom:4px;">
                <span>World Progress</span>
                <span>${lvl.next_world ? `${lvl.samples_to_next} more to ${esc(lvl.next_world)}` : "MAX LEVEL!"}</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${lvl.progress_pct}%"></div>
              </div>
            </div>

            <div class="mini-stats-row">
              <div class="mini-stat-box">
                <small>Valid Digits</small>
                <strong id="side-valid-count">${state.player.valid_samples}</strong>
              </div>
              <div class="mini-stat-box">
                <small>Streak</small>
                <strong id="side-streak">🔥 ${state.player.streak}</strong>
              </div>
              <div class="mini-stat-box">
                <small>Coins</small>
                <strong id="side-coins">${state.player.coins}</strong>
              </div>
            </div>
          </div>

          <div class="game-card">
            <h3 style="margin:0 0 10px;font-size:15px;font-weight:900;">28×28 CNN Preprocessed Output</h3>
            <div class="cnn-preview-box">
              <img id="cnn-preview-img" class="cnn-preview-img ${state.lastPreviewUrl ? "" : "hidden"}"
                   src="${state.lastPreviewUrl || ""}" alt="28x28 preprocessed digit preview" />
              <div id="cnn-preview-placeholder" class="${state.lastPreviewUrl ? "hidden" : ""}"
                   style="width:64px;height:64px;border:2px dashed #475569;border-radius:8px;display:grid;place-items:center;font-size:11px;color:#94A3B8;text-align:center;">
                28×28
              </div>
              <div style="font-size:12px;line-height:1.45;color:#CBD5E1;">
                <div id="cnn-preview-label" style="font-weight:800;color:#FBD000;">
                  ${state.lastSubmittedDigit !== null ? `Last Saved: Digit ${state.lastSubmittedDigit}` : "Waiting for your first submission"}
                </div>
                <div>Grayscale · 28×28 px · Center-of-mass padded · MNIST-ready</div>
              </div>
            </div>
          </div>

          <div class="game-card">
            <div class="card-header-bar" style="margin-bottom:10px;">
              <h3 style="margin:0;font-size:15px;font-weight:900;">Active Challenges</h3>
              <button class="btn-arcade btn-slate btn-sm" id="goto-dash-btn">All</button>
            </div>
            <div id="side-challenges-list" class="challenges-list">
              ${renderChallengesHtml(activeChallenges, true)}
            </div>
          </div>
        </aside>
      </div>
    `;

    const canvasEl = document.getElementById("digit-canvas");
    const clearBtn = document.getElementById("btn-clear-canvas");
    const undoBtn = document.getElementById("btn-undo-canvas");
    const submitBtn = document.getElementById("btn-submit-digit");
    const feedbackEl = document.getElementById("play-feedback");

    const dc = new DigitCanvas(canvasEl, (status) => {
      undoBtn.disabled = !status.canUndo;
      submitBtn.disabled = !status.hasInk || state.submitting;
    });
    state.activeCanvas = dc;

    clearBtn.addEventListener("click", () => {
      MarioAudio.sfx.clear();
      dc.clear();
      feedbackEl.classList.add("hidden");
    });

    undoBtn.addEventListener("click", () => {
      MarioAudio.sfx.click();
      dc.undo();
    });

    document.getElementById("goto-dash-btn").addEventListener("click", () => {
      MarioAudio.sfx.click();
      navigate("dashboard");
    });

    async function handleSubmit() {
      if (state.submitting) return;
      if (!dc.hasInk()) {
        MarioAudio.sfx.error();
        feedbackEl.className = "feedback-banner error";
        feedbackEl.textContent = "Canvas is empty! Draw the requested digit first.";
        feedbackEl.classList.remove("hidden");
        return;
      }

      state.submitting = true;
      submitBtn.disabled = true;
      submitBtn.textContent = "SAVING...";
      feedbackEl.classList.add("hidden");

      try {
        const payload = dc.exportPayload();
        const res = await MarioAPI.submitSample({
          digit: state.currentTarget.digit,
          ...payload,
        });

        state.player = res.player;
        state.currentTarget = res.next_target;
        state.lastPreviewUrl = res.sample.preprocessed_url;
        state.lastSubmittedDigit = res.sample.digit;
        updateHud();

        // Audio & block bump + floating coin reward
        if (res.leveled_up || res.new_challenges.length > 0 || res.new_achievements.length > 0) {
          MarioAudio.sfx.fanfare();
        } else if (res.reward.is_bonus_need) {
          MarioAudio.sfx.bonusCoin();
        } else {
          MarioAudio.sfx.coin();
        }

        const qBlock = document.getElementById("target-q-block");
        qBlock.classList.remove("bump");
        void qBlock.offsetWidth;
        qBlock.classList.add("bump");

        const frame = document.getElementById("canvas-frame");
        const pop = document.createElement("div");
        pop.className = "coin-pop-float";
        pop.textContent = `+${res.reward.total_points} PTS · +${res.reward.coins} COIN${res.reward.coins > 1 ? "S" : ""}`;
        frame.appendChild(pop);
        window.setTimeout(() => pop.remove(), 950);

        // Update target & side panel smoothly without re-mounting the canvas DOM
        qBlock.textContent = res.next_target.digit;
        document.getElementById("target-heading").innerHTML = `Draw the digit <span style="color:#FBD000;">${res.next_target.digit}</span>`;
        document.getElementById("bonus-need-badge").classList.toggle("hidden", !res.next_target.is_bonus_need);
        document.getElementById("normal-need-note").classList.toggle("hidden", res.next_target.is_bonus_need);

        document.getElementById("side-valid-count").textContent = res.player.valid_samples;
        document.getElementById("side-streak").textContent = `🔥 ${res.player.streak}`;
        document.getElementById("side-coins").textContent = res.player.coins;

        const prevImg = document.getElementById("cnn-preview-img");
        prevImg.src = res.sample.preprocessed_url;
        prevImg.classList.remove("hidden");
        document.getElementById("cnn-preview-placeholder").classList.add("hidden");
        document.getElementById("cnn-preview-label").textContent = `Last Saved: Digit ${res.sample.digit}`;

        // Update world progress bar & challenges asynchronously
        MarioAPI.dashboard()
          .then((d) => {
            const fill = root.querySelector(".progress-fill");
            if (fill) fill.style.width = `${d.player.level_info.progress_pct}%`;
            const listEl = document.getElementById("side-challenges-list");
            if (listEl) {
              const active = (d.challenges || []).filter((c) => !c.completed).slice(0, 3);
              listEl.innerHTML = renderChallengesHtml(active, true);
            }
          })
          .catch(() => {});

        feedbackEl.className = "feedback-banner success";
        feedbackEl.textContent = `Saved Digit ${res.sample.digit}! +${res.reward.total_points} pts (+${res.reward.coins} coin${res.reward.coins > 1 ? "s" : ""})! Now draw ${res.next_target.digit}.`;
        feedbackEl.classList.remove("hidden");

        dc.clear();

        if (res.leveled_up || res.new_challenges.length > 0 || res.new_achievements.length > 0) {
          showCelebration({
            leveledUp: res.leveled_up,
            challenges: res.new_challenges,
            achievements: res.new_achievements,
          });
        }
      } catch (err) {
        MarioAudio.sfx.error();
        feedbackEl.className = "feedback-banner error";
        feedbackEl.textContent = err.message || "Could not submit digit.";
        feedbackEl.classList.remove("hidden");
      } finally {
        state.submitting = false;
        submitBtn.textContent = "✔ SUBMIT DIGIT";
        submitBtn.disabled = !dc.hasInk();
      }
    }

    submitBtn.addEventListener("click", handleSubmit);
  }

  function renderChallengesHtml(challenges, compact = false) {
    if (!challenges || challenges.length === 0) {
      return `<p class="sub-muted">All challenges completed! You conquered the Kingdom!</p>`;
    }
    return challenges
      .map(
        (ch) => `
      <div class="challenge-item ${ch.completed ? "done" : ""}">
        <div class="challenge-icon">${MarioSprites.icon(ch.icon)}</div>
        <div class="challenge-body">
          <div class="challenge-top">
            <span>${esc(ch.title)}</span>
            <span>${ch.completed ? "CLEAR! ⭐" : `${ch.progress}/${ch.target}`}</span>
          </div>
          ${compact ? "" : `<div class="challenge-desc">${esc(ch.description)} · Reward: +${ch.reward_score} pts, +${ch.reward_coins} coins</div>`}
          <div class="progress-track" style="height:10px;margin-top:4px;">
            <div class="progress-fill ${ch.completed ? "" : "gold"}" style="width:${ch.progress_pct}%"></div>
          </div>
        </div>
      </div>
    `
      )
      .join("");
  }

  /* ========================================================================
     D. PLAYER DASHBOARD
     ======================================================================== */
  async function renderDashboard() {
    root.innerHTML = `<div class="game-card loading-card"><div class="q-block-mini bounce">?</div><p>Loading Player Dashboard...</p></div>`;

    let data;
    try {
      await ensurePlayer();
      data = await MarioAPI.dashboard();
      state.player = data.player;
      updateHud();
    } catch (err) {
      root.innerHTML = `<div class="game-card"><p class="form-error">${esc(err.message)}</p></div>`;
      return;
    }

    const p = data.player;
    const lvl = p.level_info;
    const personalTarget = Math.max(10, ...Object.values(data.digit_counts).map(Number));
    const avatars = ["mario", "luigi", "toad", "yoshi", "peach", "star"];

    root.innerHTML = `
      <section class="game-card" style="margin-bottom:20px;">
        <div class="card-header-bar">
          <div style="display:flex;align-items:center;gap:14px;">
            <div style="width:58px;height:58px;padding:6px;background:#FEF9C3;border:3px solid #1E293B;border-radius:14px;">
              ${MarioSprites.avatar(p.avatar)}
            </div>
            <div>
              <h1 class="section-title">${esc(p.username)}</h1>
              <p class="sub-muted">${esc(lvl.world)}: ${esc(lvl.world_name)} · Rank: <strong>${esc(lvl.rank)}</strong></p>
            </div>
          </div>
          <button id="dash-play-btn" class="btn-arcade btn-red">▶ BACK TO GAME</button>
        </div>

        <div class="landing-grid" style="margin-bottom:14px;">
          <div class="kpi-tile">
            <div class="kpi-label">Your Valid Samples</div>
            <div class="kpi-value">${p.valid_samples}</div>
            <div class="kpi-sub">Global total: ${data.global_stats.total_valid_samples}</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Total Score</div>
            <div class="kpi-value">${p.score}</div>
            <div class="kpi-sub">Best streak: ${p.best_streak}</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Coins Collected</div>
            <div class="kpi-value">${p.coins}</div>
            <div class="kpi-sub">Bonus-need digits: ${p.bonus_digits_count}</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Badges &amp; Quests</div>
            <div class="kpi-value">${p.achievements_count}/${data.achievements.length}</div>
            <div class="kpi-sub">${p.challenges_count}/${data.challenges.length} challenges clear</div>
          </div>
        </div>

        <div>
          <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:800;margin-bottom:5px;">
            <span>Level ${lvl.level} Progress</span>
            <span>${lvl.next_world ? `${lvl.samples_to_next} samples until ${esc(lvl.next_world)}` : "Max World Mastered!"}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${lvl.progress_pct}%"></div>
          </div>
        </div>

        <form id="profile-customize-form" style="margin-top:16px;padding-top:14px;border-top:2px solid #E2E8F0;display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
          <label style="font-size:12px;font-weight:900;color:#475569;" for="profile-nickname">Hero Nickname:</label>
          <input id="profile-nickname" class="form-input" style="width:200px;padding:7px 10px;font-size:14px;" type="text" maxlength="24" value="${esc(p.username)}" required />
          <div style="display:flex;gap:6px;flex-wrap:wrap;" id="dash-avatar-picker">
            ${avatars
              .map(
                (av) => `
              <button type="button" class="avatar-option ${p.avatar === av ? "selected" : ""}" data-avatar="${av}" style="padding:4px 6px;">
                ${MarioSprites.avatar(av)}
              </button>
            `
              )
              .join("")}
          </div>
          <button type="submit" class="btn-arcade btn-gold btn-sm">Save Name &amp; Avatar</button>
          <span id="profile-save-msg" style="font-size:12px;font-weight:800;"></span>
        </form>
      </section>

      <section class="game-card" style="margin-bottom:20px;">
        <div class="card-header-bar">
          <div>
            <h2 class="section-title">Your Handwritten Digits (0–9)</h2>
            <p class="sub-muted">Track how many valid samples you have contributed for every digit.</p>
          </div>
        </div>
        ${renderDigitDistributionChart(data.digit_counts, personalTarget)}
      </section>

      <section class="dashboard-two-col">
        <div class="game-card">
          <h2 class="section-title" style="margin-bottom:12px;">Missions &amp; Challenges</h2>
          <div class="challenges-list">
            ${renderChallengesHtml(data.challenges, false)}
          </div>
        </div>

        <div class="game-card">
          <h2 class="section-title" style="margin-bottom:12px;">Achievements &amp; Badges</h2>
          <div class="achievements-grid">
            ${data.achievements
              .map(
                (a) => `
              <div class="achievement-card ${a.unlocked ? "unlocked" : ""}">
                ${MarioSprites.icon(a.icon)}
                <strong style="font-size:13px;">${esc(a.title)}</strong>
                <span style="font-size:11px;color:#475569;">${esc(a.description)}</span>
                <span class="pill-tag ${a.unlocked ? "" : "warn"}">${a.unlocked ? "UNLOCKED" : "LOCKED"}</span>
              </div>
            `
              )
              .join("")}
          </div>
        </div>
      </section>

      <section class="game-card" style="margin-top:20px;">
        <h2 class="section-title" style="margin-bottom:6px;">Your Recent Samples (Original vs 28×28)</h2>
        <p class="sub-muted" style="margin-bottom:14px;">Every submission keeps both the raw drawing and its centered 28×28 CNN input.</p>
        ${
          data.recent_samples.length === 0
            ? `<p class="sub-muted">You haven't submitted any digits yet. Jump into Play to collect your first coin!</p>`
            : `<div class="samples-gallery">
                ${data.recent_samples
                  .map(
                    (s) => `
                  <div class="sample-pair-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                      <span class="digit-badge">${s.digit}</span>
                      <span class="pill-tag">+${s.points_awarded} pts</span>
                    </div>
                    <div class="sample-pair-imgs">
                      <img class="sample-thumb" src="${s.original_url}" alt="Original digit ${s.digit}" title="Original Drawing" />
                      <img class="sample-thumb preprocessed" src="${s.preprocessed_url}" alt="28x28 digit ${s.digit}" title="28x28 MNIST Preprocessed" />
                    </div>
                    <div class="sample-meta">${new Date(s.created_at).toLocaleString()}</div>
                  </div>
                `
                  )
                  .join("")}
              </div>`
        }
      </section>
    `;

    document.getElementById("dash-play-btn").addEventListener("click", () => {
      MarioAudio.sfx.click();
      navigate("play");
    });

    let pickedAvatar = p.avatar;
    root.querySelectorAll("#dash-avatar-picker .avatar-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        MarioAudio.sfx.click();
        pickedAvatar = btn.dataset.avatar;
        root.querySelectorAll("#dash-avatar-picker .avatar-option").forEach((b) =>
          b.classList.toggle("selected", b === btn)
        );
      });
    });

    document.getElementById("profile-customize-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const msgEl = document.getElementById("profile-save-msg");
      const newName = document.getElementById("profile-nickname").value.trim();
      try {
        const res = await MarioAPI.updateProfile({ username: newName, avatar: pickedAvatar });
        state.player = res.player;
        updateHud();
        MarioAudio.sfx.powerup();
        msgEl.style.color = "#15803D";
        msgEl.textContent = "Saved!";
        renderDashboard();
      } catch (err) {
        MarioAudio.sfx.error();
        msgEl.style.color = "#DC2626";
        msgEl.textContent = err.message;
      }
    });
  }

  /* ========================================================================
     E. LEADERBOARD
     ======================================================================== */
  async function renderLeaderboard() {
    root.innerHTML = `<div class="game-card loading-card"><div class="q-block-mini bounce">?</div><p>Loading Mushroom Kingdom Rankings...</p></div>`;
    let data;
    try {
      data = await MarioAPI.leaderboard();
    } catch (err) {
      root.innerHTML = `<div class="game-card"><p class="form-error">${esc(err.message)}</p></div>`;
      return;
    }

    const entries = data.entries || [];
    const top3 = entries.slice(0, 3);
    const me = data.current_player;

    root.innerHTML = `
      <section class="game-card">
        <div class="card-header-bar">
          <div>
            <h1 class="section-title">🏆 Kingdom Leaderboard</h1>
            <p class="sub-muted">Ranked by score and valid digit samples (${data.total_players} total players).</p>
          </div>
          <button id="lb-play-btn" class="btn-arcade btn-red">▶ CLIMB RANKS</button>
        </div>

        ${
          me
            ? `
          <div style="background:#FEF9C3;border:3px solid #CA8A04;border-radius:14px;padding:12px 16px;margin-bottom:18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
            <div>
              <strong>Your Current Position: #${me.rank}</strong> · ${esc(me.username)} (${esc(me.world)})
            </div>
            <div style="font-family:var(--font-mono);font-weight:900;">
              ${me.score} pts · ${me.valid_samples} valid digits · ${me.achievements_count} badges
            </div>
          </div>
        `
            : ""
        }

        ${
          top3.length > 0
            ? `
          <div class="podium-grid">
            ${top3
              .map(
                (p) => `
              <div class="podium-card rank-${p.rank}">
                <div style="font-weight:900;font-size:18px;margin-bottom:6px;">
                  ${p.rank === 1 ? "👑 #1 CHAMPION" : p.rank === 2 ? "🥈 #2 RUNNER-UP" : "🥉 #3 HERO"}
                </div>
                <div style="width:46px;height:46px;margin:0 auto 6px;">${MarioSprites.avatar(p.avatar)}</div>
                <div style="font-weight:900;font-size:17px;">${esc(p.username)}</div>
                <div style="font-size:12px;color:#475569;margin:2px 0 8px;">Lv.${p.level} · ${esc(p.world)}</div>
                <div style="font-family:var(--font-mono);font-weight:900;font-size:16px;">${p.score} pts</div>
                <div style="font-size:12px;">${p.valid_samples} digits · ${p.coins} coins</div>
              </div>
            `
              )
              .join("")}
          </div>
        `
            : ""
        }

        <div class="table-wrap">
          <table class="mario-table">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Player</th>
                <th>Level / World</th>
                <th>Valid Samples</th>
                <th>Score</th>
                <th>Coins</th>
                <th>Badges</th>
              </tr>
            </thead>
            <tbody>
              ${
                entries.length === 0
                  ? `<tr><td colspan="7" style="text-align:center;padding:24px;">No contributors yet. Register and draw the first digit!</td></tr>`
                  : entries
                      .map(
                        (e) => `
                    <tr class="${e.is_current_player ? "me-row" : ""}">
                      <td><strong>#${e.rank}</strong></td>
                      <td>
                        <div class="player-cell">
                          ${MarioSprites.avatar(e.avatar)}
                          <span>${esc(e.username)} ${e.is_current_player ? '<span class="pill-tag">YOU</span>' : ""}</span>
                        </div>
                      </td>
                      <td>Lv.${e.level} · ${esc(e.world)}</td>
                      <td><strong>${e.valid_samples}</strong></td>
                      <td style="font-family:var(--font-mono);"><strong>${e.score}</strong></td>
                      <td>${e.coins}</td>
                      <td>${e.achievements_count}</td>
                    </tr>
                  `
                      )
                      .join("")
              }
            </tbody>
          </table>
        </div>
      </section>
    `;

    document.getElementById("lb-play-btn").addEventListener("click", () => {
      MarioAudio.sfx.click();
      navigate("play");
    });
  }

  /* ========================================================================
     F. ADMIN & DATASET MANAGEMENT
     ======================================================================== */
  async function renderAdmin() {
    root.innerHTML = `<div class="game-card loading-card"><div class="q-block-mini bounce">?</div><p>Checking Castle Admin Access...</p></div>`;

    try {
      const status = await MarioAPI.adminStatus();
      state.isAdmin = Boolean(status.is_admin);
    } catch (_) {
      state.isAdmin = false;
    }

    if (!state.isAdmin) {
      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="game-card">
            <div style="text-align:center;margin-bottom:14px;">
              <div style="width:46px;height:46px;margin:0 auto 8px;">${MarioSprites.icon("castle")}</div>
              <h1 class="section-title" style="justify-content:center;">Admin &amp; Dataset Management</h1>
              <p class="sub-muted">Sign in with the Castle Admin Passcode to inspect samples, monitor class balance, and export the dataset.</p>
            </div>
            <div id="admin-err" class="form-error hidden"></div>
            <form id="admin-login-form">
              <div class="form-group">
                <label for="admin-passcode">Admin Passcode</label>
                <input id="admin-passcode" class="form-input" type="password" required placeholder="Default: mario-admin-2026" />
              </div>
              <button type="submit" class="btn-arcade btn-blue btn-lg" style="width:100%;">🔓 UNLOCK ADMIN PANEL</button>
            </form>
            <p class="sub-muted" style="margin-top:12px;font-size:12px;text-align:center;">
              Configurable via <code>MARIO_ADMIN_KEY</code> environment variable (default: <code>mario-admin-2026</code>).
            </p>
          </div>
        </div>
      `;
      document.getElementById("admin-login-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const code = document.getElementById("admin-passcode").value;
        const errEl = document.getElementById("admin-err");
        errEl.classList.add("hidden");
        try {
          const res = await MarioAPI.adminLogin(code);
          MarioAPI.setAdminToken(res.admin_token);
          state.isAdmin = true;
          MarioAudio.sfx.powerup();
          renderAdmin();
        } catch (err) {
          MarioAudio.sfx.error();
          errEl.textContent = err.message || "Invalid passcode";
          errEl.classList.remove("hidden");
        }
      });
      return;
    }

    let overview, sampleData;
    try {
      [overview, sampleData] = await Promise.all([
        MarioAPI.adminOverview(),
        MarioAPI.adminSamples({ ...state.adminFilters, limit: 48, offset: 0 }),
      ]);
    } catch (err) {
      root.innerHTML = `<div class="game-card"><p class="form-error">${esc(err.message)}</p></div>`;
      return;
    }

    const ds = overview.dataset_stats;
    const participants = overview.participants || [];
    const samples = sampleData.samples || [];
    const storageMode = overview.storage_mode || "sqlite";

    root.innerHTML = `
      <section class="game-card" style="margin-bottom:20px;">
        <div class="card-header-bar">
          <div>
            <h1 class="section-title">🏰 Admin &amp; Deep Learning Dataset Control</h1>
            <p class="sub-muted">Monitor collection balance, review data quality, and export structured PyTorch/TensorFlow datasets.</p>
          </div>
          <a href="${MarioAPI.adminExportUrl()}" download="mario_digit_dataset.zip" id="admin-export-btn" class="btn-arcade btn-green">
            ⬇ EXPORT DATASET (.ZIP)
          </a>
        </div>

        <div class="landing-grid" style="margin-bottom:16px;">
          <div class="kpi-tile">
            <div class="kpi-label">Total Valid Samples</div>
            <div class="kpi-value">${ds.total_valid_samples}</div>
            <div class="kpi-sub">Removed: ${ds.total_removed_samples}</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Balance Score</div>
            <div class="kpi-value">${ds.balance_score}%</div>
            <div class="kpi-sub">Min ${ds.min_count} / Max ${ds.max_count} per digit</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Contributors</div>
            <div class="kpi-value">${ds.active_contributors} / ${ds.total_players}</div>
            <div class="kpi-sub">Active writers / total registered</div>
          </div>
          <div class="kpi-tile">
            <div class="kpi-label">Underrepresented Digits</div>
            <div class="kpi-value" style="font-size:20px;color:${ds.underrepresented_digits.length ? "#B45309" : "#15803D"};">
              ${ds.underrepresented_digits.length ? ds.underrepresented_digits.join(", ") : "All Balanced"}
            </div>
            <div class="kpi-sub">Mean per digit: ${ds.mean_count}</div>
          </div>
        </div>

        <div style="background:#EFF6FF;border:2px solid #3B82F6;border-radius:12px;padding:12px 14px;font-size:13px;margin-bottom:16px;">
          <strong>Storage Mode:</strong> <code>${esc(storageMode)}</code>
          ${
            storageMode === "ephemeral_sqlite"
              ? ` — <span style="color:#B45309;font-weight:800;">Ephemeral Vercel /tmp storage active. Set <code>POSTGRES_URL</code> or <code>DATABASE_URL</code> in Vercel Environment Variables for persistent dataset storage!</span>`
              : ``
          }
          <br/>
          <strong>Export Bundle Includes:</strong> <code>original_images/&lt;0-9&gt;/*.png</code>,
          <code>preprocessed_28x28/&lt;0-9&gt;/*.png</code> (MNIST white-on-black), <code>dataset_numpy.npz</code>
          (<code>X_train/val/test</code> normalized float32), participant-grouped <code>splits.json</code> (zero writer leakage),
          <code>metadata.csv</code>, <code>metadata.json</code>, and PyTorch/Keras starter guide in <code>README_DATASET.md</code>.
        </div>

        <h3 style="margin:0 0 6px;font-size:16px;">Global Digit Distribution (0–9)</h3>
        ${renderDigitDistributionChart(ds.digit_counts, ds.target_per_digit, ds.underrepresented_digits)}
      </section>

      <section class="game-card" style="margin-bottom:20px;">
        <h2 class="section-title" style="margin-bottom:12px;">Collection Statistics by Participant</h2>
        <div class="table-wrap">
          <table class="mario-table">
            <thead>
              <tr>
                <th>Participant</th>
                <th>Valid</th>
                <th>Removed</th>
                <th>Invalid Tries</th>
                <th>Score</th>
                <th>0</th><th>1</th><th>2</th><th>3</th><th>4</th><th>5</th><th>6</th><th>7</th><th>8</th><th>9</th>
              </tr>
            </thead>
            <tbody>
              ${
                participants.length === 0
                  ? `<tr><td colspan="15" style="text-align:center;padding:18px;">No participants registered yet.</td></tr>`
                  : participants
                      .map(
                        (pt) => `
                    <tr>
                      <td>
                        <div class="player-cell">
                          ${MarioSprites.avatar(pt.avatar)}
                          <span>${esc(pt.username)}</span>
                        </div>
                      </td>
                      <td><strong>${pt.valid_samples}</strong></td>
                      <td>${pt.removed_samples}</td>
                      <td>${pt.invalid_attempts}</td>
                      <td style="font-family:var(--font-mono);">${pt.score}</td>
                      ${Array.from({ length: 10 }, (_, d) => `<td>${pt.digit_counts[String(d)] || 0}</td>`).join("")}
                    </tr>
                  `
                      )
                      .join("")
              }
            </tbody>
          </table>
        </div>
      </section>

      <section class="game-card">
        <div class="card-header-bar">
          <div>
            <h2 class="section-title">Sample Quality Inspector (${sampleData.total} matching)</h2>
            <p class="sub-muted">Inspect original vs 28×28 preprocessed samples and remove invalid items if needed.</p>
          </div>
        </div>

        <div class="filter-bar">
          <label style="font-size:13px;font-weight:800;">
            Digit:
            <select id="admin-filter-digit" class="form-input" style="width:auto;padding:6px 10px;">
              <option value="all" ${state.adminFilters.digit === "all" ? "selected" : ""}>All (0–9)</option>
              ${Array.from(
                { length: 10 },
                (_, d) =>
                  `<option value="${d}" ${state.adminFilters.digit === String(d) ? "selected" : ""}>Digit ${d}</option>`
              ).join("")}
            </select>
          </label>
          <label style="font-size:13px;font-weight:800;">
            Participant:
            <select id="admin-filter-player" class="form-input" style="width:auto;padding:6px 10px;">
              <option value="all" ${state.adminFilters.participant_id === "all" ? "selected" : ""}>All Writers</option>
              ${participants
                .map(
                  (pt) =>
                    `<option value="${esc(pt.id)}" ${state.adminFilters.participant_id === pt.id ? "selected" : ""}>${esc(pt.username)}</option>`
                )
                .join("")}
            </select>
          </label>
          <label style="font-size:13px;font-weight:800;">
            Status:
            <select id="admin-filter-status" class="form-input" style="width:auto;padding:6px 10px;">
              <option value="valid" ${state.adminFilters.status === "valid" ? "selected" : ""}>Valid Only</option>
              <option value="removed" ${state.adminFilters.status === "removed" ? "selected" : ""}>Removed Only</option>
              <option value="all" ${state.adminFilters.status === "all" ? "selected" : ""}>All</option>
            </select>
          </label>
        </div>

        ${
          samples.length === 0
            ? `<p class="sub-muted">No samples match the current filters.</p>`
            : `<div class="samples-gallery">
                ${samples
                  .map(
                    (s) => `
                  <div class="sample-pair-card ${s.status === "removed" ? "removed" : ""}">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                      <span class="digit-badge">${s.digit}</span>
                      <span class="pill-tag ${s.status === "removed" ? "danger" : ""}">${s.status.toUpperCase()}</span>
                    </div>
                    <div class="sample-pair-imgs">
                      <img class="sample-thumb" src="${s.original_url}" alt="Original ${s.id}" />
                      <img class="sample-thumb preprocessed" src="${s.preprocessed_url}" alt="28x28 ${s.id}" />
                    </div>
                    <div class="sample-meta">
                      <strong>${esc(s.username)}</strong><br/>
                      ${s.original_width}×${s.original_height} · ${(s.active_pixel_ratio * 100).toFixed(1)}% ink<br/>
                      <span title="${esc(s.id)}">${esc(s.id)}</span>
                    </div>
                    ${
                      s.status === "valid"
                        ? `<button class="btn-arcade btn-red btn-sm admin-remove-btn" data-id="${esc(s.id)}">Remove Invalid</button>`
                        : `<button class="btn-arcade btn-green btn-sm admin-restore-btn" data-id="${esc(s.id)}">Restore Sample</button>`
                    }
                  </div>
                `
                  )
                  .join("")}
              </div>`
        }
      </section>
    `;

    document.getElementById("admin-filter-digit").addEventListener("change", (e) => {
      state.adminFilters.digit = e.target.value;
      renderAdmin();
    });
    document.getElementById("admin-filter-player").addEventListener("change", (e) => {
      state.adminFilters.participant_id = e.target.value;
      renderAdmin();
    });
    document.getElementById("admin-filter-status").addEventListener("change", (e) => {
      state.adminFilters.status = e.target.value;
      renderAdmin();
    });

    root.querySelectorAll(".admin-remove-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await MarioAPI.adminRemoveSample(btn.dataset.id, "Removed by admin quality review");
          MarioAudio.sfx.clear();
          showToast("Sample Removed", "Dataset counts and score updated.", "pipe");
          renderAdmin();
        } catch (err) {
          showToast("Error", err.message, "pipe");
        }
      });
    });

    root.querySelectorAll(".admin-restore-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await MarioAPI.adminRestoreSample(btn.dataset.id);
          MarioAudio.sfx.powerup();
          showToast("Sample Restored", "Sample restored to valid dataset.", "star");
          renderAdmin();
        } catch (err) {
          showToast("Error", err.message, "pipe");
        }
      });
    });
  }

  function renderRoute() {
    switch (state.route) {
      case "landing":
        return renderLanding();
      case "play":
        return renderPlay();
      case "dashboard":
        return renderDashboard();
      case "leaderboard":
        return renderLeaderboard();
      case "admin":
        return renderAdmin();
      default:
        return renderLanding();
    }
  }

  async function init() {
    // Wire global HUD navigation
    document.querySelectorAll("[data-route]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        MarioAudio.sfx.click();
        MarioAudio.unlockIfNeeded();
        navigate(el.dataset.route);
      });
    });

    document.getElementById("toggle-bgm-btn").addEventListener("click", () => {
      MarioAudio.toggleBgm();
      updateHud();
    });

    document.getElementById("toggle-sfx-btn").addEventListener("click", () => {
      MarioAudio.toggleSfx();
      updateHud();
    });

    // Attempt to restore existing hero profile automatically
    if (MarioAPI.getToken()) {
      try {
        const res = await MarioAPI.me();
        state.player = res.player;
      } catch (_) {
        MarioAPI.setToken("");
      }
    }

    const hashRoute = (window.location.hash || "").replace(/^#/, "");
    navigate(hashRoute || "landing");
  }

  window.addEventListener("hashchange", () => {
    const hashRoute = (window.location.hash || "").replace(/^#/, "");
    if (hashRoute && hashRoute !== state.route) {
      navigate(hashRoute);
    }
  });

  init();
})();
