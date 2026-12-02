"""Unrotated PDF user-space coordinates <-> visible rotated crop, in points."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class PageGeometry:
    left: float
    bottom: float
    right: float
    top: float
    rotation: int = 0

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.left, self.bottom, self.right, self.top)):
            raise ValueError("Invalid page bounds")
        if self.right <= self.left or self.top <= self.bottom or self.rotation % 90:
            raise ValueError("Invalid page geometry")
        object.__setattr__(self, "rotation", self.rotation % 360)

    @property
    def size(self):
        w, h = self.right - self.left, self.top - self.bottom
        return (h, w) if self.rotation % 180 else (w, h)

    def to_view(self, x, y):
        u, v = x - self.left, self.top - y
        w, h = self.right - self.left, self.top - self.bottom
        return {0: (u, v), 90: (h-v, u), 180: (w-u, h-v), 270: (v, w-u)}[self.rotation]

    def to_pdf(self, x, y):
        w, h = self.right - self.left, self.top - self.bottom
        u, v = {0: (x, y), 90: (y, h-x), 180: (w-x, h-y), 270: (w-y, x)}[self.rotation]
        return self.left + u, self.top - v

    def scene_matrix(self):
        """Qt affine from raw scene (PDF x, -PDF y) to visible crop."""
        o = self.to_view(0, 0)
        x = self.to_view(1, 0)
        y = self.to_view(0, -1)
        return x[0]-o[0], x[1]-o[1], y[0]-o[0], y[1]-o[1], o[0], o[1]


def centred_anchor(x, y, width, height, angle):
    from math import radians, cos, sin
    a = radians(angle)
    return (x-cos(a)*width/2-sin(a)*height/2,
            y-sin(a)*width/2+cos(a)*height/2)


def rotated_about_center(data, angle):
    from math import radians, cos, sin
    a = radians(data["angle"])
    cx = data["x"]+cos(a)*data["width"]/2+sin(a)*data["height"]/2
    cy = data["y"]+sin(a)*data["width"]/2-cos(a)*data["height"]/2
    x, y = centred_anchor(cx, cy, data["width"], data["height"], angle)
    return dict(x=x, y=y, angle=angle)


def insertion_size(width, height, available_width, available_height):
    """Fit initial elements with a positive lower bound, even for empty viewports."""
    values = (width,height,available_width,available_height)
    if not all(isfinite(v) for v in values) or width <= 0 or height <= 0:
        raise ValueError("Invalid insertion dimensions")
    if available_width <= 0 or available_height <= 0:
        return width,height
    factor = min(1, available_width*.8/width, available_height*.8/height)
    # Normal pages get an 80% fit; tiny/sliver views must never create zero boxes.
    factor = max(factor, 1/min(width,height))
    return width*factor,height*factor
