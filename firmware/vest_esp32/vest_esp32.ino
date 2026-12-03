// Ordana Sak v0: vest firmware for ESP32 (Arduino core 2.x / 3.x).
//
// Receives one line per camera frame over USB serial at 115200 baud:
//   "L2"  rush/threat on the LEFT   -> left motor, strong
//   "C1"  something close BEHIND    -> back motor, pulsing
//   "R2"  rush on the RIGHT         -> right motor, strong
//   "X0"  all clear                 -> all motors off
// If no line arrives for TIMEOUT_MS, all motors switch off (fail-safe).
//
// Wiring: drive each coin motor through a logic-level N-MOSFET (e.g. AO3400)
// or an NPN transistor with a flyback diode. Never power motors straight from a GPIO pin.

const int PIN_LEFT = 25;
const int PIN_BACK = 26;   // "C" = directly behind the wearer
const int PIN_RIGHT = 27;
const unsigned long TIMEOUT_MS = 300;
const int STRONG = 255;
const int SOFT = 150;

char side = 'X';
int level = 0;
unsigned long lastMsg = 0;
char buf[8];
int len = 0;

void setMotors(int left, int back, int right) {
  analogWrite(PIN_LEFT, left);
  analogWrite(PIN_BACK, back);
  analogWrite(PIN_RIGHT, right);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LEFT, OUTPUT);
  pinMode(PIN_BACK, OUTPUT);
  pinMode(PIN_RIGHT, OUTPUT);
  setMotors(0, 0, 0);
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (len >= 2) {
        side = buf[0];
        level = buf[1] - '0';
        lastMsg = millis();
      }
      len = 0;
    } else if (len < (int)sizeof(buf) - 1) {
      buf[len++] = c;
    }
  }

  if (millis() - lastMsg > TIMEOUT_MS) {
    side = 'X';
    level = 0;
  }

  int power = 0;
  if (level >= 2) {
    power = STRONG;
  } else if (level == 1) {
    power = ((millis() / 200) % 2) ? SOFT : 0;  // pulse 200 ms on / 200 ms off
  }

  setMotors(side == 'L' ? power : 0, side == 'C' ? power : 0, side == 'R' ? power : 0);
}
