"use strict";
const id = name => document.getElementById(name);
const source = station => station.id.split(":")[0];
const selected = {};
const area = {"DE-FV":"German long distance", CH:"Swiss rail", FR:"SNCF", IT:"South Tyrol"};
const day = id("day"), clock = id("clock"), find = id("find");
const statusLine = id("status"), results = id("results");
const start = new Date();
day.value = new Intl.DateTimeFormat("sv-SE", {timeZone:"Europe/Zurich"}).format(start);
clock.value = new Intl.DateTimeFormat("en-GB", {timeZone:"Europe/Zurich", hour:"2-digit", minute:"2-digit"}).format(start);
let board, windows;

async function get(path, params, controller) {
  const response = await fetch(path + "?" + new URLSearchParams(params), {signal: controller?.signal});
  if (!response.ok) throw Error("Try again");
  return response.json();
}
get("/health", {}).then(info => {
  windows = info.timetables;
  id("coverage").textContent = Object.keys(windows).map(key => area[key]).join(" · ") + " available";
}).catch(() => { id("coverage").textContent = "Timetables are loading. Try again shortly."; });

function reset() {
  board?.abort();
  results.replaceChildren();
  statusLine.textContent = "Scheduled times only";
  id("hint").textContent = "No live cancellation information or alerts.";
  find.disabled = !selected.origin || (!!id("destination").value && !selected.destination);
}
function stationSearch(key, note, list) {
  const field = id(key), choices = id(list), message = id(note);
  let timer, pending;
  function clear() {
    pending?.abort();
    clearTimeout(timer);
    choices.replaceChildren();
    message.textContent = "";
  }
  function choose(station) {
    clear();
    selected[key] = station;
    field.value = station.name;
    message.textContent = area[source(station)] + " · " + station.zone;
    id("destination").disabled = false;
    reset();
    field.focus();
  }
  async function lookup(query) {
    pending = new AbortController();
    const request = pending;
    try {
      const stations = await get("/v1/stations", {q:query}, request);
      if (request.signal.aborted) return;
      const options = stations.filter(s => key === "origin" ||
        (source(s) === source(selected.origin) && s.id !== selected.origin.id));
      message.textContent = options.length ? "Select a station below." : "No matches in the available timetable. Try another name.";
      for (const station of options) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = station.name + (station.country === "?" ? "" : " · " + station.country);
        const sub = document.createElement("small");
        sub.textContent = area[source(station)] + " · " + station.id;
        button.append(sub);
        button.onclick = () => choose(station);
        choices.append(button);
      }
    } catch {
      if (!request.signal.aborted) message.textContent = "Search failed. Edit the station or press Enter to retry.";
    }
  }
  function changed() {
    clear();
    delete selected[key];
    if (key === "origin") {
      id("destination").disabled = true;
      id("destination").value = "";
      id("destination").dispatchEvent(new Event("input"));
    }
    reset();
    const query = field.value.trim();
    if (query.length >= 2) {
      message.textContent = "Searching…";
      timer = setTimeout(() => lookup(query), 300);
    }
  }
  field.oninput = changed;
  field.onkeydown = event => {
    if (event.key === "Escape") clear();
    if (event.key === "ArrowDown" && choices.firstChild) {
      event.preventDefault();
      choices.firstChild.focus();
    }
    if (event.key === "Enter" && !selected[key]) {
      event.preventDefault();
      if (choices.firstChild) choices.firstChild.focus();
      else changed();
    }
  };
}
stationSearch("origin","fromNote","fromList");
stationSearch("destination","toNote","toList");
day.oninput = clock.oninput = reset;
function line(trip) {
  const detail = document.createElement("details"), summary = document.createElement("summary");
  const time = document.createElement("strong"), number = document.createElement("b");
  const operator = document.createElement("small");
  time.textContent = trip.time;
  number.textContent = trip.number || (trip.source === "DE-FV" ? trip.route : "—");
  operator.textContent = trip.operator + " · " + trip.title;
  summary.append(time, "  ", number, "  ", trip.direction, operator);
  detail.append(summary, trip.stops.join("  ›  "));
  return detail;
}
document.querySelector("form").onsubmit = async event => {
  event.preventDefault();
  if (find.disabled) return;
  reset();
  find.disabled = true;
  board = new AbortController();
  const request = board;
  statusLine.textContent = "Finding departures…";
  id("hint").textContent = "";
  try {
    const journeys = await get("/v1/departures", {
      origin:selected.origin.id, destination:selected.destination?.id ?? "", day:day.value, clock:clock.value
    }, request);
    if (request.signal.aborted) return;
    statusLine.textContent = journeys.length ? "Scheduled departures · " + day.value : "No matching departures";
    const range = windows?.[source(selected.origin)];
    const key = day.value.replaceAll("-", "");
    id("hint").textContent = journeys.length ? "Next departures from the selected time. Tap a train for stops. No live status."
      : range && (key < range[0] || key > range[1]) ? "Outside this timetable’s date range."
      : "Try another time or destination. A missing train does not mean cancellation.";
    results.replaceChildren(...journeys.map(line));
    statusLine.focus();
  } catch {
    if (!request.signal.aborted) statusLine.textContent = "Couldn’t load departures. Try again.";
  } finally {
    if (!request.signal.aborted) find.disabled = false;
  }
};
