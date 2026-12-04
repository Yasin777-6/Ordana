// Ordana Sak v0: vest firmware for ESP32-DevKitC (Arduino core 2.x / 3.x).
// Hardware: hardware/kicad/ordana_vest.kicad_sch (8 low-side AO3400A drivers).
//
// Receives one line per camera frame over USB serial at 115200 baud.
// Each line is <direction><level>, level 0 = off, 1 = close (pulse), 2 = rush (strong).
//
//   Pad numbers, clockwise from the front of the wearer:
//            0 F
//      7 FL       1 FR
//    6 L             2 R
//      5 BL       3 BR
//            4 B
//
//   "42"  rush directly BEHIND     -> pad 4, strong
//   "51"  something close behind-left -> pad 5, pulsing
//   "X0"  all clear                -> all pads off
//   "T"   run the self-test (buzz every pad once, in order)
//
// The original 3-motor codes still work: "L" -> pad 6, "C" -> pad 4 (behind), "R" -> pad 2.
// If no line arrives for TIMEOUT_MS, all pads switch off (fail-safe).
//
// Motors are 3 V coin ERMs on the 5 V power-bank rail, so the PWM duty is capped at
// MAX_DUTY (~65 %) to keep the average voltage near 3.3 V.

const int NUM_PADS = 8;
const int PAD_PINS[NUM_PADS] = {
  18,  // 0 F
  19,  // 1 FR
  27,  // 2 R
  33,  // 3 BR
  26,  // 4 B
  32,  // 5 BL
  25,  // 6 L
  23,  // 7 FL
};
const char *PAD_NAMES[NUM_PADS] = {"F", "FR", "R", "BR", "B", "BL", "L", "FL"};

const unsigned long TIMEOUT_MS = 300;
const int MAX_DUTY = 166;          // 65 % of 255: ~3.3 V average on a 5 V rail
const int STRONG = MAX_DUTY;
const int SOFT = 110;
const unsigned long PULSE_MS = 200;  // level 1: 200 ms on / 200 ms off

int activePad = -1;  // -1 = none
int level = 0;
unsigned long lastMsg = 0;
char buf[8];
int len = 0;

void setPad(int pad, int duty) {
  for (int i = 0; i < NUM_PADS; i++) {
    int d = (i == pad) ? duty : 0;
    if (d > MAX_DUTY) d = MAX_DUTY;
    analogWrite(PAD_PINS[i], d);
  }
}

int padFromCode(char c) {
  if (c >= '0' && c <= '7') return c - '0';
  switch (c) {
    case 'L': return 6;
    case 'C': return 4;  // "center" of the rear camera = directly behind
    case 'R': return 2;
    default:  return -1;  // 'X' or anything unknown = clear
  }
}

void selfTest() {
  Serial.println("self-test: buzzing pads 0..7");
  for (int i = 0; i < NUM_PADS; i++) {
    Serial.print("  pad ");
    Serial.print(i);
    Serial.print(" ");
    Serial.println(PAD_NAMES[i]);
    setPad(i, STRONG);
    delay(250);
    setPad(-1, 0);
    delay(150);
  }
  Serial.println("self-test: done");
}

void handleLine() {
  if (len == 1 && buf[0] == 'T') {
    selfTest();
    lastMsg = 0;
    return;
  }
  if (len < 2) return;
  int lv = buf[1] - '0';
  if (lv < 0 || lv > 2) return;  // ignore garbage
  activePad = padFromCode(buf[0]);
  level = (activePad < 0) ? 0 : lv;
  lastMsg = millis();
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < NUM_PADS; i++) {
    pinMode(PAD_PINS[i], OUTPUT);
  }
  setPad(-1, 0);
  delay(300);
  selfTest();
  Serial.println("ready: send <pad 0-7 or L/C/R><level 0-2>, e.g. 42");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (len > 0) handleLine();
      len = 0;
    } else if (len < (int)sizeof(buf) - 1) {
      buf[len++] = c;
    }
  }

  if (millis() - lastMsg > TIMEOUT_MS) {
    activePad = -1;
    level = 0;
  }

  int duty = 0;
  if (level >= 2) {
    duty = STRONG;
  } else if (level == 1) {
    duty = ((millis() / PULSE_MS) % 2) ? SOFT : 0;
  }
  setPad(activePad, duty);
}
