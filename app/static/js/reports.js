import {loadLocations, locationLabel, request} from './api.js';

const form = document.getElementById('report-form');
const place = document.getElementById('report-location');
const issue = document.getElementById('barrier-type');
const path = document.getElementById('pathway');
const success = document.getElementById('report-success');
const error = form.querySelector('[role=alert]');
const submit = form.querySelector('button');
const names = new Map();
let edges = [];

function updatePaths() {
  path.replaceChildren(new Option('Location only', ''));
  const seen = new Set();
  for (const edge of edges) {
    if (![edge.from_node, edge.to_node].includes(place.value)) continue;
    if (issue.value === 'broken_lift' && edge.edge_type !== 'lift') continue;
    const key = edge.edge_id.replace(/_REV$/, '');
    if (seen.has(key)) continue;
    seen.add(key);
    const other = edge.from_node === place.value ? edge.to_node : edge.from_node;
    path.add(new Option(`${names.get(other) || other} · ${edge.edge_type} (${key})`, edge.edge_id));
  }
  path.disabled = path.options.length === 1;
}

async function init() {
  try {
    const locations = await loadLocations();
    for (const item of locations) {
      names.set(item.id, item.name);
      place.add(new Option(locationLabel(item), item.id));
    }
    try {
      const data = await request('pathways');
      edges = data.features.map(feature => feature.properties);
    } catch {
      document.getElementById('path-help').textContent = 'Connections could not load. You can still submit a location-only report.';
    }
    updatePaths();
    submit.disabled = false;
  } catch (problem) {
    error.textContent = problem.message + ' Reload this page to try again.';
    error.hidden = false;
  }
}

place.addEventListener('change', updatePaths);
issue.addEventListener('change', updatePaths);
form.addEventListener('submit', async event => {
  event.preventDefault();
  if (submit.disabled) return;
  error.hidden = true;
  submit.disabled = true;
  const payload = {
    node_id: place.value,
    location_label: names.get(place.value),
    edge_id: path.value || null,
    issue_type: issue.value,
    description: document.getElementById('report-details').value.trim(),
    is_temporary: document.getElementById('temporary').checked,
  };
  form.inert = true;
  try {
    const data = await request('reports', 'POST', payload);
    form.hidden = true;
    success.querySelector('p').textContent = `Report #${data.report_id} is pending administrator review.`;
    success.hidden = false;
    success.focus();
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
  } finally {
    form.inert = false;
    submit.disabled = false;
  }
});
document.getElementById('report-again').addEventListener('click', () => {
  form.reset();
  updatePaths();
  success.hidden = true;
  form.hidden = false;
  place.focus();
});
init();
