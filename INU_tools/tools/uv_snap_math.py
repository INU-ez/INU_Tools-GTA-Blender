"""Screen-distance UV vertex targets; no Blender state or geometry changes."""
from math import floor


def build_targets(vertices, columns, rows, project, radius):
    buckets = {}
    axes = ({}, {})
    points = [(tuple(p), 0) for p in set(map(tuple, vertices))]
    points.extend(((x / columns, y / rows), 1)
                  for x in range(columns + 1) for y in range(rows + 1))
    for uv, priority in points:
        pixel = project(*uv)
        key = (floor(pixel[0] / radius), floor(pixel[1] / radius))
        buckets.setdefault(key, []).append((uv, pixel, priority))
        for axis in (0, 1):
            axes[axis].setdefault(key[axis], []).append((uv, pixel, priority))
    return buckets, axes


def snap_delta(sources, delta, targets, project, radius, axis=None):
    """Snap the closest moved vertex within a pixel radius; don't quantize free moves."""
    best = None
    result, hit = delta, None
    spatial, axes = targets
    for source in sources:
        moved = (source[0] + delta[0], source[1] + delta[1])
        px, py = project(*moved)
        bx, by = floor(px / radius), floor(py / radius)
        if axis is None:
            candidates = (item for x in range(bx - 1, bx + 2)
                          for y in range(by - 1, by + 2)
                          for item in spatial.get((x, y), ()))
        else:
            bucket = (bx, by)[axis]
            candidates = (item for k in range(bucket - 1, bucket + 2)
                          for item in axes[axis].get(k, ()))
        for uv, pixel, priority in candidates:
            distance = ((px - pixel[0]) ** 2 + (py - pixel[1]) ** 2 if axis is None
                        else ((px, py)[axis] - pixel[axis]) ** 2)
            score = (distance, priority)
            if distance <= radius * radius and (best is None or score < best):
                best = score
                result = tuple(delta[i] + uv[i] - moved[i]
                               if axis is None or i == axis else delta[i]
                               for i in range(2))
                hit = (source[0] + result[0], source[1] + result[1])
    return result, hit
