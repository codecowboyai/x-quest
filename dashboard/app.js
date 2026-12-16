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
const compact = (value) => Number.isFinite(Number(value)) ? new Intl.NumberFormat(undefined,{notation:"compact",maximumFractionDigits:1}).format(Number(value)) : "—";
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
function relativeAge(value){
  const elapsed=Math.max(0,Math.floor((Date.now()-new Date(value).getTime())/60000));
  if(!Number.isFinite(elapsed))return '—';
  if(elapsed<1)return 'just now';
  if(elapsed<60)return `${elapsed} min ago`;
  const hours=Math.floor(elapsed/60);
  if(hours<24)return `${hours} hr ago`;
  const days=Math.floor(hours/24);
  return `${days} day${days===1?'':'s'} ago`;
}
function renderStats(data){
  const s=data.stats||{}, asof=s.asOf?new Date(s.asOf).toLocaleString():'—';
  const value=(v)=>finite(v)?fmt(v):'—';
  setText('hero-followers',s.followers==null?'—':`${compact(s.followers)} / ${s.target==null?'—':compact(s.target)}`);
  setText('hero-gain',(s.gain7d==null?'— in 7 days':`${Number(s.gain7d)>=0?'+':''}${fmt(s.gain7d)} in 7 days`)+` · as of ${asof}`);
  $('goal-fill').style.width=finite(s.followers)&&finite(s.target)&&Number(s.target)>0?`${Math.max(0,Math.min(100,Number(s.followers)/Number(s.target)*100))}%`:'0%';
  setText('goal-date',s.goalReached?'Goal reached':s.projectedDate?new Date(`${s.projectedDate}T12:00:00`).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'}):'Not enough data');
  setText('goal-date-asof',s.goalReached?'Next season can start from '+compact(s.followers)+' followers · as of '+asof:s.recalibration?.ready&&s.recalibration.atCurrentPace?'At your current pace: '+new Date(s.recalibration.atCurrentPace+'T12:00:00').toLocaleDateString()+' · as of '+asof:s.target?`Goal ${compact(s.target)} · as of ${asof}`:`No follower goal · as of ${asof}`);
  setText('reply-rate',finite(s.replyBackRate7d)?`${s.replyBackRate7d}%`:'—');setText('reply-rate-asof',`As of ${asof}`);
  setText('hero-streak',`${value(data.progress?.streak?.current)} days`);setText('best-streak',`Best ${value(data.progress?.streak?.best)} · as of ${asof}`);
  ['activity-asof','working-asof','people-asof','best-time-asof'].forEach(id=>setText(id,`As of ${asof}`));
  const act=s.activity||{}, table=$('activity-table');table.replaceChildren();
  const rows=[['Today',act.today],['Last 7 days',act.last7Days],['Since start',act.sinceStart]], cols=['Posts','Replies','Reposts / quotes'], keys=['posts','replies','repostsQuotes'];
  const tbl=document.createElement('table');tbl.className='stats-table';const head=document.createElement('tr');['Period',...cols].forEach(t=>{const th=document.createElement('th');th.textContent=t;head.append(th)});tbl.append(head);
  rows.forEach(([label,counts])=>{const tr=document.createElement('tr'),th=document.createElement('th');th.textContent=label;tr.append(th);keys.forEach(k=>{const td=document.createElement('td');td.textContent=counts?value(counts[k]):'—';tr.append(td)});tbl.append(tr)});table.append(tbl);
  const heat=$('activity-heatmap');heat.replaceChildren();(act.heatmap||[]).slice(-90).forEach(d=>{const x=document.createElement('span');x.className='heat-cell';x.dataset.level=String(Math.min(4,Number(d.count)||0));x.title=d.count==null?`${d.date}: no activity data`:`${d.date}: ${d.count} observed actions`;heat.append(x)});
  const w=s.working||{};setText('working-summary',`Views so far: ${value(w.views7d)} · Likes: ${value(w.likes7d)} · Average views per reply: ${value(w.avgViewsReply)} · per original post: ${value(w.avgViewsOriginal)}`);
  const posts=$('top-posts');posts.replaceChildren();(w.topPosts||[]).slice(0,3).forEach(p=>{const row=document.createElement('article'),a=document.createElement('a'),small=document.createElement('small');row.className='top-post';a.href=p.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=safeText(p.text||'Post text unavailable',160);small.textContent=`${value(p.views)} views so far · ${value(p.likes)} likes`;row.append(a,small);posts.append(row)});
  const people=$('people-list');people.replaceChildren();(s.people||[]).slice(0,5).forEach(p=>{const li=document.createElement('li');li.textContent=`${safeText(p.handle,32)} · ${fmt(p.count)}`;people.append(li)});if(!(s.people||[]).length){const li=document.createElement('li');li.textContent='—';people.append(li)}
  setText('best-time',s.bestTimeReady&&s.bestTime?`Most observed activity: ${s.bestTime}`:'Not enough data yet');
  const early=s.todaySignals||{}, earlyValue=(v)=>finite(v)?fmt(v):'—';
  setText('early-signals-asof',`As of ${early.asOf?new Date(early.asOf).toLocaleString():'—'}`);
  setText('early-signals-values',`Views so far on replies: ${earlyValue(early.viewsOnReplies)} · posts: ${earlyValue(early.viewsOnPosts)} · Reply-backs: ${earlyValue(early.replyBacks)}`);
  const u=data.usage||{}, usage=$('usage-stats');usage.replaceChildren();
  setText('usage-asof',u.asOf?`As of ${new Date(u.asOf).toLocaleString()}`:'As of —');
  [['X Quest reads today',`${value(u.todayCount)} / ${value(u.dailyBudget)}`],['Account reads left today / 1,000',`${value(u.readsLeftToday)} / 1,000`],['Reads left this minute',value(u.readsLeftMinute)],['Rate-limit errors today',value(u.rateLimitErrorsToday)],['Cost','$0 (free built-in reads)']].forEach(([label,val])=>{const p=document.createElement('p');p.textContent=`${label}: ${val}`;usage.append(p)});
}
function render(data) {
  if (!data || data.schemaVersion !== 1)
    throw new Error("Unsupported dashboard payload.");
  document.body.dataset.theme =
    ["knight","pirate","meme"].includes(data.player?.theme) ? data.player.theme : "knight";
  setText('freshness',data.sync?.lastSuccessfulAt?`Last synced ${relativeAge(data.sync.lastSuccessfulAt)} · say “sync” to refresh`:'Not synced · say “sync” to refresh');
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
  renderStats(data);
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
  const trend = $("trend-chart"),
    allPoints = data.stats?.trend || data.followerTrend || [],
    range=$('trend-toggle')?.value || '30',
    points = range==='all' ? allPoints : allPoints.slice(-30),
    values = points.map((p) => p.followers).filter(finite),
    min = values.length ? Math.min(...values) : 0,
    max = values.length ? Math.max(...values) : 0;
  setText(
    "trend-range",
    values.length
      ? `Observed range · ${fmt(min)}–${fmt(max)} followers · as of ${data.stats?.asOf?new Date(data.stats.asOf).toLocaleString():'—'}`
      : "Observed range · awaiting snapshots",
  );
  trend.replaceChildren();
  if(points.some(p=>finite(p.followers))){
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox',`0 0 ${Math.max(600,points.length*24)} 180`);svg.setAttribute('role','img');svg.setAttribute('aria-label','Follower counts over time');
    const valid=points.map((p,i)=>finite(p.followers)?{p,i}:null).filter(Boolean), w=Math.max(600,points.length*24), pad=16;
    const xy=valid.map(({p,i})=>[pad+i*(w-2*pad)/Math.max(1,points.length-1),150-(Number(p.followers)-min)/Math.max(1,max-min)*116]);
    const line=document.createElementNS(ns,'polyline');line.setAttribute('points',xy.map(p=>p.join(',')).join(' '));line.setAttribute('class','trend-line');svg.append(line);
    valid.forEach(({p,i},j)=>{const c=document.createElementNS(ns,'circle');c.setAttribute('cx',xy[j][0]);c.setAttribute('cy',xy[j][1]);c.setAttribute('r',p.markers?.length?'6':'4');c.setAttribute('class','trend-point');const title=document.createElementNS(ns,'title');title.textContent=`${fmt(p.followers)} followers · ${p.localDate}${p.markers?.length?' · '+p.markers.join(', '):''}`;c.append(title);svg.append(c);if(p.markers?.length){const mark=document.createElementNS(ns,'text');mark.setAttribute('x',xy[j][0]);mark.setAttribute('y',170);mark.setAttribute('text-anchor','middle');mark.setAttribute('class','trend-marker-label');mark.textContent=p.markers.map(x=>x==='posted'?'P':x==='rested'?'R':'B').join('');svg.append(mark);}});trend.append(svg);
  }
  setText(
    "trend-note",
    data.historyTrimmed ? "Older history trimmed to fit the dashboard payload."
      : points.length
      ? "Gaps mean no verified snapshot was available. Changes aren't attributed to quests."
      : "No follower snapshots yet; missing values are not treated as zero.",
  );
  $('trend-toggle')?.addEventListener('change',()=>render(data),{once:true});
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
  for(const node of mapNodes){const group=document.createElementNS(ns,"g"),circle=document.createElementNS(ns,"circle"),text=document.createElementNS(ns,"text");group.setAttribute("class",`map-node ${safeText(node.state,20)}`);circle.setAttribute("cx",node.x);circle.setAttribute("cy",node.y);circle.setAttribute("r","42");text.setAttribute("x",node.x);text.setAttribute("y",node.y+6);text.setAttribute("text-anchor","middle");text.textContent=node.state==="cleared"?"✓":node.state==="current"?"▲":node.state==="boss-active"?"⚔":"🔒";group.append(circle,text);const label=document.createElementNS(ns,"text");label.setAttribute("x",node.x);label.setAttribute("y",node.y+68);label.setAttribute("text-anchor","middle");label.setAttribute("class","map-label");const labelNum=Number(node.label);label.textContent=`L${node.level} · ${Number.isFinite(labelNum)?compact(labelNum):safeText(node.label,70)}`;group.append(label);if(node.state==="boss-active"&&finite(mapData.bossHp)){const bar=document.createElementNS(ns,"rect");bar.setAttribute("x",node.x-50);bar.setAttribute("y",node.y+42);bar.setAttribute("width",Math.max(0,100*Number(mapData.bossHp)/(Number(data.progress?.boss?.maxHp)||1)));bar.setAttribute("height","8");bar.setAttribute("rx","4");bar.setAttribute("class","map-hp");group.append(bar);}svg.append(group);}
  mapRoot.append(svg);
  const share=data.shareDraft, sharePanel=$("share-tools");
  if(share&&typeof share.text==="string"){
    sharePanel.hidden=false;setText("share-text",share.text);setText("share-asof",share.createdOn?`Draft · ${safeText(share.createdOn,20)}`:"Draft");
    const image=$("share-image"), download=$("download-share");
    let imageUrl="";try{const u=new URL(share.imageUrl,location.href);if(["https:","http:","blob:"].includes(u.protocol)||(u.protocol==="data:"&&/^data:image\/(png|jpeg);base64,/i.test(share.imageUrl)))imageUrl=u.href;}catch{}
    image.hidden=!imageUrl;if(imageUrl)image.src=imageUrl;else image.removeAttribute("src");image.alt=safeText(share.alt||"X Quest progress card",300);if(imageUrl)download.href=imageUrl;else download.removeAttribute("href");download.hidden=!imageUrl;
    $("copy-share").onclick=async()=>{try{await navigator.clipboard.writeText(share.text);setText("share-asof","Copied");}catch{setText("share-asof","Select and copy the text above");}};
  }else{sharePanel.hidden=true;}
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
