let allMatchesCache = [];
let activeFilter = 'all';

function matchCard(m) {
  const score = m.score_summary || (m.status === 'scheduled' ? 'vs' : '—');
  const result = m.result_text || (m.status === 'scheduled' ? (fmtDateTime(m.start_time)) : (m.status === 'live' ? 'Match in progress' : '—'));
  const resultClass = m.status === 'scheduled' ? 'scheduled' : '';
  return `
  <div class="col-md-6 col-xl-4">
    <a class="text-decoration-none" href="/match.html?id=${m.id}">
      <div class="match-card">
        <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
          <div class="venue"><i class="bi bi-geo-alt me-1"></i>${escapeHtml(m.venue || 'Venue TBD')}</div>
          ${statusBadge(m.status)}
        </div>
        <div class="team-row">
          <div class="team-name">${teamBadge(m.team_a.name, m.team_a.short_name)}<span>${escapeHtml(m.team_a.name)}</span></div>
          <div class="score ${m.current_innings_no ? '' : 'muted'}">${m.status !== 'scheduled' ? escapeHtml(score) : ''}</div>
        </div>
        <div class="team-row">
          <div class="team-name">${teamBadge(m.team_b.name, m.team_b.short_name)}<span>${escapeHtml(m.team_b.name)}</span></div>
          <div class="score muted">${m.status === 'scheduled' ? '<span class="small">vs</span>' : ''}</div>
        </div>
        <div class="result-line ${resultClass}">${escapeHtml(result)}</div>
      </div>
    </a>
  </div>`;
}

function tournamentCard(t) {
  const dates = [t.start_date, t.end_date].filter(Boolean).join(' to ') || 'Dates TBD';
  return `
  <div class="col-md-6 col-xl-4">
    <a class="text-decoration-none" href="/tournament.html?id=${t.id}">
      <div class="match-card">
        <div class="d-flex justify-content-between align-items-start mb-2">
          <div class="team-badge" style="width:42px;height:42px;border-radius:12px;"><i class="bi bi-trophy"></i></div>
          <span class="status-badge ${t.status === 'ongoing' ? 'status-live' : (t.status === 'completed' ? 'status-completed' : 'status-scheduled')}">
            ${t.status === 'ongoing' ? '<span class="dot"></span>' : ''}${escapeHtml(t.status || 'upcoming')}
          </span>
        </div>
        <div class="fw-bold fs-5 text-dark mb-1">${escapeHtml(t.name)}</div>
        <div class="small text-muted mb-2">${escapeHtml(t.format || 'Tournament')} ${t.season ? '• ' + escapeHtml(t.season) : ''}</div>
        <div class="small text-muted"><i class="bi bi-calendar3 me-1"></i>${escapeHtml(dates)}</div>
        <div class="small text-muted mt-1"><i class="bi bi-geo-alt me-1"></i>${escapeHtml(t.venue || 'Multiple venues')}</div>
      </div>
    </a>
  </div>`;
}

function renderMatches() {
  const live = allMatchesCache.filter(m => m.status === 'live');
  const others = allMatchesCache.filter(m => m.status !== 'live');
  const filtered = activeFilter === 'all' ? others : others.filter(m => m.status === activeFilter);

  qs('#liveMatches').innerHTML = live.length
    ? live.map(matchCard).join('')
    : `<div class="col-12"><div class="panel p-4"><div class="fw-semibold text-dark mb-1">No live matches right now</div><div class="text-muted">When a match goes live, it will appear here automatically after refresh.</div></div></div>`;

  qs('#allMatches').innerHTML = filtered.length
    ? filtered.map(matchCard).join('')
    : `<div class="col-12"><div class="panel p-4 text-muted">No matches found for this filter.</div></div>`;

  qs('#statLive').textContent = live.length;
  qs('#statUpcoming').textContent = allMatchesCache.filter(m => m.status === 'scheduled').length;
  qs('#statCompleted').textContent = allMatchesCache.filter(m => m.status === 'completed').length;
}

async function loadHome() {
  try {
    const [matches, tournaments] = await Promise.all([
      apiFetch('/api/public/matches?limit=50'),
      apiFetch('/api/public/tournaments')
    ]);
    allMatchesCache = matches;
    renderMatches();
    qs('#tournamentsList').innerHTML = tournaments.length
      ? tournaments.map(tournamentCard).join('')
      : `<div class="col-12"><div class="panel p-4 text-muted">No tournaments yet. The admin can create one from the dashboard.</div></div>`;
    qs('#statTournaments').textContent = tournaments.length;
  } catch (err) {
    qs('#liveMatches').innerHTML = `<div class="col-12"><div class="panel p-4 text-danger">Could not load data: ${escapeHtml(err.message)}</div></div>`;
    qs('#allMatches').innerHTML = '';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadHome();
  qs('#refreshBtn').addEventListener('click', loadHome);
  qsa('[data-filter]').forEach(btn => {
    btn.addEventListener('click', () => {
      qsa('[data-filter]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeFilter = btn.dataset.filter;
      renderMatches();
    });
  });
  // light auto-refresh for live scores
  setInterval(loadHome, 30000);
});
