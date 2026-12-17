import * as maplibregl from "https://unpkg.com/maplibre-gl@6.22.0/dist/maplibre-gl.mjs";

const $ = (id) => document.getElementById(id);
const form = $("trip");
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  bounds: [[-125, 24.5], [-66.5, 49.5]],
  attributionControl: {
    customAttribution: 'Routes by <a href="https://project-osrm.org">OSRM</a>, towns by <a href="https://www.geonames.org">GeoNames</a>',
  },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }));
const mapReady = new Promise((resolve) => map.once("load", resolve));

let markers = [];
let popup;
let plan;

// Town names come from other people's data, so always build nodes instead of HTML strings.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", isError);
  $("message").hidden = !text;
}

async function loadPlan(query) {
  const button = form.querySelector("button");
  button.disabled = true;
  say("Planning the route…");
  try {
    const response = await fetch(`${form.dataset.routeUrl}?${query}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || Object.values(data).flat().join(" "));
    plan = data;
    say("");
    $("result").hidden = $("profile").hidden = false;
    showSummary();
    drawProfile();
    await mapReady;
    map.resize();
    drawRoute();
  } catch (error) {
    $("result").hidden = $("profile").hidden = true;
    say(error instanceof TypeError ? "Could not reach the server. Check your connection and try again." : error.message, true);
  } finally {
    button.disabled = false;
  }
}

function showSummary() {
  const s = plan.summary;
  $("cost").textContent = usd.format(s.total_fuel_cost);
  $("facts").textContent =
    `${whole.format(s.distance_miles)} miles, about ${whole.format(s.duration_hours)} hours of driving. ` +
    (s.average_price ? `${s.gallons_bought.toFixed(1)} gallons at ${usd.format(s.average_price)} on average.` : "No fuel stop needed.");
  $("stops").replaceChildren(...plan.fuel_stops.map(stopRow));
  const a = plan.assumptions;
  $("notes").textContent =
    `Based on a ${a.range_miles}-mile range and ${a.miles_per_gallon} miles per gallon, keeping ${a.reserve_miles} miles in reserve.`;
}

function stopRow(stop) {
  const button = el("button");
  button.type = "button";
  button.append(
    el("span", "pin", stop.number),
    el("span", "name", stop.name),
    el("span", "price", usd.format(stop.cost)),
    el("span", "detail", `${stop.city}, ${stop.state}. ${stop.address}`),
    el("span", "detail", `Mile ${whole.format(stop.mile)}: ${stop.gallons.toFixed(1)} gallons at $${stop.price_per_gallon.toFixed(3)}`),
  );
  button.addEventListener("click", () => focusStop(stop));
  const item = el("li");
  item.append(button);
  return item;
}

function focusStop(stop) {
  document.querySelectorAll("#stops button").forEach((b, i) => b.classList.toggle("active", i === stop.number - 1));
  const at = [stop.longitude, stop.latitude];
  const body = el("div");
  body.append(el("strong", "", stop.name), el("div", "", `${stop.gallons.toFixed(1)} gallons, ${usd.format(stop.cost)}`));
  popup?.remove();
  popup = new maplibregl.Popup({ offset: 18, closeButton: false }).setLngLat(at).setDOMContent(body).addTo(map);
  map.easeTo({ center: at, zoom: Math.max(map.getZoom(), 8) });
}

function drawRoute() {
  const line = plan.route;
  if (map.getSource("route")) {
    map.getSource("route").setData(line);
  } else {
    map.addSource("route", { type: "geojson", data: line });
    const layout = { "line-cap": "round", "line-join": "round" };
    map.addLayer({ id: "route-edge", type: "line", source: "route", layout, paint: { "line-color": "#fff", "line-width": 8 } });
    map.addLayer({ id: "route", type: "line", source: "route", layout, paint: { "line-color": "#24408e", "line-width": 4.5 } });
  }
  popup?.remove();
  markers.forEach((m) => m.remove());
  const marker = (node, p) => new maplibregl.Marker({ element: node }).setLngLat([p.longitude, p.latitude]).addTo(map);
  markers = [plan.start, plan.finish].map((p) => marker(el("div", "pin end"), p));
  for (const stop of plan.fuel_stops) {
    const pin = el("div", "pin", stop.number);
    pin.addEventListener("click", () => focusStop(stop));
    markers.push(marker(pin, stop));
  }
  const bounds = new maplibregl.LngLatBounds();
  line.geometry.coordinates.forEach((c) => bounds.extend(c));
  plan.fuel_stops.forEach((s) => bounds.extend([s.longitude, s.latitude]));
  map.fitBounds(bounds, { padding: 56, duration: 0 });
}

// Fuel left at any mile, worked out from the stops.
function tankPoints() {
  const a = plan.assumptions;
  const points = [[0, a.fuel_at_start_miles]];
  let mile = 0;
  let level = a.fuel_at_start_miles;
  for (const stop of plan.fuel_stops) {
    level -= stop.mile - mile;
    mile = stop.mile;
    points.push([mile, level]);
    level += stop.gallons * a.miles_per_gallon;
    points.push([mile, level]);
  }
  const end = plan.summary.distance_miles;
  points.push([end, level - (end - mile)]);
  return points;
}

function drawProfile() {
  const width = Math.max($("chart").clientWidth, 300);
  const [left, right, top, priceBottom, tankTop, tankBottom, height] = [46, 12, 30, 100, 136, 180, 200];
  const end = plan.summary.distance_miles;
  const stations = plan.stations_on_route;
  const prices = stations.map((s) => s.price);
  const low = Math.floor(Math.min(...prices) * 10) / 10;
  const high = Math.ceil(Math.max(...prices) * 10) / 10;
  const range = plan.assumptions.range_miles;
  const x = (mile) => left + (Math.min(mile, end) / end) * (width - left - right);
  const yPrice = (p) => priceBottom - ((p - low) / (high - low || 1)) * (priceBottom - top);
  const yTank = (f) => tankBottom - (f / range) * (tankBottom - tankTop);

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Fuel prices and fuel left along the route");
  const add = (tag, attrs, text) => {
    const node = document.createElementNS(svg.namespaceURI, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    svg.append(node);
    return node;
  };

  add("text", { x: 0, y: 13, class: "title" }, "Price per gallon at every station on the route");
  for (const p of [low, high]) {
    add("line", { x1: left, x2: width - right, y1: yPrice(p), y2: yPrice(p), class: "grid" });
    add("text", { x: 0, y: yPrice(p) + 4 }, `$${p.toFixed(2)}`);
  }
  for (const s of stations) add("circle", { cx: x(s.mile), cy: yPrice(s.price), r: 2.5, class: "station" });

  add("text", { x: 0, y: 125, class: "title" }, "Miles of fuel in the tank");
  for (const f of [0, range]) {
    add("line", { x1: left, x2: width - right, y1: yTank(f), y2: yTank(f), class: "grid" });
    add("text", { x: 0, y: yTank(f) + 4 }, f);
  }
  const tank = tankPoints();
  const outline = tank.map(([m, f]) => `${x(m)},${yTank(f)}`).join(" L");
  add("path", { d: `M${x(0)},${yTank(0)} L${outline} L${x(end)},${yTank(0)}Z`, class: "tank" });

  const step = [25, 50, 100, 250, 500, 1000].find((n) => (end / n) * 70 < width - left) || 1000;
  for (let mile = 0; mile <= end; mile += step) {
    add("text", { x: x(mile), y: height - 4, "text-anchor": mile ? "middle" : "start" }, mile ? whole.format(mile) : "Mile 0");
  }
  const cursor = add("line", { y1: top, y2: tankBottom, class: "cursor" });
  for (const stop of plan.fuel_stops) {
    const at = { cx: x(stop.mile), cy: yPrice(stop.price_per_gallon) };
    add("circle", { ...at, r: 9, class: "stop" });
    add("text", { x: at.cx, y: at.cy + 4.5, class: "number" }, stop.number);
  }

  const tip = $("tip");
  svg.addEventListener("pointermove", (event) => {
    const px = ((event.clientX - svg.getBoundingClientRect().left) / svg.clientWidth) * width;
    const near = stations.reduce((a, b) => (Math.abs(x(b.mile) - px) < Math.abs(x(a.mile) - px) ? b : a));
    const i = tank.findLastIndex(([m]) => m <= near.mile);
    const left = tank[i][1] - (near.mile - tank[i][0]);
    cursor.setAttribute("x1", x(near.mile));
    cursor.setAttribute("x2", x(near.mile));
    cursor.style.visibility = "visible";
    tip.textContent = `Mile ${whole.format(near.mile)}: $${near.price.toFixed(3)} a gallon, ${whole.format(left)} miles in the tank`;
    tip.hidden = false;
    tip.style.left = `${Math.min(Math.max(x(near.mile) - tip.offsetWidth / 2, 0) + 12, width - tip.offsetWidth)}px`;
  });
  svg.addEventListener("pointerleave", () => {
    tip.hidden = true;
    cursor.style.visibility = "hidden";
  });
  $("chart").replaceChildren(svg);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const query = new URLSearchParams(new FormData(form));
  history.replaceState(null, "", `?${query}`);
  loadPlan(query);
});

let typing;
for (const input of [$("start"), $("finish")]) {
  input.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(async () => {
      const response = await fetch(`${form.dataset.placesUrl}?q=${encodeURIComponent(input.value)}`);
      if (!response.ok) return;
      const names = await response.json();
      $("places").replaceChildren(...names.map((name) => Object.assign(el("option"), { value: name })));
    }, 150);
  });
}

let resizing;
addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => plan && !$("profile").hidden && drawProfile(), 100);
});

// Opening a map_url from the API shows that trip straight away.
const query = new URLSearchParams(location.search);
if (query.get("start") && query.get("finish")) {
  form.start.value = query.get("start");
  form.finish.value = query.get("finish");
  loadPlan(query);
}
