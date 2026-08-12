#include <Mouse.h>

const unsigned long SERIAL_BAUD = 115200;

String nextToken(String &line) {
  line.trim();
  int index = line.indexOf(' ');
  if (index < 0) {
    String token = line;
    line = "";
    return token;
  }
  String token = line.substring(0, index);
  line = line.substring(index + 1);
  return token;
}

int buttonMask(String name) {
  name.toLowerCase();
  if (name == "left" || name == "l") return MOUSE_LEFT;
  if (name == "right" || name == "r") return MOUSE_RIGHT;
  if (name == "middle" || name == "m") return MOUSE_MIDDLE;
  return 0;
}

long parseNumber(String &line, long fallback = 0) {
  String token = nextToken(line);
  if (!token.length()) return fallback;
  return token.toInt();
}

int chunk(long value) {
  if (value > 127) return 127;
  if (value < -127) return -127;
  return (int)value;
}

void moveChunked(long dx, long dy, long wheel) {
  while (dx != 0 || dy != 0 || wheel != 0) {
    int sx = chunk(dx);
    int sy = chunk(dy);
    int sw = chunk(wheel);
    Mouse.move(sx, sy, sw);
    dx -= sx;
    dy -= sy;
    wheel -= sw;
    delay(1);
  }
}

void ok() {
  Serial.println("OK");
}

void err(const char *message) {
  Serial.print("ERR ");
  Serial.println(message);
}

void handleCommand(String line) {
  line.trim();
  if (!line.length()) return;

  String command = nextToken(line);
  command.toUpperCase();

  if (command == "PING") {
    Serial.println("OK HID_MOUSE 1");
    return;
  }

  if (command == "BTN") {
    int mask = buttonMask(nextToken(line));
    int down = (int)parseNumber(line, 0);
    if (!mask) {
      err("button");
      return;
    }
    if (down) {
      Mouse.press(mask);
    } else {
      Mouse.release(mask);
    }
    ok();
    return;
  }

  if (command == "CLICK") {
    int mask = buttonMask(nextToken(line));
    long holdMs = parseNumber(line, 20);
    if (!mask) {
      err("button");
      return;
    }
    Mouse.press(mask);
    if (holdMs > 0) delay((unsigned long)holdMs);
    Mouse.release(mask);
    ok();
    return;
  }

  if (command == "WHEEL") {
    moveChunked(0, 0, parseNumber(line, 0));
    ok();
    return;
  }

  if (command == "MOVE") {
    long dx = parseNumber(line, 0);
    long dy = parseNumber(line, 0);
    moveChunked(dx, dy, 0);
    ok();
    return;
  }

  err("command");
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  Mouse.begin();
}

void loop() {
  if (Serial.available() > 0) {
    String line = Serial.readStringUntil('\n');
    handleCommand(line);
  }
}
