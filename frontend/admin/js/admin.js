const state = {
  me: null,
  teams: [],
  players: [],
  tournaments: [],
  matches: [],
  scoreMatchId: null,
  scoreData: null,
  scorePlayers: {},
};

function showAlert(message, type = 'success') {
  const el = qs('#alertBox');
  el.className = `alert alert-${type}`;
  el.textContent = message;
  el.classList.remove('d-none');
  clearTimeout(showAlert._t);
  showAlert._t = setTimeout(() => el.classList.add('d-none'), 3500);
}

function showView(name) {
  qsa('.admin-view').forEach(v => v.classList.add('d-none'));
  const el = qs(`#view-${name}`);
  if (el) el.classList.remove('d-none');
  qsa('#adminNav .nav-link').forEach(a => a.classList.toggle('active', a.dataset.view === name));
  if (name === 'dashboard') loadDashboard();
  if (name === 'teams') loadTeams();
  if (name === 'players') loadPlayersPage();
  if (name === 'tournaments') loadTournamentsPage();
  if (name === 'matches') loadMatchesPage();
  if (name === 'scoring') loadScoringPage();
}

async function guard() {
  const token = getToken();
  if (!token) { window.location.href = '/admin/login.html'; return false; }
  try {
    state.me = await adminFetch('/api/auth/me');
    qs('#adminName').textContent = state.me.name || 'Admin';
    return true;
  } catch (e) {
    window.location.href = '/admin/login.html';
    return false;
  }
}

function fmtDT(iso) {
  if (!iso) return 'TBD';
  const d = new Date(iso);
  return d.toLocaleString([], { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}
function esc(s) { return escapeHtml(s); }

async function uploadAdminImage(file) {
  const token = getToken();
  if (!token) { window.location.href = '/admin/login.html'; throw new Error('Not authenticated'); }
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(API_BASE + '/api/admin/uploads/image', {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}` },
    body: fd,
  });
  if (res.status === 401) { clearAuth(); window.location.href = '/admin/login.html'; throw new Error('Session expired'); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Image upload failed');
  return data.url;
}

function setImagePreview(previewId, nameId, url, label) {
  const img = qs('#' + previewId);
  const nameEl = qs('#' + nameId);
  if (!img || !nameEl) return;
  if (url) {
    img.src = url;
    img.style.display = 'block';
    nameEl.textContent = label || 'Selected photo';
  } else {
    img.removeAttribute('src');
    img.style.display = 'none';
    nameEl.textContent = 'No photo selected';
  }
}

function wireImageInput(inputId, previewId, nameId, hiddenId) {
  const input = qs('#' + inputId);
  if (!input || input._bclBound) return;
  input._bclBound = true;
  input.addEventListener('change', () => {
    const file = input.files && input.files[0];
    if (file) {
      const url = URL.createObjectURL(file);
      setImagePreview(previewId, nameId, url, file.name);
    } else {
      const existing = qs('#' + hiddenId)?.value || '';
      setImagePreview(previewId, nameId, existing, existing ? 'Current photo' : 'No photo selected');
    }
  });
}

// ---------- Dashboard ----------
async function loadDashboard() {
  try {
    const [teams, players, tournaments, matches] = await Promise.all([
      adminFetch('/api/admin/teams'),
      adminFetch('/api/admin/players'),
      adminFetch('/api/admin/tournaments'),
      adminFetch('/api/admin/matches'),
    ]);
    state.teams = teams; state.players = players; state.tournaments = tournaments; state.matches = matches;
    qs('#dTeams').textContent = teams.length;
    qs('#dPlayers').textContent = players.length;
    qs('#dTournaments').textContent = tournaments.length;
    qs('#dLive').textContent = matches.filter(m => m.status === 'live').length;

    const recent = matches.slice(0, 8);
    qs('#dashboardMatches').innerHTML = recent.length ? `
      <div class="table-responsive">
        <table class="table table-bcl align-middle mb-0">
          <thead><tr><th>Match</th><th>Status</th><th>Venue</th><th>Start</th><th>Result</th><th></th></tr></thead>
          <tbody>${recent.map(m => `
            <tr>
              <td class="fw-semibold">${esc(m.team_a.name)} <span class="text-muted">vs</span> ${esc(m.team_b.name)}</td>
              <td>${statusBadge(m.status)}</td>
              <td class="small text-muted">${esc(m.venue || 'TBD')}</td>
              <td class="small text-muted">${esc(fmtDT(m.start_time))}</td>
              <td class="small">${esc(m.result_text || '—')}</td>
              <td class="text-end"><button class="btn btn-sm btn-outline-navy" onclick="openScoring(${m.id})">Score</button></td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>` : '<div class="text-muted">No matches yet. Create teams and a match to get started.</div>';
  } catch (e) {
    showAlert(e.message, 'danger');
  }
}
function syncTeamSelects() {
  const options = '<option value="">Select team</option>' + state.teams.map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('');
  const pTeam = qs('#playerTeam'); if (pTeam) pTeam.innerHTML = options;
  const filter = qs('#playersTeamFilter'); if (filter) filter.innerHTML = '<option value="">All teams</option>' + state.teams.map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('');
  const mA = qs('#mTeamA'); if (mA) mA.innerHTML = options;
  const mB = qs('#mTeamB'); if (mB) mB.innerHTML = options;
  const tTeams = qs('#tTeams'); if (tTeams) tTeams.innerHTML = state.teams.map(t => `<option value="${t.id}">${esc(t.name)} (${esc(t.short_name)})</option>`).join('');
  const mT = qs('#mTournament'); if (mT) mT.innerHTML = '<option value="">No tournament</option>' + state.tournaments.map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('');
}

// ---------- Teams handlers ----------
function resetTeamForm() {
  qs('#teamId').value=''; qs('#teamName').value=''; qs('#teamShort').value=''; qs('#teamCity').value=''; qs('#teamLogo').value='';
  const f = qs('#teamLogoFile'); if (f) f.value = '';
  setImagePreview('teamLogoPreview', 'teamLogoFileName', '', 'No photo selected');
}
function editTeam(id) {
  const t = state.teams.find(x => x.id === id); if (!t) return;
  qs('#teamId').value = t.id; qs('#teamName').value = t.name; qs('#teamShort').value = t.short_name;
  qs('#teamCity').value = t.city || ''; qs('#teamLogo').value = t.logo_url || '';
  const f = qs('#teamLogoFile'); if (f) f.value = '';
  setImagePreview('teamLogoPreview', 'teamLogoFileName', t.logo_url || '', t.logo_url ? 'Current logo' : 'No photo selected');
}
async function deleteTeam(id) {
  if (!confirm('Delete this team? Players in it may also be removed.')) return;
  try { await adminFetch(`/api/admin/teams/${id}`, { method: 'DELETE' }); showAlert('Team deleted.'); await loadTeams(); }
  catch (e) { showAlert(e.message, 'danger'); }
}
function renderTeams() {
  if (!state.teams.length) { qs('#teamsList').innerHTML = '<div class="text-muted">No teams yet.</div>'; return; }
  qs('#teamsList').innerHTML = `<div class="table-responsive"><table class="table table-bcl align-middle mb-0">
    <thead><tr><th>Team</th><th>Short</th><th>City</th><th></th></tr></thead>
    <tbody>${state.teams.map(t => `<tr>
      <td class="fw-semibold">${esc(t.name)}</td><td>${esc(t.short_name)}</td><td class="text-muted">${esc(t.city || '—')}</td>
      <td class="text-end"><button class="btn btn-sm btn-light border me-1" onclick="editTeam(${t.id})">Edit</button><button class="btn btn-sm btn-outline-danger" onclick="deleteTeam(${t.id})">Delete</button></td>
    </tr>`).join('')}</tbody></table></div>`;
}
async function loadTeams() {
  try { state.teams = await adminFetch('/api/admin/teams'); renderTeams(); syncTeamSelects(); }
  catch (e) { showAlert(e.message, 'danger'); }
}

// ---------- Players ----------
function resetPlayerForm() { qs('#playerId').value=''; qs('#playerName').value=''; qs('#playerRole').value=''; qs('#playerJersey').value=''; qs('#playerPhoto').value=''; }
function editPlayer(id) {
  const p = state.players.find(x => x.id === id); if (!p) return;
  qs('#playerId').value = p.id; qs('#playerTeam').value = p.team_id; qs('#playerName').value = p.name;
  qs('#playerRole').value = p.role || ''; qs('#playerJersey').value = p.jersey_number ?? ''; qs('#playerPhoto').value = p.photo_url || '';
}
async function deletePlayer(id) {
  if (!confirm('Delete this player?')) return;
  try { await adminFetch(`/api/admin/players/${id}`, { method: 'DELETE' }); showAlert('Player deleted.'); await loadPlayers(); }
  catch (e) { showAlert(e.message, 'danger'); }
}
function renderPlayers() {
  const list = state.players;
  const teamName = (id) => state.teams.find(t => t.id === id)?.name || id;
  if (!list.length) { qs('#playersList').innerHTML = '<div class="text-muted">No players found.</div>'; return; }
  qs('#playersList').innerHTML = `<div class="table-responsive"><table class="table table-bcl align-middle mb-0">
    <thead><tr><th>Name</th><th>Team</th><th>Role</th><th>#</th><th></th></tr></thead>
    <tbody>${list.map(p => `<tr>
      <td class="fw-semibold">${esc(p.name)}</td><td class="text-muted">${esc(teamName(p.team_id))}</td><td>${esc(p.role || '—')}</td><td>${p.jersey_number ?? '—'}</td>
      <td class="text-end"><button class="btn btn-sm btn-light border me-1" onclick="editPlayer(${p.id})">Edit</button><button class="btn btn-sm btn-outline-danger" onclick="deletePlayer(${p.id})">Delete</button></td>
    </tr>`).join('')}</tbody></table></div>`;
}
async function loadPlayers() {
  const teamId = qs('#playersTeamFilter')?.value;
  const url = teamId ? `/api/admin/players?team_id=${encodeURIComponent(teamId)}` : '/api/admin/players';
  state.players = await adminFetch(url);
  renderPlayers();
}
async function loadPlayersPage() { await loadTeams(); await loadPlayers(); syncTeamSelects(); }

// ---------- Tournaments ----------
function resetTournamentForm() { qs('#tournamentForm').reset(); qs('#tournamentId').value = ''; }
function editTournament(id) {
  const t = state.tournaments.find(x => x.id === id); if (!t) return;
  qs('#tournamentId').value = t.id; qs('#tName').value = t.name; qs('#tSeason').value = t.season || '';
  qs('#tFormat').value = t.format || 'T20'; qs('#tStart').value = t.start_date || ''; qs('#tEnd').value = t.end_date || '';
  qs('#tVenue').value = t.venue || ''; qs('#tStatus').value = t.status || 'upcoming';
}
function renderTournaments() {
  if (!state.tournaments.length) { qs('#tournamentsListAdmin').innerHTML = '<div class="text-muted">No tournaments yet.</div>'; return; }
  qs('#tournamentsListAdmin').innerHTML = `<div class="table-responsive"><table class="table table-bcl align-middle mb-0">
    <thead><tr><th>Name</th><th>Format</th><th>Season</th><th>Status</th><th></th></tr></thead>
    <tbody>${state.tournaments.map(t => `<tr>
      <td class="fw-semibold">${esc(t.name)}</td><td>${esc(t.format || '—')}</td><td>${esc(t.season || '—')}</td>
      <td>${statusBadge(t.status === 'ongoing' ? 'live' : (t.status === 'completed' ? 'completed' : 'scheduled'))}</td>
      <td class="text-end"><a class="btn btn-sm btn-light border me-1" href="/tournament.html?id=${t.id}" target="_blank">View</a><button class="btn btn-sm btn-light border" onclick="editTournament(${t.id})">Edit</button></td>
    </tr>`).join('')}</tbody></table></div>`;
}
async function loadTournaments() { state.tournaments = await adminFetch('/api/admin/tournaments'); renderTournaments(); syncTeamSelects(); }
async function loadTournamentsPage() { await loadTeams(); await loadTournaments(); syncTeamSelects(); }

// ---------- Matches ----------
async function loadMatches() { state.matches = await adminFetch('/api/admin/matches'); renderMatchesAdmin(); syncMatchSelects(); }
function renderMatchesAdmin() {
  if (!state.matches.length) { qs('#matchesListAdmin').innerHTML = '<div class="text-muted">No matches yet.</div>'; return; }
  qs('#matchesListAdmin').innerHTML = `<div class="table-responsive"><table class="table table-bcl align-middle mb-0">
    <thead><tr><th>Match</th><th>Status</th><th>Start</th><th>Result</th><th></th></tr></thead>
    <tbody>${state.matches.map(m => `<tr>
      <td class="fw-semibold">${esc(m.team_a.name)} <span class="text-muted">vs</span> ${esc(m.team_b.name)}<div class="small text-muted">${esc(m.venue || '')}</div></td>
      <td>${statusBadge(m.status)}</td><td class="small text-muted">${esc(fmtDT(m.start_time))}</td><td class="small">${esc(m.result_text || '—')}</td>
      <td class="text-end"><button class="btn btn-sm btn-navy me-1" onclick="openScoring(${m.id})">Score</button><a class="btn btn-sm btn-light border" href="/match.html?id=${m.id}" target="_blank">View</a></td>
    </tr>`).join('')}</tbody></table></div>`;
}
async function loadMatchesPage() { await Promise.all([loadTeams(), loadTournaments(), loadMatches()]); syncTeamSelects(); }
function syncMatchSelects() {
  const sel = qs('#scoreMatchSelect'); if (!sel) return;
  const current = sel.value || (state.scoreMatchId ? String(state.scoreMatchId) : '');
  sel.innerHTML = '<option value="">Select a match...</option>' + state.matches.map(m =>
    `<option value="${m.id}">#${m.id} - ${esc(m.team_a.short_name || m.team_a.name)} vs ${esc(m.team_b.short_name || m.team_b.name)} (${m.status})</option>`
  ).join('');
  if (current) sel.value = current;
}

function openScoring(matchId) {
  state.scoreMatchId = matchId;
  showView('scoring');
  setTimeout(async () => {
    await loadMatches();
    const sel = qs('#scoreMatchSelect');
    if (sel) sel.value = String(matchId);
    await loadScoreMatch(matchId);
  }, 0);
}

async function loadScoringPage() {
  await Promise.all([loadTeams(), loadMatches()]);
  syncMatchSelects();
  if (state.scoreMatchId) {
    qs('#scoreMatchSelect').value = String(state.scoreMatchId);
    await loadScoreMatch(state.scoreMatchId);
  }
}

async function loadScoreMatch(matchId) {
  if (!matchId) { qs('#scoringArea').innerHTML = '<div class="panel p-4 text-muted">Select a match to start scoring.</div>'; return; }
  state.scoreMatchId = Number(matchId);
  try {
    state.scoreData = await apiFetch(`/api/public/matches/${matchId}`);
    const match = state.scoreData.match;
    const [teamAPlayers, teamBPlayers] = await Promise.all([
      adminFetch(`/api/admin/players?team_id=${match.team_a_id}`),
      adminFetch(`/api/admin/players?team_id=${match.team_b_id}`),
    ]);
    state.scorePlayers = { [match.team_a_id]: teamAPlayers, [match.team_b_id]: teamBPlayers };
    renderScoring();
  } catch (e) {
    qs('#scoringArea').innerHTML = `<div class="panel p-4 text-danger">Error: ${esc(e.message)}</div>`;
  }
}

function playerOptions(players, placeholder) {
  return `<option value="">${esc(placeholder)}</option>` + players.map(p => `<option value="${p.id}">${esc(p.name)}${p.role ? ' ('+esc(p.role)+')' : ''}</option>`).join('');
}

function renderMiniScorecard(inn) {
  const batRows = inn.batting.map(b => `<tr><td>${esc(b.player_name)} <span class="small text-muted">${b.is_out ? esc(b.dismissal_text||'out') : 'not out'}</span></td><td class="num">${b.runs}</td><td class="num">${b.balls}</td><td class="num">${b.fours}</td><td class="num">${b.sixes}</td></tr>`).join('') || '<tr><td colspan="5" class="text-muted">No batting yet.</td></tr>';
  const bowlRows = inn.bowling.map(b => `<tr><td>${esc(b.player_name)}</td><td class="num">${esc(b.overs)}</td><td class="num">${b.runs_conceded}</td><td class="num">${b.wickets}</td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">No bowling yet.</td></tr>';
  return `
    <div class="p-3 border-bottom">
      <div class="fw-bold mb-2">Batting - ${esc(inn.batting_team_name)}</div>
      <div class="table-responsive"><table class="table table-sm table-bcl mb-0"><thead><tr><th>Batter</th><th class="num">R</th><th class="num">B</th><th class="num">4s</th><th class="num">6s</th></tr></thead><tbody>${batRows}</tbody></table></div>
    </div>
    <div class="p-3">
      <div class="fw-bold mb-2">Bowling - ${esc(inn.bowling_team_name)}</div>
      <div class="table-responsive"><table class="table table-sm table-bcl mb-0"><thead><tr><th>Bowler</th><th class="num">O</th><th class="num">R</th><th class="num">W</th></tr></thead><tbody>${bowlRows}</tbody></table></div>
      <div class="small-muted mt-2">Extras: ${inn.extras_total} (wd ${inn.extras_wides}, nb ${inn.extras_noballs}, b ${inn.extras_byes}, lb ${inn.extras_legbyes})</div>
    </div>`;
}

function renderTossForm(m) {
  return `
    <div class="panel mb-3 border-warning">
      <div class="panel-header"><h2 class="section-title fs-6 mb-0">Start match (Toss)</h2></div>
      <div class="panel-body">
        <div class="row g-2">
          <div class="col-md-4"><label class="form-label">Toss winner</label>
            <select class="form-select" id="tossWinner">
              <option value="${m.team_a_id}">${esc(m.team_a.name)}</option>
              <option value="${m.team_b_id}">${esc(m.team_b.name)}</option>
            </select>
          </div>
          <div class="col-md-4"><label class="form-label">Decision</label>
            <select class="form-select" id="tossDecision"><option value="bat">Bat</option><option value="bowl">Bowl</option></select>
          </div>
          <div class="col-md-4"><label class="form-label">Batting first</label>
            <select class="form-select" id="battingFirst">
              <option value="${m.team_a_id}">${esc(m.team_a.name)}</option>
              <option value="${m.team_b_id}">${esc(m.team_b.name)}</option>
            </select>
          </div>
        </div>
        <button class="btn btn-navy mt-3" onclick="submitToss()">Save toss & start</button>
      </div>
    </div>`;
}

function renderScoring() {
  const data = state.scoreData;
  const m = data.match;
  const inn = data.innings.find(i => i.innings_no === m.current_innings_no) || data.innings[data.innings.length - 1];
  const needsToss = !m.batting_first_team_id;

  const batTeamId = inn ? inn.batting_team_id : m.batting_first_team_id;
  const bowlTeamId = inn ? inn.bowling_team_id : (m.batting_first_team_id === m.team_a_id ? m.team_b_id : m.team_a_id);
  const batPlayers = state.scorePlayers[batTeamId] || [];
  const bowlPlayers = state.scorePlayers[bowlTeamId] || [];
  const scoreLine = inn ? `${inn.runs}/${inn.wickets}` : '0/0';
  const oversLine = inn ? `${inn.overs} ov` : '0.0 ov';

  qs('#scoringArea').innerHTML = `
    <div class="row g-3">
      <div class="col-lg-5">
        <div class="panel mb-3">
          <div class="panel-body">
            <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
              <div>
                <div class="small-muted">${esc(m.team_a.name)} vs ${esc(m.team_b.name)}</div>
                <div class="live-score-big">${esc(scoreLine)}</div>
                <div class="live-score-sub">${esc(oversLine)} • ${m.overs_limit} ov limit ${data.target ? '• Target ' + data.target : ''}</div>
                <div class="small-muted mt-1">CRR: ${data.current_run_rate ?? '—'} ${data.required_run_rate != null ? ' • RRR: ' + data.required_run_rate : ''}</div>
              </div>
              <div class="text-end">
                ${statusBadge(m.status)}
                <div class="small-muted mt-2">Innings ${m.current_innings_no}</div>
              </div>
            </div>
            ${m.result_text ? `<div class="fw-semibold mt-2" style="color:var(--bcl-green);">${esc(m.result_text)}</div>` : ''}
            <div class="d-flex flex-wrap gap-2 mt-3">
              ${(data.recent_balls || []).map(b => `<span class="ball-chip ${b==='W'?'w':(b==='4'?'b4':(b==='6'?'b6':''))}">${esc(b)}</span>`).join('') || '<span class="small-muted">No balls yet</span>'}
            </div>
          </div>
        </div>

        ${needsToss ? renderTossForm(m) : ''}

        <div class="panel mb-3">
          <div class="panel-header"><h2 class="section-title fs-6 mb-0">Manual controls</h2></div>
          <div class="panel-body">
            <div class="d-flex gap-2 flex-wrap">
              <button class="btn btn-sm btn-outline-danger" onclick="undoBall()"><i class="bi bi-arrow-counterclockwise me-1"></i>Undo last ball</button>
              <button class="btn btn-sm btn-outline-navy" onclick="rebuildMatch()"><i class="bi bi-tools me-1"></i>Rebuild score</button>
              <button class="btn btn-sm btn-outline-navy" onclick="setMatchStatus('live')">Mark live</button>
              <button class="btn btn-sm btn-outline-navy" onclick="setMatchStatus('completed')">Mark completed</button>
            </div>
            <div class="mt-3">
              <label class="form-label">Manual result note</label>
              <div class="d-flex gap-2">
                <input class="form-control form-control-sm" id="manualResultText" placeholder="e.g. Team A won by 5 wickets" value="${esc(m.result_text || '')}">
                <button class="btn btn-sm btn-navy" onclick="saveManualResult()">Save</button>
              </div>
              <div class="small-muted mt-2">Overs limit: <strong>${m.overs_limit}</strong> (use "Overs" button to change).</div>
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h2 class="section-title fs-6 mb-0">Current innings scorecard</h2></div>
          <div class="panel-body p-0">${inn ? renderMiniScorecard(inn) : '<div class="p-3 text-muted">No innings yet.</div>'}</div>
        </div>
      </div>

      <div class="col-lg-7">
        <div class="panel ${needsToss ? 'opacity-50' : ''}">
          <div class="panel-header">
            <h2 class="section-title fs-6 mb-0">Ball-by-ball scoring</h2>
            <span class="small-muted">${needsToss ? 'Set toss first' : 'Tap to record a ball'}</span>
          </div>
          <div class="panel-body">
            ${needsToss ? '<div class="text-muted">Complete the toss setup to enable scoring controls.</div>' : `
            <div class="alert alert-info py-2 small mb-3">
              <strong>How to score:</strong> select Striker, Non-striker and Bowler, then click a run/extra/wicket button. After every 6 legal balls, you will be asked to select a new bowler. Wide/No-ball/Dead ball do not count as legal balls.
            </div>
            ${state.forceNewBowler ? `<div class="alert alert-danger py-2 mb-3"><strong>Over completed.</strong> Select a NEW bowler before next ball. <button class="btn btn-sm btn-danger ms-2" onclick="focusBowlerSelect()">Select new bowler</button></div>` : ''}
            ${state.forceNewBatter ? `<div class="alert alert-danger py-2 mb-3"><strong>Wicket.</strong> Select a NEW ${state.forceNewBatter === 'non_striker' ? 'non-striker' : 'striker'} (batsman) before next ball.</div>` : ''}
            <div class="row g-2 mb-3">
              <div class="col-md-4">
                <label class="form-label">Striker</label>
                <select class="form-select" id="scoreStriker">${playerOptions(batPlayers, 'Select striker')}</select>
              </div>
              <div class="col-md-4">
                <label class="form-label">Non-striker</label>
                <select class="form-select" id="scoreNonStriker">${playerOptions(batPlayers, 'Select non-striker')}</select>
              </div>
              <div class="col-md-4">
                <label class="form-label">Bowler</label>
                <select class="form-select" id="scoreBowler">${playerOptions(bowlPlayers, 'Select bowler')}</select>
              </div>
            </div>

            <div class="mb-2 small-muted fw-semibold">Runs (off bat / normal delivery)</div>
            <div class="row g-2 mb-3">
              ${[0,1,2,3,4,6,10].map(r => `<div class="col-4 col-md-2"><button class="btn score-btn w-100 ${r===4?'run-4':''} ${r===6?'run-6':''}" onclick="scoreRun(${r})">${r}</button></div>`).join('')}
            </div>
            <div class="mb-2 small-muted fw-semibold">Runs + Out</div>
            <div class="row g-2 mb-3">
              <div class="col-6 col-md-3"><button class="btn score-btn wicket w-100" onclick="scoreRunWithWicket(6)">6 + Out</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn wicket w-100" onclick="scoreRunWithWicket(10)">10 + Out</button></div>
            </div>

            <div class="border rounded-3 p-3 mb-3 bg-light-subtle">
              <div class="d-flex justify-content-between align-items-center gap-2 mb-2">
                <div class="small-muted fw-semibold mb-0">Special Over (select at start of over)</div>
                <span class="badge text-bg-secondary" id="activeOverRuleBadge">${esc(state.activeOverRuleLabel || 'Normal over')}</span>
              </div>
              <div class="row g-2 align-items-end">
                <div class="col-md-4">
                  <label class="form-label mb-1">Over type</label>
                  <select class="form-select" id="specialOverMode" >
                    <option value="POWER_OVER">Power Over (normal scoring)</option>
                    <option value="MAGIC_OVER">Magic Over (runs x2, wicket -5)</option>
                    <option value="TARGET_HOUR">Target Over (set target)</option>
                  </select>
                </div>
                <div class="col-md-3">
                  <label class="form-label mb-1">Target runs (Target Over)</label>
                  <input class="form-control" id="targetOverRuns" type="number" min="1" placeholder="e.g. 12">
                </div>
                <div class="col-md-5 d-flex gap-2">
                  <button class="btn btn-outline-navy w-100" onclick="applySpecialOver()">Apply to this over</button>
                  <button class="btn btn-light border w-100" onclick="clearSpecialOverUI()">Clear</button>
                </div>
              </div>
              <div class="small-muted mt-2">
                Power Over: no score change (just a marker). Magic Over: runs in this over are doubled and each wicket in this over gives <strong>-5</strong> to total. Target Over: set target before over starts; if target is achieved, this over's runs are doubled, if not achieved runs from this over are not counted (and no minus runs in this over).
              </div>
            </div>

            <div class="mb-2 small-muted fw-semibold">Extras / wicket</div>
            <div class="row g-2 mb-3">
              <div class="col-6 col-md-3"><button class="btn score-btn extra w-100" onclick="scoreExtra('wide')">Wide</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn extra w-100" onclick="scoreExtra('noball')">No Ball</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn extra w-100" onclick="scoreExtra('bye')">Bye</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn extra w-100" onclick="scoreExtra('legbye')">Leg Bye</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn extra w-100" onclick="scoreExtra('deadball')">Dead Ball</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn ${state.nextBallFreeHit ? 'btn-warning' : ''} w-100" onclick="toggleFreeHit()"><i class="bi bi-lightning-charge me-1"></i>${state.nextBallFreeHit ? 'Free Hit ON' : 'Free Hit'}</button></div>
              <div class="col-6 col-md-3"><button class="btn score-btn w-100" onclick="promptSetOvers()"><i class="bi bi-clock-history me-1"></i>Overs</button></div>
              <div class="col-12 col-md-3">
                <label class="form-label mb-1">Wicket type</label>
                <select class="form-select" id="wicketTypeSelect">
                  <option value="bowled">Bowled</option>
                  <option value="caught">Caught</option>
                  <option value="lbw">LBW</option>
                  <option value="run out">Run Out</option>
                  <option value="stumped">Stumped</option>
                  <option value="hit wicket">Hit Wicket</option>
                  <option value="caught and bowled">Caught & Bowled</option>
                  <option value="retired hurt">Retired Hurt</option>
                  <option value="retired out">Retired Out</option>
                  <option value="hit the ball twice">Hit The Ball Twice</option>
                  <option value="obstructing the field">Obstructing The Field</option>
                  <option value="timed out">Timed Out</option>
                </select>
              </div>
              <div class="col-6 col-md-3 d-flex align-items-end"><button class="btn score-btn wicket w-100" onclick="scoreWicket()"><i class="bi bi-exclamation-triangle me-1"></i>Wicket</button></div>
              <div class="col-6 col-md-6 d-flex align-items-end"><button class="btn score-btn w-100" onclick="scoreRunOut()"><i class="bi bi-person-x me-1"></i>Run out</button></div>
            </div>
            <div class="small-muted mb-2">Wide/No-ball/Dead ball are <strong>not counted</strong> as legal balls in the over.</div>

            <div class="small-muted"><i class="bi bi-info-circle me-1"></i>Select striker, non-striker, and bowler before recording each ball. Use Undo if you tap the wrong button. (Auto strike-rotation is not assumed; select players as needed.)</div>
            `}
          </div>
        </div>
      </div>
    </div>
  `;

  if (!needsToss) restoreScoreSelections();
}

function getScoreContext() {
  const data = state.scoreData;
  const m = data.match;
  const inn = data.innings.find(i => i.innings_no === m.current_innings_no);
  return { data, m, inn };
}

async function submitToss() {
  const { m } = getScoreContext();
  const payload = {
    toss_winner_team_id: parseInt(qs('#tossWinner').value, 10),
    toss_decision: qs('#tossDecision').value,
    batting_first_team_id: parseInt(qs('#battingFirst').value, 10),
  };
  try {
    await adminFetch(`/api/admin/matches/${m.id}/toss`, { method: 'POST', body: JSON.stringify(payload) });
    showAlert('Toss saved. Scoring is ready.');
    await loadScoreMatch(m.id);
    await loadMatches();
  } catch (e) { showAlert(e.message, 'danger'); }
}

function selectedPlayers() {
  const striker = qs('#scoreStriker')?.value ? parseInt(qs('#scoreStriker').value, 10) : null;
  const nonStriker = qs('#scoreNonStriker')?.value ? parseInt(qs('#scoreNonStriker').value, 10) : null;
  const bowler = qs('#scoreBowler')?.value ? parseInt(qs('#scoreBowler').value, 10) : null;
  return { striker, nonStriker, bowler };
}

function saveScoreSelections() {
  state.scoreSelections = {
    striker: qs('#scoreStriker')?.value ? parseInt(qs('#scoreStriker').value, 10) : null,
    nonStriker: qs('#scoreNonStriker')?.value ? parseInt(qs('#scoreNonStriker').value, 10) : null,
    bowler: qs('#scoreBowler')?.value ? parseInt(qs('#scoreBowler').value, 10) : null,
  };
}

function focusBowlerSelect() {
  const bowlSel = qs('#scoreBowler');
  if (bowlSel) { bowlSel.classList.add('border-danger'); bowlSel.focus(); }
}

function toggleFreeHit() {
  state.nextBallFreeHit = !state.nextBallFreeHit;
  showAlert(state.nextBallFreeHit ? 'Free Hit is ON for the next ball.' : 'Free Hit turned off.', state.nextBallFreeHit ? 'warning' : 'success');
  renderScoring();
}

function restoreScoreSelections() {
  const s = state.scoreSelections || {};
  if (s.striker && qs('#scoreStriker')) qs('#scoreStriker').value = String(s.striker);
  if (s.nonStriker && qs('#scoreNonStriker')) qs('#scoreNonStriker').value = String(s.nonStriker);
  if (s.bowler && qs('#scoreBowler')) qs('#scoreBowler').value = String(s.bowler);

  // Auto-select sensible defaults if nothing selected (makes manual scoring "just work")
  const strikerSel = qs('#scoreStriker');
  const nonSel = qs('#scoreNonStriker');
  const bowlSel = qs('#scoreBowler');
  if (strikerSel && !strikerSel.value && strikerSel.options.length > 1) strikerSel.value = strikerSel.options[1].value;
  if (nonSel && !nonSel.value && nonSel.options.length > 2) nonSel.value = nonSel.options[2].value;
  // Do NOT auto-select bowler if an over just completed; force user to choose next bowler.
  if (!state.forceNewBowler) {
    if (bowlSel && !bowlSel.value && bowlSel.options.length > 1) bowlSel.value = bowlSel.options[1].value;
  } else if (bowlSel) {
    bowlSel.value = '';
  }

  // If wicket fell, clear the dismissed batsman slot so admin selects a new batsman.
  if (state.forceNewBatter === 'striker' && strikerSel) strikerSel.value = '';
  if (state.forceNewBatter === 'non_striker' && nonSel) nonSel.value = '';

  // Keep selections in sync when user changes dropdowns
  [strikerSel, nonSel, bowlSel].forEach(sel => {
    if (sel && !sel._bclBound) {
      sel._bclBound = true;
      sel.addEventListener('change', () => {
        if (sel.id === 'scoreBowler') {
          state.forceNewBowler = false;
          sel.classList.remove('border-danger');
        }
        if (sel.id === 'scoreStriker' && state.forceNewBatter === 'striker' && sel.value) {
          state.forceNewBatter = null;
          sel.classList.remove('border-danger');
        }
        if (sel.id === 'scoreNonStriker' && state.forceNewBatter === 'non_striker' && sel.value) {
          state.forceNewBatter = null;
          sel.classList.remove('border-danger');
        }
        saveScoreSelections();
      });
    }
  });
  saveScoreSelections();

  // Reflect active over rule from server (persists across refresh/rebuild)
  const rule = state.scoreData?.active_over_rule;
  if (rule && rule.mode) {
    const mode = String(rule.mode).toUpperCase();
    const label = mode === 'POWER_OVER' ? 'Power Over'
      : (mode === 'MAGIC_OVER' ? 'Magic Over'
      : (mode === 'TARGET_HOUR' ? `Target Over (${rule.target_runs || 0} runs)` : 'Normal over'));
    state.activeOverRuleLabel = `${label} (active this over)`;
    const modeSel = qs('#specialOverMode');
    if (modeSel) modeSel.value = mode;
    const t = qs('#targetOverRuns');
    if (t && mode === 'TARGET_HOUR') t.value = rule.target_runs || '';
  } else {
    state.activeOverRuleLabel = 'Normal over';
  }
  const badge = qs('#activeOverRuleBadge');
  if (badge) badge.textContent = state.activeOverRuleLabel || 'Normal over';

  if (state.forceNewBatter === 'striker' && strikerSel) {
    strikerSel.classList.add('border-danger');
    strikerSel.focus();
    showAlert('Wicket recorded. Select a new striker (new batsman).', 'warning');
  } else if (state.forceNewBatter === 'non_striker' && nonSel) {
    nonSel.classList.add('border-danger');
    nonSel.focus();
    showAlert('Wicket recorded. Select a new non-striker (new batsman).', 'warning');
  }

  if (state.forceNewBowler && bowlSel) {
    bowlSel.classList.add('border-danger');
    // focus bowler after wicket prompt only when wicket prompt is not active
    if (!state.forceNewBatter) {
      bowlSel.focus();
      // Popup as requested so it's unmistakable
      setTimeout(() => {
        alert('Over completed (6 legal balls). Please select a NEW bowler to start the next over.');
        // Force an actual picker prompt flow if possible
        const next = prompt('Enter NEXT bowler name exactly as shown in bowler list (or cancel and choose from dropdown):', '');
        if (next !== null) {
          const val = next.trim().toLowerCase();
          const opts = Array.from(bowlSel.options);
          const match = opts.find(o => o.text.toLowerCase().includes(val) && o.value);
          if (match) {
            bowlSel.value = match.value;
            state.forceNewBowler = false;
            state.lastOverBowlerId = null;
            bowlSel.classList.remove('border-danger');
            saveScoreSelections();
            showAlert(`New bowler selected: ${match.text}.`, 'success');
          } else {
            bowlSel.focus();
            showAlert('Bowler not matched. Please select from the bowler dropdown.', 'warning');
          }
        } else {
          bowlSel.focus();
        }
      }, 50);
    } else {
      showAlert('Over completed (6 legal balls). Select a new bowler to continue.', 'warning');
    }
  }
}

function shouldSwapStrikeForDelivery(payload) {
  if (!payload) return false;
  // Bye/leg-bye: odd runs mean batters crossed
  if (payload.extra_type === 'bye' || payload.extra_type === 'legbye') {
    return ((parseInt(payload.extra_runs || 0, 10)) % 2) === 1;
  }
  // Normal / no-ball: odd runs off bat mean strike changes
  if (payload.extra_type === 'none' || payload.extra_type === 'noball') {
    return ((parseInt(payload.runs_off_bat || 0, 10)) % 2) === 1;
  }
  return false;
}

async function postDelivery(payload) {
  const { m } = getScoreContext();
  saveScoreSelections();
  try {
    // Apply free-hit flag for this ball (manual toggle or auto after no-ball)
    payload.is_free_hit = !!state.nextBallFreeHit || !!payload.is_free_hit;
    const res = await adminFetch(`/api/admin/matches/${m.id}/deliveries`, { method: 'POST', body: JSON.stringify(payload) });
    // Force new bowler selection after every completed over (6 legal balls)
    state.forceNewBowler = !!(res && res.over_completed);
    if (state.forceNewBowler) {
      state.lastOverBowlerId = (state.scoreSelections && state.scoreSelections.bowler) ? String(state.scoreSelections.bowler) : null;
    }

    // Determine wicket replacement slot before any strike swap
    let newBatterSlot = null;
    if (payload.is_wicket) {
      const sel = state.scoreSelections || {};
      if (payload.dismissed_player_id && sel.nonStriker && payload.dismissed_player_id === sel.nonStriker) {
        newBatterSlot = 'non_striker';
      } else {
        newBatterSlot = 'striker';
      }
    }

    // Auto swap strike on odd runs, and also swap on over completion (end of over).
    // XOR: odd run on last ball => net no swap; even run on last ball => swap.
    const swapRuns = shouldSwapStrikeForDelivery(payload);
    const swapOver = !!(res && res.over_completed);
    const doSwap = (swapRuns !== swapOver);
    if (doSwap && state.scoreSelections?.striker && state.scoreSelections?.nonStriker) {
      const tmp = state.scoreSelections.striker;
      state.scoreSelections.striker = state.scoreSelections.nonStriker;
      state.scoreSelections.nonStriker = tmp;
      if (newBatterSlot === 'striker') newBatterSlot = 'non_striker';
      else if (newBatterSlot === 'non_striker') newBatterSlot = 'striker';
    }

    if (newBatterSlot) state.forceNewBatter = newBatterSlot;

    // Auto free-hit next ball after a no-ball (basic local rule)
    if (payload.extra_type === 'noball') {
      state.nextBallFreeHit = true;
    } else {
      // consume manual/auto free-hit after the delivery
      state.nextBallFreeHit = false;
    }

    const msg = (res && res.over_completed)
      ? 'Over completed (6 legal balls). Select a new bowler.'
      : (payload.is_wicket ? 'Wicket recorded. Select the new batsman.' : (payload.extra_type === 'noball' ? 'No-ball recorded. Next ball is Free Hit.' : 'Score updated.'));
    const type = (res && res.over_completed) || payload.is_wicket || payload.extra_type === 'noball' ? 'warning' : 'success';
    showAlert(msg, type);
    await loadScoreMatch(m.id);
  } catch (e) { showAlert(e.message, 'danger'); }
}

function ensureBowlerSelectedForNewOver() {
  if (state.forceNewBowler) {
    const bowler = qs('#scoreBowler')?.value;
    if (!bowler) {
      const bowlSel = qs('#scoreBowler');
      if (bowlSel) { bowlSel.classList.add('border-danger'); bowlSel.focus(); }
      alert('Over completed (6 legal balls). Please select a NEW bowler before starting the next over.');
      showAlert('Over completed (6 legal balls). Please select a new bowler before scoring the next ball.', 'warning');
      return false;
    }
    // Prevent same bowler continuing immediately after over completion
    if (state.lastOverBowlerId && String(bowler) === String(state.lastOverBowlerId)) {
      const bowlSel = qs('#scoreBowler');
      if (bowlSel) { bowlSel.classList.add('border-danger'); bowlSel.focus(); }
      alert('Please select a DIFFERENT bowler for the new over.');
      showAlert('Select a different bowler for the new over.', 'warning');
      return false;
    }
    state.forceNewBowler = false;
    state.lastOverBowlerId = null;
  }
  return true;
}

function ensureBatterSelectedAfterWicket() {
  if (state.forceNewBatter === 'striker') {
    const v = qs('#scoreStriker')?.value;
    if (!v) {
      const el = qs('#scoreStriker');
      if (el) { el.classList.add('border-danger'); el.focus(); }
      alert('Wicket fell. Please select a NEW striker (new batsman) before scoring the next ball.');
      showAlert('Select new striker (new batsman) before next ball.', 'warning');
      return false;
    }
    state.forceNewBatter = null;
  }
  if (state.forceNewBatter === 'non_striker') {
    const v = qs('#scoreNonStriker')?.value;
    if (!v) {
      const el = qs('#scoreNonStriker');
      if (el) { el.classList.add('border-danger'); el.focus(); }
      alert('Wicket fell. Please select a NEW non-striker (new batsman) before scoring the next ball.');
      showAlert('Select new non-striker (new batsman) before next ball.', 'warning');
      return false;
    }
    state.forceNewBatter = null;
  }
  return true;
}

async function scoreRun(runs) {
  const { m } = getScoreContext();
  const { striker, nonStriker, bowler } = selectedPlayers();
  if (!striker || !bowler) { showAlert('Select striker and bowler first (top of scoring panel).', 'warning'); return; }
  if (!ensureBatterSelectedAfterWicket()) return;
  if (!ensureBowlerSelectedForNewOver()) return;
  await postDelivery({
    innings_no: m.current_innings_no,
    batsman_id: striker,
    non_striker_id: nonStriker,
    bowler_id: bowler,
    runs_off_bat: runs,
    extra_type: 'none',
    extra_runs: 0,
    is_wicket: false
  });
}

async function scoreRunWithWicket(runs) {
  const { m } = getScoreContext();
  const { striker, nonStriker, bowler } = selectedPlayers();
  if (!striker || !bowler) { showAlert('Select striker and bowler first (top of scoring panel).', 'warning'); return; }
  if (!ensureBatterSelectedAfterWicket()) return;
  if (!ensureBowlerSelectedForNewOver()) return;

  // No popups: use selected wicket type and default dismissed batsman to striker.
  const wicketType = getSelectedWicketType('run out');
  const dismissed = striker || nonStriker;
  if (!dismissed) { showAlert('Select striker/non-striker first.', 'warning'); return; }
  state.pendingNewBatterSlot = striker ? 'striker' : 'non_striker';

  await postDelivery({
    innings_no: m.current_innings_no,
    batsman_id: striker,
    non_striker_id: nonStriker,
    bowler_id: bowler,
    runs_off_bat: runs,
    extra_type: 'none',
    extra_runs: 0,
    is_wicket: true,
    wicket_type: wicketType.toLowerCase().trim(),
    dismissed_player_id: dismissed,
    fielder_name: null
  });
}

async function scoreExtra(type) {
  const { m } = getScoreContext();
  const { striker, nonStriker, bowler } = selectedPlayers();
  if (!striker || !bowler) { showAlert('Select striker and bowler first.', 'warning'); return; }
  if (!ensureBatterSelectedAfterWicket()) return;
  if (!ensureBowlerSelectedForNewOver()) return;
  let extraRuns = 1;

  if (type === 'deadball') {
    extraRuns = 0; // not a legal ball and no runs
  }
  if (type === 'bye' || type === 'legbye') {
    const input = prompt('How many bye/leg-bye runs?', '1');
    if (input === null) return;
    extraRuns = Math.max(0, Math.min(6, parseInt(input, 10) || 0));
  }
  if (type === 'wide' || type === 'noball') {
    const input = prompt(`Extra runs on ${type} (including the penalty run)?`, '1');
    if (input === null) return;
    extraRuns = Math.max(1, Math.min(7, parseInt(input, 10) || 1));
  }

  await postDelivery({
    innings_no: m.current_innings_no,
    batsman_id: striker,
    non_striker_id: nonStriker,
    bowler_id: bowler,
    runs_off_bat: 0,
    extra_type: type,
    extra_runs: extraRuns,
    is_wicket: false
  });
}

async function promptSetOvers() {
  const { m } = getScoreContext();
  const input = prompt('How many overs for this match? (e.g. 6, 10, 20)', String(m.overs_limit || 20));
  if (input === null) return;
  const overs = Math.max(1, Math.min(90, parseInt(input, 10) || 0));
  if (!overs) { showAlert('Invalid overs value.', 'warning'); return; }
  try {
    await adminFetch(`/api/admin/matches/${m.id}`, { method: 'PATCH', body: JSON.stringify({ overs_limit: overs }) });
    showAlert(`Overs limit set to ${overs}.`);
    await loadScoreMatch(m.id);
    await loadMatches();
  } catch (e) { showAlert(e.message, 'danger'); }
}

async function clearSpecialOverUI() {
  const { m } = getScoreContext();
  try {
    await adminFetch(`/api/admin/matches/${m.id}/over-rule`, { method: 'POST', body: JSON.stringify({ mode: 'CLEAR' }) });
  } catch (e) {
    // ignore if no active innings/over start; still reset UI
  }
  state.activeOverRuleLabel = 'Normal over';
  const badge = qs('#activeOverRuleBadge');
  if (badge) badge.textContent = 'Normal over';
  const t = qs('#targetOverRuns'); if (t) t.value = '';
  showAlert('Special over cleared for current over start.', 'success');
  try { await loadScoreMatch(m.id); } catch {}
}

async function applySpecialOver() {
  const { m } = getScoreContext();
  const mode = qs('#specialOverMode')?.value;
  const targetRunsRaw = qs('#targetOverRuns')?.value;
  const payload = { mode };
  if (mode === 'TARGET_HOUR') {
    const tr = parseInt(targetRunsRaw, 10);
    if (!tr || tr < 1) { showAlert('Enter target runs for Target Over.', 'warning'); return; }
    payload.target_runs = tr;
  }
  try {
    const res = await adminFetch(`/api/admin/matches/${m.id}/over-rule`, { method: 'POST', body: JSON.stringify(payload) });
    const label = mode === 'POWER_OVER' ? 'Power Over' : (mode === 'MAGIC_OVER' ? 'Magic Over' : `Target Over (${payload.target_runs} runs)`);
    state.activeOverRuleLabel = label + ' (active this over)';
    showAlert(`${label} applied for this over.`, 'success');
    await loadScoreMatch(m.id);
  } catch (e) { showAlert(e.message, 'danger'); }
}

function getSelectedWicketType(defaultType = 'bowled') {
  const el = qs('#wicketTypeSelect');
  return (el && el.value ? el.value : defaultType).toLowerCase().trim();
}

async function scoreWicket() {
  const { m } = getScoreContext();
  const { striker, nonStriker, bowler } = selectedPlayers();
  if (!striker || !bowler) { showAlert('Select striker and bowler first.', 'warning'); return; }
  if (!ensureBatterSelectedAfterWicket()) return;
  if (!ensureBowlerSelectedForNewOver()) return;

  const who = prompt('Who is out? type "striker" or "non-striker"', 'striker');
  if (who === null) return;
  const outIsNonStriker = who.toLowerCase().includes('non');
  const dismissed = outIsNonStriker ? nonStriker : striker;
  if (!dismissed) { showAlert('Select the batsman who is out (striker/non-striker) first.', 'warning'); return; }

  const wicketType = getSelectedWicketType('bowled');
  const needsFielder = ['caught', 'run out', 'stumped', 'caught and bowled'].includes(wicketType);
  const fielder = needsFielder ? (prompt('Fielder name (optional):', '') || null) : null;

  // remember which slot needs replacement after refresh
  state.pendingNewBatterSlot = outIsNonStriker ? 'non_striker' : 'striker';

  await postDelivery({
    innings_no: m.current_innings_no,
    batsman_id: striker,
    non_striker_id: nonStriker,
    bowler_id: bowler,
    runs_off_bat: 0,
    extra_type: 'none',
    extra_runs: 0,
    is_wicket: true,
    wicket_type: wicketType,
    dismissed_player_id: dismissed,
    fielder_name: fielder
  });
}

async function scoreRunOut() {
  const { m } = getScoreContext();
  const { striker, nonStriker, bowler } = selectedPlayers();
  if (!striker || !bowler) { showAlert('Select striker and bowler first.', 'warning'); return; }
  if (!ensureBatterSelectedAfterWicket()) return;
  if (!ensureBowlerSelectedForNewOver()) return;
  const runs = prompt('Runs completed before run out?', '0');
  if (runs === null) return;
  const who = prompt('Who is out? type "striker" or "non-striker"', 'striker');
  if (who === null) return;
  const outIsNonStriker = who.toLowerCase().includes('non');
  const dismissed = outIsNonStriker ? nonStriker : striker;
  if (!dismissed) { showAlert('Select the batsman who is out (striker/non-striker) first.', 'warning'); return; }
  const fielder = prompt('Fielder name (optional):', '') || null;

  state.pendingNewBatterSlot = outIsNonStriker ? 'non_striker' : 'striker';

  await postDelivery({
    innings_no: m.current_innings_no,
    batsman_id: striker,
    non_striker_id: nonStriker,
    bowler_id: bowler,
    runs_off_bat: Math.max(0, Math.min(6, parseInt(runs, 10) || 0)),
    extra_type: 'none',
    extra_runs: 0,
    is_wicket: true,
    wicket_type: 'run out',
    dismissed_player_id: dismissed,
    fielder_name: fielder
  });
}

async function undoBall() {
  const { m } = getScoreContext();
  if (!confirm('Undo the last ball?')) return;
  try {
    await adminFetch(`/api/admin/matches/${m.id}/undo-last`, { method: 'POST' });
    showAlert('Last ball undone.');
    await loadScoreMatch(m.id);
  } catch (e) { showAlert(e.message, 'danger'); }
}

async function rebuildMatch() {
  const { m } = getScoreContext();
  if (!confirm('Rebuild innings totals and scorecards from ball-by-ball records?')) return;
  try {
    await adminFetch(`/api/admin/matches/${m.id}/rebuild`, { method: 'POST' });
    showAlert('Score rebuilt from deliveries.');
    await loadScoreMatch(m.id);
  } catch (e) { showAlert(e.message, 'danger'); }
}

async function setMatchStatus(status) {
  const { m } = getScoreContext();
  try {
    await adminFetch(`/api/admin/matches/${m.id}`, { method: 'PATCH', body: JSON.stringify({ status }) });
    showAlert(`Match marked as ${status}.`);
    await loadScoreMatch(m.id);
    await loadMatches();
  } catch (e) { showAlert(e.message, 'danger'); }
}

async function saveManualResult() {
  const { m } = getScoreContext();
  const result_text = qs('#manualResultText').value.trim();
  const payload = { result_text, is_manual_override: true };
  // If a result is declared, close the live match automatically.
  if (result_text) payload.status = 'completed';
  try {
    await adminFetch(`/api/admin/matches/${m.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
    showAlert(result_text ? 'Result saved and match marked completed.' : 'Result note saved.');
    await loadScoreMatch(m.id);
    await loadMatches();
  } catch (e) { showAlert(e.message, 'danger'); }
}

async function submitToss() {
  const { m } = getScoreContext();
  const tossWinner = parseInt(qs('#tossWinner').value, 10);
  const decision = qs('#tossDecision').value;
  // compute batting first
  let battingFirst = parseInt(qs('#battingFirst').value, 10);
  // if user left default, compute from decision
  const other = (tossWinner === m.team_a_id) ? m.team_b_id : m.team_a_id;
  // Respect explicit battingFirst select; but also make it consistent:
  // if decision bat -> tossWinner bats, if bowl -> other bats.
  battingFirst = (decision === 'bat') ? tossWinner : other;
  // sync UI select for clarity
  const bf = qs('#battingFirst'); if (bf) bf.value = String(battingFirst);
  const payload = { toss_winner_team_id: tossWinner, toss_decision: decision, batting_first_team_id: battingFirst };
  try {
    await adminFetch(`/api/admin/matches/${m.id}/toss`, { method: 'POST', body: JSON.stringify(payload) });
    showAlert('Toss saved. Scoring is ready.');
    await loadScoreMatch(m.id);
    await loadMatches();
  } catch (e) { showAlert(e.message, 'danger'); }
}

// ---------- Init / wiring ----------
document.addEventListener('DOMContentLoaded', async () => {
  const ok = await guard();
  if (!ok) return;

  qsa('#adminNav .nav-link[data-view]').forEach(a => {
    a.addEventListener('click', (e) => { e.preventDefault(); showView(a.dataset.view); });
  });

  qs('#logoutBtn').addEventListener('click', () => { clearAuth(); window.location.href = '/admin/login.html'; });
  qs('#refreshDashboardBtn').addEventListener('click', loadDashboard);
  qs('#refreshScoreBtn').addEventListener('click', () => { if (state.scoreMatchId) loadScoreMatch(state.scoreMatchId); });
  qs('#scoreMatchSelect').addEventListener('change', (e) => { const v = e.target.value; if (v) loadScoreMatch(v); });

  wireImageInput('teamLogoFile', 'teamLogoPreview', 'teamLogoFileName', 'teamLogo');
  wireImageInput('playerPhotoFile', 'playerPhotoPreview', 'playerPhotoFileName', 'playerPhoto');

  // Team form
  qs('#teamForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = qs('#teamId').value;
    try {
      let logoUrl = qs('#teamLogo').value.trim() || null;
      const logoFile = qs('#teamLogoFile').files && qs('#teamLogoFile').files[0];
      if (logoFile) {
        logoUrl = await uploadAdminImage(logoFile);
        qs('#teamLogo').value = logoUrl;
      }
      const payload = { name: qs('#teamName').value.trim(), short_name: qs('#teamShort').value.trim(), city: qs('#teamCity').value.trim() || null, logo_url: logoUrl };
      if (id) await adminFetch(`/api/admin/teams/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
      else await adminFetch('/api/admin/teams', { method: 'POST', body: JSON.stringify(payload) });
      showAlert(id ? 'Team updated.' : 'Team created.');
      resetTeamForm(); await loadTeams();
    } catch (err) { showAlert(err.message, 'danger'); }
  });
  qs('#teamFormReset').addEventListener('click', resetTeamForm);

  // Player form
  qs('#playerForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = qs('#playerId').value;
    try {
      let photoUrl = qs('#playerPhoto').value.trim() || null;
      const photoFile = qs('#playerPhotoFile').files && qs('#playerPhotoFile').files[0];
      if (photoFile) {
        photoUrl = await uploadAdminImage(photoFile);
        qs('#playerPhoto').value = photoUrl;
      }
      const payload = {
        team_id: parseInt(qs('#playerTeam').value, 10),
        name: qs('#playerName').value.trim(),
        role: qs('#playerRole').value || null,
        jersey_number: qs('#playerJersey').value ? parseInt(qs('#playerJersey').value, 10) : null,
        photo_url: photoUrl
      };
      if (id) await adminFetch(`/api/admin/players/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
      else await adminFetch('/api/admin/players', { method: 'POST', body: JSON.stringify(payload) });
      showAlert(id ? 'Player updated.' : 'Player created.');
      resetPlayerForm(); await loadPlayers();
    } catch (err) { showAlert(err.message, 'danger'); }
  });
  qs('#playerFormReset').addEventListener('click', resetPlayerForm);
  qs('#playersTeamFilter').addEventListener('change', loadPlayers);

  // Tournament form
  qs('#tournamentForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = qs('#tournamentId').value;
    const teamIds = Array.from(qs('#tTeams').selectedOptions).map(o => parseInt(o.value, 10));
    const payload = {
      name: qs('#tName').value.trim(),
      season: qs('#tSeason').value.trim() || null,
      format: qs('#tFormat').value,
      start_date: qs('#tStart').value || null,
      end_date: qs('#tEnd').value || null,
      venue: qs('#tVenue').value.trim() || null,
      status: qs('#tStatus').value,
      team_ids: teamIds
    };
    try {
      if (id) await adminFetch(`/api/admin/tournaments/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
      else await adminFetch('/api/admin/tournaments', { method: 'POST', body: JSON.stringify(payload) });
      showAlert(id ? 'Tournament updated.' : 'Tournament created.');
      resetTournamentForm(); await loadTournaments();
    } catch (err) { showAlert(err.message, 'danger'); }
  });
  qs('#tournamentFormReset').addEventListener('click', resetTournamentForm);

  // Match form
  qs('#matchForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      tournament_id: qs('#mTournament').value ? parseInt(qs('#mTournament').value, 10) : null,
      team_a_id: parseInt(qs('#mTeamA').value, 10),
      team_b_id: parseInt(qs('#mTeamB').value, 10),
      venue: qs('#mVenue').value.trim() || null,
      start_time: qs('#mStart').value ? new Date(qs('#mStart').value).toISOString() : null,
      overs_limit: parseInt(qs('#mOvers').value, 10) || 20
    };
    try {
      await adminFetch('/api/admin/matches', { method: 'POST', body: JSON.stringify(payload) });
      showAlert('Match created.');
      qs('#matchForm').reset(); qs('#mOvers').value = 20;
      await loadMatches();
    } catch (err) { showAlert(err.message, 'danger'); }
  });

  // initial load
  await loadDashboard();
});
