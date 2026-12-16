const REFRESH_MS = 5000;
const RING_START = 56;
const RING_STEP = 20;
const RING_ARC = (Math.PI * 4) / 3;
const SETTLE_MS = 260;
const PULSE_MS = 2400;
const NARROW = 640;
const ROOMY_ZOOM = 0.72;
const ROOMY = { seat: 215, side: 112, above: 66, below: 152, gap: 150, people: 150, tile: 54 };
const COMPACT = { seat: 112, side: 60, above: 44, below: 74, gap: 84, people: 110, tile: 36 };
const TABLE = 0.4;
const SOLO = 0.78;
const LEGEND = 44;
const TALK_SPOTS = [0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74];
const OPEN_WAIT_MS = 1500;
const WAITING_SHOWN = 4;
const TALK_BENDS = [0, 80, -80, 160, -160, 240, -240];
const TALK_OFFSETS = [0, -40, 40, -70, 70, -100, 100];
const COLOURS = { open: "#a8a399", claimed: "#839dd4", blocked: "#de7b4e", done: "#577662" };
const SIZES = { open: 6.5, claimed: 10, blocked: 8, done: 7 };
const GROUPS = [
  ["claimed", "In progress"],
  ["blocked", "Blocked"],
  ["open", "Open"],
  ["done", "Done"],
];
const CLOTHS = [
  ["#35593f", "#86a892", "#dde6dc"],
  ["#b3542c", "#e89a72", "#f8e3d8"],
  ["#46639f", "#93abd9", "#e2e9f6"],
  ["#a37a24", "#dfb65f", "#f7ecd3"],
  ["#1d7268", "#6fb5ab", "#dfeeea"],
  ["#a44a60", "#dc8fa2", "#f9e2e7"],
];

const byId = (id) => document.getElementById(id);
const stage = byId("stage");
const canvas = byId("network");
const seats = byId("seats");
const tip = byId("tip");
const panel = byId("panel");
const brush = canvas.getContext("2d");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const narrow = matchMedia("(max-width: 820px)");
const nodes = new Map();
const seatElements = new Map();
const cloths = new Map();
const pulses = [];
let page = JSON.parse(byId("data").textContent);
let shown = "";
let room = null;
let lit = null;
let drawnAt = 0;
let trail = [{ kind: "overview", id: "", scroll: 0 }];
let drawnPanel = "";
let talks = [];
const expanded = new Set();
const TALKS_CLOSED = "agent-board-conversations-closed";
const unopened = byId("unopened");

function element(tag, className, text) {
  const made = document.createElement(tag);
  if (className) made.className = className;
  if (text) made.textContent = text;
  return made;
}

function since(moment) {
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(moment)) / 60000));
  if (minutes < 1) return "under a minute";
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} hr`;
  const days = Math.floor(minutes / 1440);
  return days === 1 ? "1 day" : `${days} days`;
}

function timing(task) {
  if (task.status === "open" || !task.moment) return "";
  return task.status === "claimed" ? `for ${since(task.moment)}` : `${since(task.moment)} ago`;
}

function total(counts) {
  return counts.open + counts.claimed + counts.blocked + counts.done;
}

function hubOf(id) {
  return page.hubs.find((hub) => hub.id === id);
}

function clothOf(hub) {
  const name = hub.label.split(" · ")[0];
  if (!cloths.has(name)) cloths.set(name, CLOTHS[cloths.size % CLOTHS.length]);
  return cloths.get(name);
}

function weave(hub) {
  const size = 108;
  const thread = 4;
  const number = parseInt(hub.id.slice(0, 6), 16);
  const cloth = element("canvas", "tile");
  cloth.width = cloth.height = size;
  const paint = cloth.getContext("2d");
  const [deep, mid, pale] = clothOf(hub);
  const turn = (number % 97) * 2.4;
  const shift = number % 13;
  for (let x = 0; x < size; x += thread) {
    for (let y = 0; y < size; y += thread) {
      const across = (x * Math.cos(turn) + y * Math.sin(turn)) / size;
      const wave = Math.sin(across * 5 + Math.sin((y / size) * 4 + turn) * 1.3 + shift);
      paint.fillStyle = wave > 0.35 ? deep : wave > -0.4 ? mid : pale;
      paint.fillRect(x, y, thread, thread);
      const over = (x / thread + y / thread) % 2 === 0;
      paint.fillStyle = over ? "rgba(255,255,255,.2)" : "rgba(28,26,22,.1)";
      if (over) paint.fillRect(x, y + 1, thread, thread - 2);
      else paint.fillRect(x + 1, y, thread - 2, thread);
    }
  }
  return cloth;
}

function walkEllipse(centre, radius, start) {
  const steps = 360;
  const at = (step) => {
    const angle = start + (step / steps) * Math.PI * 2;
    return { x: centre.x + radius.x * Math.cos(angle), y: centre.y + radius.y * Math.sin(angle) };
  };
  const lengths = [0];
  for (let step = 1; step <= steps; step++) {
    const from = at(step - 1);
    const to = at(step);
    lengths.push(lengths[step - 1] + Math.hypot(to.x - from.x, to.y - from.y));
  }
  return (share) => at(lengths.findIndex((length) => length >= (((share % 1) + 1) % 1) * lengths[steps]));
}

function findGroups() {
  const workers = page.hubs.filter((hub) => hub.role === "worker");
  const leads = page.hubs.filter((hub) => hub.role === "lead");
  const others = page.hubs.filter((hub) => hub.role === "person");
  const groups = [];
  leads.forEach((lead, index) => {
    groups.push({ person: lead, workers: workers.filter((worker) => worker.lead === lead.id) });
    const share = Math.ceil(others.length / (leads.length - index));
    for (const person of others.splice(0, share)) groups.push({ person, workers: [] });
  });
  return [...groups, ...others.map((person) => ({ person, workers: [] }))];
}

function slotsOf(group) {
  return (group.workers.length || 0.8) + 0.3;
}

function tryLayout(groups, area, zoom, size) {
  const width = area.width / zoom;
  const height = area.height / zoom;
  const edge = { x: width / 2 - size.side, y: (height - size.above - size.below) / 2 };
  const centre = { x: width / 2, y: size.above + edge.y };
  const layout = { size, zoom, centre, radius: edge };
  if (groups.length > 1) {
    const slots = groups.reduce((sum, group) => sum + slotsOf(group), 0);
    const round = 0.97 * Math.PI * (edge.x + edge.y);
    const spread = round >= slots * size.seat && round * TABLE >= groups.length * size.people;
    return { ...layout, fits: spread && edge.y * (1 - TABLE) >= size.gap && edge.x * (1 - TABLE) >= size.gap };
  }
  const count = groups[0]?.workers.length ?? 0;
  const radius = { x: Math.min(edge.x, Math.max(width * 0.36, size.gap)), y: Math.min(edge.y, height * 0.36) };
  const round = 0.97 * Math.PI * (radius.x + radius.y) >= count * size.seat;
  const roomy = count < 3 ? radius.y >= 0 : round && radius.y >= size.gap * 0.9;
  return { ...layout, radius, fits: radius.x >= (count ? size.gap : 0) && roomy };
}

function bestLayout(groups, area) {
  for (const [size, lowest] of [[ROOMY, ROOMY_ZOOM], [COMPACT, 0.3]]) {
    for (let zoom = 1; zoom >= lowest; zoom -= 0.04) {
      const layout = tryLayout(groups, area, zoom, size);
      if (layout.fits) return layout;
    }
  }
  return tryLayout(groups, area, 0.3, COMPACT);
}

function seatRing(group, { centre, radius }) {
  const count = group.workers.length;
  const middle = { x: centre.x - (count === 1 ? radius.x / 2 : 0), y: centre.y };
  const starts = { 1: 0, 2: Math.PI };
  const walk = walkEllipse(middle, radius, starts[count] ?? -Math.PI / 2);
  return new Map([[group.person.id, middle], ...group.workers.map((worker, seat) => [worker.id, walk(seat / count)])]);
}

function seatTable(groups, { centre, radius }) {
  const walk = walkEllipse(centre, radius, Math.PI);
  const slots = groups.reduce((sum, group) => sum + slotsOf(group), 0);
  const hubs = new Map();
  let reached = -slotsOf(groups[0]) / 2;
  for (const group of groups) {
    const outer = walk((reached + slotsOf(group) / 2) / slots);
    const share = group.workers.length ? TABLE : SOLO;
    hubs.set(group.person.id, { x: centre.x + (outer.x - centre.x) * share, y: centre.y + (outer.y - centre.y) * share });
    group.workers.forEach((worker, seat) => hubs.set(worker.id, walk((reached + 0.65 + seat) / slots)));
    reached += slotsOf(group);
  }
  return hubs;
}

function arrange() {
  const { width, height } = stage.getBoundingClientRect();
  const groups = findGroups();
  const header = stage.querySelector("header");
  const top = width < NARROW ? header.offsetTop + header.offsetHeight + 8 : 0;
  const layout = bestLayout(groups, { width, height: height - top - LEGEND });
  layout.centre.y += top / layout.zoom;
  const hubs = groups.length > 1 ? seatTable(groups, layout) : groups.length ? seatRing(groups[0], layout) : new Map();
  room = { width, height, zoom: layout.zoom, size: layout.size, centre: layout.centre, hubs };
  stage.classList.toggle("compact", layout.size === COMPACT);
}

function ringPoints(hub, count) {
  const points = [];
  const start = RING_START - (ROOMY.tile - room.size.tile) / 2;
  for (let ring = 0; points.length < count; ring++) {
    const distance = start + ring * RING_STEP;
    const space = Math.floor((RING_ARC * distance) / RING_STEP);
    const here = Math.min(space, count - points.length);
    const gap = Math.min(RING_ARC / here, 0.5);
    for (let place = 0; place < here; place++) {
      const angle = -Math.PI / 2 + (place - (here - 1) / 2) * gap;
      points.push({ x: hub.x + distance * Math.cos(angle), y: hub.y + distance * Math.sin(angle) });
    }
  }
  return points;
}

function bend(from, to, share) {
  return {
    x: (from.x + to.x) / 2 - (to.y - from.y) * share,
    y: (from.y + to.y) / 2 + (to.x - from.x) * share,
  };
}

function workerBend(id, from, to) {
  return bend(from, to, parseInt(id.slice(-1), 16) % 2 ? 0.14 : -0.14);
}

function talkBend(from, to) {
  const middle = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 };
  return { x: middle.x + (room.centre.x - middle.x) * 0.5, y: middle.y + (room.centre.y - middle.y) * 0.5 - 24 };
}

function along(from, control, to, share) {
  const rest = 1 - share;
  return {
    x: rest * rest * from.x + 2 * rest * share * control.x + share * share * to.x,
    y: rest * rest * from.y + 2 * rest * share * control.y + share * share * to.y,
  };
}

function isOnLine(task) {
  return task.status === "claimed" && hubOf(task.hub)?.role === "worker";
}

function placeTasks() {
  const held = new Map();
  for (const task of page.tasks) {
    if (isOnLine(task)) {
      const seat = room.hubs.get(task.hub);
      const lead = room.hubs.get(hubOf(task.hub).lead);
      moveNode(task, along(lead, workerBend(task.hub, lead, seat), seat, 0.5));
      continue;
    }
    held.set(task.hub, [...(held.get(task.hub) ?? []), task]);
  }
  for (const [hub, tasks] of held) {
    const points = ringPoints(room.hubs.get(hub), tasks.length);
    tasks.forEach((task, index) => moveNode(task, points[index]));
  }
  const current = new Set(page.tasks.map((task) => task.id));
  for (const id of nodes.keys()) if (!current.has(id)) nodes.delete(id);
}

function moveNode(task, target) {
  const start = room.hubs.get(task.hub);
  const node = nodes.get(task.id) ?? { x: start.x, y: start.y, size: 0, phase: nodes.size * 1.7 };
  nodes.set(task.id, Object.assign(node, { task, target }));
}

function openTo(seat, hub) {
  const [door, , , open] = seat.children;
  open.hidden = !hub.link;
  seat.classList.toggle("linked", Boolean(hub.link));
  door.title = hub.link ? `Open ${hub.label}’s session` : `Show ${hub.label}`;
  for (const link of [door, open]) {
    if (hub.link) pointTo(link, hub);
    else link.removeAttribute("href");
  }
}

function pointTo(link, hub) {
  link.href = hub.link;
  link.target = hub.link.startsWith("https:") ? "_blank" : "";
  link.setAttribute("aria-label", `Open ${hub.label}’s session`);
}

function makeLink(hub, className) {
  const link = element("a", className);
  link.rel = "noopener";
  link.dataset.owner = hub.label.split(" · ")[0];
  link.addEventListener("click", checkOpened);
  for (const event of ["pointerenter", "focus"]) link.addEventListener(event, () => light({ hub: hub.id }));
  for (const event of ["pointerleave", "blur"]) link.addEventListener(event, () => light(null));
  return link;
}

function checkOpened({ currentTarget }) {
  const { href } = currentTarget;
  const { owner } = currentTarget.dataset;
  if (!href.startsWith("claude:")) return;
  unopened.hidden = true;
  const waiting = setTimeout(() => offerCommand(new URL(href).searchParams.get("session"), owner), OPEN_WAIT_MS);
  window.addEventListener("blur", () => clearTimeout(waiting), { once: true });
}

function offerCommand(session, owner) {
  const command = `claude --desktop --resume ${session}`;
  const words = element("p", "", `Nothing opened? This browser may block links to the Claude app. Try Chrome or Safari, or run this in a terminal on ${owner}’s computer:`);
  const copy = element("button", "", "Copy command");
  const close = element("button", "", "Close");
  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(command);
    copy.textContent = "Copied";
  });
  close.addEventListener("click", () => {
    unopened.hidden = true;
  });
  unopened.replaceChildren(words, element("code", "", command), copy, close);
  unopened.hidden = false;
}

function makeSeat(hub) {
  const seat = element("div", "seat");
  const initials = personOf(hub).split(" ").map((word) => word[0]).join("").slice(0, 2);
  const tile = hub.role === "worker" ? weave(hub) : element("div", "tile person", initials);
  if (hub.role !== "worker") tile.style.borderBottomColor = clothOf(hub)[0];
  const door = makeLink(hub, "door");
  door.tabIndex = -1;
  door.append(tile);
  const open = makeLink(hub, "enter");
  open.append("Open", element("span", "", " session"), " ↗");
  seat.append(door, element("div", "label"), element("div", "team"), open, element("div", "speech"));
  seatElements.set(hub.id, seat);
  seats.append(seat);
  return seat;
}

function personOf(hub) {
  return hub.label.split(" · ")[0];
}

function isEarlier(hub) {
  return hub.role === "person" && hub.state !== "running" && page.hubs.some((one) => one.id !== hub.id && personOf(one) === personOf(hub));
}

function stateLabel(hub, task) {
  if (hub.role === "lead") return ` · lead${{ running: "", quiet: " · quiet", ended: " · away" }[hub.state]}`;
  if (isEarlier(hub)) return " · earlier sessions";
  if (hub.state === "ended") return hub.role === "person" ? " · away" : " · ended";
  if (hub.state === "quiet") return " · quiet";
  return hub.role === "worker" && !task ? " · no task" : "";
}

function lastTask(hub) {
  const ended = page.tasks.filter((task) => task.hub === hub.id && ["done", "blocked"].includes(task.status) && task.moment);
  return ended.reduce((last, task) => (last && new Date(last.moment) > new Date(task.moment) ? last : task), null);
}

function speechOf(hub, task) {
  if (task) return [task.title, `Working on it · ${timing(task)}`];
  const last = hub.role === "worker" ? lastTask(hub) : null;
  if (last) return [last.title, `${last.status === "done" ? "Finished" : "Blocked"} ${timing(last)}`];
  return [hub.state === "running" ? hub.doing : "", ""];
}

function drawSeats() {
  seats.style.transform = `scale(${room.zoom})`;
  for (const hub of page.hubs) {
    const seat = seatElements.get(hub.id) ?? makeSeat(hub);
    const task = page.tasks.find((one) => one.hub === hub.id && isOnLine(one));
    const { x, y } = room.hubs.get(hub.id);
    seat.style.left = `${x}px`;
    seat.style.top = `${y}px`;
    seat.classList.toggle("working", Boolean(task) && hub.state === "running");
    seat.classList.toggle("ended", hub.state === "ended");
    const [, label, name, , speech] = seat.children;
    openTo(seat, hub);
    const team = page.teams.length > 1 && hub.role === "lead" ? page.teams[hub.team] : null;
    name.hidden = !team;
    if (team) name.replaceChildren(element("b", "", team.name), element("span", "", `${team.counts.done} of ${total(team.counts)} done`));
    label.replaceChildren(hub.label, element("span", "", stateLabel(hub, task)));
    const [doing, progress] = speechOf(hub, task);
    speech.hidden = !doing;
    seat.classList.toggle("brief", Boolean(team));
    speech.classList.toggle("past", hub.role === "worker" && !task);
    speech.replaceChildren(element("b", "", doing), element("time", "", progress));
  }
  for (const [id, seat] of seatElements) {
    if (room.hubs.has(id)) continue;
    seat.remove();
    seatElements.delete(id);
  }
}

function routeOf(message) {
  const sender = hubOf(message.sender).label;
  return message.receiver ? `${sender} asked ${hubOf(message.receiver).label}` : `${sender} posted a note`;
}

function isTalk(message) {
  return Boolean(message.receiver) && message.receiver !== message.sender;
}

function conversations() {
  const pairs = new Map();
  for (const message of page.messages) {
    if (!isTalk(message)) continue;
    const key = talkKey(message);
    pairs.set(key, [...(pairs.get(key) ?? []), message]);
  }
  return [...pairs.values()];
}

function crossings(line, boxes) {
  let count = 0;
  for (let share = 0.08; share < 0.93; share += 0.04) {
    const { x, y } = along(...line, share);
    if (boxes.some((box) => x > box.left && x < box.right && y > box.top && y < box.bottom)) count += 1;
  }
  return count;
}

function talkLine(message, taken) {
  const from = room.hubs.get(message.sender);
  const to = room.hubs.get(message.receiver);
  const middle = talkBend(from, to);
  const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
  const lines = TALK_BENDS.map((shift) => {
    const control = { x: middle.x + ((from.y - to.y) / length) * shift, y: middle.y + ((to.x - from.x) / length) * shift };
    return { line: [from, control, to], crossed: crossings([from, control, to], taken) };
  });
  return lines.reduce((best, next) => (next.crossed < best.crossed ? next : best)).line;
}

function boxAround({ x, y }, width, height) {
  return { left: x - width / 2, right: x + width / 2, top: y - height / 2, bottom: y + height / 2 };
}

function overlaps(one, other) {
  return one.left < other.right && other.left < one.right && one.top < other.bottom && other.top < one.bottom;
}

function takenBoxes() {
  const { tile } = room.size;
  const people = page.hubs.map((hub) => {
    const { x, y } = room.hubs.get(hub.id);
    const parts = [...seatElements.get(hub.id).querySelectorAll(".label, .team, .enter, .speech")].filter((part) => getComputedStyle(part).position !== "absolute");
    const half = Math.max(tile, ...parts.map((part) => part.offsetWidth)) / 2;
    const below = parts.reduce((sum, part) => sum + part.offsetHeight, 14);
    return { left: x - half, right: x + half, top: y - tile / 2, bottom: y + tile / 2 + below };
  });
  const tasks = [...nodes.values()].map(({ task, target }) => boxAround(target, SIZES[task.status] * 2, SIZES[task.status] * 2));
  return [...people, ...tasks];
}

function sharedArea(one, other) {
  if (!overlaps(one, other)) return 0;
  return (Math.min(one.right, other.right) - Math.max(one.left, other.left)) * (Math.min(one.bottom, other.bottom) - Math.max(one.top, other.top));
}

function talkSpot([from, control, to], width, height, taken) {
  const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
  const away = { x: (from.y - to.y) / length, y: (to.x - from.x) / length };
  const spots = TALK_OFFSETS.flatMap((offset) => TALK_SPOTS.map((share) => {
    const { x, y } = along(from, control, to, share);
    const spot = { x: x + away.x * offset, y: y + away.y * offset };
    const box = boxAround(spot, width, height);
    const hidden = box.left < 0 || box.right > room.width / room.zoom || box.top < 0 || box.bottom > room.height / room.zoom;
    return { spot, covered: hidden ? Infinity : taken.reduce((sum, other) => sum + sharedArea(box, other), 0) };
  }));
  return spots.reduce((best, next) => (next.covered < best.covered ? next : best));
}

function drawTalk() {
  for (const old of seats.querySelectorAll(".talk")) old.remove();
  const taken = takenBoxes();
  talks = conversations().map((messages) => ({ messages, line: talkLine(messages[0], taken) }));
  talks.forEach(({ messages, line }, index) => {
    const [message] = messages;
    const isLatest = index === 0 && room.size === ROOMY;
    const bubble = element("div", isLatest ? "talk latest" : "talk");
    const outcome = messages.length > 1 ? `${message.outcome} · ${messages.length - 1} earlier` : message.outcome;
    const count = messages.length === 1 ? "1 message" : `${messages.length} messages`;
    if (isLatest) bubble.append(element("small", "", routeOf(message)), element("b", "", message.gist), element("small", "", outcome));
    else bubble.textContent = count;
    seats.append(bubble);
    const [wide, high] = [bubble.offsetWidth + 8, bubble.offsetHeight + 8];
    const { spot, covered } = talkSpot(line, wide, high, taken);
    if (covered > 0 && !isLatest) return bubble.remove();
    taken.push(boxAround(spot, wide, high));
    bubble.style.left = `${spot.x}px`;
    bubble.style.top = `${spot.y}px`;
    bubble.dataset.hubs = `${message.sender} ${message.receiver}`;
    bubble.addEventListener("pointerenter", () => light({ message: message.id }));
    bubble.addEventListener("pointerleave", () => light(null));
    bubble.dataset.talk = talkKey(message);
    bubble.addEventListener("click", () => visit({ kind: "talk", id: talkKey(message) }, true));
  });
}

function litHubs() {
  if (!lit) return null;
  if (lit.team) {
    const index = page.teams.findIndex((team) => team.id === lit.team);
    return index < 0 ? null : new Set(page.hubs.filter((one) => one.team === index).map((one) => one.id));
  }
  if (lit.message) {
    const message = page.messages.find((one) => one.id === lit.message);
    return new Set([message?.sender, message?.receiver]);
  }
  const hub = lit.task ? nodes.get(lit.task)?.task.hub : lit.hub;
  const workers = lit.hub ? page.hubs.filter((one) => one.lead === lit.hub).map((one) => one.id) : [];
  return new Set([hub, hubOf(hub)?.lead, ...workers]);
}

function isLit(node, hubs) {
  if (!hubs) return true;
  if (lit.team) return hubs.has(node.task.hub);
  return lit.task ? lit.task === node.task.id : [node.task.hub, hubOf(node.task.hub)?.lead].includes(lit.hub);
}

function drawLink(from, control, to, colour, width) {
  brush.beginPath();
  brush.moveTo(from.x, from.y);
  brush.quadraticCurveTo(control.x, control.y, to.x, to.y);
  brush.strokeStyle = colour;
  brush.lineWidth = width;
  brush.stroke();
}

function drawTrail([from, control, to], share, colour, size, strength) {
  for (let tail = 0; tail < 14; tail++) {
    const spot = along(from, control, to, Math.max(0, share - tail * 0.009));
    brush.globalAlpha = Math.sin(share * Math.PI) * (1 - tail / 14) * strength;
    brush.beginPath();
    brush.arc(spot.x, spot.y, size, 0, Math.PI * 2);
    brush.fillStyle = colour;
    brush.fill();
  }
  brush.globalAlpha = 1;
}

function drawWorkers(now, hubs) {
  const working = new Set(page.tasks.filter(isOnLine).map((task) => task.hub));
  for (const worker of page.hubs.filter((hub) => hub.role === "worker")) {
    const seat = room.hubs.get(worker.id);
    const lead = room.hubs.get(worker.lead);
    const line = [lead, workerBend(worker.id, lead, seat), seat];
    const shade = !hubs || (hubs.has(worker.id) && !lit.message) ? 1 : 0.25;
    const busy = working.has(worker.id) && worker.state !== "ended";
    brush.globalAlpha = shade;
    drawLink(...line, busy ? "rgba(131,157,212,.3)" : "rgba(125,106,79,.22)", busy ? 3 : 1);
    if (!busy || still.matches) continue;
    for (let pulse = 0; pulse < 3; pulse++) drawTrail(line, (now / 2600 + pulse / 3) % 1, COLOURS.claimed, 1.6, 0.5 * shade);
  }
  brush.globalAlpha = 1;
}

function isKept(message, hubs) {
  const ends = [message.sender, message.receiver];
  if (lit.message) return ends.every((id) => hubs.has(id));
  if (lit.team) return ends.some((id) => hubs.has(id));
  return ends.some((id) => id === lit.hub || (hubs.has(id) && hubOf(id).lead === lit.hub));
}

function drawConversations(now, hubs) {
  brush.lineCap = "round";
  for (const { messages: [message], line } of talks) {
    const apart = hubs && !isKept(message, hubs);
    brush.globalAlpha = apart ? 0.15 : 1;
    brush.setLineDash([0.1, 7]);
    brush.lineDashOffset = still.matches ? 0 : (message.answered ? 1 : -1) * ((now / 90) % 7.1);
    drawLink(...line, "rgba(28,26,22,.55)", 2);
  }
  brush.setLineDash([]);
  brush.lineCap = "butt";
  brush.globalAlpha = 1;
}

function drawPulses(now) {
  for (const pulse of [...pulses]) {
    pulse.start ??= now;
    const share = (now - pulse.start) / PULSE_MS;
    const message = page.messages.find((one) => one.id === pulse.id);
    if (share >= 1 || !message) {
      pulses.splice(pulses.indexOf(pulse), 1);
      continue;
    }
    if (isTalk(message)) {
      const talk = talks.find(({ messages }) => messages.includes(message));
      const line = talk.messages[0].sender === message.sender ? talk.line : talk.line.toReversed();
      drawTrail(pulse.back ? line.toReversed() : line, share, "#1c1a16", 4, 0.9);
      continue;
    }
    const { x, y } = room.hubs.get(message.sender);
    brush.beginPath();
    brush.arc(x, y, room.size.tile / 2 + share * 70, 0, Math.PI * 2);
    brush.strokeStyle = `rgba(28,26,22,${(1 - share) * 0.5})`;
    brush.lineWidth = 1.5;
    brush.stroke();
  }
}

function clearTiles() {
  const size = room.size.tile;
  brush.fillStyle = "#fcfcfa";
  for (const { x, y } of room.hubs.values()) brush.fillRect(x - size / 2, y - size / 2, size, size);
}

function drawNode(node, now, hubs) {
  const { status, warning, id } = node.task;
  const reach = node.size * (room.size === COMPACT ? 0.8 : 1);
  brush.globalAlpha = isLit(node, hubs) ? 1 : 0.2;
  if (status === "claimed" && !warning && !still.matches) {
    const pulse = (now / 1800 + node.phase) % 1;
    brush.beginPath();
    brush.arc(node.drawnX, node.drawnY, reach + pulse * 12, 0, Math.PI * 2);
    brush.fillStyle = `rgba(131,157,212,${(1 - pulse) * 0.35})`;
    brush.fill();
  }
  if (status === "blocked") {
    brush.beginPath();
    brush.arc(node.drawnX, node.drawnY, reach + 4, 0, Math.PI * 2);
    brush.fillStyle = "rgba(222,123,78,.22)";
    brush.fill();
  }
  brush.beginPath();
  brush.arc(node.drawnX, node.drawnY, reach, 0, Math.PI * 2);
  brush.fillStyle = COLOURS[status];
  brush.fill();
  brush.strokeStyle = lit?.task === id || isPicked("task", id) ? "#1c1a16" : "#fcfcfa";
  brush.lineWidth = 1.5;
  brush.stroke();
  brush.globalAlpha = 1;
}

function draw(now) {
  requestAnimationFrame(draw);
  const scale = Math.min(devicePixelRatio || 1, 2);
  const width = Math.round(room.width * scale);
  const height = Math.round(room.height * scale);
  if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
  brush.setTransform(scale * room.zoom, 0, 0, scale * room.zoom, 0, 0);
  brush.clearRect(0, 0, room.width / room.zoom, room.height / room.zoom);
  const hubs = litHubs();
  drawWorkers(now, hubs);
  drawConversations(now, hubs);
  drawPulses(now);
  const ease = still.matches ? 1 : 1 - Math.exp((drawnAt - now) / SETTLE_MS);
  drawnAt = now;
  const drift = still.matches ? 0 : 1.6;
  for (const node of nodes.values()) {
    node.x += (node.target.x - node.x) * ease;
    node.y += (node.target.y - node.y) * ease;
    node.size += (SIZES[node.task.status] - node.size) * ease;
    node.drawnX = node.x + Math.sin(now / 1500 + node.phase) * drift;
    node.drawnY = node.y + Math.cos(now / 1900 + node.phase) * drift;
    if (isOnLine(node.task)) continue;
    const hub = room.hubs.get(node.task.hub);
    brush.globalAlpha = isLit(node, hubs) ? 1 : 0.3;
    drawLink(hub, hub, { x: node.drawnX, y: node.drawnY }, "rgba(125,106,79,.28)", 1);
    brush.globalAlpha = 1;
  }
  clearTiles();
  for (const node of nodes.values()) drawNode(node, now, hubs);
}

function hereNow() {
  return trail.at(-1);
}

function keyOf({ kind, id }) {
  return `${kind}:${id}`;
}

function talkKey(message) {
  return [message.sender, message.receiver].sort().join();
}

function messagesOf(key) {
  return page.messages.filter((message) => message.receiver && talkKey(message) === key);
}

function talkKeys() {
  return [...new Set(page.messages.filter((message) => message.receiver).map(talkKey))];
}

function isThere({ kind, id }) {
  if (kind === "hub") return Boolean(hubOf(id));
  if (kind === "task") return page.tasks.some((task) => task.id === id);
  if (kind === "team") return page.teams.some((team) => team.id === id);
  return ["overview", "teams"].includes(kind) || messagesOf(id).length > 0;
}

function teamOf(hub) {
  return page.teams[hub.team]?.name ?? "";
}

function talkNames(key) {
  const [one, other] = [messagesOf(key)[0].sender, messagesOf(key)[0].receiver];
  return one === other ? `${hubOf(one).label}’s own agents` : `${hubOf(one).label} and ${hubOf(other).label}`;
}

function titleOf({ kind, id }) {
  if (kind === "hub") return hubOf(id).label;
  if (kind === "talk") return talkNames(id);
  if (kind === "team") return page.teams.find((team) => team.id === id).name;
  if (kind === "overview") return page.teams.length > 1 ? "Activity" : "Overview";
  return kind === "task" ? "Task" : "Teams";
}

function opening(text) {
  return text.trim().match(/^[^\n]*?[.!?](?=\s)|^[^\n]*/)[0];
}

function joined(facts) {
  return facts.filter(Boolean).join(" · ");
}

function clip(key, content, lines) {
  const block = element("div", "clip");
  block.style.setProperty("--lines", lines);
  block.classList.toggle("whole", expanded.has(key));
  const body = element("div", "words");
  if (typeof content === "string") body.innerHTML = content;
  else body.append(content);
  block.append(body, foldButton(key, expanded.has(key) ? "Show less" : "Show more", "expand"));
  return block;
}

function fitClips() {
  for (const block of panel.querySelectorAll(".clip:not(.whole)")) {
    const words = block.querySelector(".words");
    block.classList.toggle("long", words.scrollHeight > words.clientHeight + 4);
  }
}

function foldButton(key, label, className) {
  const button = element("button", className, label);
  button.type = "button";
  button.dataset.key = button.dataset.fold = key;
  button.setAttribute("aria-expanded", expanded.has(key));
  return button;
}

function goButton(target, className, label) {
  const button = element("button", className, label);
  button.type = "button";
  button.dataset.row = keyOf(target);
  button.dataset.key = `go:${keyOf(target)}`;
  return button;
}

function makeRow(target, { dot, title, text, facts }) {
  const row = goButton(target, "row");
  const words = element("span", "text");
  if (title) words.append(element("b", "", title));
  if (text) words.append(element("span", "gist", text));
  if (facts) words.append(element("small", "", facts));
  row.append(element("i", dot), words);
  return row;
}

function section(label, count, rows) {
  if (!rows.length) return [];
  const group = element("section");
  const title = element("h3", "", label);
  if (count) title.append(element("span", "", String(count)));
  group.append(title, ...rows);
  return [group];
}

function foldSection(key, label, count, rows) {
  if (!rows.length) return [];
  const group = element("section");
  const title = element("h3", "folding");
  const button = foldButton(key, label, "");
  if (count) button.append(element("span", "", String(count)));
  title.append(button);
  group.append(title, ...(expanded.has(key) ? rows : []));
  return [group];
}

function taskRow(task, named) {
  const facts = joined([task.status !== "open" && named && task.worker, timing(task), task.warning && "session ended"]);
  return makeRow({ kind: "task", id: task.id }, { dot: `dot ${task.status}`, text: task.title, facts: joined([facts, plainReason(task)]) });
}

function plainReason(task) {
  const reason = task.reason.replace(/^blocked\b[:.]?\s*/i, "");
  return reason && opening(reason[0].toUpperCase() + reason.slice(1));
}

function taskSections(tasks, counts, named) {
  return GROUPS.flatMap(([status, label]) => {
    const rows = tasks.filter((task) => task.status === status).map((task) => taskRow(task, named));
    const hidden = counts && status !== "claimed" && rows.length ? counts[status] - rows.length : 0;
    if (hidden > 0) rows.push(element("p", "none", `${hidden} more not shown.`));
    const count = rows.length && (hidden > 0 ? counts[status] : rows.length);
    return status === "done" ? foldSection(`${keyOf(hereNow())}:done`, label, count, rows) : section(label, count, rows);
  });
}

function waitingRows() {
  const waiting = page.messages.filter((message) => message.waiting_for);
  const rows = waiting.slice(0, WAITING_SHOWN).map((message) => {
    const facts = `${hubOf(message.sender).label} asked · ${since(message.moment)} ago`;
    const row = makeRow({ kind: "talk", id: talkKey(message) }, { dot: "dot waiting", title: message.waiting_for, text: message.gist, facts });
    row.dataset.key = `waiting:${message.id}`;
    return row;
  });
  const hidden = waiting.length - rows.length;
  return hidden ? [...rows, element("p", "none", `${hidden} more, in the conversations below.`)] : rows;
}

function workingRows() {
  const claimed = page.tasks.filter((task) => task.status === "claimed").map((task) => {
    const quiet = !task.warning && hubOf(task.hub).state === "quiet" && "quiet";
    const facts = joined([timing(task), quiet, task.warning && "session ended"]);
    return makeRow({ kind: "hub", id: task.hub }, { dot: "dot claimed", title: task.worker, text: task.title, facts });
  });
  const people = page.hubs.filter((hub) => hub.role === "person" && hub.doing && hub.state !== "ended" && !isEarlier(hub));
  return [...claimed, ...people.map((hub) => makeRow({ kind: "hub", id: hub.id }, { dot: "dot claimed", title: hub.label, text: hub.doing, facts: hub.state === "quiet" && "Quiet" }))];
}

function teamRow(team) {
  const { claimed, blocked, open, done } = team.counts;
  const status = blocked ? "blocked" : claimed ? "claimed" : open ? "open" : "done";
  const left = [[blocked, "blocked"], [claimed, "in progress"], [open, "open"]].filter(([count]) => count).map(([count, word]) => `${count} ${word}`);
  const progress = left.length ? [`${done} of ${total(team.counts)} done`, ...left] : [done ? `all ${done} done` : "no tasks yet"];
  return makeRow({ kind: "team", id: team.id }, { dot: `dot ${status}`, title: team.name, text: team.goal, facts: joined([leadNames(team), ...progress]) });
}

function leadsOf(team) {
  return page.hubs.filter((hub) => hub.role === "lead" && page.teams[hub.team] === team);
}

function leadNames(team) {
  return leadsOf(team).map((hub) => hub.label).join(" and ");
}

function teamLink(team) {
  if (!team.link) return element("p", "none", "Only people on this team can open its page, which has the task results.");
  const link = element("a", "enter", "Open team page ↗");
  link.href = team.link;
  link.dataset.key = `page:${team.id}`;
  return link;
}

function teamParts(team) {
  const index = page.teams.indexOf(team);
  const members = page.hubs.filter((hub) => hub.team === index);
  const ids = new Set(members.map((hub) => hub.id));
  const tasks = page.tasks.filter((task) => task.team === index && !isOnLine(task));
  const talking = talkKeys().filter((key) => key.split(",").some((id) => ids.has(id)));
  const head = viewHead([team.name], [`${team.counts.done} of ${total(team.counts)} tasks done`]);
  head.append(teamLink(team));
  return [
    head,
    ...section("Goal", 0, [clip(`goal:${team.id}`, element("p", "", team.goal), 3)]),
    ...section("People", 0, leadsOf(team).map((hub) => makeRow({ kind: "hub", id: hub.id }, { dot: "dot lead", title: hub.label, text: hub.doing, facts: joined(["Lead", { quiet: "quiet", ended: "away" }[hub.state]]) }))),
    ...section("Workers", 0, members.filter((hub) => hub.role === "worker").map(workerRow)),
    ...taskSections(tasks, team.counts, true),
    ...section("Conversations", 0, talkRows(talking)),
  ];
}

function talkRows(keys) {
  return keys.map((key) => {
    const [latest, ...earlier] = messagesOf(key);
    const team = page.teams.length > 1 && teamOf(hubOf(latest.sender));
    const facts = joined([team, `${latest.outcome}, ${since(latest.moment)} ago`, earlier.length && `${earlier.length} earlier`]);
    return makeRow({ kind: "talk", id: key }, { dot: "line", title: talkNames(key), facts });
  });
}

function readTalks() {
  try {
    if (!localStorage.getItem(TALKS_CLOSED)) expanded.add("talks");
  } catch {
    expanded.add("talks");
  }
}

function keepTalks() {
  try {
    if (expanded.has("talks")) localStorage.removeItem(TALKS_CLOSED);
    else localStorage.setItem(TALKS_CLOSED, "yes");
  } catch {
    return;
  }
}

function overviewParts() {
  const single = page.teams.length === 1;
  const waiting = waitingRows();
  const working = workingRows();
  const unclaimed = page.tasks.filter((task) => task.status !== "claimed");
  const none = element("p", "none", page.hubs.length ? "Nobody is working on a task." : "Nobody has shared any work in the last 3 days.");
  return [
    ...(single ? [clip("goal", element("p", "", page.teams[0].goal), 2)] : []),
    ...section("Waiting for a person", page.messages.filter((message) => message.waiting_for).length, waiting),
    ...section("Working now", 0, working.length ? working : [none]),
    ...(single ? taskSections(unclaimed, page.teams[0].counts, true) : []),
    ...foldSection("talks", "Conversations", talkKeys().length, talkRows(talkKeys())),
  ];
}

function viewHead(title, facts) {
  const head = element("header");
  const name = element("h2");
  const line = element("p");
  name.append(...title);
  line.append(...facts);
  head.append(name, line);
  return head;
}

function workerRow(worker) {
  const task = page.tasks.find((one) => one.hub === worker.id && isOnLine(one));
  const state = { running: task ? "" : "no task", quiet: "quiet", ended: "ended" }[worker.state];
  return makeRow({ kind: "hub", id: worker.id }, { dot: task ? "dot claimed" : "dot idle", title: worker.label, text: task?.title, facts: joined([task && timing(task), state]) });
}

function hubTalkRow(key, id) {
  const messages = messagesOf(key);
  const [latest] = messages;
  const waiting = messages.filter((message) => message.waiting_for);
  const other = hubOf(latest.sender === id ? latest.receiver : latest.sender);
  const count = plural(messages.length, "question");
  const state = waiting.length ? `${waiting.length} waiting for ${waiting[0].waiting_for}` : `latest ${since(latest.moment)} ago`;
  return makeRow({ kind: "talk", id: key }, {
    dot: waiting.length ? "dot waiting" : "line",
    title: other.id === id ? "With their own agents" : `With ${other.label}`,
    text: (waiting[0] ?? latest).gist,
    facts: joined([count, state]),
  });
}

function noteBlock(note) {
  const key = `note:${note.id}`;
  const block = element("article", "note");
  const button = foldButton(key, "", "row");
  const words = element("span", "text");
  if (!expanded.has(key)) words.append(element("span", "gist", opening(note.text)));
  words.append(element("small", "", `${since(note.moment)} ago`));
  button.append(words);
  block.append(button);
  if (expanded.has(key)) block.append(fullText(note.asked));
  return block;
}

function fullText(html) {
  const body = element("div", "words");
  body.innerHTML = html;
  return body;
}

function hubFacts(hub) {
  const idle = hub.role === "worker" && !page.tasks.some((task) => task.hub === hub.id && isOnLine(task));
  const state = { running: idle ? " · no task" : "", quiet: " · quiet", ended: hub.role === "person" ? "Away" : " · session ended" }[hub.state];
  if (isEarlier(hub)) return ["Earlier sessions"];
  if (hub.role === "person") return [state.replace(" · quiet", "Quiet")];
  const team = page.teams[hub.team];
  const name = page.teams.length > 1 ? goButton({ kind: "team", id: team.id }, "link", team.name) : team.name;
  if (hub.role === "lead") return ["Leads ", name, { running: "", quiet: " · quiet", ended: " · away" }[hub.state]];
  return ["Works for ", goButton({ kind: "hub", id: hub.lead }, "link", hubOf(hub.lead).label), " on ", name, state];
}

function sessionLink(hub) {
  if (!hub.link) return element("p", "none", "No session link yet. It appears once this session runs the latest plugin.");
  const link = makeLink(hub, "enter");
  link.append("Open session ↗");
  link.dataset.key = `session:${hub.id}`;
  pointTo(link, hub);
  return link;
}

function hubParts(hub) {
  const isLead = hub.role === "lead";
  const team = page.teams[hub.team];
  const apart = isLead && page.teams.length > 1;
  const workers = isLead ? page.hubs.filter((one) => one.lead === hub.id) : [];
  const tasks = page.tasks.filter((task) => (isLead ? task.team === hub.team && !isOnLine(task) : task.hub === hub.id));
  const talking = talkKeys().filter((key) => key.split(",").includes(hub.id));
  const notes = page.messages.filter((message) => !message.receiver && message.sender === hub.id);
  const parts = [
    ...section(hub.state === "running" ? "Working on" : "Last worked on", 0, hub.doing ? [clip(`doing:${hub.id}`, element("p", "", hub.doing), 3)] : []),
    ...section("Conversations", 0, talking.map((key) => hubTalkRow(key, hub.id))),
    ...(apart ? section("Team", 0, [teamRow(team)]) : section("Workers", 0, workers.map(workerRow))),
    ...(apart ? [] : taskSections(tasks, isLead ? team.counts : null, isLead)),
    ...foldSection(`notes:${hub.id}`, "Notes", notes.length, notes.map(noteBlock)),
  ];
  const head = viewHead([hub.label], hubFacts(hub));
  if (hub.is_own && (hub.role !== "person" || hub.link)) head.append(sessionLink(hub));
  return [head, ...(parts.length ? parts : [element("p", "none", "Nothing shared in the last 3 days.")])];
}

function earlierBlock(message) {
  const key = `${message.id}:earlier`;
  if (expanded.has(key)) return questionBlock(message);
  const block = element("article", "question");
  const button = foldButton(key, "", "earlier");
  button.append(stateLine(message), element("span", "gist", message.gist));
  block.append(button);
  return block;
}

function stateLine(message) {
  const state = element("span", "state");
  state.append(element("i", message.waiting_for ? "dot waiting" : "line"), message.outcome, element("span", "", `${since(message.moment)} ago`));
  return state;
}

function questionBlock(message) {
  const block = element("article", "question");
  const folds = [
    ["background", "Background", message.background],
    ["asked", "Question", message.asked],
    ["answer", message.waiting_for ? "Stand-in’s best guess" : "Full answer", message.answer],
    ["replies", "Replies", message.replies],
  ].filter(([, , html]) => html).map(([part, label, html]) => ({ key: `${message.id}:${part}`, label, html }));
  const buttons = element("div", "folds");
  buttons.append(...folds.map(({ key, label }) => foldButton(key, label, "expand")));
  block.append(stateLine(message), element("p", "", message.gist), buttons);
  const opened = folds.filter(({ key }) => expanded.has(key));
  for (const { label, html } of opened) block.append(...(opened.length > 1 ? [element("h4", "", label)] : []), fullText(html));
  return block;
}

function talkParts(key) {
  const messages = messagesOf(key);
  const [{ sender, receiver }] = messages;
  const names = [sender, receiver].map((id) => goButton({ kind: "hub", id }, "link", hubOf(id).label));
  const title = sender === receiver ? [names[0], "’s own agents"] : [names[0], " and ", names[1]];
  const waiting = messages.filter((message) => message.waiting_for);
  const facts = [teamOf(hubOf(sender)), joined([plural(messages.length, "question"), waiting.length && `${waiting.length} waiting for ${waiting[0].waiting_for}`])].filter(Boolean).join("\n");
  return [viewHead(title, [facts]), ...messages.map((message, index) => (index && !message.waiting_for ? earlierBlock(message) : questionBlock(message)))];
}

function taskParts(task) {
  const status = GROUPS.find(([name]) => name === task.status)[1];
  const team = page.teams[task.team];
  const name = page.teams.length > 1 ? goButton({ kind: "team", id: team.id }, "link", team.name) : team.name;
  const doer = task.status === "open" ? name : goButton({ kind: "hub", id: task.hub }, "link", task.worker);
  const facts = [element("i", `dot ${task.status}`), [status, timing(task)].filter(Boolean).join(" "), task.status === "open" ? " in " : " · ", doer];
  if (task.status !== "open" && page.teams.length > 1) facts.push("\n", name);
  const elsewhere = page.whole_board && task.status !== "open" && task.status !== "claimed";
  const pointer = element("p", "none", `${task.status === "blocked" ? "The reason" : "The result"} is on the team’s own page.`);
  return [
    viewHead([task.title], facts),
    ...(task.warning ? [element("p", "none", task.warning)] : []),
    ...section(task.status === "blocked" ? "Why it is blocked" : "Result", 0, task.result ? [clip(`${task.id}:result`, task.result, 14)] : []),
    ...foldSection(`${task.id}:detail`, "What was asked", 0, task.detail ? [fullText(task.detail)] : []),
    ...(elsewhere ? [pointer, teamLink(team)] : []),
  ];
}

function viewParts({ kind, id }) {
  if (kind === "hub") return hubParts(hubOf(id));
  if (kind === "talk") return talkParts(id);
  if (kind === "team") return teamParts(page.teams.find((team) => team.id === id));
  if (kind === "teams") return page.teams.map(teamRow);
  if (kind === "task") return taskParts(page.tasks.find((task) => task.id === id));
  return overviewParts();
}

function backBar() {
  const bar = element("nav");
  const button = element("button", "back", titleOf(trail.at(-2)));
  button.type = "button";
  button.dataset.key = "back";
  button.setAttribute("aria-label", `Back to ${titleOf(trail.at(-2))}`);
  bar.append(button, element("kbd", "", "Esc"));
  return bar;
}

function tabBar() {
  const bar = element("nav", "tabs");
  bar.setAttribute("role", "tablist");
  for (const [kind, label] of [["overview", "Activity"], ["teams", "Teams"]]) {
    const button = element("button", "", label);
    button.type = "button";
    button.dataset.tab = kind;
    button.dataset.key = `tab:${kind}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", hereNow().kind === kind);
    if (kind === "teams") button.append(element("span", "", String(page.teams.length)));
    bar.append(button);
  }
  return bar;
}

function topBar() {
  if (trail.length > 1) return [backBar()];
  return page.teams.length > 1 ? [tabBar()] : [];
}

function showTab(kind) {
  trail = [{ kind, id: "", scroll: 0 }];
  drawPanel();
  if (!narrow.matches) scroller().scrollTop = 0;
  focusOn(`tab:${kind}`);
  light(null);
}

function drawPanel() {
  trail = trail.filter(isThere);
  if (page.teams.length < 2 && trail[0].kind === "teams") trail[0].kind = "overview";
  const fresh = element("div");
  fresh.append(...topBar(), ...viewParts(hereNow()));
  markPicked();
  if (fresh.innerHTML === drawnPanel) return;
  drawnPanel = fresh.innerHTML;
  const pressed = panel.contains(document.activeElement) && document.activeElement.dataset.key;
  const { scrollTop } = scroller();
  panel.replaceChildren(...fresh.childNodes);
  fitClips();
  scroller().scrollTop = scrollTop;
  if (pressed) focusOn(pressed);
}

function focusOn(key) {
  panel.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });
}

function scroller() {
  return narrow.matches ? document.scrollingElement : panel.parentElement;
}

function visit(target, fromDiagram) {
  const inside = panel.contains(document.activeElement);
  if (keyOf(target) !== keyOf(hereNow())) {
    hereNow().scroll = scroller().scrollTop;
    if (fromDiagram) trail = [{ ...trail[0], scroll: narrow.matches ? scroller().scrollTop : trail[0].scroll }];
    const seen = trail.findIndex((one) => keyOf(one) === keyOf(target));
    trail = seen < 0 ? [...trail, { ...target, scroll: 0 }] : trail.slice(0, seen + 1);
    drawPanel();
  }
  if (narrow.matches) panel.parentElement.scrollIntoView({ behavior: still.matches || !fromDiagram ? "auto" : "smooth" });
  else scroller().scrollTop = 0;
  if (inside) focusOn("back");
  light(null);
}

function goBack(steps) {
  if (trail.length === 1) return;
  const inside = panel.contains(document.activeElement);
  const left = hereNow();
  trail = trail.slice(0, Math.max(1, trail.length - steps));
  drawPanel();
  scroller().scrollTop = hereNow().scroll;
  if (inside) focusOn(`go:${keyOf(left)}`);
  light(null);
}

function isPicked(kind, id) {
  return hereNow().kind === kind && hereNow().id === id;
}

function markPicked() {
  for (const bubble of seats.querySelectorAll(".talk")) bubble.classList.toggle("picked", isPicked("talk", bubble.dataset.talk));
  for (const [id, seat] of seatElements) {
    for (const part of seat.querySelectorAll(".label, .team")) {
      part.tabIndex = 0;
      part.setAttribute("role", "button");
    }
    seat.dataset.hub = id;
    seat.classList.toggle("picked", isPicked("hub", id));
    seat.classList.toggle("chosen", isPicked("team", page.teams[hubOf(id).team]?.id));
  }
}

function targetOf(row) {
  if (!row) return null;
  const [kind, id] = row.dataset.row.split(":");
  return kind === "talk" ? { message: messagesOf(id)[0].id } : { [kind]: id };
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function drawHeader() {
  const workers = page.hubs.filter((hub) => hub.role === "worker" && hub.state !== "ended").length;
  const people = new Set(page.hubs.map(personOf)).size;
  const done = page.teams.reduce((sum, team) => sum + team.counts.done, 0);
  const all = page.teams.reduce((sum, team) => sum + total(team.counts), 0);
  const facts = [
    people > 1 && plural(people, "person").replace("persons", "people"),
    page.teams.length > 1 && plural(page.teams.length, "team"),
    plural(workers, "worker"),
    `${done} of ${all} tasks done`,
  ];
  byId("name").textContent = page.title;
  byId("facts").textContent = facts.filter(Boolean).join(" · ");
}

function light(next) {
  lit = next ?? (hereNow().kind === "team" ? { team: hereNow().id } : null);
  const hubs = litHubs();
  for (const row of panel.querySelectorAll(".row[data-row]")) {
    const target = targetOf(row);
    row.classList.toggle("lit", Boolean(next) && ["hub", "task", "message", "team"].some((kind) => next[kind] && next[kind] === target[kind]));
  }
  const near = new Set(lit?.hub || lit?.team ? page.messages.filter((one) => isTalk(one) && hubs && isKept(one, hubs)).flatMap((one) => [one.sender, one.receiver]) : []);
  for (const [id, seat] of seatElements) seat.classList.toggle("dim", Boolean(hubs) && !hubs.has(id) && !near.has(id));
  for (const bubble of seats.querySelectorAll(".talk")) {
    const [sender, receiver] = bubble.dataset.hubs.split(" ");
    bubble.classList.toggle("dim", Boolean(hubs) && !isKept({ sender, receiver }, hubs));
  }
}

function nodeUnder(event) {
  const bounds = stage.getBoundingClientRect();
  const x = (event.clientX - bounds.left) / room.zoom;
  const y = (event.clientY - bounds.top) / room.zoom;
  let nearest = null;
  let reach = 14;
  for (const node of nodes.values()) {
    const distance = Math.hypot(node.x - x, node.y - y);
    if (distance < reach) [nearest, reach] = [node, distance];
  }
  return nearest;
}

function talkUnder(event) {
  const bounds = stage.getBoundingClientRect();
  const x = (event.clientX - bounds.left) / room.zoom;
  const y = (event.clientY - bounds.top) / room.zoom;
  const shares = Array.from({ length: 101 }, (_, step) => step / 100);
  return talks.find(({ line }) => shares.some((share) => Math.hypot(along(...line, share).x - x, along(...line, share).y - y) < 9))?.messages[0];
}

function showTip(node) {
  tip.hidden = !node;
  if (!node) return;
  const facts = node.task.status === "open" ? "Open" : `${node.task.worker} · ${timing(node.task)}`;
  tip.replaceChildren(node.task.title, element("small", "", facts));
  const half = tip.offsetWidth / 2 + 8;
  tip.style.left = `${Math.min(room.width - half, Math.max(half, node.x * room.zoom))}px`;
  tip.style.top = `${Math.max(tip.offsetHeight + 22, node.y * room.zoom)}px`;
}

function redraw() {
  arrange();
  placeTasks();
  drawSeats();
  drawTalk();
  markPicked();
  light(lit?.team ? null : lit);
}

function show() {
  drawHeader();
  drawPanel();
  redraw();
}

function notice(before) {
  const known = new Map(before.messages.map((message) => [message.id, message.outcome]));
  for (const { id, outcome } of page.messages) {
    if (known.get(id) !== outcome) pulses.push({ id, back: known.has(id) });
  }
}

function warn(text) {
  byId("offline").textContent = text;
  byId("offline").hidden = !text;
}

async function refresh() {
  if (document.hidden) return;
  try {
    const address = new URL(location.href);
    address.pathname += "/data";
    const response = await fetch(address, { cache: "no-store" });
    if (response.status === 410) return warn("This link has expired. Run /agent-board:board for a new one.");
    if (!response.ok) throw new Error(response.statusText);
    const text = await response.text();
    const latest = `${Math.floor(Date.now() / 60000)}${text}`;
    warn("");
    if (latest === shown) return;
    shown = latest;
    const before = page;
    page = JSON.parse(text);
    notice(before);
    show();
  } catch {
    warn("Can’t reach the board. This may be out of date.");
  }
}

canvas.addEventListener("pointermove", (event) => {
  const node = nodeUnder(event);
  const message = node ? null : talkUnder(event);
  canvas.style.cursor = node || message ? "pointer" : "";
  if (node?.task.id !== lit?.task || message?.id !== lit?.message) light(node ? { task: node.task.id } : message && { message: message.id });
  showTip(node);
});
canvas.addEventListener("pointerleave", () => {
  light(null);
  showTip(null);
});
canvas.addEventListener("click", (event) => {
  const node = nodeUnder(event);
  const message = talkUnder(event);
  if (node) visit({ kind: "task", id: node.task.id }, true);
  else if (message) visit({ kind: "talk", id: talkKey(message) }, true);
  else goBack(trail.length);
});
seats.addEventListener("click", (event) => {
  const team = event.target.closest(".team")?.closest(".seat");
  if (team) return visit({ kind: "team", id: page.teams[hubOf(team.dataset.hub).team].id }, true);
  if (event.target.closest(".label, .speech, .door:not([href])")) visit({ kind: "hub", id: event.target.closest(".seat").dataset.hub }, true);
});
seats.addEventListener("keydown", (event) => {
  if (!event.target.matches(".label, .team") || !["Enter", " "].includes(event.key)) return;
  event.preventDefault();
  event.target.click();
});
panel.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const { key, fold, row, tab } = button.dataset;
  if (tab) return showTab(tab);
  if (key === "back") return goBack(1);
  if (row) return visit({ kind: row.split(":")[0], id: row.split(":")[1] }, false);
  if (!expanded.delete(fold)) expanded.add(fold);
  if (fold === "talks") keepTalks();
  drawPanel();
});
for (const event of ["pointerover", "focusin"]) panel.addEventListener(event, ({ target }) => light(targetOf(target.closest("[data-row]"))));
for (const event of ["pointerleave", "focusout"]) panel.addEventListener(event, () => light(null));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") goBack(1);
});
readTalks();
show();
new ResizeObserver(redraw).observe(stage);
requestAnimationFrame(draw);
setInterval(refresh, REFRESH_MS);
document.addEventListener("visibilitychange", refresh);
