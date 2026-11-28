const REFRESH_MS = 5000;

const STATE_LABELS = {
  ok: "Healthy",
  warning: "Warning",
  critical: "Critical",
  unavailable: "Unavailable",
  loading: "Loading",
  error: "Offline",
};

const OVERALL_LABELS = {
  ok: "All systems nominal",
  warning: "Attention needed",
  critical: "Critical condition",
};

const SECURITY_LABELS = {
  ok: "No security patches",
  warning: "Patches available",
  unavailable: "Scan unavailable",
  loading: "Loading",
};

const CHECK_NAMES = {
  cpu: "CPU",
  ram: "Memory",
  disk: "Disk",
  cpu_temperature: "CPU temperature",
};

const elements = {
  connectionPill: document.getElementById("connection-pill"),
  connectionLabel: document.getElementById("connection-label"),
  refreshButton: document.getElementById("refresh-button"),
  overallStatus: document.getElementById("overall-status"),
  statusOrb: document.getElementById("status-orb"),
  insight: document.getElementById("insight"),
  hostname: document.getElementById("hostname"),
  uptime: document.getElementById("uptime"),
  lastUpdated: document.getElementById("last-updated"),
  cpuCores: document.getElementById("cpu-cores"),
  totalRam: document.getElementById("total-ram"),
  availableRam: document.getElementById("available-ram"),
  totalDisk: document.getElementById("total-disk"),
  freeDisk: document.getElementById("free-disk"),
  securityCard: document.getElementById("security-card"),
  securityStatus: document.getElementById("security-status"),
  securityCount: document.getElementById("security-count"),
  securityTotal: document.getElementById("security-total"),
  securityLastChecked: document.getElementById("security-last-checked"),
  securityNextCheck: document.getElementById("security-next-check"),
  securitySchedule: document.getElementById("security-schedule"),
  securityAptLists: document.getElementById("security-apt-lists"),
  securityInsight: document.getElementById("security-insight"),
  securityPackages: document.getElementById("security-packages"),
  securityError: document.getElementById("security-error"),
  scheduleBanner: document.getElementById("schedule-banner"),
  scheduleNextScan: document.getElementById("schedule-next-scan"),
  scheduleWeeklyWindow: document.getElementById("schedule-weekly-window"),
  scheduleTimezone: document.getElementById("schedule-timezone"),
};

let refreshInFlight = false;

function byId(id) {
  return document.getElementById(id);
}

function asFiniteNumber(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function formatPercent(value) {
  const number = asFiniteNumber(value);
  return number === null ? "—" : number.toFixed(number >= 10 ? 0 : 1);
}

function formatTemperature(value) {
  const number = asFiniteNumber(value);
  return number === null ? "N/A" : number.toFixed(1);
}

function formatNumber(value) {
  const number = asFiniteNumber(value);
  return number === null ? "—" : new Intl.NumberFormat().format(number);
}

function formatBytes(value) {
  const number = asFiniteNumber(value);
  if (number === null) {
    return "—";
  }

  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let scaled = Math.max(0, number);
  let unitIndex = 0;

  while (scaled >= 1024 && unitIndex < units.length - 1) {
    scaled /= 1024;
    unitIndex += 1;
  }

  const digits = scaled >= 100 || unitIndex === 0 ? 0 : scaled >= 10 ? 1 : 2;
  return `${scaled.toFixed(digits)} ${units[unitIndex]}`;
}

function formatUptime(value) {
  const seconds = asFiniteNumber(value);
  if (seconds === null) {
    return "—";
  }

  const wholeSeconds = Math.max(0, Math.floor(seconds));
  const days = Math.floor(wholeSeconds / 86_400);
  const hours = Math.floor((wholeSeconds % 86_400) / 3_600);
  const minutes = Math.floor((wholeSeconds % 3_600) / 60);

  if (days > 0) {
    return `${days}d ${hours}h ${minutes}m`;
  }
  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }
  if (minutes > 0) {
    return `${minutes}m`;
  }
  return `${wholeSeconds}s`;
}

function formatDateTime(value) {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function pluralize(count, singular, plural = `${singular}s`) {
  return `${count} ${count === 1 ? singular : plural}`;
}

function formatList(items) {
  if (items.length <= 1) {
    return items[0] || "";
  }
  if (items.length === 2) {
    return `${items[0]} and ${items[1]}`;
  }
  return `${items.slice(0, -1).join(", ")}, and ${items[items.length - 1]}`;
}

function stateLabel(state) {
  return STATE_LABELS[state] || "Unknown";
}

function setConnection(state, label) {
  elements.connectionPill.dataset.state = state;
  elements.connectionLabel.textContent = label;
}

function setText(element, value) {
  element.textContent = value;
}

function setMetric(cardId, badgeId, valueId, barId, detailId, state, valueText, percent, detailText) {
  const card = byId(cardId);
  const badge = byId(badgeId);
  const value = byId(valueId);
  const bar = byId(barId);
  const detail = byId(detailId);
  const safeState = state || "unavailable";
  const width = Math.max(0, Math.min(100, asFiniteNumber(percent) ?? 0));

  card.dataset.state = safeState;
  badge.dataset.state = safeState;
  badge.textContent = stateLabel(safeState);
  value.textContent = valueText;
  bar.style.width = `${width}%`;
  detail.textContent = detailText;
}

function setCheck(checkName, state) {
  const row = document.querySelector(`[data-check="${checkName}"] strong`);
  if (!row) {
    return;
  }
  const safeState = state || "unavailable";
  row.dataset.state = safeState;
  row.textContent = stateLabel(safeState);
}

function describeCheck(checkName, metrics) {
  switch (checkName) {
    case "cpu":
      return `CPU at ${formatPercent(metrics.cpu_percent)}%`;
    case "ram":
      return `memory at ${formatPercent(metrics.ram_percent)}%`;
    case "disk":
      return `disk at ${formatPercent(metrics.disk_percent)}%`;
    case "cpu_temperature":
      return `CPU temperature at ${formatTemperature(metrics.cpu_temperature)}°C`;
    default:
      return checkName;
  }
}

function buildInsight(health, metrics) {
  const checks = health.checks || {};
  const active = Object.entries(checks).filter(
    ([, state]) => state === "critical" || state === "warning",
  );

  if (health.status === "critical") {
    const critical = active
      .filter(([, state]) => state === "critical")
      .map(([name]) => describeCheck(name, metrics));
    return `Critical condition detected: ${formatList(critical)}. Investigate immediately and reduce load before services are affected.`;
  }

  if (health.status === "warning") {
    const warnings = active
      .filter(([, state]) => state === "warning")
      .map(([name]) => describeCheck(name, metrics));
    return `Attention: ${formatList(warnings)} above the warning threshold. The system is still serving, but this trend should be reviewed.`;
  }

  const summary = [
    `CPU ${formatPercent(metrics.cpu_percent)}%`,
    `memory ${formatPercent(metrics.ram_percent)}%`,
    `disk ${formatPercent(metrics.disk_percent)}%`,
  ];

  if (asFiniteNumber(metrics.cpu_temperature) !== null) {
    summary.push(`CPU temperature ${formatTemperature(metrics.cpu_temperature)}°C`);
  }

  const base = `All monitored resources are within safe limits (${formatList(summary)}).`;
  if (checks.cpu_temperature === "unavailable") {
    return `${base} CPU temperature is unavailable on this host, so the remaining checks are active.`;
  }
  return base;
}

function renderOverall(health, metrics) {
  const state = health.status || "error";
  elements.overallStatus.dataset.state = state;
  elements.statusOrb.dataset.state = state;
  elements.overallStatus.textContent = OVERALL_LABELS[state] || "Status unknown";
  elements.insight.textContent = buildInsight(health, metrics);
}

function renderChecks(checks) {
  for (const checkName of Object.keys(CHECK_NAMES)) {
    setCheck(checkName, checks[checkName] || "unavailable");
  }
}

function buildSecurityInsight(security) {
  if (!security) {
    return "Security scan unavailable.";
  }

  const securityCount = asFiniteNumber(security.security_patches);
  const totalCount = asFiniteNumber(security.available_patches);
  const schedule = security.schedule || {};
  const windowLabel =
    schedule.day && schedule.time ? `${schedule.day} ${schedule.time}` : "Sunday 03:00";

  if (security.status === "unavailable") {
    return `Could not read APT patch state${security.error ? `: ${security.error}` : "."}`;
  }

  if (securityCount !== null && securityCount > 0) {
    return `${pluralize(securityCount, "security patch", "security patches")} available. Plan to apply them during the weekly window (${windowLabel}).`;
  }

  if (totalCount !== null && totalCount > 0) {
    return `No security-origin patches found. ${pluralize(totalCount, "non-security upgrade")} waiting in the repository.`;
  }

  return "No security patches available. The host is current with the repository metadata.";
}

function renderSecurityPackages(packages) {
  elements.securityPackages.replaceChildren();

  if (!Array.isArray(packages) || packages.length === 0) {
    const empty = document.createElement("li");
    empty.className = "package-empty";
    empty.textContent = "No packages waiting for upgrade.";
    elements.securityPackages.append(empty);
    return;
  }

  const visiblePackages = packages.slice(0, 10);
  for (const packageInfo of visiblePackages) {
    const item = document.createElement("li");
    const name = document.createElement("strong");
    const tag = document.createElement("span");
    const origin = document.createElement("span");
    const version = document.createElement("span");

    name.textContent = packageInfo.name || "Unknown package";
    tag.className = "package-tag";
    tag.dataset.security = String(Boolean(packageInfo.security));
    tag.textContent = packageInfo.security ? "Security" : "Upgrade";
    origin.className = "package-origin";
    origin.textContent = packageInfo.origin || "Unknown origin";
    version.className = "package-version";
    version.textContent = `${packageInfo.installed || "?"} → ${packageInfo.candidate || "?"}`;

    item.append(name, tag, origin, version);
    elements.securityPackages.append(item);
  }

  if (packages.length > visiblePackages.length) {
    const more = document.createElement("li");
    more.className = "package-empty";
    more.textContent = `+ ${packages.length - visiblePackages.length} more packages`;
    elements.securityPackages.append(more);
  }
}

function renderSecurity(security) {
  const safeSecurity = security || {
    status: "unavailable",
    error: "No security data returned.",
    packages: [],
  };
  const state = safeSecurity.status || "unavailable";
  const securityCount = asFiniteNumber(safeSecurity.security_patches);
  const totalCount = asFiniteNumber(safeSecurity.available_patches);
  const schedule = safeSecurity.schedule || {};

  elements.securityCard.dataset.state = state;
  elements.securityStatus.dataset.state = state;
  elements.securityStatus.textContent = SECURITY_LABELS[state] || "Unknown";
  elements.securityCount.textContent =
    securityCount === null ? "—" : formatNumber(securityCount);
  elements.securityTotal.textContent = totalCount === null ? "—" : formatNumber(totalCount);
  elements.securityLastChecked.textContent = formatDateTime(safeSecurity.last_checked);
  elements.securityNextCheck.textContent = formatDateTime(safeSecurity.next_check);
  elements.securitySchedule.textContent =
    schedule.day && schedule.time ? `${schedule.day} ${schedule.time}` : "Sunday 03:00";
  elements.securityAptLists.textContent = formatDateTime(safeSecurity.apt_lists_updated);
  elements.securityInsight.textContent = buildSecurityInsight(safeSecurity);
  elements.securityError.hidden = !safeSecurity.error;
  elements.securityError.textContent = safeSecurity.error || "";
  renderSecurityPackages(safeSecurity.packages);

  elements.scheduleBanner.dataset.state = state;
  elements.scheduleNextScan.textContent = formatDateTime(safeSecurity.next_check);
  elements.scheduleWeeklyWindow.textContent =
    schedule.day && schedule.time ? `${schedule.day} ${schedule.time}` : "Sunday 03:00";
  elements.scheduleTimezone.textContent = schedule.timezone || "System local time";
}

function render(metrics, health, security) {
  const checks = health.checks || {};
  const cpu = asFiniteNumber(metrics.cpu_percent);
  const ram = asFiniteNumber(metrics.ram_percent);
  const disk = asFiniteNumber(metrics.disk_percent);
  const temperature = asFiniteNumber(metrics.cpu_temperature);
  const totalRam = asFiniteNumber(metrics.total_ram);
  const availableRam = asFiniteNumber(metrics.available_ram);
  const totalDisk = asFiniteNumber(metrics.total_disk);
  const freeDisk = asFiniteNumber(metrics.free_disk);

  setMetric(
    "cpu-card",
    "cpu-state",
    "cpu-value",
    "cpu-bar",
    "cpu-detail",
    checks.cpu,
    formatPercent(cpu),
    cpu,
    `${formatNumber(metrics.cpu_cores)} logical cores · 100 ms sample`,
  );

  setMetric(
    "ram-card",
    "ram-state",
    "ram-value",
    "ram-bar",
    "ram-detail",
    checks.ram,
    formatPercent(ram),
    ram,
    `${formatBytes(totalRam !== null && availableRam !== null ? totalRam - availableRam : null)} used of ${formatBytes(totalRam)}`,
  );

  setMetric(
    "disk-card",
    "disk-state",
    "disk-value",
    "disk-bar",
    "disk-detail",
    checks.disk,
    formatPercent(disk),
    disk,
    `${formatBytes(totalDisk !== null && freeDisk !== null ? totalDisk - freeDisk : null)} used of ${formatBytes(totalDisk)} · ${formatBytes(freeDisk)} free`,
  );

  setMetric(
    "temperature-card",
    "temperature-state",
    "temperature-value",
    "temperature-bar",
    "temperature-detail",
    checks.cpu_temperature,
    formatTemperature(temperature),
    temperature,
    temperature === null
      ? "Sensor not exposed by this host; other checks remain active."
      : `${formatTemperature(temperature)}°C · warning above 75°C`,
  );
  byId("temperature-unit").textContent = temperature === null ? "" : "°C";

  setText(elements.hostname, metrics.hostname || "—");
  setText(elements.uptime, formatUptime(metrics.uptime));
  setText(elements.cpuCores, `${formatNumber(metrics.cpu_cores)} logical`);
  setText(elements.totalRam, formatBytes(totalRam));
  setText(elements.availableRam, formatBytes(availableRam));
  setText(elements.totalDisk, formatBytes(totalDisk));
  setText(elements.freeDisk, formatBytes(freeDisk));
  setText(
    elements.lastUpdated,
    new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }),
  );

  renderOverall(health, metrics);
  renderChecks(checks);
  renderSecurity(security);
}

function renderError(error) {
  elements.overallStatus.dataset.state = "error";
  elements.statusOrb.dataset.state = "error";
  elements.overallStatus.textContent = "Backend unreachable";
  elements.insight.textContent = `Could not load live metrics: ${error.message}. Check that the PI-AI-OS API is running and refresh the page.`;
  renderSecurity({
    status: "unavailable",
    error: error.message,
    packages: [],
  });
  setConnection("error", "Connection lost");
}

async function fetchJson(path) {
  const response = await fetch(path, {
    cache: "no-store",
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    throw new Error(`${path} returned HTTP ${response.status}`);
  }

  return response.json();
}

async function refresh() {
  if (refreshInFlight) {
    return;
  }

  refreshInFlight = true;
  elements.refreshButton.disabled = true;
  elements.refreshButton.classList.add("is-spinning");

  try {
    const securityRequest = fetchJson("/api/system/security").catch((error) => {
      console.error("PI-AI-OS security refresh failed", error);
      return {
        status: "unavailable",
        error: error.message,
        packages: [],
      };
    });
    const [metrics, health, security] = await Promise.all([
      fetchJson("/api/system"),
      fetchJson("/api/system/health"),
      securityRequest,
    ]);
    render(metrics, health, security);
    setConnection("live", "Live");
  } catch (error) {
    console.error("PI-AI-OS dashboard refresh failed", error);
    renderError(error);
  } finally {
    refreshInFlight = false;
    elements.refreshButton.disabled = false;
    elements.refreshButton.classList.remove("is-spinning");
  }
}

elements.refreshButton.addEventListener("click", refresh);

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    refresh();
  }
});

refresh();
setInterval(refresh, REFRESH_MS);
