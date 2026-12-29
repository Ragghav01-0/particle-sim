#!/usr/bin/env python3
"""Particle physics sandbox. Run:  ./run.sh"""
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
PRESET_AT_START = 3
for i, a in enumerate(sys.argv):
    if a == "--shot":
        SCREENSHOT, SHOT_FRAMES = sys.argv[i + 1], int(sys.argv[i + 2])
    if a == "--preset":
        n = sys.argv[i + 1][:1]  # "4", or an older name such as "4 LHC"
        if n not in tuple("123456789"):
            sys.exit(f"--preset takes a number from 1 to {len(PRESETS)}")
        PRESET_AT_START = int(n) - 1

KEYS = {imgui.Key.space: "pause", imgui.Key.n: "next", imgui.Key.y: "photons",
        imgui.Key.c: "clear", imgui.Key.escape: "quit"}
PRESET_KEYS = {getattr(imgui.Key, f"_{i + 1}"): i for i in range(len(PRESETS))}

# interface colours are neutral: strong colour is kept for the particles
TEXT, DIM = imgui.ImVec4(0.90, 0.91, 0.93, 1.0), imgui.ImVec4(0.60, 0.63, 0.68, 1.0)
WHITE, CLEAR = imgui.ImVec4(1, 1, 1, 1), imgui.ImVec4(0, 0, 0, 0)
MARGIN = 36
OVERLAY = (imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_background
           | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.always_auto_resize
           | imgui.WindowFlags_.no_bring_to_front_on_focus)
FONTS = {}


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


def load_style():
    fonts = os.path.join(os.path.dirname(imgui_bundle.__file__), "assets", "fonts", "Roboto")
    for name in ("Regular", "Bold"):  # the first one loaded is the default
        FONTS[name] = imgui.get_io().fonts.add_font_from_file_ttf(os.path.join(fonts, f"Roboto-{name}.ttf"), 16.0)
    imgui.style_colors_dark()
    st = imgui.get_style()
    st.window_rounding, st.frame_rounding, st.grab_rounding = 8.0, 5.0, 5.0
    st.window_border_size = 0.0
    st.frame_padding = imgui.ImVec2(12, 6)
    C = imgui.Col_
    for col, rgba in {
            C.text: (0.90, 0.91, 0.93, 1), C.text_disabled: (0.60, 0.63, 0.68, 1),
            C.window_bg: (0.055, 0.063, 0.082, 0.94), C.popup_bg: (0.08, 0.09, 0.115, 1),
            C.title_bg: (0.055, 0.063, 0.082, 1), C.title_bg_active: (0.055, 0.063, 0.082, 1),
            C.frame_bg: (0.13, 0.145, 0.18, 1), C.frame_bg_hovered: (0.17, 0.19, 0.23, 1),
            C.frame_bg_active: (0.20, 0.22, 0.27, 1), C.slider_grab: (0.72, 0.74, 0.78, 1),
            C.slider_grab_active: (1, 1, 1, 1), C.check_mark: (0.90, 0.91, 0.93, 1),
            C.button: (0.106, 0.122, 0.153, 1), C.button_hovered: (0.17, 0.19, 0.23, 1),
            C.button_active: (0.23, 0.255, 0.31, 1), C.header: (0.17, 0.19, 0.23, 1),
            C.header_hovered: (0.20, 0.22, 0.27, 1), C.header_active: (0.23, 0.255, 0.31, 1),
            C.separator: (0.16, 0.175, 0.21, 1), C.nav_cursor: (0.90, 0.91, 0.93, 1)}.items():
        st.set_color_(col, imgui.ImVec4(*rgba))


def overlay(name, x, y, px=0.0, py=0.0, flags=0):
    """Begin a see-through window whose (px, py) corner stays at (x, y)."""
    imgui.set_next_window_pos(imgui.ImVec2(x, y), 0, imgui.ImVec2(px, py))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(0, 0))
    imgui.begin(name, None, OVERLAY | flags)
    imgui.pop_style_var()


def draw_title(preset):
    name, about, _ = PRESETS[preset]
    overlay("##title", MARGIN, 30, flags=imgui.WindowFlags_.no_inputs)
    imgui.push_font(FONTS["Bold"], 28.0)
    imgui.text(name)
    imgui.pop_font()
    imgui.text_disabled(about)
    imgui.end()


def draw_key(sim, wh):
    """Colour key: the particles in the box now, with neutrinos on one row."""
    counts = np.bincount(sim.t, minlength=len(P.NAMES))
    rows = [(P.NAMES[i], P.COLOR[i], c) for i, c in enumerate(counts) if c and i not in P.NEUTRINOS]
    if counts[P.NEUTRINOS].any():
        rows.append(("Neutrinos", P.COLOR[P.NU_MU], counts[P.NEUTRINOS].sum()))
    overlay("##key", MARGIN, wh - 92, py=1.0, flags=imgui.WindowFlags_.no_inputs)
    for name, rgb, c in rows:
        p = imgui.get_cursor_screen_pos()
        imgui.get_window_draw_list().add_circle_filled(
            imgui.ImVec2(p.x + 5, p.y + imgui.get_text_line_height() / 2), 5,
            imgui.color_convert_float4_to_u32(imgui.ImVec4(*rgb, 1)))
        imgui.dummy(imgui.ImVec2(10, 0))
        imgui.same_line(0, 12)
        imgui.text(name)
        count = str(c)
        imgui.same_line(170 - imgui.calc_text_size(count).x)
        imgui.text_disabled(count)
    imgui.end()


def draw_top_bar(ww, n, paused, controls):
    """Returns the new (paused, controls)."""
    overlay("##top", ww - MARGIN, 30, px=1.0)
    imgui.align_text_to_frame_padding()
    imgui.text_disabled(f"{n:,} particle{'' if n == 1 else 's'}")
    imgui.same_line(0, 24)
    imgui.text_disabled(f"{imgui.get_io().framerate:.0f} FPS")
    imgui.same_line(0, 24)
    if imgui.button("Resume" if paused else "Pause", imgui.ImVec2(84, 0)):
        paused = not paused
    imgui.same_line(0, 10)
    if imgui.button("Hide controls" if controls else "Controls", imgui.ImVec2(120, 0)):
        controls = not controls
    imgui.end()
    return paused, controls


def draw_presets(ww, wh, current):
    """Row of presets along the bottom edge. Returns the one clicked, or None."""
    clicked = None
    pad = 8
    labels = [f"{i + 1}  {p[0]}" for i, p in enumerate(PRESETS)]
    imgui.push_font(FONTS["Bold"], 16.0)  # bold widths, so selecting one never moves the rest
    widths = [imgui.calc_text_size(s).x + 2 * pad for s in labels]
    imgui.pop_font()
    room = ww - 2 * MARGIN + 2 * pad
    gap = max((room - sum(widths)) / (len(labels) - 1), 0)
    overlay("##presets", MARGIN - pad, wh - 24, py=1.0)
    p = imgui.get_cursor_screen_pos()
    imgui.push_style_var(imgui.StyleVar_.frame_padding, imgui.ImVec2(0, 6))
    imgui.push_style_color(imgui.Col_.button, CLEAR)
    for i, s in enumerate(labels):
        if i:
            imgui.same_line(0, gap)
        imgui.push_font(FONTS["Bold" if i == current else "Regular"], 16.0)
        imgui.push_style_color(imgui.Col_.text, WHITE if i == current else DIM)
        if imgui.button(s, imgui.ImVec2(widths[i], 0)):
            clicked = i
        imgui.pop_style_color()
        imgui.pop_font()
    imgui.pop_style_color()
    imgui.pop_style_var()
    imgui.end()
    line = imgui.color_convert_float4_to_u32(imgui.ImVec4(0.16, 0.175, 0.21, 1))
    imgui.get_background_draw_list().add_line(imgui.ImVec2(MARGIN, p.y - 10), imgui.ImVec2(ww - MARGIN, p.y - 10), line)
    return clicked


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
    io.set_ini_filename(None)  # panels have fixed places, so there is no layout to save
    io.config_flags |= imgui.ConfigFlags_.nav_enable_keyboard
    load_style()
    imgui.backends.glfw_init_for_opengl(ctypes.cast(win, ctypes.c_void_p).value, True)
    imgui.backends.opengl3_init("#version 150")

    S = Settings()
    sim = Sim(S)
    preset = PRESET_AT_START
    apply_preset(preset, sim, S)
    rend = Renderer(ctx)
    cam = {"yaw": 0.6, "pitch": 0.35, "dist": 52.0}
    paused = controls = False
    sel = None
    names = list(P.NAMES)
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
            for k, i in PRESET_KEYS.items():
                if imgui.is_key_pressed(k, False):
                    preset = i
                    apply_preset(preset, sim, S)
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

        # ---- UI
        x0 = ww - wide
        paused, controls = draw_top_bar(ww, n, paused, controls)
        clicked = draw_presets(ww, wh, preset)
        if clicked is not None:
            preset, sel = clicked, None
            apply_preset(preset, sim, S)
            n = len(sim.t)
        if not controls:
            draw_title(preset)
            draw_key(sim, wh)
        else:
            if window("Physics", 0, 0, wide, 450):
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

            if window("Boundary / View", 0, 455, wide, 230):
                S.bmode = int(imgui.combo("Mode", int(S.bmode), ["reflect", "wrap", "absorb"])[1])
                S.size = slider("Size", S.size, 6.0, 50.0, "%.1f")
                S.psize = slider("P.Size", S.psize, 0.05, 0.6, "%.3f")
                S.trail = int(imgui.slider_int("Trail len", int(S.trail), 2, 96)[1])
                S.auto_orbit = slider("Auto-orbit", S.auto_orbit, 0.0, 0.5, "%.2f")
                S.show_photons = imgui.checkbox("Photons shown (Y)", S.show_photons)[1]
            imgui.end()

            if window("Spawn", 0, 690, wide, 220):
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

            if window("Stats", x0, 80, wide, 330):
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

        if sel is not None:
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
