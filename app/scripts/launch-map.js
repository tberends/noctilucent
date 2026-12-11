import * as L from "leaflet";
import { maplibreGL } from "https://unpkg.com/@maplibre/maplibre-gl-leaflet@0.1.4/dist/leaflet-maplibre-gl.mjs";

// DWD CDC station list and NOAA IGRA2 GMM00010113.
const station = [53.7123, 7.1519];
const styleUrl = "https://tiles.openfreemap.org/styles/fiord";
const attribution = '<a href="https://openfreemap.org/">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a> Data from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

const pointHeight = (point) => {
    if (Array.isArray(point) && Number.isFinite(point[2])) return point[2];
    if (point && Number.isFinite(point.alt)) return point.alt;
    return 0;
};

const mapElement = document.getElementById("launch-map");
if (mapElement) {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const map = L.map(mapElement, {
        scrollWheelZoom: false,
        minZoom: 5,
        maxZoom: 12,
        maxBounds: [[-85, -180], [85, 180]],
        maxBoundsViscosity: 1,
        zoomAnimation: !reduceMotion,
        fadeAnimation: !reduceMotion
    }).setView(station, 8);

    const layer = maplibreGL({
        style: styleUrl,
        attributionControl: { customAttribution: attribution }
    }).addTo(map);

    const icon = L.divIcon({
        className: "launch-marker",
        html: '<span class="launch-marker-pulse" aria-hidden="true"></span><span class="launch-marker-core" aria-hidden="true"></span>',
        iconSize: [14, 14],
        iconAnchor: [7, 7]
    });

    L.marker(station, {
        icon,
        title: "DWD-station 10113, Norderney",
        keyboard: true
    }).addTo(map);

    const trajectory = L.layerGroup().addTo(map);

    let fitted = false;
    const showTrajectory = (points) => {
        trajectory.clearLayers();
        if (!points || points.length < 2) return;

        const colorOf = window.Noctilucent?.heightColor;
        for (let i = 1; i < points.length; i += 1) {
            const a = points[i - 1];
            const b = points[i];
            const height = (pointHeight(a) + pointHeight(b)) / 2;
            const color = typeof colorOf === "function" ? colorOf(height) : "#9fd6ff";
            L.polyline([a, b], {
                className: "launch-trajectory",
                color,
                weight: 2.5,
                opacity: 0.9,
                lineCap: "round",
                lineJoin: "round"
            }).addTo(trajectory);
        }

        if (!fitted) {
            const bounds = L.latLngBounds(points);
            if (bounds.isValid()) {
                map.fitBounds(bounds.pad(0.45), {
                    animate: !reduceMotion,
                    maxZoom: 9
                });
                fitted = true;
            }
        }
    };

    window.addEventListener("noctilucent:trajectory", (event) => {
        showTrajectory(event.detail?.points || []);
    });
    if (window.Noctilucent?.trajectory?.points) {
        showTrajectory(window.Noctilucent.trajectory.points);
    }

    let frame = 0;
    const refreshSize = () => {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => map.invalidateSize());
    };

    map.whenReady(refreshSize);
    layer.getMaplibreMap().once("load", refreshSize);
    window.addEventListener("resize", refreshSize);
}
