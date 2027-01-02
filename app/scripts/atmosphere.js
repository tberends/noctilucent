const MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const FIELD_INDEX = {
    TEMP: 0,
    SKNT: 1,
    DRCT: 2,
    RELH: 3,
    MIXR: 4,
    THTA: 5,
    TEMP_ANOM: 6,
    SKNT_ANOM: 7,
    THTA_ANOM: 8
};
const FIELD_COUNT = 9;
const DAY = 86400000;
const FLIGHTS_FAILED = "De trajecten zijn niet geladen. De kaart en het 3D-beeld tonen geen oplating.";

const SCALES = {
    TEMP: {
        min: -80,
        max: 30,
        unit: "°C",
        stops: [
            [-80, [18, 32, 74]],
            [-50, [32, 78, 140]],
            [-20, [150, 196, 214]],
            [0, [232, 214, 176]],
            [15, [214, 140, 96]],
            [30, [168, 64, 58]]
        ]
    },
    TEMP_ANOM: {
        min: -12,
        max: 12,
        unit: "°C",
        stops: [
            [-12, [24, 56, 120]],
            [-6, [70, 130, 180]],
            [-2, [150, 196, 214]],
            [0, [214, 220, 228]],
            [2, [232, 200, 160]],
            [6, [214, 140, 96]],
            [12, [168, 64, 58]]
        ]
    },
    SKNT: {
        min: 0,
        max: 120,
        unit: "kt",
        stops: [
            [0, [12, 20, 36]],
            [20, [40, 78, 112]],
            [50, [150, 196, 214]],
            [90, [236, 242, 246]],
            [120, [255, 252, 245]]
        ]
    },
    SKNT_ANOM: {
        min: -30,
        max: 30,
        unit: "kt",
        stops: [
            [-30, [24, 56, 120]],
            [-15, [70, 130, 180]],
            [-5, [150, 196, 214]],
            [0, [214, 220, 228]],
            [5, [232, 200, 160]],
            [15, [214, 140, 96]],
            [30, [168, 64, 58]]
        ]
    },
    RELH: {
        min: 0,
        max: 100,
        unit: "%",
        stops: [
            [0, [92, 74, 52]],
            [40, [70, 96, 112]],
            [70, [46, 110, 150]],
            [100, [214, 236, 248]]
        ]
    },
    MIXR: {
        // Archive max ≈ 14.6 g/kg near the surface; 12 clipped humid peaks.
        min: 0,
        max: 15,
        unit: "g/kg",
        stops: [
            [0, [16, 28, 40]],
            [3, [36, 90, 110]],
            [8, [120, 190, 180]],
            [15, [236, 244, 232]]
        ]
    },
    THTA: {
        // Same blue→cream→red family as TEMP. Stops follow layer medians
        // so troposphere (~6 K std) and stratosphere (~50–110 K std) both move.
        min: 270,
        max: 1000,
        unit: "K",
        stops: [
            [270, [18, 32, 74]],
            [290, [32, 78, 140]],
            [310, [90, 140, 180]],
            [330, [150, 196, 214]],
            [380, [200, 205, 190]],
            [450, [232, 214, 176]],
            [600, [222, 165, 115]],
            [750, [214, 140, 96]],
            [900, [185, 90, 70]],
            [1000, [168, 64, 58]]
        ]
    },
    THTA_ANOM: {
        min: -20,
        max: 20,
        unit: "K",
        stops: [
            [-20, [24, 56, 120]],
            [-10, [70, 130, 180]],
            [-3, [150, 196, 214]],
            [0, [214, 220, 228]],
            [3, [232, 200, 160]],
            [10, [214, 140, 96]],
            [20, [168, 64, 58]]
        ]
    }
};

const PERIODS = {
    "14d": { source: "recent", days: 14 },
    "60d": { source: "recent", days: 60 },
    "1y": { source: "year", days: 365 },
    all: { source: "archive", days: null }
};

const STATIONS = ["norderney", "de_bilt"];
const DEFAULT_STATION = "norderney";

let meta = null;
let recent = null;
// Paths per period; `null` when not loaded. The archive has none.
let flights = { recent: null, year: null };
let year = null;
let archive = null;
let currentStation = DEFAULT_STATION;
let loadToken = 0;
let active = null;
let t0 = 0;
let t1 = 0;
let range0 = 0;
let range1 = 0;
let selected = 0;
let hoverHeight = null;
let hoverField = null;
// Balloon height of the 3D view in m, drawn as a second line in the height charts.
let flightHeight = null;
let band = null;
let moisture = "RELH";
let temperature = "TEMP";
let windField = "SKNT";
let theta = "THTA";
let dragging = false;
let activePeriod = "60d";
let lastTap = 0;

const FIELD_CANVAS = {
    "temp-field": null,
    "wind-field": null,
    "moist-field": null,
    "theta-field": null
};

function fieldForCanvas(fieldId) {
    if (fieldId === "temp-field") return temperature;
    if (fieldId === "wind-field") return windField;
    if (fieldId === "moist-field") return moisture;
    if (fieldId === "theta-field") return theta;
    return FIELD_CANVAS[fieldId];
}

function formatNum(value, digits) {
    if (value == null || !Number.isFinite(Number(value))) return "geen";
    return Number(value).toFixed(digits).replace(".", ",");
}

function formatStamp(ms) {
    const date = new Date(ms);
    const hours = String(date.getUTCHours()).padStart(2, "0");
    const minutes = String(date.getUTCMinutes()).padStart(2, "0");
    return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}, ${hours}:${minutes} UTC`;
}

function formatTick(ms, span) {
    const date = new Date(ms);
    if (span > 800 * DAY) return String(date.getUTCFullYear());
    if (span > 60 * DAY) return `${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
    return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
}

function dewpoint(temp, humidity) {
    if (!Number.isFinite(temp) || !Number.isFinite(humidity) || humidity <= 0) return null;
    const capped = Math.min(humidity, 100);
    const a = 17.625;
    const b = 243.04;
    const gamma = Math.log(capped / 100) + (a * temp) / (b + temp);
    return (b * gamma) / (a - gamma);
}

function colorAt(stops, min, max, value) {
    const clamped = Math.min(max, Math.max(min, value));
    if (clamped <= stops[0][0]) return stops[0][1];
    for (let i = 1; i < stops.length; i += 1) {
        if (clamped <= stops[i][0]) {
            const [start, from] = stops[i - 1];
            const [end, to] = stops[i];
            const fraction = (clamped - start) / (end - start || 1);
            return from.map((channel, index) => Math.round(channel + (to[index] - channel) * fraction));
        }
    }
    return stops[stops.length - 1][1];
}

function paintScale(id, scale) {
    const host = document.getElementById(id);
    if (!host) return;
    const gradient = scale.stops.map(([value, rgb]) => {
        const percent = ((value - scale.min) / (scale.max - scale.min)) * 100;
        return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]}) ${percent}%`;
    }).join(", ");
    host.innerHTML = `<span>${formatNum(scale.min, 0)}</span><i style="background:linear-gradient(90deg, ${gradient})"></i><span>${formatNum(scale.max, 0)} ${scale.unit}</span>`;
}

async function loadView(key, source = meta) {
    const spec = source[key];
    const response = await fetch(spec.file);
    if (!response.ok) throw new Error(spec.file);
    const buffer = await response.arrayBuffer();
    const nH = source.heights.length;
    const nT = spec.times.length;
    const fieldCount = (source.fields && source.fields.length) || FIELD_COUNT;
    if (buffer.byteLength !== fieldCount * nH * nT * 4) {
        throw new Error(`Onverwachte grootte van ${spec.file}`);
    }
    return {
        times: spec.times.map((stamp) => Date.parse(stamp)),
        tropopause: spec.tropopause,
        nH,
        nT,
        buffer,
        heights: source.heights
    };
}

function fieldValues(view, name) {
    const offset = FIELD_INDEX[name] * view.nH * view.nT;
    return new Float32Array(view.buffer, offset * 4, view.nH * view.nT);
}

function sample(view, name, heightIndex, timeIndex) {
    return fieldValues(view, name)[heightIndex * view.nT + timeIndex];
}

function prepare(canvas, rightMargin, leftMargin = 48) {
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth || 320;
    const height = canvas.clientHeight || 200;
    const pixelWidth = Math.max(1, Math.round(width * dpr));
    const pixelHeight = Math.max(1, Math.round(height * dpr));
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const plot = {
        x: leftMargin,
        y: 8,
        w: Math.max(10, width - leftMargin - rightMargin),
        h: Math.max(10, height - 34)
    };
    canvas._box = { ctx, width, height, plot };
    return canvas._box;
}

function yOfHeight(box, heights, meters) {
    const low = heights[0];
    const high = heights[heights.length - 1];
    const fraction = (meters - low) / (high - low || 1);
    return box.plot.y + box.plot.h - fraction * box.plot.h;
}

function xOfIndex(box, index) {
    const columns = Math.max(1, t1 - t0);
    return box.plot.x + ((index - t0 + 0.5) / columns) * box.plot.w;
}

function xEdge(box, index) {
    const columns = Math.max(1, t1 - t0);
    return box.plot.x + ((index - t0) / columns) * box.plot.w;
}

function xOfTime(box, ms) {
    const start = active.times[t0];
    const end = active.times[t1 - 1];
    const fraction = (ms - start) / (end - start || 1);
    return box.plot.x + fraction * box.plot.w;
}

function drawHeightAxis(ctx, box, heights) {
    ctx.save();
    ctx.font = "11px 'Source Sans 3', sans-serif";
    ctx.fillStyle = "#93a4c3";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const maxMeters = heights[heights.length - 1];
    const step = maxMeters > 20000 ? 10000 : 5000;
    for (let meters = 0; meters <= maxMeters + 1; meters += step) {
        const y = yOfHeight(box, heights, meters);
        if (y < box.plot.y - 1 || y > box.plot.y + box.plot.h + 1) continue;
        ctx.fillText(String(Math.round(meters / 1000)), box.plot.x - 8, y);
        ctx.strokeStyle = "rgba(214, 228, 240, 0.08)";
        ctx.beginPath();
        ctx.moveTo(box.plot.x, y);
        ctx.lineTo(box.plot.x + box.plot.w, y);
        ctx.stroke();
    }
    ctx.restore();
}

function drawTimeAxis(ctx, box) {
    const start = active.times[t0];
    const end = active.times[t1 - 1];
    const span = end - start;
    ctx.save();
    ctx.font = "11px 'Source Sans 3', sans-serif";
    ctx.fillStyle = "#93a4c3";
    ctx.textBaseline = "top";
    const ticks = span > 800 * DAY ? 5 : span > 60 * DAY ? 4 : 7;
    const y = box.plot.y + box.plot.h + 8;
    const plotLeft = box.plot.x;
    const plotRight = box.plot.x + box.plot.w;
    for (let i = 0; i < ticks; i += 1) {
        const label = formatTick(start + (span * i) / (ticks - 1), span);
        const width = ctx.measureText(label).width;
        const atStart = i === 0;
        const atEnd = i === ticks - 1;
        let x = plotLeft + (box.plot.w * i) / (ticks - 1);
        if (atStart) {
            ctx.textAlign = "left";
            x = Math.max(0, Math.min(plotLeft, box.width - width));
        } else if (atEnd) {
            ctx.textAlign = "right";
            x = Math.min(box.width, Math.max(plotRight, width));
        } else {
            ctx.textAlign = "center";
            const half = width / 2;
            x = Math.min(box.width - half, Math.max(half, x));
        }
        ctx.fillText(label, x, y);
    }
    ctx.restore();
}

function drawHeat(canvas, fieldName) {
    const scale = SCALES[fieldName];
    const box = prepare(canvas, 12);
    const { ctx, plot } = box;
    const columns = t1 - t0;
    const rows = active.nH;
    const values = fieldValues(active, fieldName);
    const offscreen = document.createElement("canvas");
    offscreen.width = columns;
    offscreen.height = rows;
    const imageCtx = offscreen.getContext("2d");
    const image = imageCtx.createImageData(columns, rows);
    for (let heightIndex = 0; heightIndex < rows; heightIndex += 1) {
        const imageRow = rows - 1 - heightIndex;
        for (let timeIndex = t0; timeIndex < t1; timeIndex += 1) {
            const value = values[heightIndex * active.nT + timeIndex];
            const offset = (imageRow * columns + (timeIndex - t0)) * 4;
            if (!Number.isFinite(value)) continue;
            const [red, green, blue] = colorAt(scale.stops, scale.min, scale.max, value);
            image.data[offset] = red;
            image.data[offset + 1] = green;
            image.data[offset + 2] = blue;
            image.data[offset + 3] = 255;
        }
    }
    imageCtx.putImageData(image, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(offscreen, plot.x, plot.y, plot.w, plot.h);
    drawHeightAxis(ctx, box, active.heights);
    drawTimeAxis(ctx, box);
    return box;
}

function drawTropopause(box) {
    const { ctx, plot } = box;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    ctx.strokeStyle = "rgba(247, 244, 239, 0.9)";
    ctx.lineWidth = 1.4;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    let open = false;
    for (let timeIndex = t0; timeIndex < t1; timeIndex += 1) {
        const height = active.tropopause[timeIndex];
        if (height == null || !Number.isFinite(height)) {
            open = false;
            continue;
        }
        const x = xOfIndex(box, timeIndex);
        const y = yOfHeight(box, active.heights, height);
        if (!open) {
            ctx.moveTo(x, y);
            open = true;
        } else {
            ctx.lineTo(x, y);
        }
    }
    ctx.stroke();
    ctx.restore();
}

function drawBarb(ctx, x, y, fromDeg, knots) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate((fromDeg * Math.PI) / 180);
    ctx.strokeStyle = "rgba(244, 247, 251, 0.88)";
    ctx.fillStyle = "rgba(244, 247, 251, 0.88)";
    ctx.lineWidth = 1;
    if (knots < 2.5) {
        ctx.beginPath();
        ctx.arc(0, 0, 2.2, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        return;
    }
    const staff = 16;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(0, -staff);
    ctx.stroke();
    let remaining = Math.round(knots / 5) * 5;
    let feather = -staff;
    while (remaining >= 50 && feather < -2) {
        ctx.beginPath();
        ctx.moveTo(0, feather);
        ctx.lineTo(7, feather + 3);
        ctx.lineTo(0, feather + 6);
        ctx.closePath();
        ctx.fill();
        feather += 6;
        remaining -= 50;
    }
    while (remaining >= 10 && feather < -1) {
        ctx.beginPath();
        ctx.moveTo(0, feather);
        ctx.lineTo(7, feather + 3.5);
        ctx.stroke();
        feather += 3.2;
        remaining -= 10;
    }
    if (remaining >= 5 && feather < -1) {
        ctx.beginPath();
        ctx.moveTo(0, feather);
        ctx.lineTo(4, feather + 2);
        ctx.stroke();
    }
    ctx.restore();
}

function drawBarbs(box) {
    const { ctx, plot } = box;
    const speed = fieldValues(active, "SKNT");
    const direction = fieldValues(active, "DRCT");
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    const xStep = plot.w < 520 ? 34 : 42;
    const yStep = 28;
    for (let x = plot.x + xStep / 2; x < plot.x + plot.w; x += xStep) {
        for (let y = plot.y + yStep / 2; y < plot.y + plot.h; y += yStep) {
            const fractionX = (x - plot.x) / plot.w;
            const fractionY = 1 - (y - plot.y) / plot.h;
            const timeIndex = Math.min(t1 - 1, t0 + Math.floor(fractionX * (t1 - t0)));
            const heightIndex = Math.min(active.nH - 1, Math.round(fractionY * (active.nH - 1)));
            const knots = speed[heightIndex * active.nT + timeIndex];
            const degrees = direction[heightIndex * active.nT + timeIndex];
            if (!Number.isFinite(knots) || !Number.isFinite(degrees)) continue;
            drawBarb(ctx, x, y, degrees, knots);
        }
    }
    ctx.restore();
}

function pointsInView(times, values) {
    const start = active.times[t0];
    const end = active.times[t1 - 1];
    const points = [];
    for (let i = 0; i < times.length; i += 1) {
        const time = times[i];
        const value = values[i];
        if (time < start || time > end || value == null || !Number.isFinite(value)) continue;
        points.push([time, value]);
    }
    return points;
}

function strokeSeries(ctx, points, xOf, yOf, color, dash) {
    if (!points.length) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.6;
    ctx.setLineDash(dash);
    ctx.beginPath();
    let previous = null;
    points.forEach(([time, value]) => {
        const x = xOf(time);
        const y = yOf(value);
        if (previous == null || time - previous > 36 * 3600000) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        previous = time;
    });
    ctx.stroke();
    ctx.restore();
}

function extent(values, floor, ceiling) {
    let min = Infinity;
    let max = -Infinity;
    values.forEach((value) => {
        if (value < min) min = value;
        if (value > max) max = value;
    });
    if (!Number.isFinite(min)) return [floor, ceiling];
    return [Math.min(floor, min), Math.max(ceiling, max)];
}

function niceStep(rough) {
    if (!(rough > 0)) return 1;
    const power = 10 ** Math.floor(Math.log10(rough));
    const fraction = rough / power;
    const nice = fraction < 1.5 ? 1 : fraction < 3.5 ? 2 : fraction < 7.5 ? 5 : 10;
    return nice * power;
}

function niceTicks(min, max) {
    if (!(max > min)) return [min];
    const step = niceStep((max - min) / 4);
    const start = Math.ceil(min / step) * step;
    const ticks = [];
    for (let value = start; value <= max + step * 0.01; value += step) ticks.push(value);
    return ticks;
}

let soundingScale = null;

function soundingAxis(view) {
    if (soundingScale && soundingScale.view === view) return soundingScale;
    const temp = fieldValues(view, "TEMP");
    const humidity = fieldValues(view, "RELH");
    let lo = Infinity;
    let hi = -Infinity;
    for (let index = 0; index < temp.length; index += 1) {
        const warm = temp[index];
        if (Number.isFinite(warm)) {
            if (warm < lo) lo = warm;
            if (warm > hi) hi = warm;
        }
        const cold = dewpoint(warm, humidity[index]);
        if (cold != null) {
            if (cold < lo) lo = cold;
            if (cold > hi) hi = cold;
        }
    }
    if (!Number.isFinite(lo)) {
        lo = -120;
        hi = 30;
    }
    const min = Math.floor(lo / 40) * 40;
    const max = Math.ceil(hi / 10) * 10;
    const step = 40;
    const ticks = [min];
    for (let value = min + step; value < max - 12; value += step) ticks.push(value);
    if (ticks[ticks.length - 1] !== max) ticks.push(max);
    soundingScale = { view, min, max, ticks };
    return soundingScale;
}

function drawLineChart(canvas, layers, rightMargin) {
    if (typeof canvas === "string") canvas = document.getElementById(canvas);
    const box = prepare(canvas, rightMargin);
    const { ctx, plot } = box;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    layers.forEach((layer) => {
        const points = pointsInView(meta.indices.times, meta.indices[layer.key]);
        strokeSeries(ctx, points, (time) => xOfTime(box, time), layer.yOf, layer.color, layer.dash);
    });
    ctx.restore();
    drawTimeAxis(ctx, box);
    return box;
}

function drawK() {
    const points = pointsInView(meta.indices.times, meta.indices.k);
    const values = points.map((point) => point[1]);
    const [min, max] = extent(values, -10, 40);
    const yOf = (value) => {
        const box = document.getElementById("k-field")._box;
        const fraction = (value - min) / (max - min || 1);
        return box.plot.y + box.plot.h - fraction * box.plot.h;
    };
    const box = drawLineChart("k-field", [{
        key: "k",
        color: "#e6c27a",
        dash: [],
        yOf
    }], 12);
    const ticks = niceTicks(min, max);
    box.ctx.font = "11px 'Source Sans 3', sans-serif";
    box.ctx.fillStyle = "#93a4c3";
    box.ctx.textAlign = "right";
    box.ctx.textBaseline = "middle";
    ticks.forEach((tick) => {
        box.ctx.fillText(formatNum(tick, 0), box.plot.x - 8, yOf(tick));
    });
}

function drawCape() {
    const leftKeys = ["cape", "mucape"];
    const rightKeys = ["lifted", "virtualLifted"];
    const leftValues = [];
    const rightValues = [];
    leftKeys.forEach((key) => {
        pointsInView(meta.indices.times, meta.indices[key]).forEach((point) => leftValues.push(point[1]));
    });
    rightKeys.forEach((key) => {
        pointsInView(meta.indices.times, meta.indices[key]).forEach((point) => rightValues.push(point[1]));
    });
    const leftMax = extent(leftValues, 0, 500)[1];
    const [rightMin, rightMax] = extent(rightValues, -8, 8);
    const yLeft = (value) => {
        const box = document.getElementById("cape-field")._box;
        return box.plot.y + box.plot.h - (value / leftMax) * box.plot.h;
    };
    const yRight = (value) => {
        const box = document.getElementById("cape-field")._box;
        const fraction = (value - rightMin) / (rightMax - rightMin || 1);
        return box.plot.y + box.plot.h - fraction * box.plot.h;
    };
    const box = drawLineChart("cape-field", [
        { key: "cape", color: "#e7a08a", dash: [], yOf: yLeft },
        { key: "mucape", color: "#f3d2c4", dash: [2, 3], yOf: yLeft },
        { key: "lifted", color: "#8eb7e8", dash: [], yOf: yRight },
        { key: "virtualLifted", color: "#d5e6f8", dash: [2, 3], yOf: yRight }
    ], 46);
    box.ctx.font = "11px 'Source Sans 3', sans-serif";
    box.ctx.textBaseline = "middle";
    box.ctx.fillStyle = "#e7a08a";
    box.ctx.textAlign = "right";
    niceTicks(0, leftMax).forEach((tick) => {
        box.ctx.fillText(formatNum(tick, 0), box.plot.x - 8, yLeft(tick));
    });
    box.ctx.fillStyle = "#8eb7e8";
    box.ctx.textAlign = "left";
    niceTicks(rightMin, rightMax).forEach((tick) => {
        box.ctx.fillText(formatNum(tick, 0), box.plot.x + box.plot.w + 8, yRight(tick));
    });
}

// Launch site of the loaded station; set from meta.json in loadStation().
let stationLat = 53.7123;
let stationLon = 7.1519;
const ASCENT_MPS = 5;
const HODO_STOPS = [
    { km: 0, color: "#e7a08a" },
    { km: 1, color: "#e7c48a" },
    { km: 3, color: "#9fd6ff" },
    { km: 6, color: "#8eb7e8" },
    { km: 12, color: "#6f9fd6" }
];

function parseHexColor(hex) {
    const n = parseInt(hex.slice(1), 16);
    return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 };
}

function profileSeries(timeIndex) {
    const temperature = [];
    const dew = [];
    for (let heightIndex = 0; heightIndex < active.nH; heightIndex += 1) {
        const temp = sample(active, "TEMP", heightIndex, timeIndex);
        const humidity = sample(active, "RELH", heightIndex, timeIndex);
        temperature.push(temp);
        dew.push(dewpoint(temp, humidity));
    }
    return { temperature, dew };
}

function windComponents(knots, fromDeg) {
    const speed = knots * 0.514444;
    const rad = (fromDeg * Math.PI) / 180;
    return {
        u: -speed * Math.sin(rad),
        v: -speed * Math.cos(rad)
    };
}

function parcelPath(temperature, dew) {
    let start = 0;
    while (start < temperature.length && (!Number.isFinite(temperature[start]) || !Number.isFinite(dew[start]))) {
        start += 1;
    }
    if (start >= temperature.length) return null;
    const t0 = temperature[start];
    const td0 = dew[start];
    const z0 = active.heights[start];
    const zLcl = z0 + Math.max(0, 125 * (t0 - td0));
    const parcel = new Array(temperature.length).fill(null);
    let moist = null;
    for (let i = start; i < temperature.length; i += 1) {
        const z = active.heights[i];
        if (!Number.isFinite(z)) continue;
        if (z <= zLcl) {
            parcel[i] = t0 - 0.0098 * (z - z0);
            moist = parcel[i];
        } else {
            if (moist == null) moist = t0 - 0.0098 * (zLcl - z0);
            const prevZ = i > start ? active.heights[i - 1] : zLcl;
            const step = Math.max(0, z - (Number.isFinite(prevZ) ? prevZ : zLcl));
            moist -= 0.0065 * step;
            parcel[i] = moist;
        }
    }
    return { parcel, start, zLcl };
}

function shadeBuoyancy(ctx, box, xOf, temperature, parcelTemps) {
    const { plot } = box;
    const tropopause = active.tropopause[selected];
    const top = Number.isFinite(tropopause) ? Math.min(tropopause, 14000) : 12000;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    for (let i = 0; i < temperature.length - 1; i += 1) {
        const z0 = active.heights[i];
        const z1 = active.heights[i + 1];
        if (!Number.isFinite(z0) || z0 > top) continue;
        const tEnv0 = temperature[i];
        const tEnv1 = temperature[i + 1];
        const p0 = parcelTemps[i];
        const p1 = parcelTemps[i + 1];
        if (![tEnv0, tEnv1, p0, p1].every(Number.isFinite)) continue;
        const y0 = yOfHeight(box, active.heights, z0);
        const y1 = yOfHeight(box, active.heights, Math.min(z1, top));
        const warm = (p0 + p1) / 2 > (tEnv0 + tEnv1) / 2;
        ctx.fillStyle = warm ? "rgba(231, 160, 138, 0.38)" : "rgba(142, 183, 232, 0.32)";
        ctx.beginPath();
        ctx.moveTo(xOf(tEnv0), y0);
        ctx.lineTo(xOf(tEnv1), y1);
        ctx.lineTo(xOf(p1), y1);
        ctx.lineTo(xOf(p0), y0);
        ctx.closePath();
        ctx.fill();
    }
    ctx.restore();
}

function hodoColor(heightM) {
    if (!Number.isFinite(heightM)) return HODO_STOPS[0].color;
    const km = Math.max(0, Math.min(HODO_STOPS[HODO_STOPS.length - 1].km, heightM / 1000));
    let index = 0;
    while (index < HODO_STOPS.length - 1 && HODO_STOPS[index + 1].km <= km) {
        index += 1;
    }
    const start = HODO_STOPS[index];
    const end = HODO_STOPS[Math.min(index + 1, HODO_STOPS.length - 1)];
    if (start.km === end.km) return start.color;
    const t = (km - start.km) / (end.km - start.km);
    const a = parseHexColor(start.color);
    const b = parseHexColor(end.color);
    const r = Math.round(a.r + (b.r - a.r) * t);
    const g = Math.round(a.g + (b.g - a.g) * t);
    const blue = Math.round(a.b + (b.b - a.b) * t);
    return `rgb(${r}, ${g}, ${blue})`;
}

// Shared with the map and the 3D view, so all use the same colours and notation.
window.Noctilucent = window.Noctilucent || {};
window.Noctilucent.heightColor = hodoColor;
window.Noctilucent.scales = {
    ...SCALES,
    HEIGHT: {
        min: HODO_STOPS[0].km,
        max: HODO_STOPS[HODO_STOPS.length - 1].km,
        unit: "km",
        stops: HODO_STOPS.map(({ km, color }) => {
            const { r, g, b } = parseHexColor(color);
            return [km, [r, g, b]];
        })
    }
};
Object.assign(window.Noctilucent, { colorAt, paintScale, formatNum, formatStamp });
// For analysis.js, so both files draw with the same margins, ticks and labels.
Object.assign(window.Noctilucent, { months: MONTHS, prepare, niceTicks, drawHoverLabel });

async function loadFlights(slug, name) {
    const response = await fetch(`app/data/${slug}-${name}.json`);
    if (!response.ok) throw new Error(`${slug}-${name}.json`);
    const spec = await response.json();
    const blob = await fetch(spec.file);
    if (!blob.ok) throw new Error(spec.file);
    const values = new Int16Array(await blob.arrayBuffer());
    const total = spec.count.reduce((sum, count) => sum + count, 0) * spec.fields.length;
    if (values.length !== total) throw new Error(`Onverwachte grootte van ${spec.file}`);
    const field = (index, name) => {
        const column = spec.fields.indexOf(name);
        const count = spec.count[index];
        const start = spec.offset[index] + column * count;
        const step = spec.fieldSteps[column];
        const origin = { lat_deg: spec.lat, lon_deg: spec.lon }[name] ?? 0;
        return Float32Array.from(
            values.subarray(start, start + count),
            (value) => (value === spec.missing ? NaN : origin + value * step)
        );
    };
    const stepM = spec.stepS * spec.ascentRateMS;
    const columnStart = (column) => (column > 0 ? spec.columnEnds[column - 1] : 0);
    return {
        ...spec,
        times: spec.times.map((stamp) => Date.parse(stamp)),
        stepM,
        field,
        heightM: (index, step) => spec.baseM[index] + step * stepM,
        // Soundings of the chart columns from `from` up to `to`.
        inColumns(from, to) {
            const indices = [];
            for (let i = columnStart(from); i < spec.columnEnds[to - 1]; i += 1) {
                if (spec.count[i]) indices.push(i);
            }
            return indices;
        },
        isEmpty: (column) => columnStart(column) === spec.columnEnds[column]
    };
}

// Path of the last sounding in a column, thinned to one point per 450 m for the map.
function recordedTrajectory(column) {
    const paths = window.Noctilucent.flights;
    const index = paths ? paths.inColumns(column, column + 1).at(-1) : undefined;
    if (index === undefined) return [];
    const lat = paths.field(index, "lat_deg");
    const lon = paths.field(index, "lon_deg");
    const stride = Math.max(1, Math.round(450 / paths.stepM));
    const points = [];
    for (let step = 0; step < lat.length; step += 1) {
        if (step % stride && step !== lat.length - 1) continue;
        points.push([lat[step], lon[step], paths.heightM(index, step)]);
    }
    return points;
}

function publishSelection() {
    const detail = {
        // From the data on screen: activePeriod is already the next one while it loads.
        source: active === recent ? "recent" : active === year ? "year" : "archive",
        column: selected,
        from: t0,
        to: t1,
        heightM: hoverHeight == null ? null : active.heights[hoverHeight]
    };
    window.Noctilucent.selection = detail;
    window.dispatchEvent(new CustomEvent("noctilucent:selection", { detail }));
}

function buildTrajectory(timeIndex) {
    const surface = Number.isFinite(active.heights[0]) ? active.heights[0] : 0;
    const points = [[stationLat, stationLon, surface]];
    let lat = stationLat;
    let lon = stationLon;
    let prevZ = surface;
    for (let heightIndex = 1; heightIndex < active.nH; heightIndex += 1) {
        const z = active.heights[heightIndex];
        const knots = sample(active, "SKNT", heightIndex, timeIndex);
        const degrees = sample(active, "DRCT", heightIndex, timeIndex);
        if (!Number.isFinite(z) || !Number.isFinite(knots) || !Number.isFinite(degrees)) continue;
        const dz = z - prevZ;
        if (!(dz > 0)) continue;
        const dt = dz / ASCENT_MPS;
        const { u, v } = windComponents(knots, degrees);
        const metersEast = u * dt;
        const metersNorth = v * dt;
        lat += metersNorth / 111320;
        lon += metersEast / (111320 * Math.cos((lat * Math.PI) / 180) || 1);
        points.push([lat, lon, z]);
        prevZ = z;
        if (z > 30000) break;
    }
    return points;
}

function publishTrajectory() {
    if (!active) return;
    const detail = {
        // An archive column is a mean of many soundings, without a path of its own.
        points: active === archive ? buildTrajectory(selected) : recordedTrajectory(selected),
        time: active.times[selected]
    };
    window.Noctilucent = window.Noctilucent || {};
    window.Noctilucent.heightColor = hodoColor;
    window.Noctilucent.trajectory = detail;
    window.dispatchEvent(new CustomEvent("noctilucent:trajectory", { detail }));
}

function strokeProfile(ctx, box, series, xOf, color, width = 1.8, alpha = 1) {
    const { plot } = box;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    let open = false;
    series.forEach((value, heightIndex) => {
        if (!Number.isFinite(value)) {
            open = false;
            return;
        }
        const x = xOf(value);
        const y = yOfHeight(box, active.heights, active.heights[heightIndex]);
        if (!open) {
            ctx.moveTo(x, y);
            open = true;
        } else {
            ctx.lineTo(x, y);
        }
    });
    ctx.stroke();
    ctx.restore();
}

function drawProfileGuides(ctx, box, xOf, min, max) {
    const { plot } = box;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    if (0 >= min && 0 <= max) {
        const x = xOf(0);
        ctx.strokeStyle = "rgba(231, 238, 248, 0.42)";
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(x, plot.y);
        ctx.lineTo(x, plot.y + plot.h);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = "rgba(231, 238, 248, 0.55)";
        ctx.font = "10px 'Source Sans 3', sans-serif";
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.fillText("0 °C", Math.min(x + 4, plot.x + plot.w - 28), plot.y + 4);
    }
    const tropopause = active.tropopause[selected];
    if (tropopause != null && Number.isFinite(tropopause)) {
        const y = yOfHeight(box, active.heights, tropopause);
        if (y >= plot.y && y <= plot.y + plot.h) {
            ctx.strokeStyle = "rgba(159, 214, 255, 0.7)";
            ctx.lineWidth = 1.2;
            ctx.setLineDash([5, 4]);
            ctx.beginPath();
            ctx.moveTo(plot.x, y);
            ctx.lineTo(plot.x + plot.w, y);
            ctx.stroke();
            ctx.setLineDash([]);
        }
    }
    ctx.restore();
}

function drawProfileBarbs(ctx, box) {
    const { plot } = box;
    const step = plot.h < 320 ? 5 : 4;
    const x = plot.x + plot.w - 10;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x, plot.y, plot.w, plot.h);
    ctx.clip();
    for (let heightIndex = 0; heightIndex < active.nH; heightIndex += step) {
        const knots = sample(active, "SKNT", heightIndex, selected);
        const degrees = sample(active, "DRCT", heightIndex, selected);
        if (!Number.isFinite(knots) || !Number.isFinite(degrees)) continue;
        const y = yOfHeight(box, active.heights, active.heights[heightIndex]);
        if (y < plot.y + 8 || y > plot.y + plot.h - 8) continue;
        drawBarb(ctx, x, y, degrees, knots);
    }
    ctx.restore();
}

function drawHodograph() {
    const canvas = document.getElementById("hodograph");
    if (!canvas || !active) return;
    const box = prepare(canvas, 8, 8);
    const { ctx, plot } = box;
    const vectors = [];
    let maxSpeed = 20;
    for (let heightIndex = 0; heightIndex < active.nH; heightIndex += 1) {
        const height = active.heights[heightIndex];
        const knots = sample(active, "SKNT", heightIndex, selected);
        const degrees = sample(active, "DRCT", heightIndex, selected);
        if (!Number.isFinite(height) || !Number.isFinite(knots) || !Number.isFinite(degrees)) continue;
        if (height > 12000) break;
        const rad = (degrees * Math.PI) / 180;
        const u = -knots * Math.sin(rad);
        const v = -knots * Math.cos(rad);
        vectors.push({ u, v, height, knots });
        maxSpeed = Math.max(maxSpeed, Math.hypot(u, v));
    }
    maxSpeed = Math.ceil(maxSpeed / 10) * 10;
    const size = Math.min(plot.w, plot.h);
    const ox = plot.x + plot.w / 2;
    const oy = plot.y + plot.h / 2;
    const scale = (size * 0.42) / (maxSpeed || 1);
    const toX = (u) => ox + u * scale;
    const toY = (v) => oy - v * scale;

    ctx.save();
    ctx.strokeStyle = "rgba(147, 164, 195, 0.28)";
    ctx.fillStyle = "rgba(147, 164, 195, 0.55)";
    ctx.lineWidth = 1;
    ctx.font = "10px 'Source Sans 3', sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    for (let ring = 10; ring <= maxSpeed; ring += 10) {
        ctx.beginPath();
        ctx.arc(ox, oy, ring * scale, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillText(`${ring}`, ox + 3, oy - ring * scale);
    }
    ctx.beginPath();
    ctx.moveTo(ox - size * 0.45, oy);
    ctx.lineTo(ox + size * 0.45, oy);
    ctx.moveTo(ox, oy - size * 0.45);
    ctx.lineTo(ox, oy + size * 0.45);
    ctx.stroke();
    ctx.fillText("W", ox - size * 0.45, oy - 8);
    ctx.fillText("O", ox + size * 0.42, oy - 8);
    ctx.fillText("N", ox + 4, oy - size * 0.45);
    ctx.fillText("Z", ox + 4, oy + size * 0.42);

    for (let i = 1; i < vectors.length; i += 1) {
        const a = vectors[i - 1];
        const b = vectors[i];
        const x0 = toX(a.u);
        const y0 = toY(a.v);
        const x1 = toX(b.u);
        const y1 = toY(b.v);
        const gradient = ctx.createLinearGradient(x0, y0, x1, y1);
        gradient.addColorStop(0, hodoColor(a.height));
        gradient.addColorStop(1, hodoColor(b.height));
        ctx.strokeStyle = gradient;
        ctx.lineWidth = 2;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        ctx.stroke();
    }
    let markedKm = -1;
    vectors.forEach((point) => {
        const km = Math.floor(point.height / 1000);
        if (km <= markedKm || km < 1 || km > 12) return;
        if (point.height - km * 1000 > 250) return;
        markedKm = km;
        ctx.fillStyle = hodoColor(point.height);
        ctx.beginPath();
        ctx.arc(toX(point.u), toY(point.v), 2.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#93a4c3";
        ctx.fillText(`${km}`, toX(point.u) + 4, toY(point.v));
    });
    if (vectors.length) {
        ctx.fillStyle = "#e7eef8";
        ctx.beginPath();
        ctx.arc(toX(vectors[0].u), toY(vectors[0].v), 3, 0, Math.PI * 2);
        ctx.fill();
    }
    ctx.restore();
}

function drawProfile() {
    const canvas = document.getElementById("profile");
    const box = prepare(canvas, 18, 26);
    const { ctx, plot } = box;
    const { temperature, dew } = profileSeries(selected);
    const axis = soundingAxis(active);
    const { min, max } = axis;
    const xOf = (value) => plot.x + ((value - min) / (max - min)) * plot.w;
    const lifted = parcelPath(temperature, dew);

    if (selected > 0) {
        const gap = active.times[selected] - active.times[selected - 1];
        if (gap > 0 && gap <= 36 * 3600000) {
            const previous = profileSeries(selected - 1);
            strokeProfile(ctx, box, previous.temperature, xOf, "#f2d3b0", 1.2, 0.22);
            strokeProfile(ctx, box, previous.dew, xOf, "#8eb7e8", 1.2, 0.22);
        }
    }

    drawHeightAxis(ctx, box, active.heights);
    if (lifted) shadeBuoyancy(ctx, box, xOf, temperature, lifted.parcel);
    drawProfileGuides(ctx, box, xOf, min, max);
    strokeProfile(ctx, box, temperature, xOf, "#f2d3b0");
    strokeProfile(ctx, box, dew, xOf, "#8eb7e8");
    if (lifted) strokeProfile(ctx, box, lifted.parcel, xOf, "#f7fbff", 1.5, 0.9);
    drawProfileBarbs(ctx, box);

    ctx.font = "11px 'Source Sans 3', sans-serif";
    ctx.fillStyle = "#93a4c3";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const ticks = axis.ticks;
    ticks.forEach((tick, index) => {
        const atStart = index === 0;
        const atEnd = index === ticks.length - 1;
        ctx.textAlign = atStart ? "left" : atEnd ? "right" : "center";
        const x = atStart ? plot.x : atEnd ? plot.x + plot.w : xOf(tick);
        ctx.fillText(formatNum(tick, 0), x, plot.y + plot.h + 8);
    });

    const surfaceTemp = temperature[0];
    const surfaceDew = dew[0];
    const wind = sample(active, "SKNT", 0, selected);
    const direction = sample(active, "DRCT", 0, selected);
    const tropopause = active.tropopause[selected];
    const kIndex = indexValueAt("k");
    const cape = indexValueAt("cape");
    const mucape = indexValueAt("mucape");
    const energy = mucape != null && Number.isFinite(mucape) ? mucape : cape;
    const energyLabel = mucape != null && Number.isFinite(mucape) ? "MUCAPE" : "CAPE";
    document.getElementById("profile-time").textContent = formatStamp(active.times[selected]);
    document.getElementById("profile-meta").innerHTML = `
        <div><dt>Temperatuur</dt><dd>${formatNum(surfaceTemp, 1)} °C</dd></div>
        <div><dt>Dauwpunt</dt><dd>${formatNum(surfaceDew, 1)} °C</dd></div>
        <div><dt>Wind</dt><dd>${formatNum(direction, 0)}° · ${formatNum(wind, 0)} kt</dd></div>
        <div><dt>Tropopauze</dt><dd>${tropopause == null ? "geen" : `${formatNum(tropopause / 1000, 1)} km`}</dd></div>
        <div data-tone="${toneForK(kIndex)}"><dt>K-index</dt><dd>${formatNum(kIndex, 1)}</dd></div>
        <div data-tone="${toneForCape(energy)}"><dt>${energyLabel}</dt><dd>${energy == null ? "geen" : `${formatNum(energy, 0)} J/kg`}</dd></div>
    `;
}

function drawSoundingPanel() {
    drawProfile();
    drawHodograph();
    publishTrajectory();
}

function toneForK(value) {
    if (value == null || !Number.isFinite(value)) return "neutral";
    if (value >= 35) return "alert";
    if (value >= 26) return "watch";
    if (value < 20) return "calm";
    return "neutral";
}

function toneForCape(value) {
    if (value == null || !Number.isFinite(value)) return "neutral";
    if (value >= 2500) return "alert";
    if (value >= 1000) return "watch";
    return "calm";
}

function indexValueAt(key) {
    const times = meta.indices.times;
    const values = meta.indices[key];
    if (!times.length) return null;
    const stamp = active.times[selected];
    let bestIndex = 0;
    let bestDelta = Math.abs(times[0] - stamp);
    for (let i = 1; i < times.length; i += 1) {
        const delta = Math.abs(times[i] - stamp);
        if (delta < bestDelta) {
            bestIndex = i;
            bestDelta = delta;
        }
    }
    if (bestDelta > 18 * 3600000) return null;
    const value = values[bestIndex];
    return value == null || !Number.isFinite(value) ? null : value;
}

function hoverStamp() {
    return formatStamp(active.times[selected]);
}

function hoverLabelLines(fieldId) {
    const time = hoverStamp();
    if (fieldId === "k-field") {
        return [time, `K ${formatNum(indexValueAt("k"), 1)}`];
    }
    if (fieldId === "cape-field") {
        const cape = indexValueAt("cape");
        const mucape = indexValueAt("mucape");
        const energy = mucape != null && Number.isFinite(mucape) ? mucape : cape;
        const energyLabel = mucape != null && Number.isFinite(mucape) ? "MUCAPE" : "CAPE";
        return [time, `${energyLabel} ${formatNum(energy, 0)}`];
    }
    if (hoverHeight == null || FIELD_CANVAS[fieldId] === undefined) return [time];
    const fieldName = fieldForCanvas(fieldId);
    const scale = SCALES[fieldName];
    const value = sample(active, fieldName, hoverHeight, selected);
    const heightKm = active.heights[hoverHeight] / 1000;
    const digits = fieldName === "SKNT" || fieldName === "RELH" ? 0 : 1;
    if (fieldId === "wind-field") {
        const speed = sample(active, "SKNT", hoverHeight, selected);
        const direction = sample(active, "DRCT", hoverHeight, selected);
        if (windField === "SKNT_ANOM") {
            return [
                time,
                `${formatNum(heightKm, 1)} km · Δ ${formatNum(value, 1)} kt · ${formatNum(direction, 0)}° · ${formatNum(speed, 0)} kt`
            ];
        }
        return [time, `${formatNum(heightKm, 1)} km · ${formatNum(direction, 0)}° · ${formatNum(speed, 0)} kt`];
    }
    return [time, `${formatNum(heightKm, 1)} km · ${formatNum(value, digits)} ${scale.unit}`];
}

function drawHoverLabel(ctx, plot, x, y, lines, offset = 12) {
    if (!lines || !lines.length) return;
    ctx.save();
    ctx.font = "12px 'Source Sans 3', sans-serif";
    const paddingX = 8;
    const paddingY = 6;
    const lineHeight = 15;
    let textWidth = 0;
    lines.forEach((line) => {
        textWidth = Math.max(textWidth, ctx.measureText(line).width);
    });
    const width = textWidth + paddingX * 2;
    const height = paddingY * 2 + lineHeight * lines.length - 2;
    let left = x + offset;
    let top = y - height - 10;
    if (left + width > plot.x + plot.w - 4) left = x - width - offset;
    if (top < plot.y + 4) top = y + 12;
    if (top + height > plot.y + plot.h - 4) top = plot.y + plot.h - height - 4;
    left = Math.max(plot.x + 4, Math.min(left, plot.x + plot.w - width - 4));
    ctx.fillStyle = "rgba(8, 14, 26, 0.88)";
    ctx.strokeStyle = "rgba(159, 214, 255, 0.45)";
    ctx.lineWidth = 1;
    const radius = 6;
    ctx.beginPath();
    ctx.moveTo(left + radius, top);
    ctx.arcTo(left + width, top, left + width, top + height, radius);
    ctx.arcTo(left + width, top + height, left, top + height, radius);
    ctx.arcTo(left, top + height, left, top, radius);
    ctx.arcTo(left, top, left + width, top, radius);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    lines.forEach((line, index) => {
        ctx.fillStyle = index === 0 ? "#93a4c3" : "#e7eef8";
        ctx.fillText(line, left + paddingX, top + paddingY + index * lineHeight);
    });
    ctx.restore();
}

function drawWindRose(ctx, x, y, direction, knots) {
    if (direction == null || !Number.isFinite(direction)) return;
    const radius = 26;
    ctx.save();
    ctx.translate(x, y);

    ctx.beginPath();
    ctx.arc(0, 0, radius, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(8, 14, 26, 0.88)";
    ctx.fill();
    ctx.strokeStyle = "rgba(159, 214, 255, 0.55)";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.fillStyle = "#93a4c3";
    ctx.font = "9px 'Source Sans 3', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("N", 0, -radius + 7);
    ctx.fillText("O", radius - 7, 1);
    ctx.fillText("Z", 0, radius - 6);
    ctx.fillText("W", -radius + 7, 1);
    ctx.restore();

    // Reuse the chart barb so the rose cannot disagree with the vanen.
    const speed = knots != null && Number.isFinite(knots) ? knots : 10;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(1.35, 1.35);
    ctx.translate(-x, -y);
    drawBarb(ctx, x, y, direction, Math.max(5, speed));
    ctx.restore();
}

function drawCursors() {
    document.querySelectorAll(".plot").forEach((plot) => {
        const field = plot.querySelector(".field");
        const cursor = plot.querySelector(".cursor");
        if (!field._box) return;
        const source = field._box;
        const box = prepare(cursor, field.id === "cape-field" ? 46 : 12);
        const { ctx } = box;
        const x = xOfIndex(source, selected);
        ctx.strokeStyle = "rgba(247, 244, 239, 0.9)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, source.plot.y);
        ctx.lineTo(x, source.plot.y + source.plot.h);
        ctx.stroke();

        const activeHover = hoverField === field.id;
        if (flightHeight != null && !activeHover && FIELD_CANVAS[field.id] !== undefined) {
            const flightY = yOfHeight(source, active.heights, flightHeight);
            ctx.save();
            ctx.strokeStyle = "rgba(255, 214, 90, 0.85)";
            ctx.fillStyle = "rgb(255, 226, 130)";
            ctx.setLineDash([5, 4]);
            ctx.beginPath();
            ctx.moveTo(source.plot.x, flightY);
            ctx.lineTo(source.plot.x + source.plot.w, flightY);
            ctx.stroke();
            ctx.beginPath();
            ctx.arc(x, flightY, 3.2, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
        }
        let y = source.plot.y + source.plot.h / 2;
        if (activeHover && hoverHeight != null && FIELD_CANVAS[field.id] !== undefined) {
            y = yOfHeight(source, active.heights, active.heights[hoverHeight]);
            ctx.beginPath();
            ctx.moveTo(source.plot.x, y);
            ctx.lineTo(source.plot.x + source.plot.w, y);
            ctx.stroke();
            ctx.beginPath();
            ctx.arc(x, y, 3.2, 0, Math.PI * 2);
            ctx.fillStyle = "rgba(247, 244, 239, 0.95)";
            ctx.fill();
        }

        if (activeHover && !band) {
            if (field.id === "wind-field" && hoverHeight != null) {
                const direction = sample(active, "DRCT", hoverHeight, selected);
                const speed = sample(active, "SKNT", hoverHeight, selected);
                drawWindRose(ctx, x, y, direction, speed);
                drawHoverLabel(ctx, source.plot, x, y, hoverLabelLines(field.id), 38);
            } else {
                drawHoverLabel(ctx, source.plot, x, y, hoverLabelLines(field.id));
            }
        }

        if (!band) return;
        const left = xEdge(source, Math.min(band.a, band.b));
        const right = xEdge(source, Math.max(band.a, band.b) + 1);
        ctx.fillStyle = "rgba(159, 214, 255, 0.18)";
        ctx.fillRect(left, source.plot.y, Math.max(2, right - left), source.plot.h);
    });
}

function updateReadout() {
    const stamp = formatStamp(active.times[selected]);
    if (hoverField) {
        const lines = hoverLabelLines(hoverField);
        const detail = lines.length > 1 ? lines.slice(1).join(" · ") : "";
        document.getElementById("readout").textContent = detail
            ? `${stamp} · ${detail}`
            : stamp;
        return;
    }
    const temp = sample(active, "TEMP", 0, selected);
    const anomaly = sample(active, "TEMP_ANOM", 0, selected);
    const wind = sample(active, "SKNT", 0, selected);
    const anomalyText = anomaly == null || !Number.isFinite(anomaly)
        ? ""
        : ` · Δ ${formatNum(anomaly, 1)} °C`;
    document.getElementById("readout").textContent =
        `${stamp} · ${formatNum(temp, 1)} °C${anomalyText} · ${formatNum(wind, 0)} kt`;
}

function drawTempField() {
    const tempBox = drawHeat(document.getElementById("temp-field"), temperature);
    if (temperature === "TEMP") drawTropopause(tempBox);
    paintScale("scale-temp", SCALES[temperature]);
}

function drawWindField() {
    const windBox = drawHeat(document.getElementById("wind-field"), windField);
    drawBarbs(windBox);
    paintScale("scale-wind", SCALES[windField]);
}

function drawThetaField() {
    drawHeat(document.getElementById("theta-field"), theta);
    paintScale("scale-theta", SCALES[theta]);
}

function drawFields() {
    if (!active) return;
    drawTempField();
    drawWindField();
    drawHeat(document.getElementById("moist-field"), moisture);
    drawThetaField();
    drawK();
    drawCape();
    paintScale("scale-moist", SCALES[moisture]);
    drawSoundingPanel();
    drawCursors();
    updateReadout();
    publishSelection();
}

function selectIndex(index) {
    const next = Math.max(t0, Math.min(t1 - 1, index));
    if (next === selected) return;
    selected = next;
    drawSoundingPanel();
    drawCursors();
    updateReadout();
    publishSelection();
}

function setHover(canvas, clientX, clientY) {
    const nextIndex = indexFromCanvas(canvas, clientX);
    const nextHeight = heightFromCanvas(canvas, clientY);
    const timeChanged = nextIndex !== selected;
    const hoverChanged = nextHeight !== hoverHeight || canvas.id !== hoverField;
    selected = nextIndex;
    hoverHeight = nextHeight;
    hoverField = canvas.id;
    if (!timeChanged && !hoverChanged) return;
    if (timeChanged) drawSoundingPanel();
    drawCursors();
    updateReadout();
    publishSelection();
}

function clearHover() {
    if (hoverHeight == null && hoverField == null) return;
    hoverHeight = null;
    hoverField = null;
    drawCursors();
    updateReadout();
    publishSelection();
}

function indexFromCanvas(canvas, clientX) {
    const rect = canvas.getBoundingClientRect();
    const plot = canvas._box.plot;
    const fraction = (clientX - rect.left - plot.x) / plot.w;
    const columns = t1 - t0;
    return t0 + Math.floor(Math.min(0.999, Math.max(0, fraction)) * columns);
}

function heightFromCanvas(canvas, clientY) {
    if (FIELD_CANVAS[canvas.id] === undefined) return null;
    const rect = canvas.getBoundingClientRect();
    const plot = canvas._box.plot;
    const fraction = 1 - (clientY - rect.top - plot.y) / plot.h;
    return Math.min(active.nH - 1, Math.max(0, Math.round(fraction * (active.nH - 1))));
}

function drawSondeTop(km) {
    const ladder = document.getElementById("altitude-ladder");
    if (!ladder || !km) return;
    const y = 206 - km * 2.1;
    document.getElementById("ladder-top").setAttribute("transform", `translate(0 ${y})`);
    document.getElementById("ladder-measured").setAttribute("y", y);
    document.getElementById("ladder-top-km").textContent = `~${km} km`;
    ladder.setAttribute("aria-label", `Hoogteladder: oppervlak, top van de sonde rond ${km} km en mesopauze rond 80 km`);
}

function fillHero() {
    const latest = meta.latest;
    document.getElementById("station-label").textContent = `${meta.place} · ${meta.station}`;
    document.getElementById("hero-place").textContent = `Station ${meta.station} · ${meta.operator}, ${meta.place}`;
    document.getElementById("hero-title").textContent = `Radiosondes ${meta.place}`;
    const note = document.getElementById("launch-note");
    if (note && meta.launchNote) note.textContent = meta.launchNote;
    drawSondeTop(meta.sondeTopKm);
    const time = document.getElementById("latest-time");
    time.dateTime = latest.time;
    time.textContent = formatStamp(Date.parse(latest.time));
    document.getElementById("hero-temp").textContent = `${formatNum(latest.temp, 1)} °C`;
    document.getElementById("hero-dew").textContent = `${formatNum(latest.dewpoint, 1)} °C`;
    document.getElementById("hero-wind").textContent = `${formatNum(latest.windDir, 0)}° · ${formatNum(latest.windSpeed, 0)} kt`;
    document.getElementById("hero-trop").textContent = latest.tropopause == null
        ? "geen"
        : `${formatNum(latest.tropopause / 1000, 1)} km`;
    document.getElementById("hero-k").textContent = formatNum(latest.kIndex, 1);
    document.getElementById("hero-cape").textContent = latest.mucape == null
        ? "geen"
        : `${formatNum(latest.mucape, 0)} J/kg`;
    const kCard = document.getElementById("hero-k-card");
    const capeCard = document.getElementById("hero-cape-card");
    if (kCard) kCard.dataset.tone = toneForK(latest.kIndex);
    if (capeCard) capeCard.dataset.tone = toneForCape(latest.mucape);
}

async function applyPeriod(id) {
    const period = PERIODS[id];
    const token = loadToken;
    activePeriod = id;
    document.querySelectorAll("[data-period]").forEach((button) => {
        button.setAttribute("aria-pressed", button.dataset.period === id ? "true" : "false");
    });
    if (period.source === "archive" && !archive) {
        document.getElementById("status").textContent = "Archief laden…";
        const view = await loadView("archive");
        if (token !== loadToken) return;
        archive = view;
        document.getElementById("status").textContent = "";
    }
    if (period.source === "year" && !(year && flights.year)) {
        document.getElementById("status").textContent = "Jaaroverzicht laden…";
        let failed = false;
        const [view, paths] = await Promise.all([
            year ?? loadView("year"),
            // The charts work without the paths, so report this error and continue.
            loadFlights(meta.slug, "year-traj").catch((error) => {
                console.error(error);
                failed = true;
                return null;
            })
        ]);
        if (token !== loadToken) return;
        year = view;
        flights.year = paths;
        document.getElementById("status").textContent = failed ? FLIGHTS_FAILED : "";
        // Another period was chosen while this one was loading.
        if (activePeriod !== id) return;
    }
    window.Noctilucent.flights = flights[period.source] ?? null;
    if (period.source === "recent") active = recent;
    else if (period.source === "year") active = year;
    else active = archive;
    const end = active.times[active.times.length - 1];
    const startMs = period.days == null ? active.times[0] : end - period.days * DAY;
    let start = active.times.findIndex((time) => time >= startMs);
    if (start < 0) start = active.times.length - 1;
    range0 = start;
    range1 = active.nT;
    t0 = range0;
    t1 = range1;
    selected = t1 - 1;
    band = null;
    hoverHeight = null;
    hoverField = null;
    drawFields();
}

function resetToPeriod() {
    if (!active || !PERIODS[activePeriod]) return;
    t0 = range0;
    t1 = range1;
    band = null;
    hoverHeight = null;
    hoverField = null;
    if (selected < t0 || selected >= t1) selected = t1 - 1;
    drawFields();
}

function plotFromEvent(event) {
    const direct = event.target.closest?.("canvas.field, .plot");
    if (direct) return direct.closest(".plot") || direct;
    const under = document.elementFromPoint(event.clientX, event.clientY);
    return under?.closest?.("canvas.field, .plot") || null;
}

function setView(start, end) {
    const full = range1 - range0;
    let lo = Math.max(range0, Math.min(start, end));
    let hi = Math.min(range1, Math.max(start, end));
    if (hi - lo < 4) {
        const mid = Math.round((lo + hi) / 2);
        lo = Math.max(range0, mid - 2);
        hi = Math.min(range1, lo + 4);
        lo = Math.max(range0, hi - 4);
    }
    if (hi - lo >= full && lo === range0) {
        t0 = range0;
        t1 = range1;
    } else {
        t0 = lo;
        t1 = hi;
    }
    if (selected < t0 || selected >= t1) selected = t1 - 1;
    band = null;
    hoverHeight = null;
    hoverField = null;
    drawFields();
}

function zoomBy(factor, anchor) {
    const span = Math.max(1, t1 - t0);
    let next = Math.round(span * factor);
    next = Math.max(4, Math.min(range1 - range0, next));
    const fraction = (anchor - t0) / span;
    let start = Math.round(anchor - fraction * next);
    if (start < range0) start = range0;
    if (start + next > range1) start = range1 - next;
    t0 = start;
    t1 = start + next;
    if (selected < t0 || selected >= t1) selected = Math.min(t1 - 1, Math.max(t0, anchor));
    drawFields();
}

function bindCharts() {
    const charts = document.getElementById("charts");
    charts.tabIndex = 0;
    let drag = null;
    charts.addEventListener("pointerdown", (event) => {
        const canvas = event.target.closest("canvas.field");
        if (!canvas || !canvas._box) return;
        if (event.pointerType === "mouse") {
            drag = {
                x: event.clientX,
                y: event.clientY,
                index: indexFromCanvas(canvas, event.clientX),
                canvas,
                moved: false
            };
            charts.setPointerCapture(event.pointerId);
            return;
        }
        dragging = true;
        setHover(canvas, event.clientX, event.clientY);
    });
    charts.addEventListener("pointermove", (event) => {
        if (drag) {
            const index = indexFromCanvas(drag.canvas, event.clientX);
            if (Math.abs(event.clientX - drag.x) > 12) {
                drag.moved = true;
                band = { a: drag.index, b: index };
                drawCursors();
            }
            return;
        }
        const canvas = event.target.closest("canvas.field");
        if (!canvas || !canvas._box) {
            clearHover();
            return;
        }
        if (event.pointerType === "touch" && !dragging) return;
        setHover(canvas, event.clientX, event.clientY);
    });
    charts.addEventListener("pointerleave", () => {
        if (!drag) clearHover();
    });
    window.addEventListener("pointerup", (event) => {
        if (drag) {
            const now = performance.now();
            if (!drag.moved) {
                const isDouble = now - lastTap < 350;
                lastTap = now;
                if (isDouble) {
                    resetToPeriod();
                } else {
                    setHover(drag.canvas, drag.x, drag.y);
                }
            } else if (band) {
                lastTap = 0;
                const lo = Math.min(band.a, band.b);
                const hi = Math.max(band.a, band.b) + 1;
                setView(lo, hi);
            }
            drag = null;
            band = null;
            drawCursors();
        }
        dragging = false;
    });
    charts.addEventListener("dblclick", (event) => {
        if (!plotFromEvent(event)) return;
        event.preventDefault();
        resetToPeriod();
    });
    charts.addEventListener("wheel", (event) => {
        if (!event.ctrlKey && !event.metaKey) return;
        const canvas = event.target.closest("canvas.field");
        if (!canvas || !canvas._box || !active) return;
        event.preventDefault();
        const anchor = indexFromCanvas(canvas, event.clientX);
        zoomBy(event.deltaY > 0 ? 1.4 : 1 / 1.4, anchor);
    }, { passive: false });
    charts.addEventListener("keydown", (event) => {
        if (event.key === "ArrowLeft") {
            clearHover();
            selectIndex(selected - 1);
            event.preventDefault();
        } else if (event.key === "ArrowRight") {
            clearHover();
            selectIndex(selected + 1);
            event.preventDefault();
        }
    });
    document.querySelectorAll("[data-period]").forEach((button) => {
        button.addEventListener("click", () => {
            applyPeriod(button.dataset.period).catch(showError);
        });
    });
    document.querySelectorAll("[data-moisture]").forEach((button) => {
        button.addEventListener("click", () => {
            moisture = button.dataset.moisture;
            document.querySelectorAll("[data-moisture]").forEach((item) => {
                item.setAttribute("aria-pressed", item === button ? "true" : "false");
            });
            drawHeat(document.getElementById("moist-field"), moisture);
            paintScale("scale-moist", SCALES[moisture]);
            drawCursors();
        });
    });
    document.querySelectorAll("[data-temperature]").forEach((button) => {
        button.addEventListener("click", () => {
            temperature = button.dataset.temperature;
            document.querySelectorAll("[data-temperature]").forEach((item) => {
                item.setAttribute("aria-pressed", item === button ? "true" : "false");
            });
            drawTempField();
            drawCursors();
        });
    });
    document.querySelectorAll("[data-wind]").forEach((button) => {
        button.addEventListener("click", () => {
            windField = button.dataset.wind;
            document.querySelectorAll("[data-wind]").forEach((item) => {
                item.setAttribute("aria-pressed", item === button ? "true" : "false");
            });
            drawWindField();
            drawCursors();
        });
    });
    document.querySelectorAll("[data-theta]").forEach((button) => {
        button.addEventListener("click", () => {
            theta = button.dataset.theta;
            document.querySelectorAll("[data-theta]").forEach((item) => {
                item.setAttribute("aria-pressed", item === button ? "true" : "false");
            });
            drawThetaField();
            drawCursors();
        });
    });
    const observer = new ResizeObserver(() => {
        if (active) drawFields();
    });
    observer.observe(document.querySelector(".charts"));
    observer.observe(document.getElementById("profile"));
    const hodo = document.getElementById("hodograph");
    if (hodo) observer.observe(hodo);
}

function showError(error) {
    console.error(error);
    document.getElementById("status").textContent = "De meetgegevens zijn niet geladen.";
}

function stationFromUrl() {
    const slug = new URLSearchParams(window.location.search).get("station");
    return STATIONS.includes(slug) ? slug : DEFAULT_STATION;
}

function markStation(slug) {
    document.querySelectorAll("[data-station]").forEach((button) => {
        button.setAttribute("aria-pressed", button.dataset.station === slug ? "true" : "false");
    });
}

function rememberStation(slug) {
    const url = new URL(window.location.href);
    if (slug === DEFAULT_STATION) url.searchParams.delete("station");
    else url.searchParams.set("station", slug);
    window.history.replaceState(null, "", url);
}

async function loadStation(slug) {
    const token = ++loadToken;
    markStation(slug);
    const status = document.getElementById("status");
    status.textContent = "Meetgegevens laden…";
    const response = await fetch(`app/data/${slug}-meta.json`);
    if (!response.ok) throw new Error(`${slug}-meta.json`);
    const nextMeta = await response.json();
    let flightsFailed = false;
    const [nextRecent, nextFlights] = await Promise.all([
        loadView("recent", nextMeta),
        // The charts work without the paths, so report this error below and continue.
        loadFlights(slug, "traj").catch((error) => {
            console.error(error);
            flightsFailed = true;
            return null;
        })
    ]);
    if (token !== loadToken) return;
    meta = nextMeta;
    recent = nextRecent;
    flights = { recent: nextFlights, year: null };
    flightHeight = null;
    year = null;
    archive = null;
    currentStation = slug;
    stationLat = Number.isFinite(meta.lat) ? meta.lat : stationLat;
    stationLon = Number.isFinite(meta.lon) ? meta.lon : stationLon;
    fillHero();
    const detail = { slug, name: meta.place, station: meta.station, operator: meta.operator, lat: stationLat, lon: stationLon };
    window.Noctilucent = window.Noctilucent || {};
    window.Noctilucent.station = detail;
    window.Noctilucent.flights = nextFlights;
    window.Noctilucent.ground = nextFlights && { slug, ...nextFlights.ground };
    window.dispatchEvent(new CustomEvent("noctilucent:station", { detail }));
    status.textContent = "";
    await applyPeriod(activePeriod);
    if (flightsFailed && token === loadToken) {
        status.textContent = FLIGHTS_FAILED;
    }
}

function bindStations() {
    document.querySelectorAll("[data-station]").forEach((button) => {
        button.addEventListener("click", () => {
            const slug = button.dataset.station;
            if (slug === currentStation && meta) return;
            rememberStation(slug);
            loadStation(slug).catch((error) => {
                // Keep the toggle and URL in step with the data that is still on screen.
                markStation(currentStation);
                rememberStation(currentStation);
                showError(error);
                const name = button.textContent.trim();
                document.getElementById("status").textContent = `De meetgegevens van ${name} zijn niet geladen.`;
            });
        });
    });
}

window.addEventListener("noctilucent:flight-height", (event) => {
    flightHeight = event.detail.heightM;
    if (active) drawCursors();
});

async function start() {
    bindStations();
    bindCharts();
    await loadStation(stationFromUrl());
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(() => {
            if (active) drawFields();
        });
    }
}

start().catch(showError);
