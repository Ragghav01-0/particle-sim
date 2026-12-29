#!/bin/bash
# Creates .venv and installs the packages, with a particle collision to watch meanwhile.
cd "$(dirname "$0")" || exit 1
LOG=.venv/install.log
DONE="== finished"

PYTHON=""
for p in python3.12 python3.13 python3.11 python3.14 python3; do
  "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && PYTHON=$p && break
done
[ -n "$PYTHON" ] || { echo "Python 3.11 or newer is needed: https://www.python.org/downloads/" >&2; exit 1; }

setup() {
  # keep an environment that already works
  .venv/bin/python -m pip --version 2>/dev/null || "$PYTHON" -m venv .venv || return
  .venv/bin/python -m pip install --disable-pip-version-check -r src/requirements.txt || return
  # not glfw: loading it next to imgui_bundle's own copy can crash on macOS (see src/app.py)
  .venv/bin/python -c 'import imgui_bundle, moderngl, numpy, scipy'
}

# Two protons collide and throw out pairs of particles, back to back. Charged ones
# curve in a magnetic field, as in the simulator. Drawn with braille dots (2x4 per
# character). Stops once the log ends with DONE and a whole collision has been shown.
read -r -d '' ANIMATION <<'AWK'
function dot(x, y, c,   col, row, bit) {
  x = int(x); y = int(y)
  if (x < 0 || y < 0 || x >= W * 2 || y >= H * 4) return 0
  col = int(x / 2); row = int(y / 4); bit = y % 4 + (x % 2) * 4 + 1
  if (!((col, row, bit) in seen)) { seen[col, row, bit]; mask[col, row] += B[bit] }
  color[col, row] = c
  return 1
}
function ball(x, y, c) { if (dot(x, y, c)) head[int(x / 2), int(y / 4)] = c }
function collide(   i, k, a, q) {   # choose the products of the next collision
  split("", seen); split("", mask); split("", color)
  for (i = 0; i < 14; i += 2) {
    k = int(rand() * 4) + 1; a = rand() * 6.283; q = k == 4 ? 0 : 1
    for (j = i; j < i + 2; j++) {
      X[j] = W; Y[j] = H * 2; A[j] = a + (j - i) * 3.1416; V[j] = 0.5 + 0.12 * k
      T[j] = (j - i ? -q : q) * (k == 1 ? 0.07 : k == 2 ? 0.03 : 0.012)
      C[j] = k == 1 ? (j - i ? 208 : 75) : k == 2 ? (j - i ? 35 : 84) : k == 3 ? (j - i ? 205 : 171) : 228
    }
  }
}
BEGIN {
  srand(); split("1 2 4 64 8 16 32 128", B, " "); BEAM = 22; EVENT = 90
  for (f = 0; ; f++) {
    line = ""; while ((getline l < LOG) > 0) line = l; close(LOG)
    if (f >= EVENT && line == DONE) break
    t = f % EVENT; split("", head)
    if (t == 0) collide()
    if (t < BEAM) {
      for (x = t * W / BEAM; x < (t + 1) * W / BEAM; x++) { dot(x, H * 2, 203); dot(W * 2 - 1 - x, H * 2, 203) }
      ball(x, H * 2, 203); ball(W * 2 - 1 - x, H * 2, 203)
    } else for (j = 0; j < 14; j++) {
      for (s = 0; s < 2; s++) { X[j] += V[j] * cos(A[j]); Y[j] += V[j] * sin(A[j]); A[j] += T[j] * V[j]; dot(X[j], Y[j], C[j]) }
      ball(X[j], Y[j], C[j])
    }
    out = f ? sprintf("\033[%dA", H + 2) : ""
    for (r = 0; r < H; r++) {
      for (c = 0; c < W; c++) {
        if ((c, r) in head) out = out sprintf("\033[1;38;5;%dm●\033[0m", head[c, r])
        else if ((c, r) in mask) { m = mask[c, r]; out = out sprintf("\033[38;5;%dm%c%c%c\033[0m", color[c, r], 226, 160 + int(m / 64), 128 + m % 64) }
        else out = out " "
      }
      out = out "\033[K\n"
    }
    gsub(/[^ -~]/, "", line)
    printf "%s \033[38;5;203m●\033[0m proton \033[38;5;84m●\033[0m pion \033[38;5;171m●\033[0m muon \033[38;5;75m●\033[0m electron \033[38;5;228m●\033[0m photon\033[K\n\033[2m %s\033[0m\033[K\n", out, substr(line, 1, W - 1)
    fflush(); system("sleep 0.05")
  }
}
AWK

mkdir -p .venv; : > "$LOG"
echo "Installing Particle Sandbox with $("$PYTHON" --version)"
read -r rows cols < <(stty size 2>/dev/null)
W=$((${cols:-0} - 2)); [ $W -gt 80 ] && W=80
H=$((${rows:-0} - 5)); [ $H -gt 17 ] && H=17
anim=""
if [ -t 1 ] && [ $W -ge 50 ] && [ $H -ge 8 ]; then
  # /dev/tty: on Ctrl-C this can run while stdout still points at the log
  trap 'kill $anim 2>/dev/null; printf "\033[?25h" > /dev/tty' EXIT
  trap 'exit 130' INT TERM
  printf '\033[?25l'
  LC_ALL=C awk -v W="$W" -v H="$H" -v LOG="$LOG" -v DONE="$DONE" "$ANIMATION" &
  anim=$!
fi

if ! setup >> "$LOG" 2>&1; then
  [ -n "$anim" ] && { kill $anim; wait $anim; } 2>/dev/null
  printf '\nInstallation failed. Last lines of %s:\n\n' "$LOG" >&2
  tail -n 15 "$LOG" >&2
  exit 1
fi
echo "$DONE" >> "$LOG"
[ -n "$anim" ] && wait $anim

printf '\nDone. Start it with:\n\n  .venv/bin/python src/app.py\n\n'
