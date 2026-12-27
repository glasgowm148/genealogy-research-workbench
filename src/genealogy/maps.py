"""GeoJSON maps derived from research-place coordinates."""

from __future__ import annotations

from html import escape
import json
from typing import Any, Mapping


def boundary_error(boundary: object) -> str | None:
    """Accept only credited, simplified geographic outlines intended for publication."""
    if not isinstance(boundary, dict) or set(boundary) != {"type", "coordinates", "credit"}:
        return "a public boundary needs only type, coordinates and credit"
    credit = boundary["credit"]
    if not isinstance(credit, str) or not credit.strip() or len(credit) > 300:
        return "a public boundary needs a credit of at most 300 characters"
    if boundary["type"] not in ("Polygon", "MultiPolygon"):
        return "a public boundary must be a Polygon or MultiPolygon"
    polygons = boundary["coordinates"]
    if boundary["type"] == "Polygon":
        polygons = [polygons]
    if not isinstance(polygons, list) or not polygons:
        return "a public boundary needs at least one polygon"
    count = 0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            return "each polygon needs at least one ring"
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return "a boundary ring must be closed and have at least four positions"
            count += len(ring)
            if count > 4000:
                return "simplify a public boundary to at most 4,000 positions"
            for point in ring:
                if (not isinstance(point, list) or len(point) != 2 or
                        any(type(v) not in (float, int) for v in point) or
                        not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90)):
                    return "boundary positions must be longitude and latitude in degrees"
            if any(abs(a[0] - b[0]) > 180 for a, b in zip(ring, ring[1:])):
                return "split a boundary at the antimeridian"
            if len({tuple(p) for p in ring}) < 3:
                return "a boundary ring needs at least three distinct points"
    return None


def map_xy(longitude: float, latitude: float, width: int = 960) -> tuple[float, float]:
    """Project coordinates onto the reader's equirectangular world map."""
    return (longitude + 180) * width / 360, (90 - latitude) * width / 360


def boundary_paths(boundary: dict, width: int = 960) -> tuple[list[str], list[tuple[float, float]]]:
    """Return one SVG path per polygon, retaining interior rings and all extents."""
    polygons = boundary["coordinates"]
    if boundary["type"] == "Polygon":
        polygons = [polygons]
    paths, points = [], []
    for polygon in polygons:
        commands = []
        for ring in polygon:
            xy = [map_xy(*p, width) for p in ring]
            points.extend(xy)
            commands.append("M" + "L".join(f"{x:.6f},{y:.6f}" for x, y in xy[:-1]) + "Z")
        paths.append("".join(commands))
    return paths, points


def locator_box(points: list[tuple[float, float]], minimum: float) -> tuple[float, float, float, float]:
    """Frame all supplied markers and outlines with room for labels at the edges."""
    xs, ys = zip(*points)
    w = min(max((max(xs) - min(xs)) * 1.3, (max(ys) - min(ys)) * 2.6, minimum), 960)
    h = w / 2
    left = min(max((max(xs) + min(xs)) / 2 - w / 2, 0), 960 - w)
    top = min(max((max(ys) + min(ys)) / 2 - h / 2, 0), 480 - h)
    return left, top, w, h


def geojson(project: Mapping[str, Any]) -> dict[str, Any]:
    features = []
    for place in project.get("places", []):
        coordinates = place.get("coordinates")
        if coordinates is None and place.get("longitude") is not None and place.get("latitude") is not None:
            coordinates = [place["longitude"], place["latitude"]]
        if not (isinstance(coordinates, (list, tuple)) and len(coordinates) == 2):
            continue
        try:
            longitude, latitude = float(coordinates[0]), float(coordinates[1])
        except (TypeError, ValueError):
            continue
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            continue
        properties = {key: value for key, value in place.items() if key != "coordinates"}
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [longitude, latitude]}, "properties": properties})
    return {"type": "FeatureCollection", "features": features}


def render_map_html(project: Mapping[str, Any]) -> str:
    """Render an offline SVG overview and coordinate table without map services."""
    data = geojson(project)
    title = escape(str(project.get("project", {}).get("title", "Genealogy research")))
    points = []
    rows = []
    for index, feature in enumerate(data["features"], start=1):
        longitude, latitude = feature["geometry"]["coordinates"]
        properties = feature.get("properties", {})
        name = str(properties.get("name") or properties.get("id") or f"Place {index}")
        x = (float(longitude) + 180) / 360 * 960
        y = (90 - float(latitude)) / 180 * 480
        points.append(
            f'<g><circle cx="{x:.2f}" cy="{y:.2f}" r="6"><title>{escape(name)}</title></circle>'
            f'<text x="{x + 9:.2f}" y="{y + 4:.2f}">{escape(name)}</text></g>'
        )
        rows.append(
            f'<tr><th scope="row">{escape(name)}</th><td>{latitude:.6g}</td><td>{longitude:.6g}</td>'
            f'<td><code>{escape(str(properties.get("id") or ""))}</code></td></tr>'
        )
    embedded = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} — places</title><style>body{{margin:0;background:#fbfaf6;color:#17212b;font:16px/1.5 system-ui,sans-serif}}main{{max-width:76rem;margin:auto;padding:2rem}}svg{{width:100%;height:auto;background:#e9f1ed;border:1px solid #c8d1cc}}circle{{fill:#9d3d2f;stroke:white;stroke-width:2}}text{{font-size:12px;paint-order:stroke;stroke:#e9f1ed;stroke-width:3px;stroke-linejoin:round}}.table-wrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;background:white;margin-top:1rem}}th,td{{padding:.6rem;text-align:left;border-bottom:1px solid #d7d3c8}}</style></head><body><main><h1>{title}: places</h1><p>This offline overview uses an equirectangular projection; coordinates remain available as GeoJSON exports.</p><svg viewBox="0 0 960 480" role="img" aria-label="Research place overview"><path d="M0 240H960M480 0V480" stroke="#b6c5bd" fill="none"/>{''.join(points)}</svg><div class="table-wrap"><table><thead><tr><th>Place</th><th>Latitude</th><th>Longitude</th><th>Record ID</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan="4">No mapped places recorded.</td></tr>'}</tbody></table></div><script type="application/json" id="map-data">{embedded}</script></main></body></html>"""
