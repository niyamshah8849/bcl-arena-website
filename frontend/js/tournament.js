function getId() {
  const id = new URLSearchParams(location.search).get('id');
  return id ? parseInt(id, 10) : null;
}

function pointsTable(rows) {
  if (!rows.length) return `<div class="text-muted">No points table data yet. Add teams to the tournament and complete matches.</div>`;
  return `
    <div class="table-responsive">
      <table class="table table-bcl align-middle mb-0">
        <thead><tr>
          <th>#</th><th>Team</th><th class="num">P</th><th class="num">W</th><th class="num">L</th><th class="num">T</th><th class="num">NR</th><th class="num">NRR</th><th class="num">Pts</th>
        </tr></thead>
        <tbody>
          ${rows.map((r, i) => `
            <tr>
              <td>${i + 1}</td>
              <td class="fw-semibold">${escapeHtml(r.team_name)} <span class="text-muted small">(${escapeHtml(r.short_name)})</span></td>
              <td class="num">${r.played}</td>
              <td class="num">${r.won}</td>
              <td class="num">${r.lost}</td>
              <td class="num">${r.tied}</td>
              <td class="num">${r.no_result}</td>
              <td class="num">${r.net_run_rate.toFixed(3)}</td>
              <td class="num fw-bold">${r.points}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function matchRow(m) {
  return `
    <a class="text-decoration-none" href="/match.html?id=${m.id}">
      <div class="d-flex justify-content-between align-items-center gap-3 py-3 border-bottom flex-wrap">
        <div>
          <div class="fw-semibold text-dark">${escapeHtml(m.team_a.name)} <span class="text-muted">vs</span> ${escapeHtml(m.team_b.name)}</div>
          <div class="small text-muted">${escapeHtml(m.venue || 'Venue TBD')} ${m.start_time ? '• ' + escapeHtml(fmtDateTime(m.start_time)) : ''}</div>
        </div>
        <div class="text-end">
          <div>${statusBadge(m.status)}</div>
          <div class="small mt-1 ${m.result_text ? 'text-success fw-semibold' : 'text-muted'}">${escapeHtml(m.result_text || m.score_summary || '')}</div>
        </div>
      </div>
    </a>`;
}

async function loadTournament() {
  const id = getId();
  if (!id) { qs('#tRoot').innerHTML = '<div class="panel p-4 text-danger">Missing tournament id.</div>'; return; }
  try {
    const [data, points] = await Promise.all([
      apiFetch(`/api/public/tournaments/${id}`),
      apiFetch(`/api/public/tournaments/${id}/points`)
    ]);
    const t = data.tournament;
    const matches = data.matches || [];
    qs('#tRoot').innerHTML = `
      <div class="panel mb-4">
        <div class="panel-body p-4">
          <div class="d-flex justify-content-between align-items-start gap-3 flex-wrap">
            <div>
              <div class="hero-pill mb-2"><i class="bi bi-trophy"></i> Tournament</div>
              <h1 class="h2 fw-bold mb-1" style="color:var(--bcl-navy);">${escapeHtml(t.name)}</h1>
              <div class="text-muted">${escapeHtml(t.format || 'Tournament')} ${t.season ? '• ' + escapeHtml(t.season) : ''} ${t.venue ? '• ' + escapeHtml(t.venue) : ''}</div>
              ${t.description ? `<p class="mt-3 mb-0 text-muted">${escapeHtml(t.description)}</p>` : ''}
            </div>
            <div>${statusBadge(t.status === 'ongoing' ? 'live' : (t.status === 'completed' ? 'completed' : 'scheduled'))}</div>
          </div>
        </div>
      </div>

      <div class="row g-4">
        <div class="col-lg-7">
          <div class="panel h-100">
            <div class="panel-header"><h2 class="section-title fs-5 mb-0">Points Table</h2></div>
            <div class="panel-body">${pointsTable(points)}</div>
          </div>
        </div>
        <div class="col-lg-5">
          <div class="panel h-100">
            <div class="panel-header"><h2 class="section-title fs-5 mb-0">Teams</h2></div>
            <div class="panel-body">
              ${data.teams.length ? `<div class="d-flex flex-wrap gap-2">${data.teams.map(tm => `<span class="badge rounded-pill text-bg-light border px-3 py-2 text-dark">${escapeHtml(tm.name)}</span>`).join('')}</div>` : '<div class="text-muted">No teams assigned yet.</div>'}
            </div>
          </div>
        </div>
      </div>

      <div class="panel mt-4">
        <div class="panel-header"><h2 class="section-title fs-5 mb-0">Matches</h2><span class="small-muted">${matches.length} match(es)</span></div>
        <div class="panel-body py-0">
          ${matches.length ? matches.map(matchRow).join('') : '<div class="py-4 text-muted">No matches scheduled for this tournament yet.</div>'}
        </div>
      </div>
    `;
  } catch (err) {
    qs('#tRoot').innerHTML = `<div class="panel p-4 text-danger">Could not load tournament: ${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener('DOMContentLoaded', loadTournament);
