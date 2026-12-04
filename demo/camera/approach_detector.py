"""Ordana Sak v0: detect a person approaching or rushing toward the camera.

Point a webcam (or the phone/USB camera that will sit on the collar) at the
area behind you. The script tracks the nearest person with MediaPipe Pose,
estimates how fast they are closing in from how quickly their body grows in
the frame, and reports a direction: left / center / right.

Optionally it sends the alert to the vest's ESP32 over serial as
"<pad><level>\n", e.g. "42\n" = rush directly behind (pad 4, strong).

Usage:
    pip install -r requirements.txt
    python approach_detector.py                  # default webcam
    python approach_detector.py --rear           # camera faces backwards
    python approach_detector.py --video test.mp4 # run on a recording
    python approach_detector.py --serial /dev/ttyUSB0 --log run.csv
"""

import argparse
import collections
import csv
import time

import cv2
import mediapipe as mp

POSE = mp.solutions.pose.PoseLandmark


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    p.add_argument("--video", help="video file instead of a live camera")
    p.add_argument("--rear", action="store_true",
                   help="camera faces backwards: mirror left/right so directions match the wearer's body")
    p.add_argument("--serial", help="ESP32 serial port, e.g. /dev/ttyUSB0 or COM3")
    p.add_argument("--near", type=float, default=0.45,
                   help="body size (fraction of frame height) that counts as close (default 0.45)")
    p.add_argument("--rush", type=float, default=0.9,
                   help="relative growth per second that counts as a rush (default 0.9)")
    p.add_argument("--log", help="write a CSV log of every frame for benchmarking")
    return p.parse_args()


def body_scale(lm):
    """Size of the person in the frame (0..1), from torso height or shoulder width."""
    def ok(i):
        return lm[i].visibility > 0.5

    sizes = []
    if ok(POSE.LEFT_SHOULDER) and ok(POSE.RIGHT_SHOULDER):
        sw = abs(lm[POSE.LEFT_SHOULDER].x - lm[POSE.RIGHT_SHOULDER].x)
        sizes.append(sw * 1.6)
        if ok(POSE.LEFT_HIP) and ok(POSE.RIGHT_HIP):
            sy = (lm[POSE.LEFT_SHOULDER].y + lm[POSE.RIGHT_SHOULDER].y) / 2
            hy = (lm[POSE.LEFT_HIP].y + lm[POSE.RIGHT_HIP].y) / 2
            sizes.append(abs(hy - sy) * 1.4)
    return max(sizes) if sizes else None


def center_x(lm):
    return (lm[POSE.LEFT_SHOULDER].x + lm[POSE.RIGHT_SHOULDER].x) / 2


def arm_raised(lm):
    for wrist, shoulder in ((POSE.LEFT_WRIST, POSE.LEFT_SHOULDER), (POSE.RIGHT_WRIST, POSE.RIGHT_SHOULDER)):
        if lm[wrist].visibility > 0.5 and lm[wrist].y < lm[shoulder].y:
            return True
    return False


def direction(x, rear):
    side = "L" if x < 0.33 else "R" if x > 0.66 else "C"
    if rear and side != "C":  # a rear camera sees the wearer's left on the right side of the image
        side = "R" if side == "L" else "L"
    return side


# Vest pads, clockwise from the front: 0 F, 1 FR, 2 R, 3 BR, 4 B, 5 BL, 6 L, 7 FL.
# A rear camera only sees behind the wearer; a front camera only sees ahead.
PADS_REAR = {"L": 5, "C": 4, "R": 3}
PADS_FRONT = {"L": 7, "C": 0, "R": 1}


def pad_for(side, rear):
    """Vest pad number (0-7) for a camera-relative side, or None when clear."""
    return (PADS_REAR if rear else PADS_FRONT).get(side)


def main():
    args = parse_args()
    cap = cv2.VideoCapture(args.video if args.video else args.camera)
    if not cap.isOpened():
        raise SystemExit("Could not open camera/video")

    port = None
    if args.serial:
        import serial  # pyserial
        port = serial.Serial(args.serial, 115200, timeout=0)

    logf = open(args.log, "w", newline="") if args.log else None
    log = csv.writer(logf) if logf else None
    if log:
        log.writerow(["t", "scale", "growth_per_s", "direction", "level", "arm_raised"])

    history = collections.deque()  # (time, scale)
    names = {"L": "LEFT", "C": "CENTER", "R": "RIGHT"}
    t_start = time.time()
    fps_t, fps_n, fps = time.time(), 0, 0.0

    with mp.solutions.pose.Pose(model_complexity=0, min_detection_confidence=0.5,
                                min_tracking_confidence=0.5) as pose:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            now = time.time()
            result = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

            level, side, growth, scale, raised = 0, "X", 0.0, None, False
            if result.pose_landmarks:
                lm = result.pose_landmarks.landmark
                scale = body_scale(lm)
                if scale:
                    history.append((now, scale))
                    while history and now - history[0][0] > 0.4:
                        history.popleft()
                    if len(history) >= 3 and history[-1][0] > history[0][0]:
                        t0, s0 = history[0]
                        growth = (scale - s0) / s0 / (now - t0)  # relative growth per second
                    side = direction(center_x(lm), args.rear)
                    raised = arm_raised(lm)
                    if growth > args.rush and scale > 0.15:
                        level = 2  # rushing in
                    elif scale > args.near and (raised or growth > args.rush / 2):
                        level = 2  # close and hostile-looking
                    elif scale > args.near:
                        level = 1  # close
            else:
                history.clear()

            if port:
                pad = pad_for(side, args.rear) if level else None
                port.write(f"{pad if pad is not None else 'X'}{level if pad is not None else 0}\n".encode())
            if log:
                log.writerow([f"{now - t_start:.3f}", f"{scale or 0:.3f}", f"{growth:.2f}",
                              side, level, int(raised)])

            fps_n += 1
            if now - fps_t >= 1.0:
                fps, fps_n, fps_t = fps_n / (now - fps_t), 0, now
            color = (40, 40, 255) if level == 2 else (0, 176, 255) if level == 1 else (120, 200, 120)
            label = ("RUSH " if level == 2 else "CLOSE " if level == 1 else "clear ") + (names.get(side, "") if level else "")
            cv2.putText(frame, label, (16, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 3)
            cv2.putText(frame, f"growth {growth:+.2f}/s  fps {fps:.0f}", (16, 75),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
            if result.pose_landmarks:
                mp.solutions.drawing_utils.draw_landmarks(frame, result.pose_landmarks,
                                                          mp.solutions.pose.POSE_CONNECTIONS)
            cv2.imshow("Ordana Sak v0", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()
    if logf:
        logf.close()


if __name__ == "__main__":
    main()
