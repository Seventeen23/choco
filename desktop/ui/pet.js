"use strict";
/*
 * Choco — a procedural chibi cat pet.
 *
 * Draws the cat on a canvas from scratch (no assets needed) and animates it
 * from a "mood" that the sync layer sets. Any state in the mood enum below
 * drives both an expression and a movement loop.
 */

const Mood = {
  happy: "happy",
  idle: "idle",
  busy: "busy",
  alert: "alert",
  sleepy: "sleepy",
  sad: "sad",
};

const MoodChipLabel = {
  happy: "caught up",
  idle: "chillin'",
  busy: "busy bee",
  alert: "heads up!",
  sleepy: "naptime",
  sad: "needs a pat",
};

const Pet = {
  canvas: null,
  ctx: null,
  mood: Mood.idle,
  tempMood: null, // short-lived override from interactions (hearts, jump)
  beat: 0,
  blink: { next: 0, phase: 0 },
  tailPhase: 0,
  bobPhase: 0,
  hearts: [],
  zzz: 0,
  walking: 0, // seconds to shuffle while idle
  walkDir: 1,
  padX: 0,
  facts: [
    "meow.",
    "* purrs *",
    "did you drink water today?",
    "I polish your daily report ✨",
    "one paw at a time.",
    "* bat at your cursor *",
    "remember the dentist thing?",
    "treat needed for stress relief 🍬",
    "your wallet is judging you",
    "nap = productivity",
  ],
  factTimer: 0,

  init(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.blink.next = Date.now() + 1500 + Math.random() * 2500;
    this.factTimer = Date.now() + 9000 + Math.random() * 8000;
    const loop = (now) => {
      this.tick(now);
      this.draw();
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  },

  setMood(mood) {
    this.mood = mood in Mood ? mood : Mood.idle;
    this.dispatchChange();
  },

  dispatchChange() {
    const evt = new CustomEvent("choco:mood", { detail: { mood: this.mood } });
    window.dispatchEvent(evt);
  },

  setTempMood(mood, ms) {
    this.tempMood = mood;
    clearTimeout(this._tmp);
    this._tmp = setTimeout(() => {
      this.tempMood = null;
    }, ms);
  },

  effectiveMood() {
    return this.tempMood || this.mood;
  },

  tick(now) {
    this.beat += 1;
    this.tailPhase = (this.beat * 0.06) % (Math.PI * 2);
    this.bobPhase = (this.beat * 0.1) % (Math.PI * 2);

    // blink occasionally (not while sleeping)
    if (this.effectiveMood() !== Mood.sleepy) {
      if (now >= this.blink.next) {
        this.blink.phase = 1;
        this.blink.next = now + 120 + Math.random() * 220;
      }
      if (this.blink.phase > 0) {
        this.blink.phase -= 0.03;
        if (this.blink.phase <= 0) {
          this.blink.phase = 0;
          this.blink.next = now + 1600 + Math.random() * 3200;
        }
      }
    } else {
      this.blink.phase = 0;
    }

    // idle wandering: shuffle a few steps every so often
    if (this.effectiveMood() === Mood.idle && this.walking <= 0) {
      if (Math.random() < 0.004) {
        this.walking = 1.2 + Math.random() * 1.5;
        this.walkDir = Math.random() < 0.5 ? -1 : 1;
      }
    }
    if (this.walking > 0) {
      this.walking -= 1 / 60;
      this.padX += this.walkDir;
      if (this.padX < -28 || this.padX > 28) this.walkDir *= -1;
      if (this.walking <= 0) this.padX = 0;
    }

    // floating hearts when happy / being petted
    if (Math.random() < (this.effectiveMood() === Mood.happy ? 0.03 : 0.005)) {
      this.hearts.push({ x: 80 + Math.random() * 80, y: 200, vy: 0.6, alpha: 1 });
    }
    for (const h of this.hearts) {
      h.y -= h.vy;
      h.alpha -= 0.012;
    }
    this.hearts = this.hearts.filter((h) => h.alpha > 0);

    // Zzz when sleeping
    if (this.effectiveMood() === Mood.sleepy && Math.random() < 0.03) {
      this.zzz = Date.now();
    }

    // ambient speech bubble
    if (now >= this.factTimer && !this._bubbleShownAt) {
      window.dispatchEvent(new CustomEvent("choco:bubble", { detail: { text: this.pickFact() } }));
      this._bubbleShownAt = now;
      this.factTimer = now + 12000 + Math.random() * 15000;
    }
    if (this._bubbleShownAt && now - this._bubbleShownAt > 3200) {
      this._bubbleShownAt = null;
      window.dispatchEvent(new CustomEvent("choco:bubble", { detail: { hide: true } }));
    }
  },

  pickFact() {
    const base = this.facts[Math.floor(Math.random() * this.facts.length)];
    const chip = MoodChipLabel[this.mood];
    return Math.random() < 0.25 && chip ? `${chip} · ${base}` : base;
  },

  // ----------------------------------------------------------------------
  // drawing
  // ----------------------------------------------------------------------

  draw() {
    const c = this.ctx;
    const mood = this.effectiveMood();
    c.clearRect(0, 0, 240, 256);

    const breathe = Math.sin(this.bobPhase) * 1.4;
    let bobY = 0;

    if (mood === Mood.happy) bobY = -Math.abs(Math.sin(this.bobPhase * 2)) * 8;
    else if (mood === Mood.busy) bobY = Math.sin(this.bobPhase) * 1.2;

    const tx = 120 + this.padX;
    const ty = 128 + bobY + (mood === Mood.sleepy ? 10 : 0);

    c.save();
    c.translate(tx, ty);

    this.drawTail(c, mood);
    this.drawBody(c, mood, breathe);
    this.drawPaws(c, mood);
    this.drawHead(c, mood, breathe);
    this.drawFace(c, mood);

    c.restore();

    if (mood === Mood.busy) this.drawSweat(c, tx, ty);
    if (mood === Mood.sleepy || this.zzz && Date.now() - this.zzz < 2000) {
      this.drawZzz(c, tx, ty);
    }
    this.drawHearts(c);
  },

  drawTail(c, mood) {
    const wag = Math.sin(this.tailPhase) * (mood === Mood.busy ? 10 : mood === Mood.happy ? 8 : 4);
    c.lineWidth = 12;
    c.lineCap = "round";
    c.strokeStyle = "#f0a35e";
    c.beginPath();
    c.moveTo(52, 48);
    c.quadraticCurveTo(34, 30, 40 + wag, 10);
    c.stroke();
  },

  drawBody(c, mood, breathe) {
    c.fillStyle = "#f0a35e";
    c.beginPath();
    c.ellipse(0, 34, 44, 34 + breathe, 0, 0, Math.PI * 2);
    c.fill();

    c.fillStyle = "#f8d2a0";
    c.beginPath();
    c.ellipse(0, 46, 24, 18, 0, 0, Math.PI * 2);
    c.fill();

    // little stripes down the tail-side of the body
    c.strokeStyle = "#df8b47";
    c.lineWidth = 4;
    c.lineCap = "round";
    for (const sx of [-32, -38]) {
      c.beginPath();
      c.moveTo(sx, 20);
      c.lineTo(sx, 12);
      c.stroke();
    }
  },

  drawPaws(c, mood) {
    c.fillStyle = "#f0a35e";
    c.beginPath();
    c.ellipse(-16, 66, 12, 8, 0, 0, Math.PI * 2);
    c.ellipse(16, 66, 12, 8, 0, 0, Math.PI * 2);
    c.fill();

    // busy typing paws jitter
    if (mood === Mood.busy) {
      const j = Math.sin(this.bobPhase * 3) * 1.5;
      c.beginPath();
      c.ellipse(-16 + j, 60, 10, 6, 0, 0, Math.PI * 2);
      c.ellipse(16 - j, 60, 10, 6, 0, 0, Math.PI * 2);
      c.fill();
    }
  },

  drawHead(c, mood, breathe) {
    const earLower = mood === Mood.sad ? 8 : 0;
    c.fillStyle = "#f0a35e";

    // ears
    const earY = -86 + earLower;
    c.beginPath();
    c.moveTo(-30, earY + 16);
    c.lineTo(-20, earY);
    c.lineTo(-8, earY + 16);
    c.closePath();
    c.fill();
    c.beginPath();
    c.moveTo(8, earY + 16);
    c.lineTo(20, earY);
    c.lineTo(30, earY + 16);
    c.closePath();
    c.fill();

    // inner ears
    c.fillStyle = mood === Mood.sad ? "#e8b7c0" : "#f6b9a8";
    c.beginPath();
    c.moveTo(-27, earY + 14);
    c.lineTo(-20, earY + 4);
    c.lineTo(-13, earY + 14);
    c.closePath();
    c.fill();
    c.beginPath();
    c.moveTo(13, earY + 14);
    c.lineTo(20, earY + 4);
    c.lineTo(27, earY + 14);
    c.closePath();
    c.fill();

    // head
    c.fillStyle = "#f0a35e";
    c.beginPath();
    let hrx = 34, hry = 30;
    if (mood === Mood.alert) { hrx = 35; hry = 31; }
    c.ellipse(0, -52, hrx, hry + breathe * 0.4, 0, 0, Math.PI * 2);
    c.fill();

    // forehead stripes
    c.strokeStyle = "#df8b47";
    c.lineWidth = 4;
    c.lineCap = "round";
    c.beginPath();
    c.moveTo(0, -84);
    c.lineTo(0, -74);
    c.moveTo(-12, -81);
    c.lineTo(-9, -72);
    c.moveTo(12, -81);
    c.lineTo(9, -72);
    c.stroke();

    // cheek fluff
    c.fillStyle = "#f0a35e";
    c.beginPath();
    c.ellipse(-32, -42, 8, 10, 0, 0, Math.PI * 2);
    c.fill();
    c.beginPath();
    c.ellipse(32, -42, 8, 10, 0, 0, Math.PI * 2);
    c.fill();
  },

  drawFace(c, mood) {
    const ex = 13; // eye x offset
    const eyesY = -56;

    if (mood === Mood.sleepy) {
      // closed sleepy eyes
      c.strokeStyle = "#5b3a21";
      c.lineWidth = 2.5;
      c.lineCap = "round";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex, eyesY, 7, Math.PI * 1.15, Math.PI * 1.85);
        c.stroke();
      }
    } else if (mood === Mood.happy || mood === Mood.sad) {
      const arc = mood === Mood.happy ? 1 : -1;
      c.strokeStyle = "#5b3a21";
      c.lineWidth = 2.6;
      c.lineCap = "round";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex, eyesY, 7, 0, Math.PI);
        c.stroke();
        if (mood === Mood.happy) {
          c.strokeStyle = "#5b3a21";
          c.beginPath();
          c.moveTo(s * ex - 5, eyesY + 7);
          c.quadraticCurveTo(s * ex, eyesY + 12, s * ex + 5, eyesY + 7);
          c.stroke();
        }
      }
      if (mood === Mood.sad) {
        c.beginPath();
        c.arc(-ex, eyesY, 7, Math.PI * 0.15, Math.PI * 0.85);
        c.stroke();
      }
      void arc;
    } else if (mood === Mood.alert) {
      // wide-open alert eyes
      c.fillStyle = "#3d2815";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex, eyesY, 7.2, 0, Math.PI * 2);
        c.fill();
      }
      c.fillStyle = "#fff";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex - 2, eyesY - 2, 2.2, 0, Math.PI * 2);
        c.fill();
      }
    } else {
      // normal eyes, occasionally blinking
      const blinkAmt = this.blink.phase > 0 ? Math.max(0, Math.min(1, this.blink.phase * 1.6)) : 0;
      c.fillStyle = "#3d2815";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex, eyesY, 6.4, 0, Math.PI * 2);
        c.fill();
      }
      if (blinkAmt > 0) {
        c.fillStyle = "#f0a35e";
        for (const s of [-1, 1]) {
          c.beginPath();
          c.arc(s * ex, eyesY, 6.4, 0, Math.PI * 2);
          c.fill();
          const ry = 6.4 * (1 - blinkAmt);
          c.fillStyle = "#3d2815";
          c.beginPath();
          c.ellipse(s * ex, eyesY, 6.4, Math.max(0.4, ry), 0, 0, Math.PI * 2);
          c.fill();
          c.fillStyle = "#f0a35e";
        }
      }
      // highlights
      c.fillStyle = "#fff";
      for (const s of [-1, 1]) {
        c.beginPath();
        c.arc(s * ex - 2, eyesY - 2, 2, 0, Math.PI * 2);
        c.fill();
      }
    }

    // nose
    c.fillStyle = "#e8796b";
    c.beginPath();
    c.moveTo(-4, -44);
    c.lineTo(4, -44);
    c.lineTo(0, -38);
    c.closePath();
    c.fill();

    // mouth
    c.strokeStyle = "#5b3a21";
    c.lineWidth = 2;
    c.lineCap = "round";
    c.beginPath();
    c.arc(-4, -34, 4.5, 0.15, Math.PI * 0.85);
    c.stroke();
    c.beginPath();
    c.arc(4, -34, 4.5, Math.PI * 0.15, Math.PI * 0.85);
    c.stroke();

    // whiskers
    c.strokeStyle = "rgba(90,60,35,0.6)";
    c.lineWidth = 1.6;
    for (const s of [-1, 1]) {
      c.beginPath();
      c.moveTo(s * 38, -48);
      c.lineTo(s * 52, -52);
      c.moveTo(s * 38, -42);
      c.lineTo(s * 52, -42);
      c.moveTo(s * 38, -36);
      c.lineTo(s * 50, -33);
      c.stroke();
    }

    // alert "!" thought mark
    if (mood === Mood.alert) {
      c.fillStyle = "#facc15";
      c.beginPath();
      c.arc(46, -74, 9, 0, Math.PI * 2);
      c.fill();
      c.fillStyle = "#78350f";
      c.font = "bold 14px sans-serif";
      c.textAlign = "center";
      c.fillText("!", 46, -69);
    }
  },

  drawSweat(c, tx, ty) {
    c.strokeStyle = "#7fb9d9";
    c.lineWidth = 2.5;
    c.lineCap = "round";
    c.beginPath();
    c.moveTo(tx + 42, ty - 96 + 4);
    c.quadraticCurveTo(tx + 48, ty - 102, tx + 42, ty - 106);
    c.stroke();
    c.fillStyle = "#a8d4ec";
    c.beginPath();
    c.arc(tx + 42, ty - 106, 3, 0, Math.PI * 2);
    c.fill();
  },

  drawZzz(c, tx, ty) {
    const z = (Date.now() % 1200) / 1200;
    const rise = z * 26;
    c.font = "bold 14px sans-serif";
    c.fillStyle = `rgba(90,80,120,${1 - z})`;
    c.textAlign = "center";
    c.fillText("z", tx + 34, ty - 96 - rise);
    c.font = "bold 11px sans-serif";
    c.fillText("Z", tx + 44, ty - 84 - rise * 0.8);
  },

  drawHearts(c) {
    for (const h of this.hearts) {
      const s = 1.4 * h.alpha;
      c.save();
      c.globalAlpha = Math.max(0, h.alpha);
      c.translate(h.x, h.y);
      c.scale(s, s);
      c.fillStyle = "#f47c9c";
      c.beginPath();
      c.moveTo(0, 4);
      c.bezierCurveTo(-5, -1, -3, -5, 0, -2);
      c.bezierCurveTo(3, -5, 5, -1, 0, 4);
      c.fill();
      c.restore();
    }
  },

  // ----------------------------------------------------------------------
  // interactions
  // ----------------------------------------------------------------------

  pet() {
    this.setTempMood(Mood.happy, 1800);
    window.dispatchEvent(new CustomEvent("choco:bubble", { detail: { text: "purr purr 🥰" } }));
  },

  poke() {
    this.setTempMood(Mood.alert, 1500);
    window.dispatchEvent(new CustomEvent("choco:bubble", { detail: { text: "meow?! 😾" } }));
  },

  walkLeft() {
    this.padX -= 3;
  },
  walkRight() {
    this.padX += 3;
  },
};