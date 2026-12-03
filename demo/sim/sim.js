// Ordana Sak v0: simulation core (no DOM, runs in the browser and in Node).
// Everything here is SIMULATED: people, sensors and noise are models, not real-world data.
(function (root) {
  'use strict';

  const CFG = {
    spawnRadius: 6.5,        // m, where people appear
    contactDist: 0.45,       // m, counts as "reached the wearer"
    sensorRange: 6.0,        // m, rear camera + laser distance sensors (assumed)
    sensorHz: 15,            // Hz, typical multizone ToF frame rate (assumed)
    distNoise: 0.03,         // m, 1-sigma distance noise (assumed)
    bearingNoiseDeg: 5,      // deg, 1-sigma direction noise (assumed)
    visibleHalfAngle: 70,    // deg, the wearer's own eyes cover +-70 deg in front
    motors: 8,               // vibration motors around the torso
    intent: { maxDist: 4.5, closingSpeed: 2.2, ttc: 1.6, confirm: 2 },
    distanceOnly: { alarmDist: 1.6 },
    holdTime: 0.4,           // s, keep vibrating after the last positive sample
  };

  const SECTORS = ['front', 'front-right', 'right', 'back-right', 'back', 'back-left', 'left', 'front-left'];

  function makeRng(seed) { // mulberry32, deterministic for repeatable benchmarks
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Bearing from the wearer: 0 = forward (screen up, -y), positive = clockwise (to the right).
  function bearingDeg(x, y) { return Math.atan2(x, -y) * 180 / Math.PI; }
  function wrap(a) { while (a > 180) a -= 360; while (a <= -180) a += 360; return a; }
  function motorFor(b) {
    const step = 360 / CFG.motors;
    return ((Math.round(wrap(b) / step) % CFG.motors) + CFG.motors) % CFG.motors;
  }
  function inBlindZone(b) { return Math.abs(wrap(b)) > CFG.visibleHalfAngle; }
  function median(xs) {
    if (!xs.length) return null;
    const s = xs.slice().sort((p, q) => p - q), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  class World {
    constructor(mode, seed) {
      this.mode = mode; // 'intent' (Sak) or 'distance' (2013-style proximity only)
      this.rng = makeRng(seed == null ? Math.floor(Math.random() * 1e9) : seed);
      this.t = 0;
      this.agents = [];
      this.nextId = 1;
      this.sensorAcc = 0;
      this.events = [];
      this.stats = { rushers: 0, detected: 0, correctDir: 0, leadTimes: [], falseAlarms: 0, missed: 0 };
    }

    gauss() {
      let u = 0, v = 0;
      while (!u) u = this.rng();
      while (!v) v = this.rng();
      return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    }
    rand(a, b) { return a + this.rng() * (b - a); }
    blindBearing() {
      const half = CFG.visibleHalfAngle;
      return wrap(half + this.rng() * (360 - 2 * half));
    }

    // type: 'walker' (passes by), 'talker' (walks up slowly, stands, leaves), 'rusher' (charges at the wearer)
    spawn(type, opts) {
      opts = opts || {};
      const a = {
        id: this.nextId++, type, x: 0, y: 0, vx: 0, vy: 0, state: 'walk', timer: 0,
        alertOn: false, alertHold: 0, alerted: false, alertTime: null, alertMotor: null,
        firstMotor: null, trueMotorAtAlert: null, level: 0, posCount: 0, done: false,
        est: { d: null, vr: 0, b: 0 },
      };
      const R = CFG.spawnRadius;
      if (type === 'walker') {
        const th = this.rand(0, 2 * Math.PI);
        const p = this.rand(1.0, 2.5) * (this.rng() < 0.5 ? -1 : 1); // closest approach
        const L = 7.5, ux = Math.cos(th), uy = Math.sin(th), nx = -uy, ny = ux;
        const s = this.rand(1.2, 1.6);
        a.x = p * nx - L * ux; a.y = p * ny - L * uy;
        a.vx = ux * s; a.vy = uy * s; a.life = (2 * L) / s;
      } else {
        const bDeg = opts.bearing != null ? opts.bearing
          : (type === 'rusher' ? this.blindBearing() : this.rand(-180, 180));
        const b = bDeg * Math.PI / 180;
        a.x = R * Math.sin(b); a.y = -R * Math.cos(b);
        a.speed = this.rand(1.1, 1.4);
        if (type === 'rusher') {
          a.rushAt = this.rand(3.5, 5.0);
          a.rushSpeed = this.rand(4.0, 5.5);
          this.stats.rushers++;
        }
        if (type === 'talker') { a.stopAt = this.rand(1.0, 1.4); a.standFor = this.rand(1.5, 3.0); }
      }
      this.agents.push(a);
      return a;
    }

    step(dt) {
      this.t += dt;
      for (const a of this.agents) {
        if (a.done) continue;
        const d = Math.hypot(a.x, a.y);
        if (a.type === 'walker') {
          a.life -= dt;
          if (a.life <= 0) a.done = true;
        } else {
          const ux = -a.x / d, uy = -a.y / d; // unit vector toward the wearer
          if (a.type === 'rusher') {
            if (a.state === 'walk') {
              a.vx = ux * a.speed; a.vy = uy * a.speed;
              if (d <= a.rushAt) a.state = 'rush';
            }
            if (a.state === 'rush') {
              a.vx = ux * a.rushSpeed; a.vy = uy * a.rushSpeed;
              if (d <= CFG.contactDist) { a.state = 'hit'; a.vx = a.vy = 0; this.onContact(a); }
            } else if (a.state === 'hit') {
              a.timer += dt;
              if (a.timer > 0.8) a.done = true;
            }
          } else if (a.type === 'talker') {
            if (a.state === 'walk') {
              a.vx = ux * a.speed; a.vy = uy * a.speed;
              if (d <= a.stopAt) { a.state = 'stand'; a.vx = a.vy = 0; }
            } else if (a.state === 'stand') {
              a.timer += dt;
              if (a.timer > a.standFor) a.state = 'leave';
            } else if (a.state === 'leave') {
              a.vx = -ux * a.speed; a.vy = -uy * a.speed;
              if (d > CFG.spawnRadius) a.done = true;
            }
          }
        }
        a.x += a.vx * dt; a.y += a.vy * dt;
      }

      this.sensorAcc += dt;
      const sdt = 1 / CFG.sensorHz;
      while (this.sensorAcc >= sdt) { this.sensorAcc -= sdt; this.sense(sdt); }

      for (const a of this.agents) {
        if (a.alertOn) {
          a.alertHold -= dt;
          if (a.alertHold <= 0) { a.alertOn = false; a.level = 0; }
        }
      }
      this.agents = this.agents.filter(a => !a.done);
    }

    sense(sdt) {
      for (const a of this.agents) {
        if (a.done) continue;
        const d = Math.hypot(a.x, a.y);
        if (d > CFG.sensorRange) { a.est.d = null; a.est.vr = 0; a.posCount = 0; continue; }
        const dm = d + CFG.distNoise * this.gauss();
        const bm = wrap(bearingDeg(a.x, a.y) + CFG.bearingNoiseDeg * this.gauss());
        if (a.est.d !== null) {
          const vrRaw = (dm - a.est.d) / sdt;
          a.est.vr += 0.5 * (vrRaw - a.est.vr); // simple low-pass filter
        }
        a.est.d = dm; a.est.b = bm;

        const level = this.decide(a);
        if (level) {
          if (!a.alerted) this.onAlertStart(a, bm);
          a.alertOn = true; a.alertHold = CFG.holdTime; a.level = level; a.alertMotor = motorFor(bm);
        }
      }
    }

    decide(a) {
      const e = a.est;
      if (!inBlindZone(e.b)) { a.posCount = 0; return 0; } // the wearer can see it
      if (this.mode === 'distance') return e.d < CFG.distanceOnly.alarmDist ? 1 : 0;
      const c = CFG.intent, closing = -e.vr;
      const fast = e.d < c.maxDist && closing > c.closingSpeed && e.d / closing < c.ttc;
      a.posCount = fast ? a.posCount + 1 : 0;
      return a.posCount >= c.confirm ? 2 : 0;
    }

    onAlertStart(a, bm) {
      a.alerted = true;
      a.alertTime = this.t;
      a.firstMotor = motorFor(bm);
      a.trueMotorAtAlert = motorFor(bearingDeg(a.x, a.y));
      if (a.type !== 'rusher') this.stats.falseAlarms++;
      this.events.push({ t: this.t, id: a.id, type: a.type, sector: SECTORS[a.firstMotor] });
      if (this.events.length > 50) this.events.shift();
    }

    onContact(a) {
      if (a.alerted && a.alertTime <= this.t) {
        this.stats.detected++;
        this.stats.leadTimes.push(this.t - a.alertTime);
        if (a.firstMotor === a.trueMotorAtAlert) this.stats.correctDir++;
      } else {
        this.stats.missed++;
      }
    }

    motorLevels() {
      const levels = new Array(CFG.motors).fill(0);
      for (const a of this.agents) {
        if (a.alertOn && a.alertMotor != null) levels[a.alertMotor] = Math.max(levels[a.alertMotor], a.level);
      }
      return levels;
    }
  }

  // One trial = one rusher from the blind zone + two people walking past + one person walking up to talk.
  function runBenchmark(mode, trials, seed) {
    trials = trials || 50;
    const w = new World(mode, seed == null ? 1 : seed);
    const dt = 1 / 60;
    for (let i = 0; i < trials; i++) {
      w.agents = [];
      w.spawn('rusher');
      const sched = [
        { at: w.rand(0, 1.5), type: 'walker', done: false },
        { at: w.rand(0, 1.5), type: 'walker', done: false },
        { at: w.rand(0, 1.0), type: 'talker', done: false },
      ];
      const t0 = w.t, end = t0 + 9;
      while (w.t < end) {
        for (const s of sched) {
          if (!s.done && w.t - t0 >= s.at) { w.spawn(s.type); s.done = true; }
        }
        w.step(dt);
      }
    }
    const s = w.stats;
    return {
      mode, trials,
      detectionRate: s.detected / Math.max(1, s.rushers),
      directionRate: s.correctDir / Math.max(1, s.detected),
      medianLead: median(s.leadTimes),
      falseAlarmsPerTrial: s.falseAlarms / trials,
    };
  }

  const api = { CFG, SECTORS, World, runBenchmark, bearingDeg, motorFor, inBlindZone, wrap };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.SakSim = api;
})(typeof window !== 'undefined' ? window : globalThis);
