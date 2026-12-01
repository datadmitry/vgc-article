"""Interactive incidence graph used by the KOMPAS report window."""

import math
import tkinter as tk
from tkinter import font

# Three disjoint paths between Б1 and Б2, plus the branch through Б3.
DEMO_LAYOUT = {
    "p1": (-1.25, 0), "p2": (0.95, -1.32), "p3": (0.95, 1.32),
    "p4": (-0.15, 0), "p5": (2.05, 0), "p6": (1.43, 0),
    "b1": (-0.15, -1.05), "b2": (-0.15, 1.05), "b3": (0.64, 0),
    "b4": (1.72, -0.75), "b5": (1.72, 0.75),
}


def incidence(report):
    return [(f"b{i}", f"p{part}") for i, base in enumerate(report["bases"], 1) for part in base]


def graph_layout(report):
    if (report["assembly"], report["strategy"], report["bases"]) == (
        "28908_ecdb7553", "S2", [[1, 2, 4], [1, 3, 4], [4, 6], [2, 5], [3, 5]],
    ):
        return DEMO_LAYOUT.copy()
    # DFS keeps neighboring parts and bases near each other in circular order.
    labels = [f"p{part['no']}" for part in report["parts"]]
    links = incidence(report)
    neighbors = {key: [] for key in labels + [f"b{i}" for i in range(1, len(report["bases"]) + 1)]}
    for base, part in links:
        neighbors[part].append(base)
        neighbors[base].append(part)
    order = []
    visited = set()
    for start in neighbors:
        queue = [start]
        while queue:
            node = queue.pop()
            if node in visited:
                continue
            visited.add(node)
            order.append(node)
            queue.extend(reversed(neighbors[node]))
    if len(order) <= 35 and len(links) <= 70:
        reduce_crossings(order, links)
    return {
        node: (math.sin(2 * math.pi * i / len(order)), -math.cos(2 * math.pi * i / len(order)))
        for i, node in enumerate(order)
    }


def reduce_crossings(order, links):
    def crossings():
        positions = {node: i for i, node in enumerate(order)}
        spans = [sorted((positions[a], positions[b])) for a, b in links]
        return sum(a < c < b < d or c < a < d < b
                   for i, (a, b) in enumerate(spans) for c, d in spans[:i])

    best = crossings()
    for _ in range(3):
        improved = False
        for i in range(len(order) - 1):
            order[i], order[i + 1] = order[i + 1], order[i]
            score = crossings()
            if score < best:
                best = score
                improved = True
            else:
                order[i], order[i + 1] = order[i + 1], order[i]
        if not improved or not best:
            break


def rotate_view(point, yaw, pitch):
    """Object coordinates to the orthographic camera; positive z is nearer."""
    x, y, z = point
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    x, z = cy * x + sy * z, -sy * x + cy * z
    return x, cp * y - sp * z, sp * y + cp * z


def unrotate_view(point, yaw, pitch):
    x, y, z = rotate_view(point, 0, -pitch)
    return rotate_view((x, y, z), -yaw, 0)


class GraphView(tk.Canvas):
    def __init__(self, parent, report, names, on_select):
        super().__init__(parent, width=450, height=350, background="white", highlightthickness=0)
        self.report = report
        self.on_select = on_select
        self.links = incidence(report)
        self.text_font = font.nametofont("TkDefaultFont")
        self.labels = {f"p{i}": name for i, name in names.items()}
        self.labels.update({f"b{i}": f"Б{i}" for i in range(1, len(report["bases"]) + 1)})
        self.core = {f"p{i}" for i in report["core_parts"]} | {f"b{i}" for i in report["core_bases"]}
        self.selected = set()
        self.drag = None
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.move_node)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<ButtonPress-2>", self.start_pan)
        self.bind("<B2-Motion>", self.drag_pan)
        self.bind("<ButtonPress-3>", self.start_rotation)
        self.bind("<B3-Motion>", self.drag_rotation)
        self.bind("<MouseWheel>", lambda e: self.change_zoom(1.15 ** (e.delta / 120), e.x, e.y))
        self.bind("<Button-4>", lambda e: self.change_zoom(1.15, e.x, e.y))
        self.bind("<Button-5>", lambda e: self.change_zoom(1 / 1.15, e.x, e.y))
        self.reset()

    def reset(self):
        layout = graph_layout(self.report)
        xs, ys = zip(*layout.values())
        center_x = (max(xs) + min(xs)) / 2
        center_y = (max(ys) + min(ys)) / 2
        self.span = (max(xs) - min(xs), max(ys) - min(ys))
        self.positions = {key: (x - center_x, y - center_y, 0.26 if key.startswith("p") else -0.26)
                          for key, (x, y) in layout.items()}
        self.yaw = self.pitch = 0
        self.zoom = 1
        self.pan = (0, 0)
        self.draw()

    def rotate(self, yaw, pitch=0):
        self.yaw = (self.yaw + yaw) % math.tau
        self.pitch = (self.pitch + pitch) % math.tau
        self.draw()

    def change_zoom(self, factor, x, y):
        zoom = min(5, max(0.35, self.zoom * factor))
        ratio = zoom / self.zoom
        ox = self.winfo_width() / 2 + self.pan[0]
        oy = self.winfo_height() / 2 + self.pan[1]
        self.pan = (self.pan[0] + (x - ox) * (1 - ratio),
                    self.pan[1] + (y - oy) * (1 - ratio))
        self.zoom = zoom
        self.draw()

    def transformed(self):
        rotated = {key: rotate_view(point, self.yaw, self.pitch) for key, point in self.positions.items()}
        label_width = min(180, max(self.text_font.measure(t) for t in self.labels.values()) + 16)
        scale = min(max(25, self.winfo_width() - label_width) / max(self.span[0], 0.5),
                    max(25, self.winfo_height() - 50) / max(self.span[1], 0.5))
        origin = (self.winfo_width() / 2 + self.pan[0], self.winfo_height() / 2 + self.pan[1])
        return rotated, origin, scale * self.zoom

    def draw(self):
        self.delete("all")
        rotated, origin, scale = self.transformed()
        self.screen = {key: (origin[0] + x * scale, origin[1] + y * scale)
                       for key, (x, y, _) in rotated.items()}
        ordered_links = sorted(self.links, key=lambda link: rotated[link[0]][2] + rotated[link[1]][2])
        for base, part in ordered_links:
            active = base in self.selected and part in self.selected
            color = "#1765a6" if active else "#b42318" if base in self.core else "#a5aeb7"
            coordinates = (*self.screen[base], *self.screen[part])
            self.create_line(*coordinates, fill=color, width=4 if active else 2, tags=(base,))
        label_limit = max(40, min(164, self.winfo_width() // 3))
        for key in sorted(self.screen, key=lambda node: rotated[node][2]):
            x, y = self.screen[key]
            body = key.startswith("p")
            color = "#b42318" if key in self.core else "#344054"
            border = "#1765a6" if key in self.selected else color
            fill = "#e1f0ff" if key in self.selected else "white"
            label = self.labels[key]
            if self.text_font.measure(label) > label_limit:
                while self.text_font.measure(label + "…") > label_limit:
                    label = label[:-1]
                label += "…"
            text = self.create_text(x, y, text=label, fill=color, tags=(key,))
            x1, y1, x2, y2 = self.bbox(text)
            shape = self.create_rectangle(x1-6, y1-4, x2+6, y2+4, fill=fill, outline=border,
                                          width=3 if key in self.selected else 1 if body else 2,
                                          tags=(key,))
            self.tag_lower(shape, text)

    def choose(self, parts, bases=()):
        self.selected = {f"p{i}" for i in parts} | {f"b{i}" for i in bases}
        self.draw()

    def press(self, event):
        tags = self.gettags("current")
        self.drag = (tags[0], event.x, event.y, False, self.transformed()) if tags else None

    def move_node(self, event):
        if not self.drag:
            return
        key, x, y, moved, transform = self.drag
        if not moved and abs(event.x - x) + abs(event.y - y) < 5:
            return
        camera, _, scale = transform
        px, py, depth = camera[key]
        point = (px + (event.x - x) / scale, py + (event.y - y) / scale, depth)
        self.positions[key] = unrotate_view(point, self.yaw, self.pitch)
        self.drag = (key, x, y, True, transform)
        self.draw()

    def release(self, _):
        if self.drag and not self.drag[3]:
            self.on_select(self.drag[0])
        self.drag = None

    def start_pan(self, event):
        self.pan_start = (event.x - self.pan[0], event.y - self.pan[1])

    def drag_pan(self, event):
        self.pan = (event.x - self.pan_start[0], event.y - self.pan_start[1])
        self.draw()

    def start_rotation(self, event):
        self.rotation_start = (event.x, event.y)

    def drag_rotation(self, event):
        x, y = self.rotation_start
        self.rotate((event.x - x) * 0.012, (event.y - y) * 0.012)
        self.rotation_start = (event.x, event.y)
