"""Pure highlight/ink geometry; payload-local coordinates are PDF user units."""
from math import hypot
from lmmt.editing.elements import make_element


def local_to_pdf(data, x, y):
    from math import radians, cos, sin
    angle = radians(data["angle"])
    return (data["x"]+cos(angle)*x+sin(angle)*y,
            data["y"]+sin(angle)*x-cos(angle)*y)


def highlight_from_quads(quads, color="#ffe066", opacity=.4, mode="text", text=""):
    xs = [quad[i] for quad in quads for i in range(0, 8, 2)]
    ys = [quad[i] for quad in quads for i in range(1, 8, 2)]
    if not xs or max(xs) <= min(xs) or max(ys) <= min(ys):
        return None
    left, top = min(xs), max(ys)
    local = [[value-left if i % 2 == 0 else top-value
              for i, value in enumerate(quad)] for quad in quads]
    return make_element("highlight", left, top, max(xs)-left, top-min(ys),
                        quads=local, color=color, opacity=opacity, mode=mode, text=text)


def selected_text_quads(characters, start, end):
    """Select a reading-order character range between two PDF-space pointer hits."""
    def hit(point):
        candidates = []
        for pos, (_, text, box) in enumerate(characters):
            l, b, r, t = box
            if r <= l or t <= b:
                continue
            dx, dy = max(l-point[0], 0, point[0]-r), max(b-point[1], 0, point[1]-t)
            distance = hypot(dx, dy)
            if distance <= max(3, (t-b)*.65):
                candidates.append((distance, hypot((l+r)/2-point[0], (b+t)/2-point[1]), pos))
        return min(candidates)[2] if candidates else None
    first, last = hit(start), hit(end)
    if first is None or last is None:
        return [], ""
    selected = characters[min(first, last):max(first, last)+1]
    boxes = []
    for _, text, (l, b, r, t) in selected:
        if not text.strip() or r <= l or t <= b:
            continue
        if boxes:
            pl, pb, pr, pt = boxes[-1]
            overlap = min(pt, t)-max(pb, b)
            gap = max(l-pr, pl-r, 0)
            if overlap >= min(t-b, pt-pb)*.5 and gap <= max(t-b, pt-pb)*.75:
                boxes[-1] = (min(pl,l), min(pb,b), max(pr,r), max(pt,t))
                continue
        boxes.append((l,b,r,t))
    return [[l,t,r,t,l,b,r,b] for l,b,r,t in boxes], "".join(c[1] for c in selected)


def simplify_points(points, tolerance=.3):
    """Iterative Ramer-Douglas-Peucker filtering, independent of screen zoom."""
    if len(points) < 3:
        return list(points)
    keep = {0, len(points)-1}
    pending = [(0, len(points)-1)]
    while pending:
        first, last = pending.pop()
        ax, ay = points[first]
        bx, by = points[last]
        dx, dy = bx-ax, by-ay
        length = dx*dx+dy*dy
        farthest, index = 0, None
        for i in range(first+1, last):
            px, py = points[i]
            u = max(0, min(1, ((px-ax)*dx+(py-ay)*dy)/length)) if length else 0
            distance = hypot(px-(ax+u*dx), py-(ay+u*dy))
            if distance > farthest:
                farthest, index = distance, i
        if farthest > tolerance:
            keep.add(index)
            pending.extend(((first,index), (index,last)))
    return [points[i] for i in sorted(keep)]


def smooth_commands(points):
    """Midpoint quadratic smoothing expressed as exact cubic Bézier segments."""
    if not points:
        return []
    commands = [("M", *points[0])]
    if len(points) == 1:
        return commands
    if len(points) == 2:
        return commands + [("L", *points[1])]
    current = points[0]
    for i in range(1, len(points)):
        control = points[i]
        end = ((control[0]+points[i+1][0])/2, (control[1]+points[i+1][1])/2) if i+1 < len(points) else control
        c1 = (current[0]+(control[0]-current[0])*2/3, current[1]+(control[1]-current[1])*2/3)
        c2 = (end[0]+(control[0]-end[0])*2/3, end[1]+(control[1]-end[1])*2/3)
        commands.append(("C", *c1, *c2, *end))
        current = end
    return commands


def ink_from_points(points, color="#30343a", stroke_width=2, opacity=1, simplify=True):
    points = simplify_points(points) if simplify else list(points)
    if not points:
        return None
    # A click becomes a tiny round-capped segment, with the same appearance as a dot.
    if len(points) == 1:
        points.append((points[0][0]+.01, points[0][1]))
    padding = stroke_width/2 + .1
    left = min(p[0] for p in points)-padding
    top = max(p[1] for p in points)+padding
    width = max(p[0] for p in points)-left+padding
    height = top-min(p[1] for p in points)+padding
    return make_element("ink", left, top, width, height,
                        points=[[x-left, top-y] for x,y in points], color=color,
                        stroke_width=stroke_width, opacity=opacity)


def sampled_smooth_points(points, steps=12):
    """Polyline fallback for PDF readers that regenerate an Ink appearance."""
    result = []
    current = None
    for command in smooth_commands(points):
        if command[0] in ("M","L"):
            current = (command[1],command[2])
            result.append(current)
        else:
            c1,c2,end = command[1:3],command[3:5],command[5:7]
            for i in range(1,steps+1):
                t=i/steps
                result.append(tuple((1-t)**3*current[j]+3*(1-t)**2*t*c1[j]
                                    +3*(1-t)*t*t*c2[j]+t**3*end[j] for j in (0,1)))
            current = end
    return result
