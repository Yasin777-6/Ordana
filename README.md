<p align="center">
  <img src="assets/renders/logo.jpg" width="520" alt="Ordana Sak logo">
</p>

<h3 align="center">A wearable sixth sense for people who protect others.</h3>

<p align="center"><a href="https://ordana-sak-prototype.brave-note-5854.chatgpt.site">Visit the Ordana Sak website</a></p>

<p align="center">
  <img src="assets/renders/hero.jpg" width="49%" alt="Ordana Sak, front view">
  <img src="assets/renders/back.jpg" width="49%" alt="Ordana Sak, back view with collar sensor pod">
</p>
<p align="center"><sub>Concept renders (AI-generated). Not photos of the prototype.</sub></p>

---

Bodyguards and security staff are paid to watch every direction, but human eyes only cover what's in front of them. The dangerous moment usually comes from behind: someone rushing out of a crowd, a thrown bottle, a scooter on the sidewalk.

**Sak** watches the blind zone for you. When something is about to reach you, vibration on your torso points to the exact direction, before you could turn your head.

> *Sak* (Kyrgyz: сак) means alert, watchful. *Сак бол!* means "Be careful!"

<p align="center">
  <img src="assets/renders/blind-zone.jpg" width="70%" alt="Diagram: your eyes cover the front, Sak watches the blind zone behind">
</p>

## One rule: anything about to hit you
Sak doesn't try to recognise every kind of danger. It asks one question about everything around you: **how many seconds until this reaches me?** (time-to-contact). The same rule covers:

| Threat | How Sak sees it | Warning possible? (estimate) |
|---|---|---|
| Person rushing from behind | camera + laser distance sensors | yes, ~0.5–1 s |
| Thrown object (stone, bottle) | radar velocity + 120 fps camera | yes for throws from ~8 m and farther. Point-blank throws are too fast for any human |
| Scooter or bike from behind | radar + camera | yes, a common everyday case |
| Falling object from above | cap camera looking up | yes from ~3 m and higher (a 3 m fall takes ~0.78 s) |
| Hazard on the floor (glass, nails) | shoe camera | yes, while walking |

Flying insects use the same trick: they react to how fast something grows in view (looming), not to what it is.

## The system
<p align="center">
  <img src="assets/renders/exploded.jpg" width="90%" alt="Exploded view of the Sak system">
</p>

| Part | What it does |
|---|---|
| **Collar sensor pod** (magnetic, removable) | wide-angle camera, laser distance sensor, radar: watches behind you |
| **Cap** | strip of three rear micro-cameras: 360° view from the highest point, plus above |
| **8 vibration pads** around the torso | show which direction the threat is coming from |
| **Belt pack** | battery + small computer that runs the AI and drives the pads |
| **Compression shirt** | holds everything against the body, cables run inside the seams |

<p align="center">
  <img src="assets/renders/details.jpg" width="90%" alt="Close-ups: collar pod, cap cameras, belt pack, vibration pad">
</p>

## Works under a suit
Only the collar pod and the cap show. The rest stays under normal clothes.

<p align="center">
  <img src="assets/renders/discreet.jpg" width="80%" alt="Bodyguard wearing Sak under a suit">
</p>

## Sak Pro (future): reflex assist with muscle stimulation
A future version adds thin electrode patches that gently trigger the arm muscles. When a strike comes from the blind side, the arm starts rising into a guard faster than a normal reaction. Research shows that well-timed muscle stimulation can speed up reaction by about 80 ms while the user still feels in control (Kasahara, Nishida & Lopes, CHI 2019, [doi:10.1145/3290605.3300873](https://doi.org/10.1145/3290605.3300873)).

<p align="center">
  <img src="assets/renders/ems-map.jpg" width="90%" alt="Sak Pro electrode map: arms and shoulders only; head, neck and chest forbidden">
</p>

- **Electrodes only on the forearms, biceps/triceps and shoulders.**
- **Never on the head, neck or chest.**
- Sak Pro will only ship after proper safety certification. v0 and v1 use **vibration only**.

<p align="center">
  <img src="assets/renders/turnaround-pro.jpg" width="90%" alt="Sak Pro turnaround: front, side, back and three-quarter">
</p>

## v0 prototype: the real design
The concept renders above are the vision. This is what v0 actually is: a camera in a collar pod, 8 vibration pads around the ribs, and a belt pack with the driver board. Every part below is a real 3D-printable model or the actual PCB from [`hardware/`](hardware/), rendered in Blender. These are renders, not photos yet.

<p align="center">
  <img src="hardware/render/sak_v0_back.jpg" width="49%" alt="Sak v0 from behind: collar camera pod, back pads, belt pack">
  <img src="hardware/render/sak_v0_closeup.jpg" width="49%" alt="Close-up: pad leads run along the waist into the belt pack">
</p>
<p align="center">
  <img src="hardware/render/sak_v0_front.jpg" width="32%" alt="Sak v0 front view: front and side pads">
  <img src="hardware/render/sak_v0_side.jpg" width="32%" alt="Sak v0 side view">
  <img src="hardware/render/sak_v0_parts.jpg" width="32%" alt="All 3D-printed parts: belt pack, pad pods, collar pod">
</p>

### Driver board
A 2-layer, 100 × 64 mm PCB: an ESP32 plugs into sockets and drives the 8 motors through MOSFETs, powered from a USB power bank. The Gerbers are ready to order from JLCPCB or PCBWay ([`hardware/kicad/fab/`](hardware/kicad/fab/)).

<p align="center">
  <img src="hardware/kicad/render/pcb_top.png" width="49%" alt="Driver PCB, top view">
  <img src="hardware/kicad/render/pcb_iso.png" width="49%" alt="Driver PCB, 3D view">
</p>
<p align="center">
  <img src="hardware/render/sak_v0_board.jpg" width="60%" alt="Belt pack opened: driver PCB inside, lid lifted off">
</p>
<p align="center"><sub>Build guide, parts list and wiring: <a href="hardware/README.md">hardware/README.md</a></sub></p>

## What's in this repo
| Path | What it is | Status |
|---|---|---|
| [`demo/camera/`](demo/camera/) | Camera detector (MediaPipe Pose): flags a person rushing toward the camera and reports left / center / right | Written, not yet tested on real video |
| [`firmware/vest_esp32/`](firmware/vest_esp32/) | ESP32 firmware: receives alerts over serial and drives 8 vibration pads, with a self-test and a fail-safe timeout | Compiles, waiting for parts |
| [`hardware/`](hardware/) | v0 driver schematic and routed PCB with factory files (KiCad), 3D-printable belt pack, pad pods and magnetic collar camera pod (STL/STEP), Blender renders, parts list and build guide | Designed, not yet built |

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
2. Field tests with bodyguards and security staff in Bishkek.
3. **v1:** 60 GHz radar + 120 fps camera for thrown objects and fast vehicles. Cap camera for falling objects.
4. Tiered low-power sensing for a 10-hour shift.
5. Team version: one guard's alert reaches the whole protection team.
6. **Sak Pro:** muscle-stimulation reflex assist, after certification.

## Prior work
- SpiderSense (University of Illinois Chicago, 2013): ultrasonic sensors + pressure on the skin. Blindfolded users pointed at an approaching person 95% of the time, as reported by CNET.
- Haptic Radar (2006), [doi:10.1109/iswc.2006.286344](https://doi.org/10.1109/iswc.2006.286344).

---
<p align="center">Built in Bishkek, Kyrgyzstan · <a href="https://github.com/Yasin777-6">@Yasin777-6</a></p>
