// Panel "Trajectorie": couples the scene to the chart cursor, the flight slider and the buttons.
// The paths come from <station>-traj and <station>-year-traj (.json and .bin), computed in src/trajectory.py.
const shared = window.Noctilucent;
const byId = (id) => document.getElementById(id);
const PLAIN_COLOR = [255, 214, 90];
const MISSING_COLOR = [110, 122, 145];

const card = byId("flight");
const body = byId("flight-body");
const stage = byId("flight-stage");
const message = byId("flight-message");
const slider = byId("flight-slider");
const playButton = byId("flight-play");
const enlargeButton = byId("flight-enlarge");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let scene = null;
let index = -1; // selected sounding in shared.flights, -1 without a path
let position = 0; // flight time in steps
let last = 0; // last step of the slider
let color = "plain";
let speed = 250;
let tracks = "one";
let groundStyle = "relief";
let shownGround = "";
let groundNote = "";
let shownRange = "";
let playing = 0;
let paths = new Map();
let pathsOf = null;

function pathOf(i) {
    const { flights } = shared;
    if (!paths.has(i)) {
        const eastKm = flights.field(i, "east_km");
        paths.set(i, {
            eastKm,
            northKm: flights.field(i, "north_km"),
            heightKm: Float32Array.from(eastKm, (_, step) => flights.heightM(i, step) / 1000)
        });
    }
    return paths.get(i);
}

function visibleFlights() {
    const { flights, selection } = shared;
    return flights.inColumns(selection.from, selection.to);
}

function colorsOf(i) {
    const { heightKm } = pathOf(i);
    const colors = new Uint8Array(heightKm.length * 3);
    const scale = shared.scales[color];
    const values = color === "plain" || color === "HEIGHT" ? heightKm : shared.flights.field(i, color);
    values.forEach((value, step) => {
        let rgb = MISSING_COLOR;
        if (color === "plain") rgb = PLAIN_COLOR;
        else if (Number.isFinite(value)) rgb = shared.colorAt(scale.stops, scale.min, scale.max, value);
        colors.set(rgb, step * 3);
    });
    return colors;
}

function announceHeight(heightM) {
    window.dispatchEvent(new CustomEvent("noctilucent:flight-height", { detail: { heightM } }));
}

function updateReadout() {
    const { flights, formatNum, formatStamp } = shared;
    const at = Math.min(position, flights.count[index] - 1);
    const heightM = flights.heightM(index, at);
    // Values belong to the nearest sample, at most half a step away.
    const valueOf = (name) => flights.field(index, name)[Math.round(at)];
    const show = (name, digits, unit) => (
        Number.isFinite(valueOf(name)) ? `${formatNum(valueOf(name), digits)} ${unit}` : "geen"
    );
    const direction = valueOf("DRCT");
    const rows = [
        ["Hoogte", `${formatNum(heightM / 1000, 1)} km`],
        ["Druk", show("PRES", 0, "hPa")],
        ["Temperatuur", show("TEMP", 1, "°C")],
        ["Wind", `${Number.isFinite(direction) ? `${formatNum(direction, 0)}° · ` : ""}${show("SKNT", 0, "kt")}`],
        ["Vochtigheid", show("RELH", 0, "%")]
    ];
    if (color === "MIXR") rows.push(["Mix", show("MIXR", 2, "g/kg")]);
    if (color === "THTA") rows.push(["θ", show("THTA", 0, "K")]);
    byId("flight-time").textContent = formatStamp(flights.times[index]);
    byId("flight-values").innerHTML = rows.map(([name, value]) => `<div><dt>${name}</dt><dd>${value}</dd></div>`).join("");
    const minutes = Math.round((position * flights.stepS) / 60);
    byId("flight-elapsed").textContent = `T+ ${minutes} min (geschat)`;
    slider.value = String(position);
    slider.setAttribute("aria-valuetext", `${minutes} minuten, ${formatNum(heightM / 1000, 1)} km`);
    return heightM;
}

function setPosition(value) {
    position = Math.max(0, Math.min(last, value));
    scene.setPosition(position);
    announceHeight(updateReadout());
}

function stop() {
    cancelAnimationFrame(playing);
    playing = 0;
    playButton.textContent = "▶";
    playButton.setAttribute("aria-label", "Vlucht afspelen");
}

function play() {
    if (position >= last) setPosition(0);
    playButton.textContent = "❚❚";
    playButton.setAttribute("aria-label", "Vlucht pauzeren");
    let before = performance.now();
    const frame = (now) => {
        const seconds = Math.max(0, now - before) / 1000;
        before = now;
        setPosition(position + (seconds * speed) / shared.flights.stepS);
        if (position >= last) stop();
        else playing = requestAnimationFrame(frame);
    };
    playing = requestAnimationFrame(frame);
}

function setEnabled(enabled) {
    body.querySelectorAll("button:not(#flight-enlarge), input, select").forEach((control) => { control.disabled = !enabled; });
    body.querySelector(".flight-readout").hidden = !enabled;
    scene?.setVisible(enabled);
}

function showUnavailable(text) {
    stop();
    index = -1;
    setEnabled(false);
    byId("flight-elapsed").textContent = "";
    message.textContent = text;
    announceHeight(null);
}

function paint() {
    scene.setFlightColors(colorsOf(index), color !== "plain" && color !== "HEIGHT");
    byId("flight-scale-row").hidden = color === "plain";
    if (color !== "plain") shared.paintScale("flight-scale", shared.scales[color]);
}

function drawOthers(repaint = false) {
    const { selection, flights } = shared;
    const range = tracks === "all" ? `${flights.slug} ${selection.source} ${selection.from} ${selection.to}` : "";
    if (range !== shownRange || (repaint && range)) {
        shownRange = range;
        const shown = range ? visibleFlights() : null;
        scene.setOthers(shown && shown.map(pathOf), shown && shown.map(colorsOf), color === "plain");
    }
    const counts = tracks === "all" ? visibleFlights().map((i) => flights.count[i]) : [flights.count[index]];
    last = Math.max(...counts) - 1;
    slider.max = String(last);
}

async function loadGround() {
    const { ground } = shared;
    if (!ground) return;
    const { slug } = ground;
    const key = `${slug} ${groundStyle}`;
    if (key === shownGround) return;
    if (!shownGround.startsWith(`${slug} `)) scene.setGroundArea(ground);
    shownGround = key;
    const note = (text) => {
        groundNote = text;
        if (index >= 0) message.textContent = text;
    };
    note("Ondergrond laden…");
    try {
        await scene.setGround(ground.wide.files[groundStyle], ground.detail.files[groundStyle]);
        if (key === shownGround) note("");
    } catch (error) {
        console.error(error);
        if (key !== shownGround) return;
        shownGround = "";
        note("De ondergrond is niet geladen.");
    }
}

function applySelection() {
    if (!scene) return;
    const { selection, flights } = shared;
    if (!selection) {
        showUnavailable("De meetgegevens zijn nog niet geladen.");
        return;
    }
    loadGround();
    byId("flight-note").hidden = selection.source !== "year";
    if (selection.source === "archive") {
        showUnavailable("Deze periode toont gemiddelden over meerdere oplatingen, zonder eigen traject. Kies 14 dagen, 60 dagen of een jaar voor het 3D-beeld.");
        return;
    }
    if (!flights) {
        showUnavailable("De trajecten zijn niet geladen.");
        return;
    }
    const atTop = index < 0 || (position >= last && !playing);
    const otherSet = pathsOf !== flights;
    if (otherSet) {
        // The same moment in the flight, counted in the time step of the new set.
        if (pathsOf) position *= pathsOf.stepS / flights.stepS;
        paths = new Map();
        pathsOf = flights;
    }
    const next = flights.inColumns(selection.column, selection.column + 1).at(-1);
    if (next === undefined) {
        showUnavailable(flights.isEmpty(selection.column)
            ? "Op deze dag is er geen oplating."
            : "Deze oplating heeft te weinig windmetingen voor een traject.");
        return;
    }
    const changed = next !== index || otherSet;
    if (index < 0) setEnabled(true);
    index = next;
    message.textContent = groundNote;
    if (changed) {
        scene.setFlight(pathOf(index), flights.tropopauseM[index]);
        paint();
    }
    drawOthers();
    if (selection.heightM != null) {
        stop();
        setPosition((selection.heightM - flights.baseM[index]) / flights.stepM);
    } else {
        setPosition(atTop ? last : position);
    }
    if (changed) scene.keepInView();
}

// Several selections can arrive within one frame while the cursor moves.
let pending = 0;
function onSelection() {
    if (pending || !scene) return;
    pending = requestAnimationFrame(() => {
        pending = 0;
        applySelection();
    });
}

function press(name, value) {
    document.querySelectorAll(`[data-flight-${name}]`).forEach((button) => {
        button.setAttribute("aria-pressed", String(button.getAttribute(`data-flight-${name}`) === value));
    });
}

function choose(name, action) {
    document.querySelectorAll(`[data-flight-${name}]`).forEach((button) => {
        button.addEventListener("click", () => {
            const value = button.getAttribute(`data-flight-${name}`);
            press(name, value);
            action(value);
        });
    });
}

function enlarge(on) {
    card.classList.toggle("is-enlarged", on);
    document.body.classList.toggle("flight-enlarged", on);
    enlargeButton.title = on ? "Verkleinen" : "Vergroten";
    enlargeButton.setAttribute("aria-label", enlargeButton.title);
    scene.setTouch(on);
}

async function load() {
    message.textContent = "3D-beeld laden…";
    try {
        const { createScene } = await import("./trajectory-3d.js");
        await document.fonts.ready;
        scene = createScene(stage, { reduceMotion });
    } catch (error) {
        console.error(error);
        message.textContent = "Het 3D-beeld is niet geladen. Controleer de verbinding en of WebGL aanstaat in de browser.";
        return;
    }
    scene.setTouch(false);
    enlargeButton.hidden = false;
    applySelection();
}

enlargeButton.addEventListener("click", () => enlarge(!card.classList.contains("is-enlarged")));
window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && card.classList.contains("is-enlarged")) enlarge(false);
});
playButton.addEventListener("click", () => (playing ? stop() : play()));
slider.addEventListener("input", () => {
    stop();
    setPosition(Number(slider.value));
});
// Without Ctrl or ⌘ the wheel scrolls the page, as in the charts.
stage.addEventListener("wheel", (event) => {
    if (!event.ctrlKey && !event.metaKey && !card.classList.contains("is-enlarged")) event.stopPropagation();
}, { capture: true, passive: true });

// On a phone one button steps through the speeds instead of showing all of them.
const speedButton = byId("flight-speed");
const speedButtons = [...document.querySelectorAll("[data-flight-speed]")];
choose("speed", (value) => {
    speed = Number(value);
    speedButton.textContent = speedButtons.find((button) => button.dataset.flightSpeed === value).textContent;
    speedButton.setAttribute("aria-label", `Afspeelsnelheid: ${speedButton.textContent}`);
});
speedButton.addEventListener("click", () => {
    const current = speedButtons.findIndex((button) => Number(button.dataset.flightSpeed) === speed);
    speedButtons[(current + 1) % speedButtons.length].click();
});
byId("flight-more").addEventListener("click", ({ currentTarget }) => {
    currentTarget.setAttribute("aria-expanded", String(currentTarget.getAttribute("aria-expanded") !== "true"));
});
choose("color", (value) => {
    color = value;
    paint();
    drawOthers(true);
    setPosition(position);
});
choose("tracks", (value) => {
    const atTop = position >= last;
    tracks = value;
    drawOthers();
    setPosition(atTop ? last : position);
    scene.view(document.querySelector('[data-flight-view][aria-pressed="true"]').dataset.flightView, true);
});
choose("view", (value) => scene.view(value, true));
choose("vertical", (value) => scene.setVertical(Number(value)));
choose("ground", (value) => {
    groundStyle = value;
    loadGround();
});
document.querySelectorAll("[data-flight-zoom]").forEach((button) => {
    button.addEventListener("click", () => scene.zoom(button.dataset.flightZoom === "in" ? 0.75 : 1 / 0.75));
});
window.addEventListener("noctilucent:selection", onSelection);

// Three.js and the ground images are large, so wait until the panel is almost in view.
setEnabled(false);
const nearView = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    nearView.disconnect();
    load();
}, { rootMargin: "300px" });
nearView.observe(card);
