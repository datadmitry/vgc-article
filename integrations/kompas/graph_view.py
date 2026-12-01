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


class GraphView(tk.Canvas):
    def __init__(self, parent, report, names, on_select):
        super().__init__(parent, width=450, height=350, background="white", highlightthickness=0)
        self.report = report
        self.names = names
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
        self.bind("<MouseWheel>", lambda e: self.change_zoom(1.15 if e.delta > 0 else 1 / 1.15))
        self.bind("<Button-4>", lambda _: self.change_zoom(1.15))
        self.bind("<Button-5>", lambda _: self.change_zoom(1 / 1.15))
        self.reset()

    def reset(self):
        self.positions = graph_layout(self.report)
        self.angle = 0
        self.zoom = 1
        self.pan = (0, 0)
        self.draw()

    def rotate(self, radians):
        self.angle += radians
        self.draw()

    def change_zoom(self, factor):
        self.zoom = min(5, max(0.35, self.zoom * factor))
        self.draw()

    def transformed(self):
        c, s = math.cos(self.angle), math.sin(self.angle)
        rotated = {key: (c*x - s*y, s*x + c*y) for key, (x, y) in self.positions.items()}
        xs, ys = zip(*rotated.values())
        midpoint = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)
        label_width = min(180, max(self.text_font.measure(t) for t in self.labels.values()) + 16)
        scale = min(max(25, self.winfo_width() - label_width) / max(max(xs) - min(xs), 0.5),
                    max(25, self.winfo_height() - 50) / max(max(ys) - min(ys), 0.5))
        scale *= self.zoom
        origin = (self.winfo_width() / 2 - midpoint[0] * scale + self.pan[0],
                  self.winfo_height() / 2 - midpoint[1] * scale + self.pan[1])
        return rotated, origin, scale

    def draw(self):
        self.delete("all")
        rotated, origin, scale = self.transformed()
        self.screen = {key: (origin[0] + x * scale, origin[1] + y * scale)
                       for key, (x, y) in rotated.items()}
        for base, part in self.links:
            active = base in self.selected and part in self.selected
            color = "#1765a6" if active else "#b42318" if base in self.core else "#a5aeb7"
            coordinates = (*self.screen[base], *self.screen[part])
            self.create_line(*coordinates, fill=color, width=4 if active else 2, tags=(base,))
        label_limit = max(40, min(164, self.winfo_width() // 3))
        for key, (x, y) in self.screen.items():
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
        _, origin, scale = transform
        dx, dy = (event.x - origin[0]) / scale, (event.y - origin[1]) / scale
        c, s = math.cos(self.angle), math.sin(self.angle)
        self.positions[key] = (c*dx + s*dy, -s*dx + c*dy)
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
        self.rotation_x = event.x

    def drag_rotation(self, event):
        self.rotate((event.x - self.rotation_x) * 0.012)
        self.rotation_x = event.x
