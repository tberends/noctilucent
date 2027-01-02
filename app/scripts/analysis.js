// Section "Analyse": one quantity at one pressure level through the year, for chosen years over
// the spread of all years. Daily means and percentiles come from src/seasonal.py; this file draws.
const shared = window.Noctilucent;
const byId = (id) => document.getElementById(id);

const FIELDS = {
    TEMP: { name: "Temperatuur", unit: "°C", digits: 1 },
    SKNT: { name: "Windsnelheid", unit: "kt", digits: 0, floor: 0 },
    RELH: { name: "Relatieve vochtigheid", unit: "%", digits: 0, floor: 0 },
    MIXR: { name: "Mengverhouding", unit: "g/kg", digits: 2, floor: 0 },
    THTA: { name: "Potentiële temperatuur", unit: "K", digits: 1 },
    HGHT: { name: "Geopotentiële hoogte", unit: "m", digits: 0 }
};
// Checked for colour blindness on the card background. A year keeps its colour until it is removed.
const YEAR_COLORS = ["#ffd65a", "#e8795a", "#5cc79a", "#b48cf0"];
const DEFAULT_YEARS = 2;
const MONTH_STARTS = [0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335];
const MAX_GAP = 3; // days; a longer gap breaks the line
const LOW_REACH = 80; // percent of the soundings; below this the spread can be biased
const HUMIDITY_LIMIT_HPA = 300;

const card = byId("analysis");
const canvas = byId("analysis-field");
const cursorCanvas = byId("analysis-cursor");
const message = byId("analysis-message");
const yearSelect = byId("analysis-add");
const allButton = byId("analysis-all");

let data = null;
let token = 0;
let field = "TEMP";
let level = 10;
let chosen = YEAR_COLORS.map(() => null); // year per colour
let ownChoice = false; // false while the years follow the newest data at the level
let showAll = false;
let hover = null; // slot under the cursor
let scaleY = null;

async function fetchData(slug) {
    const response = await fetch(`app/data/${slug}-seasonal.json`);
    if (!response.ok) throw new Error(`${slug}-seasonal.json`);
    const spec = await response.json();
    const blob = await fetch(spec.file);
    if (!blob.ok) throw new Error(spec.file);
    const values = new Int16Array(await blob.arrayBuffer());
    const cells = spec.levelsHpa.length * spec.fields.length * spec.slots;
    const split = cells * spec.statistics.length;
    if (values.length !== split + cells * spec.years.length) {
        throw new Error(`Onverwachte grootte van ${spec.file}`);
    }
    const row = (start, rowsPerField, index) => {
        const fieldIndex = spec.fields.indexOf(field);
        const block = spec.levelsHpa.indexOf(level) * spec.fields.length + fieldIndex;
        const from = start + (block * rowsPerField + index) * spec.slots;
        const step = spec.fieldSteps[fieldIndex];
        return Float32Array.from(values.subarray(from, from + spec.slots), (value) => (
            value === spec.missing ? NaN : value * step
        ));
    };
    return {
        ...spec,
        // Both read the chosen quantity and level.
        spread: (name) => row(0, spec.statistics.length, spec.statistics.indexOf(name)),
        daily: (year) => row(split, spec.years.length, spec.years.indexOf(year))
    };
}

const hasData = (values) => values.some(Number.isFinite);

// Everything on screen for the current choice, read once per change instead of per frame.
let view = null;

function readView() {
    const daily = new Map();
    data.years.forEach((year) => {
        const values = data.daily(year);
        if (hasData(values)) daily.set(year, values);
    });
    const measured = [...daily.keys()];
    if (!ownChoice) {
        const newest = measured.slice(-DEFAULT_YEARS).reverse();
        chosen = YEAR_COLORS.map((_, i) => newest[i] ?? null);
    }
    view = {
        daily,
        measured,
        spread: Object.fromEntries(data.statistics.map((name) => [name, data.spread(name)]))
    };
}

function selectedYears() {
    return chosen
        .map((year, i) => ({ year, color: YEAR_COLORS[i] }))
        .filter(({ year }) => year !== null);
}

function rangeOf(lines) {
    let min = Infinity;
    let max = -Infinity;
    lines.forEach((values) => values.forEach((value) => {
        if (!Number.isFinite(value)) return;
        if (value < min) min = value;
        if (value > max) max = value;
    }));
    if (min > max) return null;
    const margin = (max - min || 1) * 0.04;
    return [Math.max(FIELDS[field].floor ?? -Infinity, min - margin), max + margin];
}

const xOfSlot = (plot, slot) => plot.x + ((slot + 0.5) / data.slots) * plot.w;
const withUnit = (value) => `${shared.formatNum(value, FIELDS[field].digits)} ${FIELDS[field].unit}`;

function drawAxes({ ctx, plot }) {
    ctx.font = "11px 'Source Sans 3', sans-serif";
    ctx.strokeStyle = "rgba(214, 228, 240, 0.08)";
    ctx.fillStyle = "#93a4c3";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const ticks = shared.niceTicks(scaleY.min, scaleY.max);
    const step = ticks.length > 1 ? ticks[1] - ticks[0] : 1;
    const digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    ticks.forEach((tick) => {
        const y = scaleY.of(tick);
        ctx.fillText(shared.formatNum(tick, digits), plot.x - 8, y);
        ctx.beginPath();
        ctx.moveTo(plot.x, y);
        ctx.lineTo(plot.x + plot.w, y);
        ctx.stroke();
    });
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const narrow = plot.w / 12 < 26;
    MONTH_STARTS.forEach((start, month) => {
        const left = plot.x + (start / data.slots) * plot.w;
        const right = plot.x + ((MONTH_STARTS[month + 1] ?? data.slots) / data.slots) * plot.w;
        if (month) {
            ctx.beginPath();
            ctx.moveTo(left, plot.y);
            ctx.lineTo(left, plot.y + plot.h);
            ctx.stroke();
        }
        const name = shared.months[month];
        ctx.fillText(narrow ? name[0].toUpperCase() : name, (left + right) / 2, plot.y + plot.h + 8);
    });
}

function fillBand({ ctx, plot }, low, high, color) {
    ctx.fillStyle = color;
    let start = null;
    for (let slot = 0; slot <= data.slots; slot += 1) {
        const present = Number.isFinite(low[slot]) && Number.isFinite(high[slot]);
        if (present && start === null) start = slot;
        if (present || start === null) continue;
        ctx.beginPath();
        for (let i = start; i < slot; i += 1) ctx.lineTo(xOfSlot(plot, i), scaleY.of(high[i]));
        for (let i = slot - 1; i >= start; i -= 1) ctx.lineTo(xOfSlot(plot, i), scaleY.of(low[i]));
        ctx.fill();
        start = null;
    }
}

function strokeLine({ ctx, plot }, values, color, width) {
    const runs = [];
    let previous = -Infinity;
    values.forEach((value, slot) => {
        if (!Number.isFinite(value)) return;
        if (slot - previous > MAX_GAP) runs.push([]);
        runs.at(-1).push([xOfSlot(plot, slot), scaleY.of(value)]);
        previous = slot;
    });
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = width;
    ctx.lineJoin = "round";
    runs.forEach((points) => {
        ctx.beginPath();
        if (points.length === 1) {
            // A day without neighbours would be invisible as a line.
            ctx.arc(points[0][0], points[0][1], Math.max(0.8, width), 0, 2 * Math.PI);
            ctx.fill();
            return;
        }
        points.forEach(([x, y]) => ctx.lineTo(x, y));
        ctx.stroke();
    });
}

function draw() {
    if (!data || !view || !canvas.clientWidth) return;
    const box = shared.prepare(canvas, 12);
    const { ctx, plot } = box;
    const { spread, daily } = view;
    const years = selectedYears();
    const others = showAll ? [...daily.values()] : [];
    const range = rangeOf([
        ...Object.values(spread),
        ...years.map(({ year }) => daily.get(year) ?? []),
        ...others
    ]);
    scaleY = null;
    if (range) {
        const [min, max] = range;
        scaleY = { min, max, of: (value) => plot.y + plot.h - ((value - min) / (max - min)) * plot.h };
        drawAxes(box);
        fillBand(box, spread.p10, spread.p90, "rgba(111, 159, 214, 0.22)");
        fillBand(box, spread.p25, spread.p75, "rgba(111, 159, 214, 0.34)");
        others.forEach((values) => strokeLine(box, values, "rgba(214, 228, 240, 0.3)", 0.8));
        strokeLine(box, spread.min, "rgba(159, 214, 255, 0.5)", 0.8);
        strokeLine(box, spread.max, "rgba(159, 214, 255, 0.5)", 0.8);
        strokeLine(box, spread.p50, "#d7ebf8", 1.6);
        // The first colour is drawn last, so the newest year stays on top.
        years.toReversed().forEach(({ year, color }) => {
            if (daily.has(year)) strokeLine(box, daily.get(year), color, 1.7);
        });
    }
    drawCursor();
}

function slotLabel(slot) {
    const month = MONTH_STARTS.findLastIndex((start) => start <= slot);
    return `${slot - MONTH_STARTS[month] + 1} ${shared.months[month]}`;
}

function cursorLines(slot) {
    const { spread, daily } = view;
    const lines = [slotLabel(slot)];
    selectedYears().forEach(({ year }) => {
        const value = daily.get(year)?.[slot];
        lines.push(`${year}: ${Number.isFinite(value) ? withUnit(value) : "geen meting"}`);
    });
    const between = (low, high) => `${shared.formatNum(low, FIELDS[field].digits)} tot ${withUnit(high)}`;
    if (Number.isFinite(spread.p50[slot])) {
        lines.push(`Mediaan: ${withUnit(spread.p50[slot])}`);
        lines.push(`10–90%: ${between(spread.p10[slot], spread.p90[slot])}`);
    }
    if (Number.isFinite(spread.min[slot])) {
        lines.push(`Min–max: ${between(spread.min[slot], spread.max[slot])}`);
    }
    return lines;
}

function drawCursor() {
    const { ctx, plot } = shared.prepare(cursorCanvas, 12);
    if (hover === null || !scaleY) return;
    const x = xOfSlot(plot, hover);
    ctx.strokeStyle = "rgba(231, 238, 248, 0.55)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, plot.y);
    ctx.lineTo(x, plot.y + plot.h);
    ctx.stroke();
    selectedYears().forEach(({ year, color }) => {
        const value = view.daily.get(year)?.[hover];
        if (!Number.isFinite(value)) return;
        ctx.beginPath();
        ctx.arc(x, scaleY.of(value), 4, 0, 2 * Math.PI);
        ctx.fillStyle = color;
        ctx.strokeStyle = "#0d1524";
        ctx.lineWidth = 2;
        ctx.fill();
        ctx.stroke();
    });
    shared.drawHoverLabel(ctx, plot, x, plot.y + plot.h / 2, cursorLines(hover));
}

function setHover(slot) {
    hover = slot === null ? null : Math.max(0, Math.min(data.slots - 1, slot));
    drawCursor();
}

function fillYears() {
    const host = byId("analysis-years");
    host.replaceChildren(...selectedYears().map(({ year, color }) => {
        const button = document.createElement("button");
        const empty = !view.daily.has(year);
        button.type = "button";
        button.style.setProperty("--year-color", color);
        button.title = `${year} verwijderen`;
        button.setAttribute("aria-label", `${year}${empty ? ", geen metingen," : ""} verwijderen`);
        button.textContent = empty ? `${year} (geen metingen)` : String(year);
        button.addEventListener("click", () => {
            ownChoice = true;
            chosen = chosen.map((item) => (item === year ? null : item));
            update();
            yearSelect.focus({ preventScroll: true });
        });
        return button;
    }));
    const full = !chosen.includes(null);
    const free = view.measured.filter((year) => !chosen.includes(year)).reverse();
    yearSelect.replaceChildren(
        new Option(full ? `Maximaal ${chosen.length} jaren` : "Jaar toevoegen", ""),
        ...free.map((year) => new Option(String(year), String(year)))
    );
    yearSelect.disabled = full || !free.length;
}

function noteText() {
    const index = data.levelsHpa.indexOf(level);
    const { year, winter, summer } = data.reachPercent;
    const notes = [`${year[index]}% van de oplatingen heeft een meting op ${level} hPa (winter ${winter[index]}%, zomer ${summer[index]}%).`];
    if (year[index] < LOW_REACH) notes.push("De pluim kan daardoor vertekend zijn.");
    const last = view.measured.at(-1);
    if (last !== undefined && last < data.years.at(-1)) notes.push(`De laatste metingen op dit niveau zijn uit ${last}.`);
    if (view.measured.length && !hasData(view.spread.p50)) notes.push("Er zijn te weinig metingen voor een pluim.");
    if ((field === "RELH" || field === "MIXR") && level < HUMIDITY_LIMIT_HPA) {
        notes.push(`Vochtmetingen boven ${HUMIDITY_LIMIT_HPA} hPa zijn onnauwkeurig.`);
    }
    return notes.join(" ");
}

function update() {
    if (!data) return;
    readView();
    const { name, unit } = FIELDS[field];
    const title = `${name} op ${level} hPa`;
    byId("analysis-title").textContent = `${title} (${unit})`;
    byId("analysis-note").textContent = noteText();
    byId("analysis-window").textContent = `${data.windowDays} dagen`;
    byId("analysis-span").textContent = view.measured.length
        ? `${view.measured[0]}–${view.measured.at(-1)}`
        : "";
    canvas.setAttribute("aria-label", `${title} door het jaar: ${selectedYears().map(({ year }) => year).join(", ")} tegen de spreiding van alle jaren. Pijltjestoetsen verplaatsen de datum.`);
    message.textContent = view.measured.length ? "" : "Geen metingen voor deze keuze.";
    fillYears();
    draw();
}

async function load(slug) {
    const current = ++token;
    message.textContent = "Jaarverloop laden…";
    try {
        const next = await fetchData(slug);
        if (current !== token) return;
        data = next;
        // Own years stay as long as the new station has at least one of them at this level.
        chosen = chosen.map((year) => (data.years.includes(year) ? year : null));
        if (!chosen.some((year) => year !== null && hasData(data.daily(year)))) ownChoice = false;
        hover = null;
        update();
    } catch (error) {
        if (current !== token) return;
        console.error(error);
        data = null;
        view = null;
        shared.prepare(canvas, 12);
        shared.prepare(cursorCanvas, 12);
        message.textContent = "Het jaarverloop is niet geladen.";
    }
}

function choose(attribute, apply) {
    const buttons = [...card.querySelectorAll(`[${attribute}]`)];
    buttons.forEach((button) => button.addEventListener("click", () => {
        buttons.forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
        apply(button.getAttribute(attribute));
        update();
    }));
}

choose("data-analysis-field", (value) => { field = value; });
choose("data-analysis-level", (value) => { level = Number(value); });
yearSelect.addEventListener("change", () => {
    const year = Number(yearSelect.value);
    const place = chosen.indexOf(null);
    if (!year || place < 0) return;
    ownChoice = true;
    chosen[place] = year;
    update();
});
allButton.addEventListener("click", () => {
    showAll = !showAll;
    allButton.setAttribute("aria-pressed", String(showAll));
    draw();
});

function slotAt(event) {
    const { plot } = canvas._box;
    const x = event.clientX - canvas.getBoundingClientRect().left;
    return Math.floor(((x - plot.x) / plot.w) * data.slots);
}
["pointerdown", "pointermove"].forEach((type) => canvas.addEventListener(type, (event) => {
    if (scaleY) setHover(slotAt(event));
}));
canvas.addEventListener("pointerleave", (event) => {
    // After a tap the values stay on screen.
    if (event.pointerType === "mouse" && data) setHover(null);
});
canvas.addEventListener("keydown", (event) => {
    const steps = { ArrowLeft: -1, ArrowRight: 1, PageUp: -30, PageDown: 30 };
    if (!scaleY) return;
    if (event.key === "Escape") setHover(null);
    else if (event.key in steps) {
        event.preventDefault();
        setHover((hover ?? 182) + steps[event.key]);
        byId("analysis-live").textContent = cursorLines(hover).join(", ");
    }
});
new ResizeObserver(draw).observe(canvas);
document.fonts?.ready.then(draw);

// The file is a few megabytes, so wait until the section is almost in view.
let near = false;
window.addEventListener("noctilucent:station", ({ detail }) => {
    if (near) load(detail.slug);
});
const nearView = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    nearView.disconnect();
    near = true;
    if (shared.station) load(shared.station.slug);
}, { rootMargin: "300px" });
nearView.observe(card);
