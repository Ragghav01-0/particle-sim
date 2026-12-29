#!/usr/bin/env python3
"""Particle physics sandbox. Run:  .venv/bin/python src/app.py"""
import ctypes
import os
import struct
import sys
import time
import zlib

import imgui_bundle

# use the same libglfw as imgui_bundle (two copies in one process can crash on macOS)
_lib = os.path.join(os.path.dirname(imgui_bundle.__file__), "libglfw.3.dylib")
if os.path.exists(_lib):
    os.environ.setdefault("PYGLFW_LIBRARY", _lib)

import glfw  # noqa: E402
import moderngl
import numpy as np
from imgui_bundle import imgui

import particles as P
from physics import Sim
from presets import PRESETS, Settings, apply_preset
from render import Renderer

SCREENSHOT = None
SHOT_FRAMES = 0
PRESET_AT_START = "4 LHC"
for i, a in enumerate(sys.argv):
    if a == "--shot":
        SCREENSHOT, SHOT_FRAMES = sys.argv[i + 1], int(sys.argv[i + 2])
    if a == "--preset":
        PRESET_AT_START = sys.argv[i + 1]

KEYS = {imgui.Key.space: "pause", imgui.Key.n: "next", imgui.Key.y: "photons",
        imgui.Key.c: "clear", imgui.Key.escape: "quit"}
PRESET_KEYS = {getattr(imgui.Key, f"_{i}"): name for i, name in
               zip([1, 2, 3, 4, 5, 6, 7, 8, 9, 0], PRESETS)}


def write_png(path, rgb, w, h):
    raw = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    open(path, "wb").write(png)


def slider(label, v, lo, hi, fmt="%.3f", log=False):
    flags = imgui.SliderFlags_.logarithmic if log else 0
    return imgui.slider_float(label, v, lo, hi, fmt, flags)[1]


def window(title, x, y, w, h):
    imgui.set_next_window_pos(imgui.ImVec2(x, y), imgui.Cond_.first_use_ever)
    imgui.set_next_window_size(imgui.ImVec2(w, h), imgui.Cond_.first_use_ever)
    r = imgui.begin(title)
    return r[0] if isinstance(r, tuple) else r


def main():
    if not glfw.init():
        sys.exit("glfw init failed")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
    glfw.window_hint(glfw.SAMPLES, 4)
    if SCREENSHOT:
        glfw.window_hint(glfw.VISIBLE, False)
    win = glfw.create_window(1600, 1000, "Particle Sandbox", None, None)
    if not win:
        sys.exit("could not create window")
    glfw.make_context_current(win)
    glfw.swap_interval(1)

    ctx = moderngl.create_context()
    imgui.create_context()
    io = imgui.get_io()
    io.set_ini_filename(os.path.join(os.path.dirname(os.path.abspath(__file__)), "imgui.ini"))
    io.config_flags |= imgui.ConfigFlags_.nav_enable_keyboard
    imgui.style_colors_dark()
    st = imgui.get_style()
    st.window_rounding = 4.0
    st.frame_rounding = 3.0
    st.set_color_(imgui.Col_.window_bg, imgui.ImVec4(0.04, 0.05, 0.08, 0.82))
    imgui.backends.glfw_init_for_opengl(ctypes.cast(win, ctypes.c_void_p).value, True)
    imgui.backends.opengl3_init("#version 150")

    S = Settings()
    sim = Sim(S)
    apply_preset(PRESET_AT_START, sim, S)
    rend = Renderer(ctx)
    cam = {"yaw": 0.6, "pitch": 0.35, "dist": 52.0}
    paused = False
    sel = None
    names = [n for n in P.NAMES]
    last_t = time.time()
    frame = 0
    drag_start = None

    while not glfw.window_should_close(win):
        glfw.poll_events()
        imgui.backends.opengl3_new_frame()
        imgui.backends.glfw_new_frame()
        imgui.new_frame()
        fbw, fbh = glfw.get_framebuffer_size(win)
        ww, wh = glfw.get_window_size(win)
        wide = 310

        # ---- keys
        if not io.want_text_input:
            for k, act in KEYS.items():
                if imgui.is_key_pressed(k, False):
                    if act == "pause":
                        paused = not paused
                    elif act == "next" and len(sim.t):
                        sel = 0 if sel is None else (sel + 1) % len(sim.t)
                    elif act == "photons":
                        S.show_photons = not S.show_photons
                    elif act == "clear":
                        sim.clear()
                        sel = None
                    elif act == "quit":
                        glfw.set_window_should_close(win, True)
            for k, name in PRESET_KEYS.items():
                if imgui.is_key_pressed(k, False):
                    apply_preset(name, sim, S)
                    sel = None

        # ---- mouse camera + picking
        if not io.want_capture_mouse:
            if io.mouse_down[0]:
                cam["yaw"] -= io.mouse_delta.x * 0.006
                cam["pitch"] = float(np.clip(cam["pitch"] + io.mouse_delta.y * 0.006, -1.5, 1.5))
            cam["dist"] = float(np.clip(cam["dist"] * (1 - io.mouse_wheel * 0.08), 8, 300))
            if imgui.is_mouse_clicked(0):
                drag_start = (io.mouse_pos.x, io.mouse_pos.y)
            if imgui.is_mouse_released(0) and drag_start is not None:
                moved = abs(io.mouse_pos.x - drag_start[0]) + abs(io.mouse_pos.y - drag_start[1])
                if moved < 4 and len(sim.t):
                    sx, sy = fbw / ww, fbh / wh
                    pts, ok = rend.project(sim.x, (ww, wh))
                    d = np.linalg.norm(pts - np.array([io.mouse_pos.x, io.mouse_pos.y]), axis=1)
                    d[~ok] = 1e9
                    k = int(np.argmin(d))
                    sel = k if d[k] < 25 else None
                drag_start = None
        else:
            drag_start = None
        if S.auto_orbit and not (io.want_capture_mouse and io.mouse_down[0]) and not io.mouse_down[0]:
            cam["yaw"] += S.auto_orbit * (time.time() - last_t)
        last_t = time.time()

        # ---- simulate
        if not paused:
            sim.step()
        sim.record_trails()
        n = len(sim.t)
        if sel is not None and sel >= n:
            sel = None

        # ---- UI: Physics
        if window("Physics", 0, 0, wide, 470):
            S.dt = slider("Timestep", S.dt, 0.001, 0.03, "%.4f")
            S.substeps = int(imgui.slider_int("Substeps", int(S.substeps), 1, 8)[1])
            S.time_x = slider("Time x", S.time_x, 0.0, 3.0, "%.2f")
            S.C = slider("c (speed of light)", S.C, 3.0, 60.0, "%.1f")
            S.coulomb = slider("Coulomb", S.coulomb, 0.0, 30.0, "%.2f")
            S.gravity = slider("Gravity", S.gravity, 0.0, 10.0, "%.2f")
            imgui.separator_text("Fields")
            for i, ax in enumerate("xyz"):
                S.B[i] = slider(f"B_{ax}", S.B[i], -5.0, 5.0, "%.2f")
            for i, ax in enumerate("xyz"):
                S.E[i] = slider(f"E_{ax}", S.E[i], -5.0, 5.0, "%.2f")
            imgui.separator_text("Interactions")
            S.pair_thr = slider("Pair Thr (MeV)", S.pair_thr, 1.1, 200.0, "%.1f", log=True)
            S.pair_prob = slider("Pair prob", S.pair_prob, 0.0, 0.3, "%.3f")
            S.inel_prob = slider("Inelastic prob", S.inel_prob, 0.0, 1.0, "%.2f")
        imgui.end()

        if window("Boundary / View", 0, 480, wide, 210):
            S.bmode = int(imgui.combo("Mode", int(S.bmode), ["reflect", "wrap", "absorb"])[1])
            S.size = slider("Size", S.size, 6.0, 50.0, "%.1f")
            S.psize = slider("P.Size", S.psize, 0.05, 0.6, "%.3f")
            S.trail = int(imgui.slider_int("Trail len", int(S.trail), 2, 96)[1])
            S.auto_orbit = slider("Auto-orbit", S.auto_orbit, 0.0, 0.5, "%.2f")
            S.show_photons = imgui.checkbox("Photons shown (Y)", S.show_photons)[1]
        imgui.end()

        if window("Spawn", 0, 700, wide, 290):
            S.spawn_type = int(imgui.combo("Type", int(S.spawn_type), names)[1])
            S.spawn_ke = slider("KE (GeV)", S.spawn_ke, 0.001, 1000.0, "%.3f", log=True)
            S.spread = slider("Spread", S.spread, 0.0, 1.0, "%.2f")
            gun = np.array([-0.85 * S.size, 0.0, 0.0])
            if imgui.button("Spawn 1"):
                sim.spawn(S.spawn_type, gun, [1, 0, 0], S.spawn_ke, 1, S.spread)
            imgui.same_line()
            if imgui.button("Burst 20"):
                sim.spawn(S.spawn_type, gun, [1, 0, 0], S.spawn_ke, 20, S.spread)
            imgui.same_line()
            if imgui.button("Clear"):
                sim.clear()
                sel = None
            imgui.text_disabled("click a particle to inspect; N cycles")
        imgui.end()

        # ---- UI: Stats / Census / Inspector / Presets
        x0 = ww - wide
        if window("Stats", x0, 0, wide, 300):
            imgui.text("PAUSED" if paused else "RUNNING")
            imgui.same_line()
            imgui.text(f"  FPS: {io.framerate:.0f}")
            imgui.text(f"Particles: {n}   Step: {sim.steps}")
            imgui.text(f"Sim time: {sim.time:.2f}")
            for k, v in sim.stats.items():
                imgui.text(f"{k.capitalize()}: {v}")
            E = sim.energy() if n else np.zeros(0)
            imgui.text(f"KE: {sim.kinetic_energy():.2f} GeV")
            imgui.text(f"Total E: {float(E.sum()):.2f} GeV")
            pq = sim.q.sum(0) if n else np.zeros(3)
            imgui.text(f"|P|: {np.linalg.norm(pq):.3f}   Q: {int(P.CHARGE[sim.t].sum()) if n else 0}")
        imgui.end()

        if window("Census", x0, 310, wide, 290):
            counts = np.bincount(sim.t, minlength=len(P.NAMES)) if n else np.zeros(len(P.NAMES), int)
            for i, c in enumerate(counts):
                if c:
                    col = P.COLOR[i]
                    imgui.text_colored(imgui.ImVec4(*col, 1.0), f"{P.NAMES[i]}: {c}")
        imgui.end()

        if window("Inspector", x0, 610, wide, 190):
            if sel is None or n == 0:
                imgui.text_disabled("nothing selected")
            else:
                t = int(sim.t[sel])
                E = float(sim.energy()[sel])
                M = P.MASS[t]
                beta = float(np.linalg.norm(sim.q[sel]) / E)
                imgui.text_colored(imgui.ImVec4(*P.COLOR[t], 1.0), f"#{sel}  {P.NAMES[t]}")
                imgui.text(f"m = {M * 1000:.3f} MeV   q = {int(P.CHARGE[t]):+d}")
                imgui.text(f"E = {E:.4f} GeV   KE = {E - M:.4f}")
                imgui.text(f"beta = {beta:.6f}   gamma = {(E / M) if M > 0 else float('inf'):.2f}")
                p = sim.x[sel]
                imgui.text(f"pos: ({p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f})")
                tau = P.TAU[t]
                imgui.text("stable" if not np.isfinite(tau) else f"decays in ~{max(sim.tau[sel], 0):.2f} (proper)")
        imgui.end()

        if window("Presets", x0, 810, wide, 180):
            for i, name in enumerate(PRESETS):
                if imgui.button(name):
                    apply_preset(name, sim, S)
                    sel = None
                if i % 3 != 2:
                    imgui.same_line()
            imgui.text_disabled("number keys 1-9,0 | space pause | Y photons")
        imgui.end()

        # ---- draw
        imgui.render()
        rend.draw(sim, S, cam, (fbw, fbh), sel)
        dd = imgui.get_draw_data()
        imgui.backends.opengl3_render_draw_data(dd)

        frame += 1
        if SCREENSHOT and frame >= SHOT_FRAMES:
            data = ctx.screen.read(viewport=(0, 0, fbw, fbh), components=3, alignment=1)
            rows = [data[y * fbw * 3:(y + 1) * fbw * 3] for y in range(fbh)][::-1]
            write_png(SCREENSHOT, b"".join(rows), fbw, fbh)
            print("saved", SCREENSHOT, fbw, fbh, "particles:", n, sim.stats)
            break
        glfw.swap_buffers(win)

    imgui.backends.opengl3_shutdown()
    imgui.backends.glfw_shutdown()
    imgui.destroy_context()
    glfw.terminate()


if __name__ == "__main__":
    main()
