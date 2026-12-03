<img src="assets/icon.svg" width="64" height="64" alt="">

# Ordana Sak

**A wearable sixth sense for people who protect others.**

Bodyguards and security staff are paid to watch every direction, but human eyes only cover what's in front of them. Sak watches the blind zone behind and beside you. When someone rushes at you, it vibrates in the exact direction of the threat, before you could turn your head.

> *Sak* (Kyrgyz: сак) means alert, watchful. *Сак бол!* means "Be careful!"

<p>
  <img src="assets/renders/studio-render.png" width="49%" alt="Concept render of the Sak vest from behind">
  <img src="assets/renders/blind-zone.png" width="49%" alt="Concept diagram of the blind zone Sak watches">
</p>

*Concept renders (AI-generated), not photos of the prototype. Exploded view: [assets/renders/exploded-view.png](assets/renders/exploded-view.png).*

## One rule: anything about to hit you
Sak does not try to recognise every kind of danger. It asks one question about everything around you: **how many seconds until this reaches me?** (time-to-contact). The same rule covers:

| Threat | How Sak sees it | Warning possible? (estimate) |
|---|---|---|
| Person rushing from behind | camera + distance sensors | yes, ~0.5–1 s |
| Thrown object (stone, bottle) | radar velocity + 120 fps camera | yes for throws from ~8 m and farther. Point-blank throws are too fast for any human |
| Scooter or bike from behind | radar + camera | yes, a common everyday case |
| Falling object from above | cap camera looking up | yes from ~3 m and higher (falling 3 m takes ~0.78 s) |
| Hazard on the floor (glass, nails) | shoe camera | yes, while walking |

Flying insects do the same thing: they react to how fast an object grows in view (looming), not to what the object is.

## How it works

```
 camera + laser distance sensors (collar / cap)
            │  15–30 frames/s
            ▼
 AI: who is closing in, how fast, from where?
            │  fast approach from the blind zone?
            ▼
 vibration motors around the torso buzz toward the threat
```

Earlier "spider-sense" suits only measured distance, so in a crowd they buzz constantly. Sak looks at **how fast** someone is closing in and from **which direction**. Someone walking past or stepping up to talk is ignored. Someone charging at you is not.

## What's in this repo

| Path | What it is | Status |
|---|---|---|
| [`demo/sim/`](demo/sim/) | Browser simulator: top-down view, compares intent-based detection with distance-only detection, plus a 50-trial benchmark | Works. **Simulated data only** |
| [`demo/camera/`](demo/camera/) | Real camera detector (MediaPipe Pose): flags a person rushing toward the camera and reports left / center / right | Written, not yet tested on real video |
| [`firmware/vest_esp32/`](firmware/vest_esp32/) | ESP32 firmware: receives alerts over serial and drives 3 vibration motors, with a fail-safe timeout | Written, waiting for parts |

### Try the simulator
Open `demo/sim/index.html` in any browser (no install). Click **Rush from behind**, switch modes, or run the benchmark.

Current simulated result (50 trials, assumed sensor noise of 3 cm / 5° / 15 Hz):

| | Intent (Sak) | Distance only |
|---|---|---|
| Rushers warned before contact | 100% | 100% |
| Correct direction | ~90–94% | ~92–96% |
| Median warning time | **~0.66 s** | ~0.23 s |
| False alarms per trial | **0** | ~1.0–1.3 |

These numbers come from a **model**, not a real-world test. They show why intent matters (earlier warning, no false alarms from people walking by), and they set the target for the hardware test.

### Run the camera detector
```bash
cd demo/camera
pip install -r requirements.txt
python approach_detector.py --rear          # camera pointing behind you
```

## Hardware test plan (v0)
- **Setup:** blindfolded wearer, friends approaching 50 times from random directions, sometimes walking past and sometimes rushing.
- **Targets:**
  - ≥ 80% of rushes get the correct direction;
  - the alert comes ≥ 0.5 s before contact;
  - ≤ 1 false alarm per 10 minutes of normal foot traffic.
- **Comparison:** the same test with and without the vest, both filmed.

## Roadmap
1. **v0:** phone camera + ESP32 + 3–8 vibration motors on a compression shirt (people rushing in).
2. Real bodyguard and security staff field tests in Bishkek.
3. **v1:** add a 60 GHz radar and a 120 fps camera for thrown objects and fast vehicles. Add a cap camera for falling objects.
4. Tiered low-power sensing for a 10-hour shift.
5. Team version: one guard's alert reaches the whole protection team.

## Safety
v0 uses vibration only. No electrical muscle stimulation is used or planned without proper certification.

## Prior work
- SpiderSense (University of Illinois Chicago, 2013): ultrasonic sensors + pressure on the skin. Blindfolded users pointed at an approaching person 95% of the time, as reported by CNET.
- Haptic Radar (2006), doi:10.1109/iswc.2006.286344.

---
Built in Bishkek, Kyrgyzstan.
