const badgeIcons = {
  trailhead: "✦",
  "conversation-starter": "✉",
  "back-for-more": "↻",
  "bridge-builder": "⌁",
  "first-breakout": "✹",
  "steady-hand": "⚑",
};
const fallback = {
  schemaVersion: 1,
  localDate: "",
  player: { handle: "", strategy: "rookie", pace: "casual", theme: "knight" },
  progress: {
    level: 1,
    xp: 0,
    currentThreshold: 0,
    nextThreshold: 80,
    streak: { current: 0, status: "open" },
  },
  quests: [],
  badges: { earned: [], locked: [] },
  followerTrend: [],
  latestReport: null,
  sync: {
    coverage: "unavailable",
    lastSuccessfulAt: null,
    usedReads: 0,
    remainingReads: 12,
    hardLimit: 12,
    deferred: [],
  },
  evidence: [],
};
const $ = (id) => document.getElementById(id),
  safeText = (value, limit = 300) => String(value ?? "").slice(0, limit),
  finite = (value) =>
    value !== null && value !== undefined && Number.isFinite(Number(value)),
  fmt = (value) => Number(value).toLocaleString();
const strategyNames = {
  rookie: "Rookie",
  connector: "Connector",
  creator: "Creator",
  builder: "Builder",
};
const defaultWhy = {
  conversation: "A useful detail gives someone a real reason to keep talking.",
  relationship:
    "A thoughtful follow-up is how a reply can become a relationship.",
  creation: "One clear idea gives people something specific to react to.",
  learning:
    "Listen to how people describe the problem before sharing a solution.",
  reflection:
    "A real reply is an opening for conversation, not a number to chase.",
  helpfulness:
    "A relevant resource helps the person in front of you—not the algorithm.",
};
const defaultWin = {
  conversation: "One relevant public reply appears in today's activity.",
  relationship: "A reply to a previously encountered account is verified.",
  creation: "One original post appears in today's public activity.",
  learning: "One relevant reply appears in today's activity.",
  reflection:
    "A reply from another account is visible on an earlier post or reply.",
  helpfulness: "One resource-sharing reply appears in today's activity.",
};
function setText(id, value) {
  $(id).textContent = safeText(value);
}
function render(data) {
  if (!data || data.schemaVersion !== 1)
    throw new Error("Unsupported dashboard payload.");
  document.body.dataset.theme =
    ["knight","pirate","meme"].includes(data.player?.theme) ? data.player.theme : "knight";
  const orbit=$("level-orbit");
  if(orbit&&data.progress?.levelIconUrl){const icon=document.createElement("img");icon.src=safeText(data.progress.levelIconUrl,240);icon.alt=`Level ${safeText(data.progress.level,12)} icon`;icon.width=42;icon.height=42;orbit.replaceChildren(icon);}
  const strategy = data.player?.strategy || "rookie",
    pace = data.player?.pace || "casual",
    quests = Array.isArray(data.quests) ? data.quests.slice(0, 3) : [],
    active = quests.find((q) => q.status !== "verified") || quests[0] || null,
    done = !!active && active.status === "verified";
  setText("handle", data.player?.handle || "Player");
  setText(
    "date-label",
    data.localDate
      ? new Date(`${data.localDate}T12:00:00`)
          .toLocaleDateString(undefined, {
            weekday: "short",
            month: "short",
            day: "numeric",
          })
          .toUpperCase() + " · TODAY'S QUEST"
      : "TODAY'S QUEST",
  );
  setText("level", `LV ${data.progress?.level ?? 1}`);
  setText(
    "level-title",
    `Level ${data.progress?.level ?? 1} · ${safeText(data.progress?.levelTitle || strategyNames[strategy] || "Rookie",40)}`,
  );
  const total = Number(data.progress?.xp) || 0,
    base = Number(data.progress?.currentThreshold) || 0,
    next = data.progress?.nextThreshold,
    within = Math.max(0, total - base),
    span = finite(next) ? Math.max(1, Number(next) - base) : 0,
    percent = span ? Math.max(0, Math.min(100, (within / span) * 100)) : 100;
  $("xp-fill").style.width = `${percent}%`;
  setText(
    "xp-current",
    finite(next)
      ? `${fmt(within)} / ${fmt(span)} XP`
      : `${fmt(within)} XP · MAX`,
  );
  setText(
    "xp-caption",
    `${fmt(total)} XP total · ${finite(next) ? `${fmt(Math.max(0, Number(next) - total))} XP to next level` : "top level reached"}`,
  );
  const streak = data.progress?.streak || {};
  setText("streak", streak.current ?? 0);
  setText(
    "streak-label",
    `day streak · ${streak.status === "pending" ? "pending sync" : streak.status === "verified" ? "verified" : "in progress"}`,
  );
  const verifiedXp = quests
    .filter((q) => q.status === "verified")
    .reduce((sum, q) => sum + (Number(q.xp) || 0), 0);
  setText(
    "today-xp",
    finite(data.progress?.xpToday) ? data.progress.xpToday : verifiedXp,
  );
  const quips = {
    rookie: "The feed is vast. Your mission is mercifully small.",
    connector: "One good follow-up. No networking side quest required.",
    creator: "Post the idea. You can resist checking it every 11 seconds.",
    builder: "Curiosity first. The pitch can stay in your pocket.",
  };
  setText("run-quip", data.flavor || quips[strategy] || quips.rookie);
  if (active) {
    setText("quest-index", done ? "MISSION CLEARED" : "FIELD NOTE 01");
    setText(
      "mission-kicker",
      done ? "TODAY'S MOVE · COMPLETE" : "YOUR DAILY MOVE",
    );
    setText(
      "mission-title",
      active.title || "One good move beats ten noisy ones.",
    );
    setText(
      "mission-brief",
      active.brief || "A useful action, a clear win, then back to your day.",
    );
    setText(
      "mission-why",
      active.whyItFits || defaultWhy[active.family] || defaultWhy.conversation,
    );
    setText(
      "mission-win",
      active.winCondition ||
        defaultWin[active.family] ||
        defaultWin.conversation,
    );
    const paceLabel =
      { casual: "5–10", standard: "15–20", sprint: "25–35" }[pace] || "5–10";
    setText("mission-time", `◷ ${active.effort || paceLabel} min`);
    setText(
      "mission-xp",
      `${done ? "✓" : "+"}${Number(active.xp) || 0} ${done ? "XP EARNED" : "XP"}`,
    );
    setText(
      "mission-status",
      done
        ? "Nicely done. The algorithm can fend for itself."
        : "No engagement-goblin rituals required.",
    );
  } else {
    setText("quest-index", "NO ACTIVE QUEST");
    setText("mission-kicker", "YOU'RE ALL CAUGHT UP");
    setText("mission-title", "Your side of the internet can wait.");
    setText(
      "mission-brief",
      "Today's quests are cleared. Go enjoy your evening; the timeline will still be there tomorrow.",
    );
    setText(
      "mission-why",
      "Progress comes from useful actions, not staying online all day.",
    );
    setText("mission-win", "Already complete. Nothing else is required today.");
    setText("mission-time", "✓ ALL CLEAR");
    setText("mission-xp", "+0 XP");
    setText("mission-status", "Quest complete. Close the app with style.");
  }
  const secondary = quests.filter((q) => q !== active);
  const list = $("quest-list");
  list.replaceChildren();
  $("other-moves-section").hidden = !secondary.length;
  const history =
    secondary.length > 0 && secondary.every((q) => q.status === "verified");
  setText(
    "other-moves-eyebrow",
    history ? "ALSO CLEARED TODAY" : "IF YOU HAVE A LITTLE MORE TIME",
  );
  setText(
    "other-moves-title",
    history ? "Extra credit, already handled" : "Side quests",
  );
  setText(
    "quest-count",
    `${secondary.length} ${secondary.length === 1 ? "move" : "moves"}`,
  );
  secondary.forEach((q, index) => {
    const card = document.createElement("article");
    card.className = `quest-card ${q.status === "verified" ? "quest-complete" : ""}`;
    const mark = document.createElement("span");
    mark.className = `quest-mark${q.status === "verified" ? " done" : ""}`;
    mark.textContent = q.status === "verified" ? "✓" : "";
    mark.setAttribute(
      "aria-label",
      q.status === "verified" ? "Verified complete" : "Awaiting verification",
    );
    const body = document.createElement("div"),
      title = document.createElement("h3"),
      brief = document.createElement("p");
    title.textContent = safeText(q.title, 120);
    brief.textContent = safeText(q.brief, 260);
    body.append(title, brief);
    const meta = document.createElement("div");
    meta.className = "quest-meta";
    const step = document.createElement("span");
    step.className = "quest-step";
    step.textContent =
      q.status === "verified"
        ? "CLEARED"
        : `SIDE ${String(index + 1).padStart(2, "0")}`;
    const xp = document.createElement("span");
    xp.className = "xp-pill";
    xp.textContent = `+${Number(q.xp) || 0} XP`;
    meta.append(step, xp);
    card.append(mark, body, meta);
    list.append(card);
  });
  const coverage = safeText(data.sync?.coverage || "unavailable");
  const coverageLabel =
    {
      verified: "Synced · full read",
      partial: "Partial read",
      unavailable: "No fresh data",
    }[coverage] || "No fresh data";
  setText("coverage", coverageLabel);
  setText(
    "latest-report",
    data.latestReport ||
      "No verified activity yet. Your first sync will add a snapshot.",
  );
  const stats = data.activityStats || {},
    sc = stats.coverage || coverage,
    statRows = [
      ["Posts made", "originalPosts"],
      ["Replies sent", "repliesSent"],
      ["Replies received", "repliesReceived"],
    ],
    root = $("activity-stats");
  root.replaceChildren();
  for (const [label, key] of statRows) {
    const item = document.createElement("div");
    item.className = "activity-stat";
    const value = document.createElement("strong"),
      observed = finite(stats[key]) ? Math.max(0, Number(stats[key])) : null;
    value.textContent =
      observed === null || sc === "unavailable"
        ? "—"
        : `${sc === "partial" ? "≥ " : ""}${fmt(observed)}`;
    const caption = document.createElement("span");
    caption.textContent = label;
    item.append(value, caption);
    root.append(item);
  }
  setText(
    "activity-coverage",
    sc === "partial"
      ? "Partial read · values are minimums. Descriptive only; no XP for volume."
      : sc === "verified"
        ? "Verified daily observations · descriptive only; volume earns no XP."
        : "No activity sync yet · unknown is not zero.",
  );
  const hard = Number(data.sync?.hardLimit) || 12,
    used = Number(data.sync?.usedReads) || 0,
    remaining = finite(data.sync?.remainingReads)
      ? Number(data.sync.remainingReads)
      : Math.max(0, hard - used);
  $("budget-label").textContent = `${used} / ${hard} · ${remaining} left`;
  $("budget-fill").style.width =
    `${Math.max(0, Math.min(100, (used / hard) * 100))}%`;
  const updated = data.asOf
    ? `Page updated · ${new Date(data.asOf).toLocaleString()}`
    : "Page update time unavailable";
  setText(
    "sync-time",
    data.sync?.lastSuccessfulAt
      ? `${updated} · last X read ${new Date(data.sync.lastSuccessfulAt).toLocaleString()}`
      : updated,
  );
  const evidence = $("evidence-list");
  evidence.replaceChildren();
  for (const item of (data.evidence || []).slice(0, 10)) {
    try {
      const url = new URL(item.url);
      if (
        !["https:", "http:"].includes(url.protocol) ||
        url.username ||
        url.password
      )
        continue;
      const a = document.createElement("a");
      a.href = url.href;
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      a.textContent = safeText(item.label || "Evidence", 100);
      evidence.append(a);
    } catch {}
  }
  const audience = data.audience || {};
  $("follower-current").textContent = finite(audience.followers)
    ? fmt(audience.followers)
    : "Unknown";
  setText(
    "follower-asof",
    audience.observedAt
      ? `Observed ${new Date(audience.observedAt).toLocaleString()}`
      : "No verified snapshot yet",
  );
  const change = audience.changeSincePrevious;
  $("follower-change").textContent = finite(change)
    ? `${Number(change) > 0 ? "+" : ""}${fmt(change)}`
    : "Unknown";
  const trend = $("trend-chart"),
    points = (data.followerTrend || []).slice(-14),
    values = points.map((p) => p.followers).filter(finite),
    min = values.length ? Math.min(...values) : 0,
    max = values.length ? Math.max(...values) : 0;
  setText(
    "trend-range",
    values.length
      ? `Observed range · ${fmt(min)}–${fmt(max)} followers`
      : "Observed range · awaiting snapshots",
  );
  trend.replaceChildren();
  for (const p of points) {
    const col = document.createElement("div");
    col.className = "trend-column";
    const bar = document.createElement("span");
    if (finite(p.followers)) {
      bar.className = "trend-bar";
      bar.style.height = `${22 + ((Number(p.followers) - min) / Math.max(1, max - min)) * 52}%`;
      bar.title = `${fmt(p.followers)} followers · ${p.localDate || "date unknown"} · ${p.coverage || "coverage unknown"}`;
    } else {
      bar.className = "trend-gap";
      bar.title = "No verified snapshot";
    }
    const label = document.createElement("span");
    label.className = "trend-label";
    label.textContent = safeText((p.localDate || "").slice(5), 5);
    col.append(bar, label);
    trend.append(col);
  }
  setText(
    "trend-note",
    points.length
      ? "Gaps mean no verified snapshot was available. Changes aren't attributed to quests."
      : "No follower snapshots yet; missing values are not treated as zero.",
  );
  const earned = data.badges?.earned || [],
    locked = data.badges?.locked || [];
  setText(
    "badge-count",
    `${earned.length} / ${earned.length + locked.length} earned`,
  );
  setText(
    "collection-copy",
    earned.length
      ? `${earned.length} ${earned.length === 1 ? "milestone" : "milestones"} in your story. Keep collecting the good moments.`
      : "Your first milestone is waiting out there.",
  );
  const badges = $("badge-list");
  badges.replaceChildren();
  for (const b of [...earned, ...locked]) {
    const isEarned = earned.some((row) => row.id === b.id),
      tile = document.createElement("article");
    tile.className = `badge-tile ${isEarned ? "earned" : "locked"}`;
    const art = document.createElement("div");
    art.className = "badge-art-wrap";
    if (b.art) {
      const image = document.createElement("img");
      image.className = "badge-art";
      image.src = b.art;
      image.alt = "";
      image.loading = "lazy";
      image.onerror = () => {
        image.remove();
        const icon = document.createElement("span");
        icon.className = "badge-icon";
        icon.textContent = badgeIcons[b.id] || "◇";
        art.append(icon);
      };
      art.append(image);
    } else {
      const icon = document.createElement("span");
      icon.className = "badge-icon";
      icon.textContent = badgeIcons[b.id] || "◇";
      art.append(icon);
    }
    const rarity = document.createElement("span");
    rarity.className = `rarity rarity-${safeText(b.rarity || "common", 16)}`;
    rarity.textContent = isEarned
      ? "UNLOCKED"
      : b.availability === "unavailable"
        ? "UNAVAILABLE"
        : safeText(b.rarity || "MYSTERY", 16).toUpperCase();
    const name = document.createElement("strong");
    name.textContent = safeText(b.name, 60);
    const desc = document.createElement("small");
    desc.textContent = safeText(b.description, 120);
    tile.append(art, rarity, name, desc);
    badges.append(tile);
  }
  const mapData=data.map||{}, mapRoot=$("quest-map"), mapNodes=Array.isArray(mapData.nodes)?mapData.nodes:[];
  $("map-progress").textContent=`Level ${data.progress?.level??1} · ${safeText(mapData.dayNumber??"—",12)} days mapped`;
  $("map-caption").textContent=data.progress?.boss?.status==="active"?`${safeText(data.progress.boss.name,80)} · ${finite(data.progress.boss.hp)?fmt(data.progress.boss.hp):"—"} HP remaining`:data.progress?.boss?.status==="unavailable"?"Next boss awaits verified capability data.":"Clear the next gate to reveal more of the map.";
  mapRoot.replaceChildren();
  const ns="http://www.w3.org/2000/svg", svg=document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 1080 1350"); svg.setAttribute("role","img"); svg.setAttribute("aria-label","X Quest world map");
  if(mapData.backgroundUrl){const bg=document.createElementNS(ns,"image");bg.setAttribute("href",safeText(mapData.backgroundUrl,300));bg.setAttribute("width","1080");bg.setAttribute("height","1350");bg.setAttribute("preserveAspectRatio","xMidYMid slice");svg.append(bg);}
  const mapPoints=Array.isArray(mapData.path)?mapData.path:[];
  for(let i=0;i<mapPoints.length-1;i++){const a=mapPoints[i],b=mapPoints[i+1],target=mapNodes[i+1],line=document.createElementNS(ns,"line");line.setAttribute("x1",a[0]);line.setAttribute("y1",a[1]);line.setAttribute("x2",b[0]);line.setAttribute("y2",b[1]);line.setAttribute("class",`map-path ${["cleared","current"].includes(target?.state)?"cleared":target?.state==="boss-active"?"active":"future"}`);svg.append(line);}
  for(const node of mapNodes){const group=document.createElementNS(ns,"g"),circle=document.createElementNS(ns,"circle"),text=document.createElementNS(ns,"text");group.setAttribute("class",`map-node ${safeText(node.state,20)}`);circle.setAttribute("cx",node.x);circle.setAttribute("cy",node.y);circle.setAttribute("r","42");text.setAttribute("x",node.x);text.setAttribute("y",node.y+6);text.setAttribute("text-anchor","middle");text.textContent=node.state==="cleared"?"✓":node.state==="current"?"▲":node.state==="boss-active"?"⚔":"🔒";group.append(circle,text);const label=document.createElementNS(ns,"text");label.setAttribute("x",node.x);label.setAttribute("y",node.y+68);label.setAttribute("text-anchor","middle");label.setAttribute("class","map-label");label.textContent=`L${node.level} · ${safeText(node.label,70)}`;group.append(label);if(node.state==="boss-active"&&finite(mapData.bossHp)){const bar=document.createElementNS(ns,"rect");bar.setAttribute("x",node.x-50);bar.setAttribute("y",node.y+42);bar.setAttribute("width",Math.max(0,100*Number(mapData.bossHp)/(Number(data.progress?.boss?.maxHp)||1)));bar.setAttribute("height","8");bar.setAttribute("rx","4");bar.setAttribute("class","map-hp");group.append(bar);}svg.append(group);}
  mapRoot.append(svg);
}
async function start() {
  try {
    let data = window.X_QUEST_DATA;
    if (!data) {
      const params = new URLSearchParams(location.search),
        path = params.get("payload") || "dashboard-payload.json";
      try {
        const response = await fetch(path, { cache: "no-store" });
        if (!response.ok) throw new Error("payload unavailable");
        data = await response.json();
      } catch {
        data = fallback;
      }
    }
    render(data);
  } catch (error) {
    $("error").hidden = false;
    $("error").textContent = safeText(error.message, 200);
  }
}
start();
