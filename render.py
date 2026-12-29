"""moderngl scene renderer: lit spheres, additive glow sprites, fading trails."""
import numpy as np
import moderngl

import particles as P
from physics import TMAX, MAXN

SPHERE_VS = """
#version 330
uniform mat4 mvp;
uniform vec3 cam;
in vec3 in_pos;
in vec3 i_pos;
in float i_rad;
in vec4 i_col;
out vec3 v_n;
out vec3 v_view;
out vec4 v_col;
void main() {
    vec3 wp = i_pos + in_pos * i_rad;
    gl_Position = mvp * vec4(wp, 1.0);
    v_n = in_pos;
    v_view = normalize(cam - wp);
    v_col = i_col;
}
"""
SPHERE_FS = """
#version 330
in vec3 v_n;
in vec3 v_view;
in vec4 v_col;
out vec4 f;
void main() {
    vec3 n = normalize(v_n);
    float ndl = max(dot(n, normalize(vec3(0.45, 0.75, 0.55))), 0.0);
    float rim = pow(1.0 - max(dot(n, normalize(v_view)), 0.0), 3.0);
    vec3 c = v_col.rgb * (0.22 + 0.9 * ndl) + v_col.rgb * rim * 0.9 + vec3(0.25) * rim;
    f = vec4(c, 1.0);
}
"""
GLOW_VS = """
#version 330
uniform mat4 mvp;
uniform float scale;
in vec3 in_pos;
in float in_size;
in vec4 in_col;
out vec4 v_col;
void main() {
    gl_Position = mvp * vec4(in_pos, 1.0);
    gl_PointSize = clamp(in_size * scale / max(gl_Position.w, 0.01), 2.0, 96.0);
    v_col = in_col;
}
"""
GLOW_FS = """
#version 330
in vec4 v_col;
out vec4 f;
void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    if (d > 1.0) discard;
    float a = exp(-d * d * 4.0) * (1.0 - d);
    f = vec4(v_col.rgb * a * v_col.a, 1.0);
}
"""
LINE_VS = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
in vec4 in_col;
out vec4 v_col;
void main() { gl_Position = mvp * vec4(in_pos, 1.0); v_col = in_col; }
"""
LINE_FS = """
#version 330
in vec4 v_col;
out vec4 f;
void main() { f = vec4(v_col.rgb * v_col.a, 1.0); }
"""
STAR_VS = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
in float in_b;
out float v_b;
void main() { gl_Position = mvp * vec4(in_pos, 1.0); gl_PointSize = 1.0 + 1.5 * in_b; v_b = in_b; }
"""
STAR_FS = """
#version 330
in float v_b;
out vec4 f;
void main() { f = vec4(vec3(0.55, 0.65, 0.9) * (0.25 + 0.6 * v_b), 1.0); }
"""


def perspective(fov, aspect, near, far):
    f = 1.0 / np.tan(fov / 2)
    m = np.zeros((4, 4))
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def look_at(eye, target, up=(0, 0, 1)):
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def uv_sphere(nu=28, nv=16):
    verts, idx = [], []
    for j in range(nv + 1):
        th = np.pi * j / nv
        for i in range(nu + 1):
            ph = 2 * np.pi * i / nu
            verts.append([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            b = a + nu + 1
            idx += [a, b, a + 1, a + 1, b, b + 1]
    return np.array(verts, "f4"), np.array(idx, "i4")


class Renderer:
    def __init__(self, ctx):
        self.ctx = ctx
        sv, si = uv_sphere()
        self.sphere_vbo = ctx.buffer(sv.tobytes())
        self.sphere_ibo = ctx.buffer(si.tobytes())
        self.inst = ctx.buffer(reserve=MAXN * 8 * 4)
        self.sphere_prog = ctx.program(vertex_shader=SPHERE_VS, fragment_shader=SPHERE_FS)
        self.sphere_vao = ctx.vertex_array(
            self.sphere_prog,
            [(self.sphere_vbo, "3f", "in_pos"), (self.inst, "3f 1f 4f/i", "i_pos", "i_rad", "i_col")],
            index_buffer=self.sphere_ibo)

        self.glow_buf = ctx.buffer(reserve=(MAXN + 4) * 8 * 4)
        self.glow_prog = ctx.program(vertex_shader=GLOW_VS, fragment_shader=GLOW_FS)
        self.glow_vao = ctx.vertex_array(
            self.glow_prog, [(self.glow_buf, "3f 1f 4f", "in_pos", "in_size", "in_col")])

        self.line_buf = ctx.buffer(reserve=MAXN * (TMAX - 1) * 2 * 7 * 4)
        self.line_prog = ctx.program(vertex_shader=LINE_VS, fragment_shader=LINE_FS)
        self.line_vao = ctx.vertex_array(self.line_prog, [(self.line_buf, "3f 4f", "in_pos", "in_col")])

        rng = np.random.default_rng(7)
        d = rng.normal(size=(1800, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        stars = np.hstack([d * rng.uniform(300, 400, (1800, 1)), rng.random((1800, 1))]).astype("f4")
        self.star_buf = ctx.buffer(stars.tobytes())
        self.star_prog = ctx.program(vertex_shader=STAR_VS, fragment_shader=STAR_FS)
        self.star_vao = ctx.vertex_array(self.star_prog, [(self.star_buf, "3f 1f", "in_pos", "in_b")])

        self.box_buf = ctx.buffer(reserve=24 * 7 * 4)
        self.box_vao = ctx.vertex_array(self.line_prog, [(self.box_buf, "3f 4f", "in_pos", "in_col")])

    # ------------------------------------------------------------------
    def matrices(self, cam, aspect):
        yaw, pitch, dist = cam["yaw"], cam["pitch"], cam["dist"]
        eye = dist * np.array([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)])
        proj = perspective(np.radians(50), aspect, 0.3, 1000.0)
        view = look_at(eye, np.zeros(3))
        return proj @ view, eye, proj

    def draw(self, sim, S, cam, fb_size, selected):
        ctx = self.ctx
        w, h = fb_size
        mvp, eye, proj = self.matrices(cam, w / max(h, 1))
        self.last_mvp = mvp
        mvp_b = mvp.T.astype("f4").tobytes()

        ctx.screen.use()
        ctx.viewport = (0, 0, w, h)
        ctx.screen.clear(0.012, 0.016, 0.035, 1.0)
        ctx.enable_only(moderngl.DEPTH_TEST | moderngl.PROGRAM_POINT_SIZE)

        # stars
        self.star_prog["mvp"].write(mvp_b)
        self.star_vao.render(moderngl.POINTS)

        n = len(sim.t)
        t = sim.t
        solid = P.SOLID[t] if n else np.zeros(0, bool)
        rad = sim.radius() if n else np.zeros(0)
        col = P.COLOR[t] if n else np.zeros((0, 3))

        if n:
            # solid spheres
            idx = np.where(solid)[0]
            if len(idx):
                inst = np.zeros((len(idx), 8), "f4")
                inst[:, :3] = sim.x[idx]
                inst[:, 3] = rad[idx]
                inst[:, 4:7] = col[idx]
                inst[:, 7] = 1.0
                if selected is not None and selected in idx:
                    k = int(np.where(idx == selected)[0][0])
                    inst[k, 4:7] = np.minimum(inst[k, 4:7] + 0.5, 1.0)
                    inst[k, 3] *= 1.25
                self.inst.write(inst.tobytes())
                self.sphere_prog["mvp"].write(mvp_b)
                self.sphere_prog["cam"].value = tuple(eye)
                self.sphere_vao.render(instances=len(idx))

        # additive stuff: trails, box, glows
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        ctx.screen.depth_mask = False

        self.line_prog["mvp"].write(mvp_b)
        L = S.size
        corners = np.array([[sx, sy, sz] for sx in (-L, L) for sy in (-L, L) for sz in (-L, L)], "f4")
        edges = []
        for a in range(8):
            for b in range(a + 1, 8):
                if (corners[a] != corners[b]).sum() == 1:
                    edges += [a, b]
        bv = np.zeros((len(edges), 7), "f4")
        bv[:, :3] = corners[edges]
        bv[:, 3:] = (0.22, 0.32, 0.6, 0.55)
        self.box_buf.write(bv.tobytes())
        self.box_vao.render(moderngl.LINES, vertices=len(edges))

        if n:
            Tl = int(min(max(S.trail, 2), TMAX))
            show = np.ones(n, bool) if S.show_photons else (t != P.PHOTON)
            ids = np.where(show)[0]
            if len(ids):
                H = sim.hist[ids, :Tl]
                a, b = H[:, :-1], H[:, 1:]
                seg = np.zeros((len(ids), Tl - 1, 2, 7), "f4")
                seg[:, :, 0, :3], seg[:, :, 1, :3] = a, b
                f = np.arange(Tl, dtype="f4") / (Tl - 1)
                al = (1.0 - f) ** 1.6
                base = np.where(np.isin(t[ids], P.NEUTRINOS), 0.18, 0.75)[:, None]
                rgb = col[ids][:, None, :]
                seg[:, :, 0, 3:6] = rgb
                seg[:, :, 1, 3:6] = rgb
                seg[:, :, 0, 6] = base * al[None, :-1]
                seg[:, :, 1, 6] = base * al[None, 1:]
                jump = np.linalg.norm(a - b, axis=2) > L
                seg[jump, :, 6] = 0.0
                if selected is not None and selected in ids:
                    k = int(np.where(ids == selected)[0][0])
                    seg[k, :, :, 3:6] = np.minimum(seg[k, :, :, 3:6] + 0.4, 1.0)
                    seg[k, :, :, 6] = 1.0 * np.stack([al[:-1], al[1:]], 1)
                data = seg.reshape(-1, 7)
                self.line_buf.write(data.tobytes())
                self.line_vao.render(moderngl.LINES, vertices=len(data))

            # glow sprites
            E = sim.energy()
            g = np.zeros((len(ids), 8), "f4")
            g[:, :3] = sim.x[ids]
            r = rad[ids]
            isph = t[ids] == P.PHOTON
            g[:, 3] = np.where(solid[ids], r * 3.2, np.where(isph, 0.9, 0.5))
            g[:, 4:7] = col[ids]
            bright = np.clip(0.35 + 0.18 * np.log10(np.maximum(E[ids], 1e-4) / 1e-3), 0.25, 1.4)
            g[:, 7] = np.where(solid[ids], 0.55, np.where(isph, bright * 1.2, 0.35))
            if selected is not None and selected in ids:
                k = int(np.where(ids == selected)[0][0])
                g[k, 3] *= 1.8
                g[k, 7] = 1.2
            self.glow_buf.write(g.tobytes())
            self.glow_prog["mvp"].write(mvp_b)
            self.glow_prog["scale"].value = float(h * proj[1, 1] * 0.5)
            self.glow_vao.render(moderngl.POINTS, vertices=len(g))

        ctx.screen.depth_mask = True
        ctx.disable(moderngl.BLEND)

    def project(self, pts, fb_size):
        """World points -> screen px (origin top-left)."""
        w, h = fb_size
        v = np.hstack([pts, np.ones((len(pts), 1))]) @ self.last_mvp.T
        ok = v[:, 3] > 0
        ndc = v[:, :2] / np.maximum(v[:, 3:4], 1e-6)
        return np.stack([(ndc[:, 0] * 0.5 + 0.5) * w, (1 - (ndc[:, 1] * 0.5 + 0.5)) * h], 1), ok
