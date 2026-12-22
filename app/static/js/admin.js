import {request} from './api.js';

const login = document.getElementById('login-form');
const error = document.querySelector('[role=alert]');

if (login) {
  login.addEventListener('submit', async event => {
    event.preventDefault();
    const button = login.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    error.hidden = true;
    try {
      await request('admin/login', 'POST', Object.fromEntries(new FormData(login)));
      location.replace(login.action);
    } catch (problem) {
      error.textContent = problem.message;
      error.hidden = false;
      button.disabled = false;
      login.elements.password.select();
    }
  });
} else {
  initQueue();
}

function initQueue() {
  const filter = document.getElementById('status');
  const refresh = document.getElementById('refresh');
  const logout = document.getElementById('logout');
  const reports = document.getElementById('reports');
  const feedback = document.getElementById('feedback');
  const template = document.getElementById('review');
  const loginUrl = document.querySelector('main').dataset.login;

  function busy(value) {
    filter.disabled = refresh.disabled = logout.disabled = value;
    reports.inert = value;
    reports.setAttribute('aria-busy', String(value));
    error.hidden = true;
  }

  function showError(problem) {
    if (problem.status === 401) {
      reports.replaceChildren();
      location.replace(loginUrl);
      return;
    }
    error.textContent = problem.message;
    error.hidden = false;
    error.scrollIntoView({block: 'nearest'});
  }

  async function load(message = '') {
    busy(true);
    reports.replaceChildren();
    feedback.textContent = message + ' Loading reports…';
    try {
      const query = filter.value ? '?status=' + filter.value : '';
      const data = await request('admin/reports' + query);
      for (const report of data.reports) reports.append(render(report));
      feedback.textContent = message + (data.count
        ? ` ${data.count} report${data.count === 1 ? '' : 's'}`
        : ' No reports match this filter.');
    } catch (problem) {
      feedback.textContent = message;
      showError(problem);
    } finally {
      busy(false);
    }
  }

  async function review(report, action, note) {
    busy(true);
    try {
      const data = await request('admin/reports/' + report.report_id, 'PATCH', {
        action, admin_note: note.trim() || report.admin_note || '',
      });
      await load(`Report #${report.report_id} ${data.report.status}.`);
      feedback.focus();
    } catch (problem) {
      busy(false);
      showError(problem);
    }
  }

  function render(report) {
    const item = template.content.firstElementChild.cloneNode(true);
    const set = (selector, text) => item.querySelector(selector).textContent = text;
    const date = new Date(report.created_at).toLocaleString();
    set('.metadata', `#${report.report_id} · ${report.status} · ${date}`);
    set('h2', report.location_label);
    const connection = report.edge_id ? 'Connection ' + report.edge_id : 'Location only';
    set('.issue', [report.issue_type.replaceAll('_', ' '), connection,
      report.is_temporary ? 'Temporary' : 'Ongoing'].join(' · '));
    set('.description', report.description);
    if (report.admin_note) set('.previous-note', 'Review note: ' + report.admin_note);

    const pending = report.status === 'pending';
    const controls = item.querySelector('.review-controls');
    if (!pending && report.status !== 'approved') {
      controls.remove();
      return item;
    }
    const effect = report.issue_type === 'broken_lift' ? 'marks the lift out of service' : 'blocks this connection in both directions';
    set('.effect', !report.edge_id ? 'Location-only reports do not change routing.' :
      pending ? `Approval ${effect}.` : 'Resolve only after checking the connection. Routing may resume.');
    for (const action of pending ? ['approve', 'reject'] : ['resolve']) {
      const button = document.createElement('button');
      button.className = action === 'reject' ? 'text-button' : 'primary-button';
      button.textContent = action[0].toUpperCase() + action.slice(1);
      button.addEventListener('click', () => review(report, action, item.querySelector('textarea').value));
      controls.querySelector('.review-bar').append(button);
    }
    return item;
  }

  filter.addEventListener('change', () => load());
  refresh.addEventListener('click', () => load());
  logout.addEventListener('click', async () => {
    busy(true);
    try {
      await request('admin/logout', 'POST');
      reports.replaceChildren();
      location.replace(loginUrl);
    } catch (problem) {
      busy(false);
      showError(problem);
    }
  });
  // Discard cached moderation data before leaving, including back/forward navigation.
  window.addEventListener('pagehide', () => reports.replaceChildren());
  window.addEventListener('pageshow', async () => {
    busy(true);
    try {
      const session = await request('admin/session');
      if (!session.authenticated) return location.replace(loginUrl);
      await load();
    } catch (problem) {
      busy(false);
      showError(problem);
    }
  });
}
