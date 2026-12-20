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
  const followers=finite(s.followers)?Number(s.followers):null;
  setText('hero-followers',followers===null?'—':`${fmt(followers)} / ${finite(s.target)?fmt(s.target):'—'}`);
  const remaining=finite(followers)&&finite(s.target)?Math.max(0,Number(s.target)-followers):null;
  setText('goal-context',`Baseline ${finite(s.baseline)?fmt(s.baseline):'—'} · Goal ${finite(s.target)?fmt(s.target):'—'}${remaining===null?'':` · ${fmt(remaining)} remaining`}`);
  setText('goal-asof',`As of ${asof}`);
  const span=finite(s.target)&&finite(s.baseline)?Math.max(1,Number(s.target)-Number(s.baseline)):0;
  $('goal-fill').style.width=followers!==null&&span?`${Math.max(0,Math.min(100,(followers-Number(s.baseline))/span*100))}%`:'0%';
  const markers=$('goal-markers');markers.replaceChildren();
  (s.milestones||[]).forEach(m=>{if(!span)return;const mark=document.createElement('span');mark.className='goal-mark';mark.style.left=`${Math.max(0,Math.min(100,(Number(m)-Number(s.baseline))/span*100))}%`;markers.append(mark)});
  const activityAsOf=data.asOf?new Date(data.asOf).toLocaleString(undefined,{timeZone:data.timezone||undefined,month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}):'—';
  setText('early-signals-asof',`As of ${activityAsOf}`);
  const active=data.quests?.[0]||{},status=active.status||'target-needed';
  const copy={assigned:active.type==='original-idea'?'Original idea quest. No target is needed.':active.target&&Object.keys(active.target).length?'A conversation is selected for today’s quest.':'Quest ready. Sync to find a specific conversation.','done-pending':'Marked done · waiting for the planned verification sync.', 'self-reported':'Self-reported · waiting for verification.',verified:'Quest verified. Your progress is recorded.',rest:'Planned rest day. Your streak is protected.',missed:'A quest day was missed. Begin again when ready.',finale:'Your 30-day finale is ready.'};
  setText('early-signals-values',copy[status]||'Target needed. Sync to find a fresh conversation.');
}

function render(data) {
  if (!data || data.schemaVersion !== 1)
    throw new Error("Unsupported dashboard payload.");
  document.body.dataset.theme = "knight";
  setText('freshness',data.sync?.lastSuccessfulAt?`Last synced ${relativeAge(data.sync.lastSuccessfulAt)} · say “sync” to refresh`:'Not synced · say “sync” to refresh');
  const orbit=$("level-orbit");
  if(orbit&&/^data:image\/webp;base64,/.test(data.progress?.levelIconUrl||"")){const icon=document.createElement("img");icon.src=data.progress.levelIconUrl;icon.alt=`Level ${safeText(data.progress.level,12)} icon`;icon.width=42;icon.height=42;icon.onerror=()=>{icon.remove();orbit.textContent="✳";};orbit.replaceChildren(icon);}
  const strategy = "rookie", pace = "casual", quests = Array.isArray(data.quests) ? data.quests.slice(0, 1) : [], active = quests[0] || null, done = !!active && ["verified","rest","missed"].includes(active.status);
  setText("handle", data.player?.handle || "Player");
  setText("date-label", data.localDate ? new Date(`${data.localDate}T12:00:00`).toLocaleDateString(undefined,{weekday:"short",month:"short",day:"numeric"}).toUpperCase()+" · TODAY'S QUEST" : "TODAY'S QUEST");
  setText("level", `LV ${data.progress?.level ?? 1}`);
  setText("level-title", `Level ${data.progress?.level ?? 1} · ${safeText(data.progress?.levelTitle || "Rookie",40)}`);
  const total=Number(data.progress?.xp)||0, base=Number(data.progress?.currentThreshold)||0, next=data.progress?.nextThreshold, within=Math.max(0,total-base), span=finite(next)?Math.max(1,Number(next)-base):0, percent=span?Math.max(0,Math.min(100,within/span*100)):100;
  $("xp-fill").style.width=`${percent}%`;
  setText("xp-current",finite(next)?`${fmt(within)} / ${fmt(span)} XP`:`${fmt(within)} XP · MAX`);
  setText("xp-caption",`${fmt(total)} XP total · ${finite(next)?`${fmt(Math.max(0,Number(next)-total))} XP to next level`:"top level reached"}`);
  const streak=data.progress?.streak||{}; setText("streak",streak.current??0); setText("streak-label",`day streak · ${(streak.status||"in progress").replaceAll("-"," ")}`); setText("today-xp",finite(data.progress?.xpToday)?data.progress.xpToday:0); setText("run-quip",streak.status==="restarted"||streak.status==="provisional"?streak.explanation||"Streak status updated from verified quest history.":"One useful quest. Then back to your day.");
  if(active){
    const stateLabels={assigned:"READY WHEN YOU ARE","done-pending":"AWAITING VERIFICATION","verified":"ALL CLEAR","self-reported":"SELF-REPORTED · VERIFYING","rest":"REST DAY","missed":"QUEST MISSED","finale":"CHALLENGE FINALE","target-needed":"TARGET NEEDED"};
    setText("quest-index",done?"MISSION CLEARED":"FIELD NOTE 01"); setText("mission-kicker",done?"TODAY'S MOVE · COMPLETE":"YOUR DAILY MOVE");
    setText("mission-title",active.title||"One good move beats ten noisy ones."); setText("mission-brief",active.brief||"A useful action, a clear win, then back to your day.");
    const sourceLabels={connect:"Fresh connect post",author:"Approved author",approved_author:"Approved author",topic:"Topic candidate",follow_up:"Prior conversation","follow-up":"Prior conversation",fallback:"Fresh conversation"};
    setText("mission-why",active.reason||active.whyItFits||"A small, relevant action is easier to build on."); setText("mission-win",active.winCondition||(active.type==="original-idea"?`Post one original idea about your topic today (${active.date||data.localDate}). It must not be a reply, quote, or repost.`:"The planned sync confirms this action."));
    const target=active.target||{}, source=sourceLabels[String(target.source||"").toLowerCase()]||"", noTargetNeeded=active.type==="original-idea"||["done-pending","verified","self-reported","complete","rest","missed","finale"].includes(active.status), fallback=noTargetNeeded?"No target needed.":active.targetHiddenAfterImport?"Target hidden after import — run candidates for a new one":"Target needed. Sync to find a fresh conversation.", targetText=[source,target.authorHandle?`@${safeText(target.authorHandle.replace(/^@/,""),32)}`:target.url?"A conversation picked for today":fallback].filter(Boolean).join(" · ");
    const targetNode=$("mission-target"); targetNode.replaceChildren();
    if(typeof target.url==="string"&&/^https:\/\/x\.com\//.test(target.url)){const link=document.createElement("a");link.href=target.url;link.rel="noreferrer";link.textContent=targetText;targetNode.append(link);}else targetNode.textContent=targetText;
    if(active.angle){const angle=document.createElement("span");angle.textContent=` · Suggested angle: ${safeText(active.angle,180)}`;targetNode.append(angle);}
    const xp=finite(active.xp)?Number(active.xp):20;
    setText("mission-time",`◷ ${active.effort||"5–10"} min`); setText("mission-xp",done?`✓ ${xp} XP EARNED`:active.status==="done-pending"?`${xp} XP PENDING`:active.status==="rest"||active.status==="missed"?"NO XP":`${xp} XP ON VERIFY`); setText("mission-status",stateLabels[active.status]||"One quest, at your pace.");
  }else{setText("quest-index","NO ACTIVE QUEST");setText("mission-kicker","YOU'RE ALL CAUGHT UP");setText("mission-title","Your next useful move can wait.");setText("mission-brief","Today's quest is complete. Enjoy the rest of your day.");setText("mission-why","Progress comes from useful actions, not staying online all day.");setText("mission-win","Already complete. Nothing else is required today.");setText("mission-target","No target needed.");setText("mission-time","✓ ALL CLEAR");setText("mission-xp","0 XP");setText("mission-status","Quest complete. Close the app with style.");}
  const author=data.authorRadar||{},pending=Number(author.suggestions)||0; setText("author-count",finite(author.count)&&Number(author.count)?`${fmt(author.count)} authors`:pending?`${fmt(pending)} suggestions`:"No authors yet");
  setText("author-radar-state",author.count?`${fmt(author.count)} approved authors ready for a useful conversation.`:pending?`${fmt(pending)} suggestions waiting for approval.`:"No authors yet. Ask Grok to find authors in your niche.");
  setText("author-tiers",author.tiers?`Tier mix · ${safeText(author.tiers,100)}`:"");
  setText("author-checks",author.enabled?`Checks on · ${safeText(author.schedule||"scheduled checks")}`:"Author Radar is off. Turn it on to track fresh posts from your niche.");
  const opportunity=$("author-opportunity");if(opportunity)opportunity.hidden=true;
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
  renderStats(data);
  const budget=data.sync?.remaining||{},hard=Number(budget.cap)||12,used=Number(budget.used)||0,planned=Number(budget.pendingPlanned)||0,remaining=Math.max(0,hard-used-planned);
  $("budget-label").textContent = `${used} / ${hard} · ${remaining} left`;
  $("budget-fill").style.width =
    `${Math.max(0, Math.min(100, (used / hard) * 100))}%`;
  const usage = $("usage-stats");usage.replaceChildren();
  [["X Quest reads today",`${fmt(used)} / ${fmt(hard)}`],["Verification reserve remaining",`${fmt(budget.verificationReserveRemaining)} / 4`],["Reads planned",fmt(budget.pendingPlanned)]].forEach(([label,value])=>{const p=document.createElement("p");p.textContent=`${label}: ${value}`;usage.append(p)});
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
  const nextBadge=$('next-badge');nextBadge.replaceChildren();
  const nextBadgeData=data.badges?.next;
  if(nextBadgeData){const row=document.createElement('div');row.className='next-badge';const art=document.createElement('img');art.src=nextBadgeData.art||'';art.alt='';art.width=54;art.height=54;const copy=document.createElement('div'),title=document.createElement('strong'),detail=document.createElement('small');title.textContent=`Next badge · ${safeText(nextBadgeData.name,60)}`;detail.textContent=nextBadgeData.progress?.label||'Availability is not yet observed';copy.append(title,detail);row.append(art,copy);nextBadge.append(row);}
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
    desc.textContent = safeText(b.criteria || b.description, 120);
    tile.append(art, rarity, name, desc);
    if(b.progress){const progress=document.createElement('div');progress.className='badge-progress';const track=document.createElement('div');track.className='progress-track';const fill=document.createElement('span');fill.style.width=`${Math.max(0,Math.min(100,Number(b.progress.percent)||0))}%`;track.append(fill);const label=document.createElement('small');label.textContent=safeText(b.progress.label,100);progress.append(track,label);tile.append(progress);}
    badges.append(tile);
  }
  const mapData=data.map||{}, mapRoot=$("quest-map"), mapNodes=Array.isArray(mapData.nodes)?mapData.nodes:[];
  $("map-progress").textContent=`Day ${safeText(mapData.dayNumber??"—",12)} of 30`;
  $("map-caption").textContent="One useful quest each day. Your route stays yours.";
  mapRoot.replaceChildren();
  const ns="http://www.w3.org/2000/svg", svg=document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 1080 1350"); svg.setAttribute("role","img"); svg.setAttribute("aria-label","X Quest world map");
  if(/^data:image\/webp;base64,/.test(mapData.backgroundUrl||"")){const bg=document.createElementNS(ns,"image");bg.setAttribute("href",mapData.backgroundUrl);bg.setAttribute("width","1080");bg.setAttribute("height","1350");bg.setAttribute("preserveAspectRatio","xMidYMid slice");svg.append(bg);}
  const mapPoints=Array.isArray(mapData.path)?mapData.path:[];
  for(let i=0;i<mapPoints.length-1;i++){const a=mapPoints[i],b=mapPoints[i+1],target=mapNodes[i+1],line=document.createElementNS(ns,"line");line.setAttribute("x1",a[0]);line.setAttribute("y1",a[1]);line.setAttribute("x2",b[0]);line.setAttribute("y2",b[1]);line.setAttribute("class",`map-path ${["cleared","current"].includes(target?.state)?"cleared":target?.state==="boss-active"?"active":"future"}`);svg.append(line);}
  for(const node of mapNodes){const group=document.createElementNS(ns,"g"),circle=document.createElementNS(ns,"circle"),text=document.createElementNS(ns,"text");group.setAttribute("class",`map-node ${safeText(node.state,20)}`);circle.setAttribute("cx",node.x);circle.setAttribute("cy",node.y);circle.setAttribute("r","42");text.setAttribute("x",node.x);text.setAttribute("y",node.y+6);text.setAttribute("text-anchor","middle");text.textContent=node.state==="cleared"?"✓":node.state==="current"?"•":"";group.append(circle,text);const label=document.createElementNS(ns,"text");label.setAttribute("x",node.x);label.setAttribute("y",node.y+68);label.setAttribute("text-anchor","middle");label.setAttribute("class","map-label");const labelNum=Number(node.label);label.textContent=safeText(node.label,70);group.append(label);svg.append(group);}
  mapRoot.append(svg);
  const share=data.shareDraft, sharePanel=$("share-tools");
  if(share&&typeof share.text==="string"){
    sharePanel.hidden=false;setText("share-text",share.text);setText("share-asof",share.createdOn?`Draft · ${safeText(share.createdOn,20)}`:"Draft");
    const image=$("share-image"), download=$("download-share");
    let imageUrl=typeof share.imageUrl==="string"&&/^data:image\/webp;base64,/.test(share.imageUrl)?share.imageUrl:"";
    image.hidden=!imageUrl;if(imageUrl){image.src=imageUrl;image.onerror=()=>{image.hidden=true;download.hidden=true;image.removeAttribute("src");};}else image.removeAttribute("src");image.alt=safeText(share.alt||"X Quest progress card",300);if(imageUrl)download.href=imageUrl;else download.removeAttribute("href");download.hidden=!imageUrl;
    $("copy-share").onclick=async()=>{try{await navigator.clipboard.writeText(share.text);setText("share-asof","Copied");}catch{setText("share-asof","Select and copy the text above");}};
  }else{sharePanel.hidden=false;setText("share-text","Ask for a share draft to preview a quest, badge, or recap. X Quest never posts it.");$('copy-share').hidden=true;$('download-share').hidden=true;$('share-image').hidden=true;setText("share-asof","Available when you ask");}
}
async function start() {
  try {
    const data = window.X_QUEST_DATA;
    if (!data) throw new Error("Dashboard data is unavailable.");
    render(data);
  } catch (error) {
    $("error").hidden = false;
    $("error").textContent = safeText(error.message, 200);
  }
}
start();
