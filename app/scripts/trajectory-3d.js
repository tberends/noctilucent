// Three.js scene of the balloon paths. Imported by flight-panel.js when the panel comes into view.
// Scene units are km: x = east, y = height above sea level, z = south.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";

const BACKGROUND = 0x070b14;
const FOV_DEG = 42;
const HALF_TAN = Math.tan(THREE.MathUtils.degToRad(FOV_DEG / 2));
const AXIS_TOP_KM = 35;
const DETAIL_PX = 4096;
const DIRECTIONS = {
    oblique: [-0.18, 0.5, 0.95],
    top: [0, 1, 0.001],
    side: [0, 0.09, 1],
    follow: [-0.3, 0.35, 0.9]
};

function label(text, color = "#c3d0e6") {
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    const font = "500 26px 'Source Sans 3', sans-serif";
    ctx.font = font;
    canvas.width = Math.ceil(ctx.measureText(text).width) + 12;
    canvas.height = 36;
    ctx.font = font;
    ctx.fillStyle = color;
    ctx.textBaseline = "middle";
    ctx.shadowColor = "#070b14";
    ctx.shadowBlur = 5;
    ctx.fillText(text, 6, 19);
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map, sizeAttenuation: false, depthTest: false, transparent: true }));
    // Drawn at twice the size for sharp text on dense screens.
    sprite.userData.px = [canvas.width / 2, canvas.height / 2];
    sprite.renderOrder = 10;
    return sprite;
}

function glowTexture() {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    gradient.addColorStop(0, "rgba(255,255,240,1)");
    gradient.addColorStop(0.14, "rgba(255,244,170,0.95)");
    gradient.addColorStop(0.35, "rgba(255,214,90,0.32)");
    gradient.addColorStop(1, "rgba(255,200,60,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 128, 128);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
}

// Square mesh with rows from north to south; `alphaAt` fades the image out at its edges.
function groundMesh(size, eastKm, northKm, alphaAt, order) {
    const position = new Float32Array(size * size * 3);
    const uv = new Float32Array(size * size * 2);
    const color = new Float32Array(size * size * 4);
    for (let i = 0; i < size * size; i += 1) {
        position.set([eastKm[i], 0, -northKm[i]], i * 3);
        uv.set([(i % size) / (size - 1), 1 - Math.floor(i / size) / (size - 1)], i * 2);
        color.set([1, 1, 1, alphaAt(eastKm[i], northKm[i])], i * 4);
    }
    const index = [];
    for (let row = 0; row < size - 1; row += 1) {
        for (let column = 0; column < size - 1; column += 1) {
            const a = row * size + column;
            index.push(a, a + size, a + 1, a + 1, a + size, a + size + 1);
        }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(position, 3));
    geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    geometry.setAttribute("color", new THREE.BufferAttribute(color, 4));
    geometry.setIndex(index);
    const material = new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.visible = false;
    mesh.renderOrder = order;
    return mesh;
}

// r, g, b from 0 to 255 per sample to the linear values the renderer expects.
function linearColors(colors) {
    const result = new Float32Array(colors.length);
    const color = new THREE.Color();
    for (let i = 0; i < colors.length; i += 3) {
        color.setRGB(colors[i] / 255, colors[i + 1] / 255, colors[i + 2] / 255, THREE.SRGBColorSpace);
        result.set([color.r, color.g, color.b], i);
    }
    return result;
}

export function createScene(host, { reduceMotion = false } = {}) {
    const renderer = new THREE.WebGLRenderer({ antialias: true, stencil: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    host.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(BACKGROUND);
    const camera = new THREE.PerspectiveCamera(FOV_DEG, 1, 1, 3000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.maxPolarAngle = Math.PI / 2 - 0.02;
    controls.minDistance = 12;
    controls.maxDistance = 700;

    let queued = 0;
    const render = () => {
        if (queued) return;
        queued = requestAnimationFrame(() => {
            queued = 0;
            renderer.render(scene, camera);
        });
    };

    const content = new THREE.Group();
    const upright = new THREE.Group(); // stretches with the vertical scale
    const axisLabels = new THREE.Group(); // moves with the vertical scale without stretching
    const ground = new THREE.Group();
    content.add(upright, axisLabels);
    scene.add(ground, content);

    const materials = new Set();
    const size = new THREE.Vector2(1, 1);
    const makeLine = (Geometry, Mesh, positions, options, order) => {
        const geometry = new Geometry();
        geometry.setPositions(positions);
        const material = new LineMaterial({ transparent: true, depthWrite: false, ...options });
        material.resolution.copy(size);
        materials.add(material);
        const mesh = new Mesh(geometry, material);
        mesh.renderOrder = order;
        return mesh;
    };
    const line = (positions, options, order = 1) => makeLine(LineGeometry, Line2, positions, options, order);
    const discard = (mesh) => {
        mesh.removeFromParent();
        mesh.geometry.dispose();
        mesh.material.dispose();
        materials.delete(mesh.material);
    };
    // Draw each pixel of a translucent line once, otherwise the segment joints add up to dots.
    const once = (ref) => ({ stencilWrite: true, stencilRef: ref, stencilFunc: THREE.NotEqualStencilFunc, stencilZPass: THREE.ReplaceStencilOp });

    // Labels keep their size in pixels, whatever the height of the view.
    const sized = [];
    const applySize = (sprite) => {
        const unit = (2 * HALF_TAN) / size.y;
        sprite.scale.set(sprite.userData.px[0] * unit, sprite.userData.px[1] * unit, 1);
    };
    const addSized = (sprite, parent) => {
        sized.push(sprite);
        parent.add(sprite);
        return sprite;
    };

    // Height axis at the launch site; the part above the path is hidden.
    const axis = line([0, 0, 0, 0, 1, 0], { color: 0x93a4c3, linewidth: 1.2, opacity: 0.7 });
    upright.add(axis);
    const axisMarks = [];
    for (let km = 5; km <= AXIS_TOP_KM; km += 5) {
        const tick = line([-1.2, km, 0, 1.2, km, 0], { color: 0x93a4c3, linewidth: 1.2, opacity: 0.8 });
        upright.add(tick);
        const text = addSized(label(`${km} km`), axisLabels);
        text.center.set(1.15, 0.5);
        text.position.set(-1.2, km, 0);
        axisMarks.push({ km, tick, text });
    }
    const tropopauseTick = line([-2.5, 0, 0, 2.5, 0, 0], { color: 0x9fd6ff, linewidth: 2.5 });
    upright.add(tropopauseTick);
    const tropopauseLabel = addSized(label("tropopauze", "#9fd6ff"), axisLabels);
    tropopauseLabel.center.set(-0.08, 0.5);
    tropopauseLabel.position.x = 2.5;
    let tropopauseKm = null;

    // Distance rings double as scale bar.
    for (const radius of [50, 100, 150]) {
        const ring = [];
        for (let i = 0; i <= 96; i += 1) {
            const angle = (i / 96) * Math.PI * 2;
            ring.push(radius * Math.sin(angle), 0.1, -radius * Math.cos(angle));
        }
        content.add(line(ring, { color: 0x9fd6ff, linewidth: 1, opacity: 0.22 }, 0));
        const text = addSized(label(`${radius} km`, "#93a4c3"), content);
        text.position.set(radius * 0.94, 0.1, radius * 0.34);
    }
    const northLabel = addSized(label("N", "#e7eef8"), content);
    northLabel.position.set(0, 0.1, -107);

    const glowMap = glowTexture();
    const balloon = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowMap, sizeAttenuation: false, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false }));
    balloon.userData.px = [46, 46];
    balloon.renderOrder = 8;
    addSized(balloon, content);
    const plumb = line([0, 0, 0, 0, 1, 0], { color: 0xc3d0e6, linewidth: 1.2, opacity: 0.6 });
    content.add(plumb);

    let flight = null; // the selected path: { eastKm, northKm, heightKm }
    let track = null; // its lines
    let others = null; // all paths of the period
    let position = 0;
    let vertical = 1;
    let currentView = "oblique";
    let moved = false;
    let tween = 0;

    function place() {
        if (!flight) return;
        const last = flight.eastKm.length - 1;
        const at = Math.min(last, position);
        const low = Math.floor(at);
        const high = Math.min(last, low + 1);
        const mix = (values) => values[low] + (values[high] - values[low]) * (at - low);
        const before = balloon.position.clone();
        balloon.position.set(mix(flight.eastKm), mix(flight.heightKm) * vertical, -mix(flight.northKm));
        plumb.position.set(balloon.position.x, 0, balloon.position.z);
        plumb.scale.y = Math.max(balloon.position.y, 0.001);
        // One line instance per segment, so the travelled part needs no new geometry.
        const count = Math.round(at);
        [track.done, track.glow].forEach((mesh) => {
            mesh.geometry.instanceCount = count;
            mesh.visible = count > 0;
        });
        if (others) placeOthers();
        if (currentView === "follow") {
            const shift = balloon.position.clone().sub(before);
            camera.position.add(shift);
            controls.target.add(shift);
            controls.update();
        }
        render();
    }

    function placeOthers() {
        const step = Math.round(position);
        const travelled = others.endOfStep[Math.min(step, others.endOfStep.length - 1)];
        others.bright.geometry.instanceCount = travelled;
        others.bright.visible = travelled > 0;
        const spots = others.balloons.geometry.attributes.position;
        let shown = 0;
        others.flights.forEach((item) => {
            // A balloon disappears where its measurements end.
            if (item === flight || step > item.eastKm.length - 1) return;
            spots.setXYZ(shown, item.eastKm[step], item.heightKm[step], -item.northKm[step]);
            shown += 1;
        });
        spots.needsUpdate = true;
        others.balloons.geometry.setDrawRange(0, shown);
    }

    // Points that must stay in view: the axis and a selection of samples from every path.
    function outline() {
        const points = [new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, axis.scale.y * vertical, 0)];
        (others ? others.flights : [flight]).forEach(({ eastKm, northKm, heightKm }) => {
            const last = eastKm.length - 1;
            for (let i = 0; i <= last; i += 1) {
                if (i % 12 && i !== last) continue;
                points.push(new THREE.Vector3(eastKm[i], heightKm[i] * vertical, -northKm[i]));
            }
            points.push(new THREE.Vector3(eastKm[last], 0, -northKm[last]));
        });
        return points;
    }

    function moveCamera(target, place, animate) {
        cancelAnimationFrame(tween);
        const fromTarget = controls.target.clone();
        const fromPlace = camera.position.clone();
        const start = performance.now();
        const step = () => {
            const t = animate ? Math.min(1, (performance.now() - start) / 450) : 1;
            const eased = t * t * (3 - 2 * t);
            controls.target.lerpVectors(fromTarget, target, eased);
            camera.position.lerpVectors(fromPlace, place, eased);
            controls.update();
            render();
            if (t < 1) tween = requestAnimationFrame(step);
        };
        step();
    }

    function view(name, animate = false) {
        currentView = name;
        moved = false;
        if (!flight) return;
        const direction = new THREE.Vector3(...DIRECTIONS[name]).normalize();
        if (name === "follow") {
            const target = balloon.position.clone();
            moveCamera(target, target.clone().addScaledVector(direction, 45), false);
            return;
        }
        const points = outline();
        const target = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
        const right = new THREE.Vector3(0, 1, 0).cross(direction).normalize();
        const up = direction.clone().cross(right);
        const tanY = HALF_TAN * 0.8;
        const tanX = HALF_TAN * camera.aspect * sideShare();
        let distance = 55;
        points.forEach((point) => {
            const p = point.clone().sub(target);
            const depth = p.dot(direction);
            distance = Math.max(distance, depth + Math.abs(p.dot(right)) / tanX, depth + Math.abs(p.dot(up)) / tanY);
        });
        distance = Math.min(distance, controls.maxDistance);
        moveCamera(target, target.clone().addScaledVector(direction, distance), animate && !reduceMotion);
    }

    // Usable share of the width: labels on the left and, on wide screens, the readout on the right.
    const sideShare = () => 1 - (2 * (size.x > 640 ? 175 : 62)) / size.x;

    // After another selection, only move the camera when the path no longer fits.
    function keepInView() {
        if (moved || currentView === "follow" || !flight) return;
        camera.updateMatrixWorld();
        const outside = outline().some((point) => {
            const p = point.project(camera);
            return Math.abs(p.x) > sideShare() + 0.02 || Math.abs(p.y) > 0.92;
        });
        if (outside) view(currentView, true);
    }

    function placeTropopause() {
        tropopauseTick.visible = tropopauseLabel.visible = tropopauseKm != null;
        if (tropopauseKm == null) return;
        tropopauseTick.position.y = tropopauseKm;
        tropopauseLabel.position.y = tropopauseKm * vertical;
    }

    function setFlight(next, tropopauseM) {
        if (track) Object.values(track).forEach(discard);
        flight = next;
        const { eastKm, northKm, heightKm } = next;
        const points = [];
        const flat = [];
        for (let i = 0; i < eastKm.length; i += 1) {
            points.push(eastKm[i], heightKm[i], -northKm[i]);
            flat.push(eastKm[i], 0.15, -northKm[i]);
        }
        const colored = { vertexColors: true };
        track = {
            shadow: line(flat, { color: 0x02050b, linewidth: 2.5, opacity: 0.75 }, 0),
            casing: line(points, { color: 0xdbe7f5, linewidth: 5, opacity: 0.35, ...once(3) }, 2),
            rest: line(points, { ...colored, linewidth: 1.6, opacity: 0.45, ...once(1) }, 3),
            glow: line(points, { ...colored, linewidth: 11, opacity: 0.2, blending: THREE.AdditiveBlending, ...once(2) }, 4),
            done: line(points, { ...colored, linewidth: 3 }, 5)
        };
        content.add(track.shadow);
        upright.add(track.casing, track.rest, track.glow, track.done);
        const axisTop = Math.min(AXIS_TOP_KM, Math.ceil(heightKm[heightKm.length - 1] / 5) * 5);
        axis.scale.y = axisTop;
        axisMarks.forEach(({ km, tick }) => { tick.visible = km <= axisTop; });
        tropopauseKm = Number.isFinite(tropopauseM) ? tropopauseM / 1000 : null;
        placeTropopause();
        thinLabels(controls.getPolarAngle());
    }

    // `casing` adds a light edge, for scales that start with a dark colour.
    function setFlightColors(colors, casing) {
        const values = linearColors(colors);
        [track.rest, track.glow, track.done].forEach((mesh) => mesh.geometry.setColors(values));
        track.casing.visible = casing;
        render();
    }

    // Segments are ordered by time step, so the first instances are everything flown so far.
    // `glow` lets the tracks add up to light; without it the colours stay readable.
    function setOthers(flights, colors, glow) {
        if (others) [others.faint, others.bright, others.balloons].forEach(discard);
        others = null;
        render();
        if (!flights) return;
        const linear = colors.map(linearColors);
        const longest = Math.max(...flights.map((item) => item.eastKm.length));
        const points = [];
        const shades = [];
        const endOfStep = [0];
        for (let step = 1; step < longest; step += 1) {
            flights.forEach((item, index) => {
                if (step > item.eastKm.length - 1) return;
                for (const i of [step - 1, step]) {
                    points.push(item.eastKm[i], item.heightKm[i], -item.northKm[i]);
                    shades.push(linear[index][i * 3], linear[index][i * 3 + 1], linear[index][i * 3 + 2]);
                }
            });
            endOfStep.push(points.length / 6);
        }
        const bundle = (options, order) => {
            const mesh = makeLine(LineSegmentsGeometry, LineSegments2, points, { vertexColors: true, blending: glow ? THREE.AdditiveBlending : THREE.NormalBlending, ...options }, order);
            mesh.geometry.setColors(shades);
            mesh.frustumCulled = false;
            upright.add(mesh);
            return mesh;
        };
        // Many tracks together would fill the middle with one bright patch.
        const share = Math.min(1, 120 / flights.length);
        const trackShare = glow ? share : Math.sqrt(share); // without glow nothing adds up
        const spots = new THREE.BufferGeometry();
        spots.setAttribute("position", new THREE.BufferAttribute(new Float32Array(flights.length * 3), 3));
        const balloons = new THREE.Points(spots, new THREE.PointsMaterial({
            map: glowMap, size: (5 + 4 * share) * renderer.getPixelRatio(), opacity: glow ? Math.sqrt(share) * 0.75 : share * 0.9, sizeAttenuation: false, transparent: true,
            blending: THREE.AdditiveBlending, depthWrite: false
        }));
        balloons.frustumCulled = false;
        balloons.renderOrder = 7;
        upright.add(balloons);
        others = {
            flights,
            endOfStep,
            balloons,
            faint: bundle({ linewidth: 1, opacity: (glow ? 0.06 : 0.12) * trackShare }, 1),
            bright: bundle({ linewidth: 1.2, opacity: (glow ? 0.24 : 0.6) * trackShare }, 2)
        };
    }

    let wide = null;
    let detail = null;
    let groundRequest = 0;
    function setGroundArea({ wide: area, detail: box }) {
        groundRequest += 1;
        [wide, detail].forEach((mesh) => {
            if (!mesh) return;
            mesh.material.map?.dispose();
            discard(mesh);
        });
        const ramp = THREE.MathUtils.smoothstep;
        wide = groundMesh(area.size, area.eastKm, area.northKm, (e, n) => 1 - ramp(Math.hypot(e, n), 260, 420), -10);
        const [west, east] = box.eastKm;
        const [south, north] = box.northKm;
        const cells = 29;
        const eastKm = [];
        const northKm = [];
        for (let i = 0; i < cells * cells; i += 1) {
            eastKm.push(west + ((east - west) * (i % cells)) / (cells - 1));
            northKm.push(north - ((north - south) * Math.floor(i / cells)) / (cells - 1));
        }
        detail = groundMesh(cells, eastKm, northKm, (e, n) => ramp(Math.min(e - west, east - e, n - south, north - n), 0, 30), -9);
        ground.add(wide, detail);
    }

    // The old images stay until both new ones are loaded, so the two never mix.
    async function setGround(wideUrl, detailUrl) {
        const request = ++groundRequest;
        const jobs = [[wide, wideUrl]];
        if (renderer.capabilities.maxTextureSize >= DETAIL_PX) jobs.push([detail, detailUrl]);
        else console.warn(`Scherpe ondergrond overgeslagen: textuurlimiet onder ${DETAIL_PX} pixels.`);
        const textures = await Promise.all(jobs.map(([, url]) => new THREE.TextureLoader().loadAsync(url)));
        if (request !== groundRequest) return;
        jobs.forEach(([mesh], i) => {
            const texture = textures[i];
            texture.colorSpace = THREE.SRGBColorSpace;
            texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
            mesh.material.map?.dispose();
            mesh.material.map = texture;
            mesh.material.needsUpdate = true;
            mesh.visible = true;
        });
        render();
    }

    // Show every height label, one per 10 km or none, depending on the room between them.
    function thinLabels(polar) {
        const distance = camera.position.distanceTo(controls.target);
        const pxPerKm = (size.y / (2 * HALF_TAN * distance)) * Math.sin(polar) * vertical;
        const stepKm = [5, 10, 20].find((km) => km * pxPerKm >= 13);
        const top = axis.scale.y;
        axisMarks.forEach(({ km, text }) => { text.visible = km <= top && km % (stepKm ?? Infinity) === 0; });
        tropopauseLabel.visible = tropopauseKm != null && polar > 0.3;
    }

    controls.addEventListener("start", () => {
        moved = true;
        cancelAnimationFrame(tween);
    });
    controls.addEventListener("change", () => {
        const polar = controls.getPolarAngle();
        thinLabels(polar);
        // From the side N would cover the axis.
        northLabel.visible = polar < 1.4;
        render();
    });

    function resize() {
        const width = host.clientWidth;
        const height = host.clientHeight;
        if (!width || !height) return;
        renderer.setSize(width, height);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        size.set(width, height);
        materials.forEach((material) => material.resolution.copy(size));
        sized.forEach(applySize);
        if (!moved && currentView !== "follow") view(currentView);
        render();
    }
    resize();
    new ResizeObserver(resize).observe(host);

    return {
        setFlight,
        setFlightColors,
        setOthers,
        setGroundArea,
        setGround,
        view,
        keepInView,
        setPosition(value) {
            position = value;
            place();
        },
        setVertical(value) {
            vertical = value;
            upright.scale.y = value;
            axisMarks.forEach(({ km, text }) => { text.position.y = km * value; });
            placeTropopause();
            thinLabels(controls.getPolarAngle());
            place();
            if (!moved && currentView !== "follow") view(currentView);
        },
        zoom(factor) {
            moved = true;
            cancelAnimationFrame(tween);
            const offset = camera.position.clone().sub(controls.target);
            const distance = THREE.MathUtils.clamp(offset.length() * factor, controls.minDistance, controls.maxDistance);
            camera.position.copy(controls.target).add(offset.setLength(distance));
            controls.update();
            render();
        },
        setVisible(visible) {
            content.visible = visible;
            render();
        },
        setTouch(enlarged) {
            // On the page a vertical swipe scrolls; enlarged, every gesture is for the scene.
            renderer.domElement.style.touchAction = enlarged ? "none" : "pan-y";
        },
        // Balloon position in pixels of the stage and its height in km, for checks.
        balloon() {
            camera.updateMatrixWorld();
            const p = balloon.position.clone().project(camera);
            return {
                x: ((p.x + 1) / 2) * size.x,
                y: ((1 - p.y) / 2) * size.y,
                heightKm: balloon.position.y / vertical
            };
        }
    };
}
