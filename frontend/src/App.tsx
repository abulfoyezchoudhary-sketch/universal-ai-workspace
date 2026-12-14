import React, { useEffect, useState } from 'react';
import ReactDOM from 'react-dom/client';

const AREAS = [
  'Home / Command Center',
  'AI Chat',
  'Agent Workspace',
  'Model Manager',
  'Browser Manager',
  'Computer Control',
  'Applications & Connectors',
  'Workflow Builder',
  'Creative Studio',
  'Coding Workspace',
  'Files & Assets',
  'Task Monitor',
  'Quality Review',
  'Memory & Preferences',
  'Settings & Security',
] as const;

type Area = (typeof AREAS)[number];

const API_BASE = 'http://127.0.0.1:8780';

const cardStyle: React.CSSProperties = {
  background: '#0e131b',
  border: '1px solid #1e293b',
  borderRadius: 12,
  padding: 16,
};

const inputStyle: React.CSSProperties = {
  background: '#07090d',
  border: '1px solid #334155',
  borderRadius: 8,
  color: '#edf2f7',
  padding: '8px 10px',
  fontSize: 13,
  width: '100%',
  boxSizing: 'border-box',
};

const btnPrimary: React.CSSProperties = {
  background: '#e2a856',
  color: '#07090d',
  border: 'none',
  borderRadius: 8,
  padding: '8px 14px',
  fontWeight: 700,
  fontSize: 12,
  cursor: 'pointer',
};

const btnSecondary: React.CSSProperties = {
  background: '#1e293b',
  color: '#edf2f7',
  border: '1px solid #334155',
  borderRadius: 8,
  padding: '8px 12px',
  fontWeight: 600,
  fontSize: 12,
  cursor: 'pointer',
};

const btnDanger: React.CSSProperties = {
  background: '#dc2626',
  color: '#fff',
  border: 'none',
  borderRadius: 8,
  padding: '8px 12px',
  fontWeight: 700,
  fontSize: 12,
  cursor: 'pointer',
};

export function App() {
  const [area, setArea] = useState<Area>('Home / Command Center');
  const [status, setStatus] = useState<any>(null);
  const [tasks, setTasks] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [profiles, setProfiles] = useState<any[]>([]);
  const [tools, setTools] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [projects, setProjects] = useState<any[]>([]);
  const [prefs, setPrefs] = useState<any>(null);
  const [notice, setNotice] = useState<{ kind: 'info' | 'ok' | 'err'; text: string } | null>(null);

  // Autonomous Goal Runner state
  const [autoGoal, setAutoGoal] = useState('Open http://127.0.0.1:8780/test-portal and capture a verified report');
  const [autoBusy, setAutoBusy] = useState(false);

  // AI Chat state
  const [chatProvider, setChatProvider] = useState('local_deterministic');
  const [chatModel, setChatModel] = useState('deterministic-planner-v1');
  const [chatInput, setChatInput] = useState('');
  const [chatBusy, setChatBusy] = useState(false);
  const [chatMessages, setChatMessages] = useState<{ role: string; content: string }[]>([
    {
      role: 'assistant',
      content:
        'Workspace AI Chat is ready. Choose a provider (Local Ollama, Groq, OpenRouter, or Offline Deterministic) and type a prompt below.',
    },
  ]);

  // Model Vault state
  const [secretRef, setSecretRef] = useState('provider.groq.api_key');
  const [secretVal, setSecretVal] = useState('');

  // Browser Manager state
  const [newProfileId, setNewProfileId] = useState('chrome_main');
  const [newProfileLabel, setNewProfileLabel] = useState('My Chrome Automation Profile');
  const [newProfileDomains, setNewProfileDomains] = useState('127.0.0.1, localhost, google.com, youtube.com');
  const [navProfileId, setNavProfileId] = useState('chrome_main');
  const [navUrl, setNavUrl] = useState('http://127.0.0.1:8780/test-portal');
  const [browserResult, setBrowserResult] = useState<any>(null);

  // Computer Control state
  const [customExePath, setCustomExePath] = useState('C:\\Windows\\notepad.exe');
  const [customExeArgs, setCustomExeArgs] = useState('');

  // Agent / Workflow Planner state
  const [planTitle, setPlanTitle] = useState('Permitted Portal Verification Run');
  const [planObjective, setPlanObjective] = useState('Run permitted test portal workflow and produce a verified local report');
  const [planProfileId, setPlanProfileId] = useState('chrome_main');
  const [planPortalUrl, setPlanPortalUrl] = useState('http://127.0.0.1:8780/test-portal');
  const [interruptText, setInterruptText] = useState('Update objective and re-verify output');

  // Creative Studio (FFmpeg) state
  const [mediaPath, setMediaPath] = useState('');
  const [mediaProbeResult, setMediaProbeResult] = useState<any>(null);

  // Coding Workspace state
  const [currentSubdir, setCurrentSubdir] = useState('');
  const [fileItems, setFileItems] = useState<any[]>([]);
  const [selectedFile, setSelectedFile] = useState<{ path: string; content: string } | null>(null);

  function showNotice(kind: 'info' | 'ok' | 'err', text: string) {
    setNotice({ kind, text });
  }

  async function apiFetch(path: string, options?: RequestInit) {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `HTTP ${res.status}`);
    }
    return data;
  }

  async function refresh() {
    try {
      const [s, t, a, p, tl, ag, pr, pf] = await Promise.all([
        apiFetch('/api/system/status'),
        apiFetch('/api/tasks'),
        apiFetch('/api/audit'),
        apiFetch('/api/browsers/profiles'),
        apiFetch('/api/tools'),
        apiFetch('/api/agents'),
        apiFetch('/api/projects'),
        apiFetch('/api/preferences'),
      ]);
      setStatus(s);
      setTasks(t.tasks || []);
      setAudit(a.events || []);
      setProfiles(p.profiles || []);
      setTools(tl.tools || []);
      setAgents(ag.agents || []);
      setProjects(pr.projects || []);
      setPrefs((prev: any) => prev || pf);
      if ((p.profiles || []).length > 0 && !p.profiles.some((x: any) => x.profile_id === navProfileId)) {
        setNavProfileId(p.profiles[0].profile_id);
        setPlanProfileId(p.profiles[0].profile_id);
      }
    } catch {
      setStatus(null);
    }
  }

  async function loadFiles(subdir = '') {
    try {
      const data = await apiFetch(`/api/files/list?subdir=${encodeURIComponent(subdir)}`);
      setCurrentSubdir(subdir);
      setFileItems(data.items || []);
    } catch (e: any) {
      showNotice('err', `Could not list files: ${e.message}`);
    }
  }

  async function openFile(relPath: string) {
    try {
      const data = await apiFetch(`/api/files/read?path=${encodeURIComponent(relPath)}`);
      setSelectedFile({ path: data.path, content: data.content });
    } catch (e: any) {
      showNotice('err', `Could not read file: ${e.message}`);
    }
  }

  useEffect(() => {
    refresh();
    loadFiles('');
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, []);

  async function triggerEmergencyStop() {
    try {
      await apiFetch('/api/emergency-stop', { method: 'POST' });
      showNotice('err', 'EMERGENCY STOP ACTIVATED — all active browser and desktop automation halted.');
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function clearEmergencyStop() {
    try {
      await apiFetch('/api/emergency-stop/clear', { method: 'POST' });
      showNotice('ok', 'Emergency stop cleared. Automation ready.');
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function runAutonomousGoal() {
    if (!autoGoal.trim() || autoBusy) return;
    setAutoBusy(true);
    try {
      const res = await apiFetch('/api/agent/run-goal', {
        method: 'POST',
        body: JSON.stringify({ goal: autoGoal.trim(), auto_approve: true, headless: false }),
      });
      showNotice('ok', `Autonomous goal finished (${res.task.state}) — ${res.task.nodes.length} steps verified.`);
      setArea('Task Monitor');
      refresh();
    } catch (e: any) {
      showNotice('err', `Autonomous run failed: ${e.message}`);
    } finally {
      setAutoBusy(false);
    }
  }

  async function sendChat() {
    if (!chatInput.trim() || chatBusy) return;
    const nextMsgs = [...chatMessages, { role: 'user', content: chatInput.trim() }];
    setChatMessages(nextMsgs);
    setChatInput('');
    setChatBusy(true);
    try {
      const data = await apiFetch('/api/chat', {
        method: 'POST',
        body: JSON.stringify({
          provider_id: chatProvider,
          model: chatModel,
          messages: nextMsgs,
        }),
      });
      setChatMessages([...nextMsgs, { role: 'assistant', content: data.reply }]);
    } catch (e: any) {
      setChatMessages([...nextMsgs, { role: 'assistant', content: `Error: ${e.message}` }]);
    } finally {
      setChatBusy(false);
      refresh();
    }
  }

  async function saveSecretKey() {
    if (!secretRef.trim() || !secretVal.trim()) {
      showNotice('err', 'Enter both a secret key reference and value.');
      return;
    }
    try {
      await apiFetch('/api/secrets', {
        method: 'POST',
        body: JSON.stringify({ ref: secretRef.trim(), value: secretVal.trim() }),
      });
      setSecretVal('');
      showNotice('ok', `Encrypted secret saved to local vault under "${secretRef}".`);
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function createBrowserProfile() {
    try {
      const domains = newProfileDomains
        .split(',')
        .map((d) => d.trim())
        .filter(Boolean);
      const bType = status?.installed_browsers?.[0]?.browser_type || 'chrome';
      const prof = await apiFetch('/api/browsers/profiles', {
        method: 'POST',
        body: JSON.stringify({
          profile_id: newProfileId.trim(),
          browser_type: bType,
          user_label: newProfileLabel.trim(),
          allowed_domains: domains,
        }),
      });
      setNavProfileId(prof.profile_id);
      setPlanProfileId(prof.profile_id);
      showNotice('ok', `Created isolated browser profile "${prof.profile_id}".`);
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function launchBrowserProfile(profileId: string, headless: boolean) {
    try {
      const res = await apiFetch(`/api/browsers/profiles/${encodeURIComponent(profileId)}/launch?headless=${headless}`, {
        method: 'POST',
      });
      showNotice('ok', `Launched ${res.browser_type} (${headless ? 'headless' : 'visible window'}) on CDP port ${res.cdp_port || 'active'}.`);
      refresh();
    } catch (e: any) {
      showNotice('err', `Launch failed: ${e.message}`);
    }
  }

  async function navigateProfile() {
    try {
      const res = await apiFetch(`/api/browsers/profiles/${encodeURIComponent(navProfileId)}/navigate`, {
        method: 'POST',
        body: JSON.stringify({ url: navUrl.trim() }),
      });
      setBrowserResult(res);
      showNotice('ok', `Navigated "${navProfileId}" to ${navUrl}`);
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function observeProfile() {
    try {
      const res = await apiFetch(`/api/browsers/profiles/${encodeURIComponent(navProfileId)}/observe`, { method: 'POST' });
      setBrowserResult(res);
      showNotice('ok', `Observed page on "${navProfileId}".`);
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function screenshotProfile() {
    try {
      const res = await apiFetch(`/api/browsers/profiles/${encodeURIComponent(navProfileId)}/screenshot`, { method: 'POST' });
      setBrowserResult(res);
      showNotice('ok', `Saved screenshot (${res.size_bytes} bytes) at ${res.screenshot_path}`);
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function launchApp(applicationId?: string, executablePath?: string) {
    try {
      const args = customExeArgs.trim() ? customExeArgs.trim().split(/\s+/) : [];
      const res = await apiFetch('/api/desktop/launch', {
        method: 'POST',
        body: JSON.stringify({
          application_id: applicationId || null,
          executable_path: executablePath || null,
          args,
        }),
      });
      showNotice('ok', `Launched app (PID ${res.pid || 'ok'}). Use EMERGENCY STOP anytime to halt controlled apps.`);
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function planVerticalSlice() {
    try {
      const res = await apiFetch('/api/tasks/plan-vertical-slice', {
        method: 'POST',
        body: JSON.stringify({
          project_title: planTitle,
          objective: planObjective,
          profile_id: planProfileId,
          portal_url: planPortalUrl,
        }),
      });
      showNotice('ok', `Planned task "${res.task.task_id}" (${res.task.nodes.length} steps). Go to Task Monitor or click Approve & Run below.`);
      setArea('Task Monitor');
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function taskAction(taskId: string, action: 'approve' | 'pause' | 'resume' | 'cancel' | 'interrupt') {
    try {
      const opts: RequestInit =
        action === 'interrupt'
          ? { method: 'POST', body: JSON.stringify({ revised_instruction: interruptText }) }
          : { method: 'POST' };
      await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}/${action}`, opts);
      showNotice('ok', `Task ${taskId}: ${action} executed.`);
      refresh();
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function probeMedia() {
    if (!mediaPath.trim()) {
      showNotice('err', 'Paste a full path to a local video or audio file first.');
      return;
    }
    try {
      const res = await apiFetch('/api/media/probe', {
        method: 'POST',
        body: JSON.stringify({ media_path: mediaPath.trim() }),
      });
      setMediaProbeResult(res.meta);
      showNotice('ok', 'Media probed successfully via FFprobe.');
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  async function savePreferences() {
    try {
      const saved = await apiFetch('/api/preferences', {
        method: 'PUT',
        body: JSON.stringify(prefs),
      });
      setPrefs(saved);
      showNotice('ok', 'Preferences saved to local SQLite database.');
    } catch (e: any) {
      showNotice('err', e.message);
    }
  }

  function renderActiveView() {
    switch (area) {
      case 'Home / Command Center':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={{ ...cardStyle, borderColor: '#e2a856' }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: '#e2a856', marginBottom: 6 }}>
                Autonomous Goal Runner — Tell It What To Do
              </div>
              <div style={{ fontSize: 12, color: '#94a3b8', marginBottom: 10 }}>
                Type any goal (include a URL to auto-launch Chrome, observe, screenshot & verify, or describe a workspace report). It plans, executes, and verifies automatically.
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  style={inputStyle}
                  value={autoGoal}
                  onChange={(e) => setAutoGoal(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && runAutonomousGoal()}
                  placeholder="Example: Open https://example.com and save a verified report"
                />
                <button style={btnPrimary} disabled={autoBusy} onClick={runAutonomousGoal}>
                  {autoBusy ? 'Running...' : 'Run Autonomously'}
                </button>
              </div>
            </section>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
              <div style={cardStyle}>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>Detected Browsers</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#e2a856', margin: '4px 0' }}>
                  {status?.installed_browsers?.length || 0}
                </div>
                <button style={btnSecondary} onClick={() => setArea('Browser Manager')}>Open Browser Manager</button>
              </div>
              <div style={cardStyle}>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>Discovered Local Apps</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#6ee7b7', margin: '4px 0' }}>
                  {status?.discovered_apps?.length || 0}
                </div>
                <button style={btnSecondary} onClick={() => setArea('Computer Control')}>Open Computer Control</button>
              </div>
              <div style={cardStyle}>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>Tasks Tracked</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#60a5fa', margin: '4px 0' }}>
                  {tasks.length}
                </div>
                <button style={btnSecondary} onClick={() => setArea('Task Monitor')}>Open Task Monitor</button>
              </div>
              <div style={cardStyle}>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>Model Providers</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#c084fc', margin: '4px 0' }}>
                  {status?.providers?.length || 0}
                </div>
                <button style={btnSecondary} onClick={() => setArea('Model Manager')}>Configure Models</button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 14 }}>
              <section style={cardStyle}>
                <h2 style={{ fontSize: 13, marginTop: 0, color: '#e2a856' }}>Quick Actions</h2>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                  <button style={btnPrimary} onClick={() => setArea('AI Chat')}>Start AI Chat</button>
                  <button style={btnSecondary} onClick={() => setArea('Browser Manager')}>Launch Chrome Profile</button>
                  <button style={btnSecondary} onClick={() => setArea('Agent Workspace')}>Plan Autonomous Task</button>
                  <button style={btnSecondary} onClick={() => setArea('Computer Control')}>Launch Windows App</button>
                </div>
              </section>
              <section style={cardStyle}>
                <h2 style={{ fontSize: 13, marginTop: 0, color: '#6ee7b7' }}>Detected Browsers</h2>
                {(status?.installed_browsers || []).map((b: any) => (
                  <div key={b.executable_path} style={{ fontSize: 12, marginBottom: 6 }}>
                    <strong>{b.browser_type}</strong> — {b.version}
                  </div>
                ))}
                {(!status?.installed_browsers || status.installed_browsers.length === 0) && (
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>No browsers detected yet.</div>
                )}
              </section>
            </div>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 13, marginTop: 0 }}>Recent Audit Trail ({audit.length} events)</h2>
              <div style={{ maxHeight: 200, overflowY: 'auto', fontSize: 11, fontFamily: 'monospace', color: '#cbd5e1' }}>
                {audit.slice(-12).reverse().map((e: any, idx: number) => (
                  <div key={idx} style={{ marginBottom: 4 }}>
                    [{e.category}] {e.action} ({e.outcome}): {e.details}
                  </div>
                ))}
                {audit.length === 0 && <div style={{ color: '#64748b' }}>No audit events recorded yet.</div>}
              </div>
            </section>
          </div>
        );

      case 'AI Chat':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: 'calc(100vh - 130px)' }}>
            <div style={{ ...cardStyle, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
              <div style={{ flex: 1, minWidth: 180 }}>
                <label style={{ fontSize: 11, color: '#94a3b8', display: 'block', marginBottom: 4 }}>Provider</label>
                <select
                  style={inputStyle}
                  value={chatProvider}
                  onChange={(e) => {
                    const pid = e.target.value;
                    setChatProvider(pid);
                    const match = (status?.models || []).find((m: any) => m.provider_id === pid);
                    if (match) setChatModel(match.name);
                  }}
                >
                  {(status?.providers || []).map((p: any) => (
                    <option key={p.provider_id} value={p.provider_id}>
                      {p.name} ({p.status})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ flex: 1, minWidth: 180 }}>
                <label style={{ fontSize: 11, color: '#94a3b8', display: 'block', marginBottom: 4 }}>Model Name</label>
                <input style={inputStyle} value={chatModel} onChange={(e) => setChatModel(e.target.value)} />
              </div>
              <button style={{ ...btnSecondary, marginTop: 18 }} onClick={() => setArea('Model Manager')}>
                Set API Key
              </button>
            </div>

            <div style={{ ...cardStyle, flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 10 }}>
              {chatMessages.map((m, i) => (
                <div
                  key={i}
                  style={{
                    alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                    maxWidth: '80%',
                    padding: '10px 14px',
                    borderRadius: 10,
                    background: m.role === 'user' ? '#1d4ed8' : '#131a25',
                    border: '1px solid #1e293b',
                    fontSize: 13,
                    whiteSpace: 'pre-wrap',
                  }}
                >
                  <div style={{ fontSize: 10, color: '#94a3b8', marginBottom: 4, textTransform: 'uppercase' }}>{m.role}</div>
                  {m.content}
                </div>
              ))}
            </div>

            <div style={{ display: 'flex', gap: 8 }}>
              <input
                style={inputStyle}
                placeholder="Ask anything or describe a task..."
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && sendChat()}
              />
              <button style={btnPrimary} disabled={chatBusy} onClick={sendChat}>
                {chatBusy ? 'Sending...' : 'Send'}
              </button>
            </div>
          </div>
        );

      case 'Agent Workspace':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Plan & Launch Autonomous Browser Task</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Project Title</label>
                  <input style={inputStyle} value={planTitle} onChange={(e) => setPlanTitle(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Browser Profile ID</label>
                  <input style={inputStyle} value={planProfileId} onChange={(e) => setPlanProfileId(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Target Portal URL</label>
                  <input style={inputStyle} value={planPortalUrl} onChange={(e) => setPlanPortalUrl(e.target.value)} />
                </div>
              </div>
              <div style={{ marginTop: 10 }}>
                <label style={{ fontSize: 11, color: '#94a3b8' }}>Task Objective</label>
                <input style={inputStyle} value={planObjective} onChange={(e) => setPlanObjective(e.target.value)} />
              </div>
              <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
                <button style={btnPrimary} onClick={planVerticalSlice}>Create 6-Step Plan</button>
                <button style={btnSecondary} onClick={() => setArea('Browser Manager')}>Create / Launch Profile First</button>
              </div>
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#6ee7b7' }}>Registered Specialist Agents ({agents.length})</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
                {agents.map((ag: any) => (
                  <div key={ag.agent_id} style={{ background: '#07090d', border: '1px solid #1e293b', borderRadius: 8, padding: 12 }}>
                    <div style={{ fontWeight: 700, fontSize: 13, color: '#fff' }}>{ag.name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8', margin: '4px 0' }}>{ag.role}</div>
                    <div style={{ fontSize: 11, color: '#6ee7b7' }}>Scopes: {(ag.allowed_scopes || []).join(', ')}</div>
                  </div>
                ))}
              </div>
            </section>
          </div>
        );

      case 'Model Manager':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Save API Key to Encrypted Vault</h2>
              <p style={{ fontSize: 12, color: '#94a3b8', marginTop: 0 }}>
                Keys are encrypted locally with Fernet and never written into logs, prompts, or plain settings.
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: 10, alignItems: 'end' }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Secret Key Ref</label>
                  <select style={inputStyle} value={secretRef} onChange={(e) => setSecretRef(e.target.value)}>
                    <option value="provider.groq.api_key">provider.groq.api_key (Groq)</option>
                    <option value="provider.openrouter.api_key">provider.openrouter.api_key (OpenRouter)</option>
                    <option value="provider.openai.api_key">provider.openai.api_key (OpenAI)</option>
                    <option value="provider.gemini.api_key">provider.gemini.api_key (Gemini API)</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>API Key Value</label>
                  <input
                    style={inputStyle}
                    type="password"
                    placeholder="Paste API key..."
                    value={secretVal}
                    onChange={(e) => setSecretVal(e.target.value)}
                  />
                </div>
                <button style={btnPrimary} onClick={saveSecretKey}>Save Encrypted</button>
              </div>
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#6ee7b7' }}>Configured Providers</h2>
              {(status?.providers || []).map((p: any) => (
                <div key={p.provider_id} style={{ padding: '10px 0', borderBottom: '1px solid #1e293b', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{p.name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>{p.base_url} • Privacy: {p.privacy_policy}</div>
                  </div>
                  <span style={{ fontSize: 11, padding: '4px 8px', borderRadius: 6, background: '#131a25', color: p.status.includes('verified') ? '#6ee7b7' : '#fde68a' }}>
                    {p.status}
                  </span>
                </div>
              ))}
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0 }}>Model Catalog</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
                {(status?.models || []).map((m: any) => (
                  <div key={m.model_id} style={{ background: '#07090d', border: '1px solid #1e293b', borderRadius: 8, padding: 12 }}>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{m.name}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>Provider: {m.provider_id} • License: {m.license}</div>
                    <div style={{ fontSize: 11, color: '#60a5fa', marginTop: 4 }}>Context: {m.context_limit} tokens</div>
                  </div>
                ))}
              </div>
            </section>
          </div>
        );

      case 'Browser Manager':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>1. Create Isolated Automation Browser Profile</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Profile ID</label>
                  <input style={inputStyle} value={newProfileId} onChange={(e) => setNewProfileId(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Label</label>
                  <input style={inputStyle} value={newProfileLabel} onChange={(e) => setNewProfileLabel(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Allowed Domains (comma-separated)</label>
                  <input style={inputStyle} value={newProfileDomains} onChange={(e) => setNewProfileDomains(e.target.value)} />
                </div>
              </div>
              <button style={{ ...btnPrimary, marginTop: 10 }} onClick={createBrowserProfile}>Create Profile</button>
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#6ee7b7' }}>2. Saved Profiles ({profiles.length})</h2>
              {profiles.length === 0 && (
                <div style={{ fontSize: 12, color: '#94a3b8' }}>No profiles yet — click "Create Profile" above to get started.</div>
              )}
              {profiles.map((p: any) => (
                <div key={p.profile_id} style={{ padding: '10px 0', borderBottom: '1px solid #1e293b', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{p.user_label} ({p.profile_id})</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>
                      {p.browser_type} • Status: {p.status} • Allowed: {(p.allowed_domains || []).join(', ')}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button style={btnPrimary} onClick={() => launchBrowserProfile(p.profile_id, false)}>Launch Visible Chrome</button>
                    <button style={btnSecondary} onClick={() => launchBrowserProfile(p.profile_id, true)}>Launch Headless</button>
                  </div>
                </div>
              ))}
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0 }}>3. Live Browser Controls</h2>
              <div style={{ display: 'grid', gridTemplateColumns: '180px 1fr', gap: 10, marginBottom: 10 }}>
                <input style={inputStyle} value={navProfileId} onChange={(e) => setNavProfileId(e.target.value)} placeholder="Profile ID" />
                <input style={inputStyle} value={navUrl} onChange={(e) => setNavUrl(e.target.value)} placeholder="https://..." />
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button style={btnPrimary} onClick={navigateProfile}>Navigate</button>
                <button style={btnSecondary} onClick={observeProfile}>Observe DOM & Prompt-Injection Check</button>
                <button style={btnSecondary} onClick={screenshotProfile}>Capture Screenshot</button>
              </div>
              {browserResult && (
                <pre style={{ marginTop: 12, background: '#07090d', padding: 12, borderRadius: 8, fontSize: 11, overflowX: 'auto', color: '#cbd5e1' }}>
                  {JSON.stringify(browserResult, null, 2)}
                </pre>
              )}
            </section>
          </div>
        );

      case 'Computer Control':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Launch Any Local Windows Application (e.g., Effect Craft)</h2>
              <p style={{ fontSize: 12, color: '#94a3b8', marginTop: 0 }}>
                Paste the full path to any `.exe` on your PC (such as Effect Craft, Notepad, or FFmpeg). Launched processes are tracked and can be stopped immediately with Emergency Stop.
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr auto', gap: 10, alignItems: 'end' }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Executable Path (.exe)</label>
                  <input style={inputStyle} value={customExePath} onChange={(e) => setCustomExePath(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Optional Arguments</label>
                  <input style={inputStyle} value={customExeArgs} onChange={(e) => setCustomExeArgs(e.target.value)} placeholder="Optional flags" />
                </div>
                <button style={btnPrimary} onClick={() => launchApp(undefined, customExePath)}>Launch App</button>
              </div>
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#6ee7b7' }}>Auto-Discovered Applications ({status?.discovered_apps?.length || 0})</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
                {(status?.discovered_apps || []).map((app: any) => (
                  <div key={app.application_id} style={{ background: '#07090d', border: '1px solid #1e293b', borderRadius: 8, padding: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 700, fontSize: 13 }}>{app.name}</div>
                      <div style={{ fontSize: 11, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{app.executable_path}</div>
                    </div>
                    <button style={btnSecondary} onClick={() => launchApp(app.application_id)}>Launch</button>
                  </div>
                ))}
              </div>
            </section>
          </div>
        );

      case 'Applications & Connectors':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Registered Tools & Adapters ({tools.length})</h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
              {tools.map((t: any) => (
                <div key={t.tool_name} style={{ background: '#07090d', border: '1px solid #1e293b', borderRadius: 8, padding: 12 }}>
                  <div style={{ fontWeight: 700, fontSize: 13, color: '#6ee7b7' }}>{t.tool_name}</div>
                  <div style={{ fontSize: 12, color: '#cbd5e1', margin: '4px 0' }}>{t.description}</div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>
                    Adapter: {t.adapter} • Scope: {t.permission_scope} • Risk: {t.risk_level}
                  </div>
                </div>
              ))}
            </div>
          </section>
        );

      case 'Workflow Builder':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>6-Stage Verified Automation Pipeline</h2>
            <p style={{ fontSize: 12, color: '#94a3b8' }}>
              Each step runs through the Durable Task Engine with SQLite checkpoints, policy verification, and interrupt/replan support.
            </p>
            <ol style={{ fontSize: 13, lineHeight: 1.8, color: '#cbd5e1' }}>
              <li><strong>n1_navigate</strong> — Open allowed URL in isolated Chrome profile</li>
              <li><strong>n2_interact</strong> — Fill input selector & click action button (non-idempotent checkpoint)</li>
              <li><strong>n3_screenshot</strong> — Capture live PNG visual proof</li>
              <li><strong>n4_download</strong> — Download output file directly into project scope</li>
              <li><strong>n5_report</strong> — Atomically write verified Markdown report</li>
              <li><strong>n6_verify</strong> — Independent Quality Agent verifies report & artifacts</li>
            </ol>
            <button style={btnPrimary} onClick={planVerticalSlice}>Build & Queue This Workflow Now</button>
          </section>
        );

      case 'Creative Studio':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Local FFmpeg / FFprobe Media Inspector</h2>
            <p style={{ fontSize: 12, color: '#94a3b8' }}>
              Inspect video or audio files on your PC (codec, resolution, duration, bitrate) before editing or rendering.
            </p>
            <div style={{ display: 'flex', gap: 10 }}>
              <input
                style={inputStyle}
                placeholder="C:\Users\WIN10\Videos\sample.mp4"
                value={mediaPath}
                onChange={(e) => setMediaPath(e.target.value)}
              />
              <button style={btnPrimary} onClick={probeMedia}>Probe Media</button>
            </div>
            {mediaProbeResult && (
              <pre style={{ marginTop: 12, background: '#07090d', padding: 12, borderRadius: 8, fontSize: 11, overflowX: 'auto', color: '#6ee7b7' }}>
                {JSON.stringify(mediaProbeResult, null, 2)}
              </pre>
            )}
          </section>
        );

      case 'Coding Workspace':
        return (
          <div style={{ display: 'grid', gridTemplateColumns: '280px 1fr', gap: 14, height: 'calc(100vh - 130px)' }}>
            <section style={{ ...cardStyle, overflowY: 'auto' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <strong style={{ fontSize: 12, color: '#e2a856' }}>/{currentSubdir}</strong>
                {currentSubdir && (
                  <button
                    style={btnSecondary}
                    onClick={() => {
                      const parts = currentSubdir.split('/').filter(Boolean);
                      parts.pop();
                      loadFiles(parts.join('/'));
                    }}
                  >
                    Up
                  </button>
                )}
              </div>
              {fileItems.map((it: any) => (
                <div
                  key={it.path}
                  onClick={() => (it.is_dir ? loadFiles(it.path) : openFile(it.path))}
                  style={{
                    padding: '6px 8px',
                    borderRadius: 6,
                    cursor: 'pointer',
                    fontSize: 12,
                    color: it.is_dir ? '#e2a856' : '#cbd5e1',
                    background: selectedFile?.path === it.path ? '#1e293b' : 'transparent',
                  }}
                >
                  {it.is_dir ? '📁 ' : '📄 '}
                  {it.name}
                </div>
              ))}
            </section>
            <section style={{ ...cardStyle, overflowY: 'auto' }}>
              <h2 style={{ fontSize: 13, marginTop: 0, color: '#6ee7b7' }}>
                {selectedFile ? selectedFile.path : 'Select a workspace file to inspect'}
              </h2>
              <pre style={{ fontSize: 12, fontFamily: 'monospace', color: '#e2e8f0', whiteSpace: 'pre-wrap' }}>
                {selectedFile ? selectedFile.content : 'Click any file in the workspace explorer on the left.'}
              </pre>
            </section>
          </div>
        );

      case 'Files & Assets':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Workspace Projects ({projects.length})</h2>
            {projects.length === 0 && (
              <div style={{ fontSize: 12, color: '#94a3b8' }}>No projects yet. Plan a task in Agent Workspace to create a structured project folder.</div>
            )}
            {projects.map((p: any) => (
              <div key={p.project_id} style={{ padding: '10px 0', borderBottom: '1px solid #1e293b' }}>
                <div style={{ fontWeight: 700, fontSize: 13 }}>{p.title}</div>
                <div style={{ fontSize: 12, color: '#cbd5e1' }}>{p.objective}</div>
                <div style={{ fontSize: 11, color: '#64748b', fontFamily: 'monospace' }}>{p.directory}</div>
              </div>
            ))}
          </section>
        );

      case 'Task Monitor':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <section style={cardStyle}>
              <label style={{ fontSize: 11, color: '#94a3b8' }}>Interrupt & Replan Instruction (used when clicking Interrupt)</label>
              <input style={inputStyle} value={interruptText} onChange={(e) => setInterruptText(e.target.value)} />
            </section>
            {tasks.length === 0 && (
              <section style={cardStyle}>
                <div style={{ fontSize: 13, color: '#94a3b8' }}>
                  No tasks yet. Go to <strong>Agent Workspace</strong> or <strong>Workflow Builder</strong> to plan a task.
                </div>
              </section>
            )}
            {tasks.map((t: any) => (
              <section key={t.task_id} style={cardStyle}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14 }}>{t.objective}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>
                      ID: {t.task_id} • State: <strong style={{ color: '#e2a856' }}>{t.state}</strong>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    <button style={btnPrimary} onClick={() => taskAction(t.task_id, 'approve')}>Approve & Run</button>
                    <button style={btnSecondary} onClick={() => taskAction(t.task_id, 'pause')}>Pause</button>
                    <button style={btnSecondary} onClick={() => taskAction(t.task_id, 'resume')}>Resume</button>
                    <button style={btnSecondary} onClick={() => taskAction(t.task_id, 'interrupt')}>Interrupt & Replan</button>
                    <button style={btnDanger} onClick={() => taskAction(t.task_id, 'cancel')}>Cancel</button>
                  </div>
                </div>
                <div style={{ marginTop: 10, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
                  {(t.nodes || []).map((n: any) => (
                    <div key={n.node_id} style={{ background: '#07090d', border: '1px solid #1e293b', borderRadius: 8, padding: 10 }}>
                      <div style={{ fontSize: 12, fontWeight: 700 }}>{n.node_id}</div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{n.tool_name}</div>
                      <div style={{ fontSize: 11, marginTop: 4, color: n.state === 'completed' ? '#6ee7b7' : n.state === 'failed' ? '#f87171' : '#fde68a' }}>
                        {n.state}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            ))}
          </div>
        );

      case 'Quality Review':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#6ee7b7' }}>Independent Quality Checks</h2>
            <p style={{ fontSize: 12, color: '#94a3b8' }}>
              Every completed workflow runs independent report and media verification checks (`quality.verify_report` / `quality.verify_media`).
            </p>
            {tasks.filter((t) => t.nodes?.some((n: any) => n.tool_name?.startsWith('quality.'))).map((t: any) => (
              <div key={t.task_id} style={{ padding: '10px 0', borderBottom: '1px solid #1e293b' }}>
                <div style={{ fontWeight: 700, fontSize: 13 }}>{t.objective}</div>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>Task State: {t.state}</div>
              </div>
            ))}
            {tasks.length === 0 && <div style={{ fontSize: 12, color: '#64748b' }}>Run a task to view its quality verification report here.</div>}
          </section>
        );

      case 'Memory & Preferences':
        return (
          <section style={cardStyle}>
            <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>User Preferences (Saved in Local SQLite)</h2>
            {prefs ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12, maxWidth: 560 }}>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Default Output Folder</label>
                  <input
                    style={inputStyle}
                    value={prefs.default_output_root || ''}
                    onChange={(e) => setPrefs({ ...prefs, default_output_root: e.target.value })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: 11, color: '#94a3b8' }}>Preferred Browser</label>
                  <input
                    style={inputStyle}
                    value={prefs.preferred_browser || ''}
                    onChange={(e) => setPrefs({ ...prefs, preferred_browser: e.target.value })}
                  />
                </div>
                <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={Boolean(prefs.require_approval_for_high_risk)}
                    onChange={(e) => setPrefs({ ...prefs, require_approval_for_high_risk: e.target.checked })}
                  />
                  Require explicit approval before high-risk actions
                </label>
                <div>
                  <button style={btnPrimary} onClick={savePreferences}>Save Preferences</button>
                </div>
              </div>
            ) : (
              <div style={{ fontSize: 12, color: '#94a3b8' }}>Loading preferences...</div>
            )}
          </section>
        );

      case 'Settings & Security':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0, color: '#e2a856' }}>Security Controls</h2>
              <div style={{ fontSize: 12, color: '#cbd5e1', lineHeight: 1.7 }}>
                <div><strong>Workspace Root:</strong> {status?.workspace_root || 'Local'}</div>
                <div><strong>Emergency Stop State:</strong> {status?.emergency_stop ? 'ACTIVE (All automation blocked)' : 'Inactive (Ready)'}</div>
                <div><strong>Credential Storage:</strong> Fernet AES-encrypted local vault (never exposed to models or logs)</div>
              </div>
              <div style={{ marginTop: 12 }}>
                <button
                  style={status?.emergency_stop ? btnPrimary : btnDanger}
                  onClick={status?.emergency_stop ? clearEmergencyStop : triggerEmergencyStop}
                >
                  {status?.emergency_stop ? 'Clear Emergency Stop' : 'Activate Emergency Stop'}
                </button>
              </div>
            </section>

            <section style={cardStyle}>
              <h2 style={{ fontSize: 14, marginTop: 0 }}>Full Audit Trail ({audit.length} events)</h2>
              <div style={{ maxHeight: 360, overflowY: 'auto', fontSize: 11, fontFamily: 'monospace', color: '#cbd5e1' }}>
                {audit.slice().reverse().map((e: any, idx: number) => (
                  <div key={idx} style={{ marginBottom: 4 }}>
                    [{e.category}] {e.action} ({e.outcome}): {e.details}
                  </div>
                ))}
              </div>
            </section>
          </div>
        );
    }
  }

  return (
    <div style={{ display: 'flex', minHeight: '100vh', background: '#07090d', color: '#edf2f7', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <aside style={{ width: 250, borderRight: '1px solid #1e293b', padding: 14, display: 'flex', flexDirection: 'column', gap: 5 }}>
        <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 8, color: '#e2a856' }}>Universal AI Workspace</div>
        {AREAS.map((item) => (
          <button
            key={item}
            onClick={() => setArea(item)}
            style={{
              textAlign: 'left',
              padding: '7px 10px',
              borderRadius: 8,
              border: '1px solid',
              borderColor: area === item ? '#e2a856' : 'transparent',
              background: area === item ? '#131a25' : 'transparent',
              color: area === item ? '#fff' : '#94a3b8',
              fontSize: 12,
              cursor: 'pointer',
            }}
          >
            {item}
          </button>
        ))}
        <div style={{ marginTop: 'auto', paddingTop: 12, borderTop: '1px solid #1e293b' }}>
          <button
            onClick={status?.emergency_stop ? clearEmergencyStop : triggerEmergencyStop}
            style={{
              width: '100%',
              padding: '9px 12px',
              borderRadius: 8,
              border: 'none',
              background: status?.emergency_stop ? '#10b981' : '#dc2626',
              color: '#fff',
              fontWeight: 700,
              fontSize: 12,
              cursor: 'pointer',
            }}
          >
            {status?.emergency_stop ? 'Clear Emergency Stop' : 'EMERGENCY STOP'}
          </button>
        </div>
      </aside>

      <main style={{ flex: 1, padding: 24, overflowY: 'auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <h1 style={{ fontSize: 20, margin: 0 }}>{area}</h1>
          <span style={{ fontSize: 12, color: status ? '#6ee7b7' : '#f87171' }}>
            {status ? `Backend Online (v${status.version}) • ${status.tools_count} Tools • ${status.agents_count} Agents` : 'Local Backend Offline'}
          </span>
        </div>

        {notice && (
          <div
            style={{
              padding: '10px 12px',
              marginBottom: 14,
              borderRadius: 8,
              background: notice.kind === 'err' ? '#450a0a' : notice.kind === 'ok' ? '#064e3b' : '#1e293b',
              color: notice.kind === 'err' ? '#fecaca' : notice.kind === 'ok' ? '#a7f3d0' : '#fde68a',
              fontSize: 12,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}
          >
            <span>{notice.text}</span>
            <button onClick={() => setNotice(null)} style={{ background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer', fontWeight: 700 }}>
              ✕
            </button>
          </div>
        )}

        {renderActiveView()}
      </main>
    </div>
  );
}

const rootEl = document.getElementById('root');
if (rootEl) {
  ReactDOM.createRoot(rootEl).render(<App />);
}
