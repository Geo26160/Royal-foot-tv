/*
 * Royal Foot TV – cartes Lovelace autonomes (aucune dépendance : ni card-mod,
 * ni mushroom, ni button-card). Chargé automatiquement par l'intégration.
 *
 * Cartes :
 *  - custom:royal-foot-tv-next-match-card  (entité « Prochain match »)
 *  - custom:royal-foot-tv-form-card        (entité « Dernier résultat »)
 *  - custom:royal-foot-tv-standings-card   (entité « Classement »)
 *  - custom:royal-foot-tv-matchday-card    (entité « Journée »)
 *  - custom:royal-foot-tv-teams-card       (aucune entité : détecte tes équipes)
 *  - custom:royal-foot-tv-leaders-card     (entité « Buteurs et passeurs »)
 */

const RF_VERSION = "2.0.8";

// ---------------------------------------------------------------- Traductions
const RF_TEXT = {
  fr: {
    noMatch: "Aucun match à venir",
    live: "En direct",
    finished: "Terminé",
    backNext: "Revenir au prochain match",
    ownGoal: "csc",
    pen: "pen.",
    tab: "tab.",
    kickoffIn: "Coup d'envoi dans",
    now: "Coup d'envoi imminent",
    day: "jour",
    days: "jours",
    form: "Forme",
    standings: "Classement",
    results: "Derniers résultats",
    upcoming: "Prochaine journée",
    pts: "Pts",
    played: "J",
    won: "G",
    drawn: "N",
    lost: "P",
    diff: "+/-",
    team: "Équipe",
    win: "V",
    draw: "N",
    loss: "D",
    missing: "Entité introuvable : ",
    noData: "Pas de données",
    entity: "Entité",
    rows: "Nombre de lignes (vide = tout)",
    highlight: "Équipes à surligner (séparées par une virgule)",
    design: "Design",
    dNight: "Nuit",
    dHa: "Natif Home Assistant",
    dLight: "Clair",
    dStadium: "Stade",
    dGlass: "Verre liquide",
    dUcl: "Ligue des champions (bleu)",
    dUel: "Europa League (orange)",
    dUecl: "Conference League (vert)",
    dCdf: "Coupe de France (bleu nuit)",
    dLp: "Ligue 1 plus",
    nextName: "Match à venir – Royal Foot TV",
    nextDesc: "Prochain match d'une équipe favorite.",
    formName: "Forme d'équipe – Royal Foot TV",
    formDesc: "Les 5 derniers résultats d'une équipe.",
    standingsName: "Classement – Royal Foot TV",
    standingsDesc: "Classement d'un championnat.",
    matchdayName: "Journée – Royal Foot TV",
    matchdayDesc: "Derniers résultats et prochaine journée.",
  },
  en: {
    noMatch: "No upcoming match",
    live: "Live",
    finished: "Full time",
    backNext: "Back to next match",
    ownGoal: "o.g.",
    pen: "pen.",
    tab: "pens",
    kickoffIn: "Kick-off in",
    now: "Kick-off imminent",
    day: "day",
    days: "days",
    form: "Form",
    standings: "Standings",
    results: "Latest results",
    upcoming: "Next matchday",
    pts: "Pts",
    played: "P",
    won: "W",
    drawn: "D",
    lost: "L",
    diff: "GD",
    team: "Team",
    win: "W",
    draw: "D",
    loss: "L",
    missing: "Entity not found: ",
    noData: "No data",
    entity: "Entity",
    rows: "Number of rows (empty = all)",
    highlight: "Teams to highlight (comma separated)",
    design: "Design",
    dNight: "Night",
    dHa: "Home Assistant (native)",
    dLight: "Light",
    dStadium: "Stadium",
    dGlass: "Liquid glass",
    dUcl: "Champions League (blue)",
    dUel: "Europa League (orange)",
    dUecl: "Conference League (green)",
    dCdf: "Coupe de France (night blue)",
    dLp: "Ligue 1 plus",
    nextName: "Next match – Royal Foot TV",
    nextDesc: "Next match of a favourite team.",
    formName: "Team form – Royal Foot TV",
    formDesc: "Last 5 results of a team.",
    standingsName: "Standings – Royal Foot TV",
    standingsDesc: "League table.",
    matchdayName: "Matchday – Royal Foot TV",
    matchdayDesc: "Latest results and next matchday.",
  },
};

function rfLang(hass) {
  const l = (hass && (hass.locale?.language || hass.language)) || "en";
  return l.toLowerCase().startsWith("fr") ? "fr" : "en";
}

// ------------------------------------------------------------------- Style
const RF_STYLE = `
  :host { display: block; }
  ha-card {
    display: block;
    background: var(--rf-bg);
    color: var(--rf-fg);
    border-radius: 18px;
    border: 1px solid var(--rf-border);
    border-bottom: 3px solid var(--rf-accent);
    padding: 16px;
    box-sizing: border-box;
    overflow: hidden;
    container-type: inline-size;
    /* Design « Nuit » (par défaut) */
    --rf-bg: linear-gradient(160deg, #101a33 0%, #0b1226 100%);
    --rf-fg: #e8edf7; --rf-muted: #8d99b3; --rf-soft: #c4cde0;
    --rf-title: #d9a441; --rf-accent: #2aa5e0;
    --rf-border: rgba(255, 255, 255, 0.06); --rf-line: rgba(255, 255, 255, 0.08);
    --rf-hl: rgba(42, 165, 224, 0.16); --rf-rank: #3a4565; --rf-rank-fg: #fff;
    --rf-win: #2e9e5b; --rf-draw: #8d99b3; --rf-loss: #d64545;
  }
  /* Design « Natif Home Assistant » : suit le thème clair/sombre de l'utilisateur */
  ha-card.ha {
    --rf-bg: var(--ha-card-background, var(--card-background-color, #fff));
    --rf-fg: var(--primary-text-color); --rf-muted: var(--secondary-text-color);
    --rf-soft: var(--primary-text-color); --rf-title: var(--primary-color);
    --rf-accent: var(--primary-color); --rf-border: var(--divider-color);
    --rf-line: var(--divider-color);
    --rf-hl: color-mix(in srgb, var(--primary-color) 14%, transparent);
    --rf-rank: var(--secondary-background-color, #ddd); --rf-rank-fg: var(--primary-text-color);
  }
  /* Design « Clair » */
  ha-card.light {
    --rf-bg: #ffffff; --rf-fg: #14213d; --rf-muted: #6b7a90; --rf-soft: #3d4a63;
    --rf-title: #0a7d4b; --rf-accent: #0a7d4b;
    --rf-border: #e3e8ef; --rf-line: #e3e8ef; --rf-hl: rgba(10, 125, 75, 0.1);
    --rf-rank: #e3e8ef; --rf-rank-fg: #14213d;
  }
  /* Design « Stade » */
  ha-card.stadium {
    --rf-bg: repeating-linear-gradient(90deg, #14532d 0 48px, #166534 48px 96px);
    --rf-fg: #f4fff6; --rf-muted: #b7e4c7; --rf-soft: #dcfce7;
    --rf-title: #fde68a; --rf-accent: #ffffff;
    --rf-border: rgba(255, 255, 255, 0.25); --rf-line: rgba(255, 255, 255, 0.22);
    --rf-hl: rgba(255, 255, 255, 0.18); --rf-rank: rgba(0, 0, 0, 0.35); --rf-rank-fg: #fff;
  }
  /* Design « Verre liquide » : translucide, flou d'arrière-plan, reflets */
  ha-card.glass {
    --rf-bg: linear-gradient(145deg, rgba(255, 255, 255, 0.22), rgba(255, 255, 255, 0.04)), rgba(30, 45, 110, 0.42);
    --rf-fg: #ffffff; --rf-muted: rgba(255, 255, 255, 0.68); --rf-soft: rgba(255, 255, 255, 0.9);
    --rf-title: #ffffff; --rf-accent: #3b82f6;
    --rf-border: rgba(255, 255, 255, 0.3); --rf-line: rgba(255, 255, 255, 0.16);
    --rf-hl: rgba(255, 255, 255, 0.16); --rf-rank: rgba(255, 255, 255, 0.2); --rf-rank-fg: #ffffff;
    border-radius: 28px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.12);
    -webkit-backdrop-filter: blur(18px) saturate(160%);
    backdrop-filter: blur(18px) saturate(160%);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.4), inset 0 -12px 28px rgba(255, 255, 255, 0.05), 0 8px 32px rgba(0, 0, 0, 0.3);
  }
  /* Design « Ligue des champions » : bleu profond, rayures diagonales blanc/rouge, points cyan */
  ha-card.ucl {
    --rf-bg: repeating-linear-gradient(118deg, transparent 0 26px, rgba(255, 255, 255, 0.07) 26px 28px, transparent 28px 54px, rgba(255, 70, 110, 0.10) 54px 56px),
      linear-gradient(160deg, #1230c8 0%, #0a1a8c 55%, #070f5c 100%);
    --rf-fg: #ffffff; --rf-muted: #9fb4ff; --rf-soft: #dbe4ff;
    --rf-title: #7fe3f5; --rf-accent: #7fe3f5;
    --rf-border: rgba(127, 227, 245, 0.25); --rf-line: rgba(255, 255, 255, 0.14);
    --rf-hl: rgba(127, 227, 245, 0.2); --rf-rank: #7fe3f5; --rf-rank-fg: #07125e;
  }
  /* Design « Europa League » : orange vif sur fond noir, bande orange diagonale */
  ha-card.uel {
    --rf-bg: repeating-linear-gradient(120deg, transparent 0 34px, rgba(240, 115, 31, 0.10) 34px 62px),
      linear-gradient(160deg, #1b1b1b 0%, #0c0c0c 100%);
    --rf-fg: #ffffff; --rf-muted: #b9a590; --rf-soft: #f1e4d6;
    --rf-title: #f58a2e; --rf-accent: #f0731f;
    --rf-border: rgba(240, 115, 31, 0.4); --rf-line: rgba(255, 255, 255, 0.1);
    --rf-hl: rgba(240, 115, 31, 0.22); --rf-rank: #f0731f; --rf-rank-fg: #111;
    border-left: 6px solid #f0731f;
  }
  /* Design « Conference League » : vert vif sur fond noir */
  ha-card.uecl {
    --rf-bg: repeating-linear-gradient(120deg, transparent 0 34px, rgba(92, 196, 58, 0.10) 34px 62px),
      linear-gradient(160deg, #1a1a1a 0%, #0a0a0a 100%);
    --rf-fg: #ffffff; --rf-muted: #a6bf9c; --rf-soft: #e1f2da;
    --rf-title: #6fdc4a; --rf-accent: #5cc43a;
    --rf-border: rgba(92, 196, 58, 0.4); --rf-line: rgba(255, 255, 255, 0.1);
    --rf-hl: rgba(92, 196, 58, 0.22); --rf-rank: #6fdc4a; --rf-rank-fg: #0b0b0b;
    border-left: 6px solid #5cc43a;
  }
  /* Design « Ligue 1 plus » : bleu électrique, lignes anthracite, séparateurs rose, accents rouge/orange/vert du classement */
  ha-card.lp {
    --rf-bg: repeating-linear-gradient(118deg, transparent 0 40px, rgba(0, 40, 200, 0.18) 40px 70px),
      linear-gradient(165deg, #3a61f0 0%, #2d52e0 55%, #2546c4 100%);
    --rf-fg: #ffffff; --rf-muted: #c3d0ff; --rf-soft: #e8eeff;
    --rf-title: #ffffff; --rf-accent: #f08ad9;
    --rf-border: rgba(240, 138, 217, 0.55); --rf-line: rgba(240, 138, 217, 0.5);
    --rf-hl: rgba(20, 20, 24, 0.55); --rf-rank: #1e1e22; --rf-rank-fg: #ffffff;
    --rf-win: #2fb457; --rf-draw: #f0872a; --rf-loss: #e8322e;
    border-bottom: 4px solid #f08ad9;
  }
  /* Design « Coupe de France » : bleu nuit, flocons discrets, pastilles claires */
  ha-card.cdf {
    --rf-bg: radial-gradient(circle at 12% 18%, rgba(255, 255, 255, 0.55) 0 1.5px, transparent 2px),
      radial-gradient(circle at 78% 10%, rgba(255, 255, 255, 0.5) 0 2px, transparent 2.5px),
      radial-gradient(circle at 90% 62%, rgba(255, 255, 255, 0.4) 0 1.5px, transparent 2px),
      radial-gradient(circle at 30% 85%, rgba(255, 255, 255, 0.45) 0 2px, transparent 2.5px),
      radial-gradient(circle at 60% 45%, rgba(255, 255, 255, 0.3) 0 1.5px, transparent 2px),
      linear-gradient(160deg, #16226e 0%, #0e1650 100%);
    --rf-fg: #ffffff; --rf-muted: #aab6e8; --rf-soft: #dde3fb;
    --rf-title: #e6ebff; --rf-accent: #c9d0f0;
    --rf-border: rgba(201, 208, 240, 0.35); --rf-line: rgba(255, 255, 255, 0.14);
    --rf-hl: rgba(201, 208, 240, 0.2); --rf-rank: #c9d0f0; --rf-rank-fg: #121a5c;
    border-radius: 24px;
  }
  /* Animations (option animations: false pour les couper ; respecte reduire les animations) */
  @media (prefers-reduced-motion: no-preference) {
    ha-card.anim .badge-live::before, ha-card.anim .tm-b.live::before {
      content: ""; display: inline-block; width: 7px; height: 7px; border-radius: 50%;
      background: currentColor; margin-right: 6px; vertical-align: middle;
      animation: rf-live 1.2s ease-in-out infinite;
    }
    ha-card.anim .tm-b:not(.live) { animation: rf-breathe 2.6s ease-in-out infinite; }
    ha-card.anim .score.pop { animation: rf-pop 0.9s ease; }
    ha-card.anim.enter .form .f, ha-card.anim.enter .tm-p { animation: rf-cascade 0.5s ease both; }
    ha-card.anim.enter tr, ha-card.anim.enter .row, ha-card.anim.enter .day, ha-card.anim.enter .tm { animation: rf-rise 0.45s ease both; }
    ha-card.anim.enter .form .f:nth-child(1), ha-card.anim.enter .tm-ps .tm-p:nth-child(1) { animation-delay: 0.09s; }
    ha-card.anim.enter .form .f:nth-child(2), ha-card.anim.enter .tm-ps .tm-p:nth-child(2) { animation-delay: 0.18s; }
    ha-card.anim.enter .form .f:nth-child(3), ha-card.anim.enter .tm-ps .tm-p:nth-child(3) { animation-delay: 0.27s; }
    ha-card.anim.enter .form .f:nth-child(4), ha-card.anim.enter .tm-ps .tm-p:nth-child(4) { animation-delay: 0.36s; }
    ha-card.anim.enter .form .f:nth-child(5), ha-card.anim.enter .tm-ps .tm-p:nth-child(5) { animation-delay: 0.45s; }
    ha-card.anim.enter tr:nth-child(1), ha-card.anim.enter .row:nth-child(1), ha-card.anim.enter .tm:nth-child(1) { animation-delay: 0.04s; }
    ha-card.anim.enter tr:nth-child(2), ha-card.anim.enter .row:nth-child(2), ha-card.anim.enter .tm:nth-child(2) { animation-delay: 0.08s; }
    ha-card.anim.enter tr:nth-child(3), ha-card.anim.enter .row:nth-child(3), ha-card.anim.enter .tm:nth-child(3) { animation-delay: 0.12s; }
    ha-card.anim.enter tr:nth-child(4), ha-card.anim.enter .row:nth-child(4), ha-card.anim.enter .tm:nth-child(4) { animation-delay: 0.16s; }
    ha-card.anim.enter tr:nth-child(5), ha-card.anim.enter .row:nth-child(5), ha-card.anim.enter .tm:nth-child(5) { animation-delay: 0.20s; }
    ha-card.anim.enter tr:nth-child(6), ha-card.anim.enter .row:nth-child(6), ha-card.anim.enter .tm:nth-child(6) { animation-delay: 0.24s; }
    ha-card.anim.enter tr:nth-child(7), ha-card.anim.enter .row:nth-child(7), ha-card.anim.enter .tm:nth-child(7) { animation-delay: 0.28s; }
    ha-card.anim.enter tr:nth-child(8), ha-card.anim.enter .row:nth-child(8), ha-card.anim.enter .tm:nth-child(8) { animation-delay: 0.32s; }
    ha-card.anim.enter tr:nth-child(9), ha-card.anim.enter .row:nth-child(9), ha-card.anim.enter .tm:nth-child(9) { animation-delay: 0.36s; }
    ha-card.anim.enter tr:nth-child(10), ha-card.anim.enter .row:nth-child(10), ha-card.anim.enter .tm:nth-child(10) { animation-delay: 0.40s; }
    ha-card.anim.enter tr:nth-child(11), ha-card.anim.enter .row:nth-child(11), ha-card.anim.enter .tm:nth-child(11) { animation-delay: 0.44s; }
    ha-card.anim.enter tr:nth-child(12), ha-card.anim.enter .row:nth-child(12), ha-card.anim.enter .tm:nth-child(12) { animation-delay: 0.48s; }
    ha-card.anim.enter tr:nth-child(13), ha-card.anim.enter .row:nth-child(13), ha-card.anim.enter .tm:nth-child(13) { animation-delay: 0.52s; }
    ha-card.anim.enter tr:nth-child(14), ha-card.anim.enter .row:nth-child(14), ha-card.anim.enter .tm:nth-child(14) { animation-delay: 0.56s; }
    ha-card.anim.enter tr:nth-child(15), ha-card.anim.enter .row:nth-child(15), ha-card.anim.enter .tm:nth-child(15) { animation-delay: 0.60s; }
    ha-card.anim.enter tr:nth-child(16), ha-card.anim.enter .row:nth-child(16), ha-card.anim.enter .tm:nth-child(16) { animation-delay: 0.64s; }
    ha-card.anim.enter tr:nth-child(17), ha-card.anim.enter .row:nth-child(17), ha-card.anim.enter .tm:nth-child(17) { animation-delay: 0.68s; }
    ha-card.anim.enter tr:nth-child(18), ha-card.anim.enter .row:nth-child(18), ha-card.anim.enter .tm:nth-child(18) { animation-delay: 0.72s; }
    ha-card.anim.enter tr:nth-child(19), ha-card.anim.enter .row:nth-child(19), ha-card.anim.enter .tm:nth-child(19) { animation-delay: 0.76s; }
    ha-card.anim.enter tr:nth-child(20), ha-card.anim.enter .row:nth-child(20), ha-card.anim.enter .tm:nth-child(20) { animation-delay: 0.80s; }
    ha-card.glass.anim { position: relative; }
    ha-card.glass.anim::after {
      content: ""; position: absolute; inset: 0; pointer-events: none;
      background: linear-gradient(115deg, transparent 35%, rgba(255, 255, 255, 0.22) 50%, transparent 65%);
      transform: translateX(-120%); animation: rf-sheen 7s ease-in-out infinite;
    }
    @keyframes rf-live { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.25; transform: scale(0.6); } }
    @keyframes rf-breathe { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.07); } }
    @keyframes rf-pop { 0% { transform: scale(1); } 35% { transform: scale(1.4); } 100% { transform: scale(1); } }
    @keyframes rf-cascade { from { opacity: 0; transform: translateY(8px) scale(0.8); } to { opacity: 1; transform: none; } }
    @keyframes rf-rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
    @keyframes rf-sheen { 0%, 55% { transform: translateX(-120%); } 100% { transform: translateX(120%); } }
  }
  .title {
    color: var(--rf-title);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    margin: 0 0 12px;
    display: flex; align-items: center; gap: 8px;
  }
  .title ha-icon { --mdc-icon-size: 18px; }
  .muted { color: var(--rf-muted); font-size: 13px; }
  .empty { text-align: center; padding: 18px 0; color: var(--rf-muted); }
  img.logo { object-fit: contain; flex: none; }
  em.lvl { font-style: normal; flex: none; align-self: center; font-size: 10px; font-weight: 700; line-height: 1; padding: 2px 5px; border-radius: 6px; background: var(--rf-rank, rgba(128,128,128,.25)); color: var(--rf-rank-fg, inherit); }
  .err { color: #ff8a80; padding: 8px 0; }

  /* --- Prochain match --- */
  .match { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px; }
  .match .team { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; }
  .match .team img { width: 64px; height: 64px; max-width: 100%; }
  .match .team span { font-weight: 700; font-size: 14px; overflow-wrap: anywhere; }
  .match .mid { text-align: center; min-width: 0; max-width: 170px; }
  .match .time { font-size: 22px; font-weight: 800; line-height: 1.15; }
  .pens { font-size: 12px; font-weight: 600; color: var(--rf-muted); letter-spacing: 0.5px; margin-top: 2px; }
  .sc .pens { font-size: 10px; letter-spacing: 0; }
  .match .score { font-size: 30px; font-weight: 800; letter-spacing: 2px; }
  .clock { margin-top: 2px; font-size: 15px; font-weight: 700; letter-spacing: 0; opacity: 0.9; }
  .badge-live {
    display: inline-block; margin-top: 4px; padding: 2px 10px; border-radius: 10px;
    background: #e53935; color: #fff; font-size: 11px; font-weight: 700;
    animation: rf-pulse 1.4s infinite;
  }
  @keyframes rf-pulse { 50% { opacity: 0.55; } }
  .tv-under-time {
    display: flex; flex-direction: column; align-items: center; gap: 3px;
    margin-top: 5px;
  }
  .tv-name {
    font-size: 11px; font-weight: 700; color: var(--rf-soft);
    line-height: 1.2; text-align: center; white-space: normal; overflow-wrap: anywhere;
  }
  .tv-source { font-size: 8px; line-height: 1; color: var(--rf-soft); opacity: 0.55; text-decoration: none; }
  .olg { text-align: center; margin-top: 8px; font-size: 8px; color: var(--rf-soft); }
  .info { text-align: center; margin-top: 12px; display: grid; gap: 2px; }
  .info .when { font-size: 14px; text-transform: capitalize; }
  .info .count { font-weight: 700; font-size: 15px; margin-top: 8px;
    padding-top: 10px; border-top: 1px solid var(--rf-line); }

  /* --- Forme --- */
  .form { display: flex; justify-content: space-around; gap: 6px; }
  .form .f { display: flex; flex-direction: column; align-items: center; gap: 6px; }
  .form .f img { width: 36px; height: 36px; }
  .form .f small { color: var(--rf-muted); font-size: 11px; }
  .pill {
    width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
    font-weight: 800; font-size: 13px; color: #fff;
  }
  .pill.V { background: var(--rf-win); }
  .pill.N { background: var(--rf-draw); }
  .pill.D { background: var(--rf-loss); }
  .pill.q { background: var(--rf-rank); color: var(--rf-rank-fg); }

  /* --- Classement --- */
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th { color: var(--rf-muted); font-weight: 600; padding: 4px 4px; text-align: center; }
  td { padding: 5px 4px; text-align: center; border-top: 1px solid var(--rf-line); }
  th.t, td.t { text-align: left; }
  td.t { font-weight: 600; width: 100%; max-width: 0; }
  .tn { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .tn span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tn img { width: 20px; height: 20px; }
  td.pts { font-weight: 800; }
  .rank {
    display: inline-grid; place-items: center; width: 24px; height: 24px; border-radius: 50%;
    background: var(--rf-rank); color: var(--rf-rank-fg); font-weight: 700; font-size: 12px;
  }
  .rank[style] { color: #fff; }
  tr.hl td { background: var(--rf-hl); }
  tr[data-team] { cursor: pointer; }
  tr[data-team]:active td { background: var(--rf-hl); }
  tr.sel td { font-weight: 800; }
  /* Carte étroite : colonnes resserrées ; G / N / P masqués seulement si vraiment très étroite
     (les designs à bordure latérale passaient juste sous 340px sur iPhone) */
  @container (max-width: 340px) {
    th, td { padding-left: 2px; padding-right: 2px; }
    .row .sc { font-size: 12px; }
  }
  @container (max-width: 290px) {
    .opt { display: none; }
  }

  /* --- Journée --- */
  .sec { margin-bottom: 14px; }
  .sec:last-child { margin-bottom: 0; }
  .navbar { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
  .navmid { flex: 1; min-width: 0; text-align: center; }
  .navt { font-weight: 700; font-size: 15px; }
  .navs { font-size: 12px; color: var(--rf-soft); }
  button.nav { flex: none; width: 36px; height: 36px; border-radius: 50%; border: 0; cursor: pointer;
    background: var(--rf-rank); color: var(--rf-rank-fg); display: grid; place-items: center; padding: 0; }
  button.nav:disabled { opacity: 0.3; cursor: default; }
  .back { text-align: center; font-size: 12px; color: var(--primary-color, #03a9f4); cursor: pointer; margin: -2px 0 6px; }
  .rnd { text-align: center; font-weight: 700; font-size: 13px; color: var(--primary-color, #03a9f4); padding: 0 0 4px; }
  .day { text-align: center; font-weight: 700; font-size: 13px; padding: 6px 0 4px;
    color: var(--rf-soft); border-top: 1px solid var(--rf-line); }
  .day:first-of-type { border-top: 0; }
  .row { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 6px;
    padding: 4px 0; font-size: 13px; }
  .row .h { display: flex; justify-content: flex-end; align-items: center; gap: 6px; text-align: right; }
  .row .a { display: flex; justify-content: flex-start; align-items: center; gap: 6px; }
  .row img { width: 20px; height: 20px; }
  .row span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row .sc { min-width: 54px; }
  .row .sc { text-align: center; font-weight: 800; }
  .row .sc.t { font-weight: 600; color: var(--rf-soft); }
  .row [data-team] { cursor: pointer; border-radius: 8px; padding: 2px 6px; }
  .row [data-team]:active { background: var(--rf-hl); }
  .row [data-team].sel { background: var(--rf-hl); }
  .row [data-team].sel span { font-weight: 800; }
  .goals { font-size: 11px; font-weight: 500; color: var(--rf-muted); line-height: 1.35; margin-top: -2px; width: 100%; }
  .goals div { overflow-wrap: anywhere; }
  .goals .tabh { font-weight: 700; margin-top: 3px; text-transform: uppercase; letter-spacing: .4px; }
  .badge-fin { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: .5px; text-transform: uppercase;
    padding: 2px 8px; border-radius: 999px; background: rgba(128,128,128,.28); margin-top: 4px; }
  .row[data-mid] { cursor: pointer; }
  .row.msel { background: rgba(128,128,128,.2); border-radius: 10px; }
`;

// ----------------------------------------------------------------- Utilitaires
const rfEsc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const rfSafeStyle = (css) => {
  const s = String(css ?? "").trim();
  if (!s || /javascript:|expression\(|<script/i.test(s)) return "";
  return s.replace(/"/g, "&quot;");
};

const rfLogo = (url, size) =>
  url
    ? `<img class="logo" src="${rfEsc(url)}" ${size ? `width="${size}" height="${size}"` : ""} loading="lazy" onerror="this.style.visibility='hidden'">`
    : "";

// Petit badge du niveau d'un club en Coupe de France (L1, L2, L3, N1, N2, R1…)
// Temps de jeu : « 29' » ou « Mi-temps »
const rfClockLabel = (clock, fr) => (clock === "HALFTIME" ? (fr ? "Mi-temps" : "Half-time") : clock || "");

const rfLvl = (level) => (level ? `<em class="lvl">${rfEsc(level)}</em>` : "");

function rfLocale(hass) {
  return hass?.locale?.language || hass?.language || "fr";
}

// --------------------------------------------- Anti-saut d'affichage (v1.5.1)
// Retrouve tous les conteneurs scrollables parents (en traversant les shadow DOM)
function rfScrollers(start) {
  const out = [];
  let n = start;
  while (n) {
    if (n.nodeType === 1) {
      const oy = getComputedStyle(n).overflowY;
      if ((oy === "auto" || oy === "scroll") && n.scrollHeight > n.clientHeight) out.push(n);
    }
    n = n.assignedSlot || n.parentNode || n.host;
  }
  const se = document.scrollingElement;
  if (se && !out.includes(se)) out.push(se);
  return out;
}

// Garde la position de scroll après un clic, le temps que les cartes se redessinent.
// Si l'utilisateur reprend la main (doigt ou molette), on arrête de forcer la position.
function rfKeepScroll(el, ms = 2000) {
  const saved = rfScrollers(el).map((s) => [s, s.scrollTop]);
  let done = false;
  const finish = () => {
    done = true;
    window.removeEventListener("touchstart", finish, true);
    window.removeEventListener("wheel", finish, true);
  };
  window.addEventListener("touchstart", finish, { passive: true, capture: true });
  window.addEventListener("wheel", finish, { passive: true, capture: true });
  const t0 = performance.now();
  const tick = () => {
    if (done || performance.now() - t0 > ms) return finish();
    for (const [s, y] of saved) if (Math.abs(s.scrollTop - y) > 1) s.scrollTop = y;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ Base
class RoyalFootBase extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._st = null;
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity est obligatoire");
    this._config = config;
    this._st = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config?.entity];
    if (st !== this._st) {
      this._st = st;
      this._render();
    }
  }

  connectedCallback() {
    // Rafraîchit le compte à rebours chaque minute
    this._timer = setInterval(() => this._render(), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 4;
  }

  get _t() {
    return RF_TEXT[rfLang(this._hass)];
  }

  // Design choisi : night (défaut), ha, light, stadium
  _design() {
    const d = this._config && this._config.design;
    return ["ha", "light", "stadium", "glass", "ucl", "uel", "uecl", "cdf", "lp"].includes(d) ? d : "night";
  }

  _frame(inner) {
    const anim = !this._config || this._config.animations !== false;
    const enter = anim && !this._played;
    // Fige la hauteur de la carte pendant le redessin pour éviter que la page se contracte
    const h = this.offsetHeight;
    if (h) this.style.minHeight = h + "px";
    // Mention exigée par la licence ODbL dès que des données OpenLigaDB sont affichées
    const at = (this._st && this._st.attributes) || {};
    const olg = /OpenLigaDB/.test(`${at.attribution || ""} ${at.note || ""} ${at.source || ""}`)
      || (!this._st && /2\. Bundesliga|3\. Liga/.test(inner));
    if (olg) inner += `<div class="olg"><a class="tv-source" href="https://www.openligadb.de" target="_blank" rel="noopener" onclick="event.stopPropagation()">Données OpenLigaDB</a> · <a class="tv-source" href="https://opendatacommons.org/licenses/odbl/1-0/" target="_blank" rel="noopener" onclick="event.stopPropagation()">ODbL</a></div>`;
    this.shadowRoot.innerHTML = `<style>${RF_STYLE}</style><ha-card class="${this._design()}${anim ? " anim" : ""}${enter ? " enter" : ""}">${inner}</ha-card>`;
    requestAnimationFrame(() => requestAnimationFrame(() => { this.style.minHeight = ""; }));
    // Animation d entree : une seule fois
    if (!inner.includes('class="err"')) this._played = true;
    // Le score fait un pop quand il change (but)
    const sc = this.shadowRoot.querySelector(".match .score");
    const txt = sc ? sc.textContent : null;
    if (anim && sc && this._lastScore != null && txt !== this._lastScore) sc.classList.add("pop");
    this._lastScore = txt;
  }

  _render() {
    if (!this._config) return;
    const t = this._t;
    if (!this._hass) return;
    if (!this._st) {
      this._frame(`<div class="err">${t.missing}${rfEsc(this._config.entity)}</div>`);
      return;
    }
    this._frame(this._body(this._st, t));
  }

  _fmtDate(iso, opts) {
    return new Date(iso).toLocaleString(rfLocale(this._hass), opts);
  }
}

// ------------------------------------- Match sélectionné (journée → carte match)
const rfSelStore = { sel: {}, cards: new Set() };
// Cache live par match (event_id) : évite de perdre le score en changeant de match
// et limite les appels Highlightly (réutilise 4 min, aligné sur le TTL backend ≈ 5 min)
const rfLiveCache = {};
const RF_LIVE_CACHE_MS = 240000;
// Quota Highlightly atteint : le score affiché date de la dernière réponse reçue
function rfPaused(paused, at, locale) {
  if (!paused && !at) return "";
  const fr = locale.startsWith("fr");
  const time = at ? new Date(at).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" }) : "";
  const text = paused
    ? (fr ? "Direct en pause (quota)" : "Live paused (quota)")
      + (time ? (fr ? " – score à " : " – score at ") + time : "")
    : (fr ? "Score relevé à " : "Score as of ") + time;
  return `<div class="muted" style="text-align:center">${rfEsc(text)}</div>`;
}

const rfKey = (a) => String((a && a.league_code) || "").toLowerCase();

function rfApplyLive(a, live) {
  if (!live || live.state === "pre") return false;
  Object.assign(a, {
    match_state: live.state,
    match_clock: live.clock,
    home_score: live.goals?.[0],
    away_score: live.goals?.[1],
    home_pens: live.pens?.[0],
    away_pens: live.pens?.[1],
  });
  if (a.event_id != null) {
    rfLiveCache[a.event_id] = {
      at: Date.now(),
      match_state: a.match_state,
      match_clock: a.match_clock,
      home_score: a.home_score,
      away_score: a.away_score,
      home_pens: a.home_pens,
      away_pens: a.away_pens,
    };
  }
  return true;
}

function rfRestoreLive(a) {
  if (a.event_id == null) return false;
  const hit = rfLiveCache[a.event_id];
  if (!hit || Date.now() - hit.at > RF_LIVE_CACHE_MS) return false;
  Object.assign(a, {
    match_state: hit.match_state,
    match_clock: hit.match_clock,
    home_score: hit.home_score,
    away_score: hit.away_score,
    home_pens: hit.home_pens,
    away_pens: hit.away_pens,
  });
  return true;
}

async function rfRefreshLive(a) {
  const since = Date.now() - new Date(a.kickoff).getTime();
  if (a.match_state === "post" || since < -60000 || since > 4 * 3600000) return;
  if (Date.now() - (a._liveAt || 0) < 295000) return;
  a._liveAt = Date.now();
  try {
    const live = (await rfDetail(a, "live")).live;
    if (rfApplyLive(a, live)) rfSelStore.cards.forEach((c) => c._onSel && c._onSel());
  } catch (err) { /* nouvel essai au prochain tour */ }
}

function rfSelect(key, a) {
  if (!key) return;
  // La page garde sa position : aucun défilement vers la carte « Prochain match »
  const any = [...rfSelStore.cards][0];
  if (any) rfKeepScroll(any);
  if (a) {
    // Cache navigateur seulement si la donnée reçue n'a pas déjà un score
    // (évite d'écraser un score plus récent venu du capteur / backend)
    const hasScore = a.home_score != null && a.away_score != null
      && (a.match_state === "in" || a.match_state === "post");
    if (!hasScore) rfRestoreLive(a);
    rfSelStore.sel[key] = a;
    // Refresh en arrière-plan (throttle + cache Highlightly côté HA)
    rfRefreshLive(a);
  } else {
    delete rfSelStore.sel[key];
  }
  rfSelStore.cards.forEach((c) => c._onSel && c._onSel());
}

const rfDetCache = {};

// Détail d'un match : demandé à Home Assistant (Highlightly)
async function rfDetail(a, need, popup = false) {
  const hass = document.querySelector("home-assistant")?.hass;
  try {
    return await hass.callWS({ type: "royal_foot_tv/match", league: String(a.league_code),
      home: a.home_team, away: a.away_team, kickoff: a.kickoff, need, popup });
  } catch (err) {
    throw new Error(err.message || "indisponible");
  }
}
// Direct du match sélectionné dans la carte Journée (vérifié toutes les 30 s, demandé toutes les 5 min)
setInterval(async () => {
  if (![...rfSelStore.cards].some((c) => c.isConnected)) return;
  for (const a of Object.values(rfSelStore.sel)) await rfRefreshLive(a);
}, 30000);

// Buteurs : { home: [{name, items:[{min, tag}]}], away: [...], tabHome: [noms], tabAway: [noms] }
function rfScorers(data, t) {
  const comp = data.header?.competitions?.[0];
  const ids = {};
  for (const c of comp?.competitors || []) ids[String(c.team?.id ?? c.id)] = c.homeAway;
  const rosterSide = {};
  for (const r of data.rosters || []) for (const p of r.roster || []) if (p.athlete?.id != null) rosterSide[p.athlete.id] = r.homeAway;
  const out = { home: [], away: [], tabHome: [], tabAway: [] };
  const seen = new Set();
  for (const e of [...(data.keyEvents || []), ...(data.plays || [])]) {
    const type = String(e.type?.type || e.type?.text || e.type?.id || "").toLowerCase();
    const scoring = typeof e.scoringPlay === "boolean" && /goal|score|penalty/.test(type) ? e.scoringPlay
      : /^goal($|-{2,3})|^own-goal|penalty-{2,3}scored|^penalty-scored/.test(type);
    if (!scoring) continue;
    const ath = (e.participants || [])[0]?.athlete;
    const name = ath?.shortName || ath?.displayName;
    if (!name) continue;
    const own = /own/.test(type);
    let side = ath.id != null ? rosterSide[ath.id] : null;
    if (!side && e.team?.id != null) side = ids[String(e.team.id)];
    if (!side) continue;
    if (own) side = side === "home" ? "away" : "home";
    const shoot = e.shootout === true || /shootout/.test(type) || (e.period?.number ?? 0) >= 5;
    const min = String(e.clock?.displayValue || "").replace(/['\s]/g, "");
    const key = `${ath.id ?? name}|${min}|${own}|${shoot}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (shoot) { out[side === "home" ? "tabHome" : "tabAway"].push(name); continue; }
    const list = out[side];
    let en = list.find((x) => x.name === name && !own === !x.own);
    if (!en) { en = { name, own, items: [] }; list.push(en); }
    en.items.push({ min: min ? `${min}'` : "", tag: own ? t.ownGoal : /pen/.test(type) ? t.pen : "" });
  }
  return out;
}
function rfScorersHtml(sc, t) {
  const side = (list, tab) => {
    const rows = list.map((e) => `<div>⚽ ${rfEsc(e.name)} ${e.items.map((i) => `${i.min}${i.tag ? ` (${i.tag})` : ""}`).join(", ")}</div>`);
    if (tab.length) rows.push(`<div class="tabh">${t.tab}</div>`, ...tab.map((n) => `<div>⚽ ${rfEsc(n)} (${t.tab})</div>`));
    return rows.length ? `<div class="goals">${rows.join("")}</div>` : "";
  };
  return { home: side(sc.home, sc.tabHome), away: side(sc.away, sc.tabAway) };
}

// ------------------------------------------------------- Statistiques du match
// Lignes : [clé, français, anglais, "low" si la plus petite valeur est la meilleure]
const RF_STATS = {
  key: [
    ["totalShots", "Tirs", "Shots"], ["shotsOnTarget", "Tirs cadrés", "Shots on target"],
    ["possessionPct", "Possession", "Possession"], ["totalPasses", "Passes", "Passes"],
    ["passAcc", "Précision des passes", "Pass accuracy"], ["foulsCommitted", "Fautes", "Fouls", "low"],
    ["yellowCards", "Cartons jaunes", "Yellow cards", "low"], ["redCards", "Cartons rouges", "Red cards", "low"],
    ["offsides", "Hors-jeu", "Offsides", "low"], ["wonCorners", "Corners", "Corners"],
  ],
  attack: [
    ["blockedShots", "Tirs contrés", "Blocked shots", "low"], ["accurateCrosses", "Centres réussis", "Accurate crosses"],
    ["totalCrosses", "Centres tentés", "Crosses"], ["accurateLongBalls", "Longs ballons réussis", "Accurate long balls"],
    ["totalLongBalls", "Longs ballons tentés", "Long balls"], ["penaltyKickGoals", "Penaltys marqués", "Penalties scored"],
    ["penaltyKickShots", "Penaltys tirés", "Penalties taken"],
  ],
  defense: [
    ["saves", "Arrêts du gardien", "Saves"], ["effectiveTackles", "Tacles réussis", "Tackles won"],
    ["totalTackles", "Tacles tentés", "Tackles"], ["interceptions", "Interceptions", "Interceptions"],
    ["effectiveClearance", "Dégagements réussis", "Effective clearances"], ["totalClearance", "Dégagements", "Clearances"],
  ],
};
const RF_STATS_CSS = `
  .st-head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;margin-bottom:8px}
  .st-head img{width:40px;height:40px;object-fit:contain}.st-head img:last-child{justify-self:end}
  .st-mid{text-align:center;font-size:24px;font-weight:700;line-height:1.2}
  .st-mid small{display:block;font-size:12px;font-weight:600;opacity:.7}
  .st-tabs{display:flex;margin-bottom:6px}
  .st-tabs button{flex:1;background:none;border:0;border-bottom:3px solid rgba(128,128,128,.3);color:inherit;font:inherit;font-size:13px;padding:8px 2px;cursor:pointer}
  .st-tabs button.on{font-weight:700;border-bottom-color:currentColor}
  .st-row{display:grid;grid-template-columns:minmax(58px,auto) 1fr minmax(58px,auto);align-items:center;gap:8px;padding:4px 0;font-size:14px}
  .st-row>span:nth-child(2){text-align:center}.st-row>span:last-child{text-align:right}
  .st-row b{display:inline-block;min-width:24px;padding:3px 8px;border-radius:999px;font-weight:600;text-align:center;white-space:nowrap}
  .st-wait{text-align:center;padding:24px 8px;opacity:.8}
`;

// Données du match : { home: {clé: valeur}, away: {...}, colors, score, state }
function rfStatsData(data) {
  const comp = data?.header?.competitions?.[0];
  const out = { home: {}, away: {}, color: {}, score: {}, state: comp?.status?.type?.state || "", clock: comp?.status?.displayClock || "", half: /halftime/i.test(comp?.status?.type?.name || "") };
  const sides = {};
  for (const c of comp?.competitors || []) {
    sides[String(c.team?.id ?? c.id)] = c.homeAway;
    out.score[c.homeAway] = c.score;
  }
  for (const t of data?.boxscore?.teams || []) {
    const side = t.homeAway || sides[String(t.team?.id)];
    if (side !== "home" && side !== "away") continue;
    out.color[side] = t.team?.color || "";
    for (const s of t.statistics || []) {
      const v = parseFloat(s.displayValue ?? s.value);
      if (!Number.isNaN(v)) out[side][s.name] = v;
    }
    // Précision des passes calculée (la valeur passPct reçue est trop arrondie)
    const v = out[side];
    if (v.totalPasses > 0 && v.accuratePasses != null) v.passAcc = Math.round((100 * v.accuratePasses) / v.totalPasses);
  }
  return out;
}

// Pastille aux couleurs du club, texte noir ou blanc selon le contraste
function rfPill(color, fallback) {
  const hex = /^[0-9a-f]{6}$/i.test(color || "") ? color : fallback;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return `background:#${hex};color:${r * 299 + g * 587 + b * 114 > 150000 ? "#000" : "#fff"}`;
}

function rfStatsHtml(data, group, fr) {
  const d = rfStatsData(data);
  const rows = RF_STATS[group].filter(([k]) => d.home[k] != null && d.away[k] != null);
  if (d.state === "pre" || !rows.length) {
    return `<div class="st-wait">${d.state === "pre"
      ? (fr ? "Les statistiques apparaîtront au coup d'envoi." : "Stats will appear at kick-off.")
      : (fr ? "Pas de statistiques disponibles pour ce match." : "No stats available for this match.")}</div>`;
  }
  const pc = (k, v) => (k === "possessionPct" || k === "passAcc" ? `${Math.round(v)} %` : v);
  const pill = { home: rfPill(d.color.home, "1c6ef2"), away: rfPill(d.color.away, "757575") };
  return rows.map(([k, f, e, low]) => {
    const h = d.home[k], a = d.away[k];
    const best = h === a ? "" : (h > a) !== (low === "low") ? "home" : "away";
    const val = (side, v) => `<span><b ${best === side ? `style="${pill[side]}"` : ""}>${rfEsc(pc(k, v))}</b></span>`;
    return `<div class="st-row">${val("home", h)}<span>${fr ? f : e}</span>${val("away", a)}</div>`;
  }).join("");
}

const rfStatsTabs = (group, fr) => `<div class="st-tabs">${[["key", "Statistiques clés", "Key stats"], ["attack", "Attaque", "Attack"], ["defense", "Défense", "Defence"]]
  .map(([k, f, e]) => `<button data-group="${k}" class="${k === group ? "on" : ""}">${fr ? f : e}</button>`).join("")}</div>`;

// Détail d'un match, partagé avec les buteurs. Rafraîchi toutes les 30 s autour du match.
function rfSummary(a, done, stats = false) {
  const k = `${rfKey(a)}|${a.event_id}`;
  const c = rfDetCache[k];
  // Requête déjà en cours (lancée par une autre carte) : on s'y abonne
  if (c?.loading) {
    c.p.then(done);
    return c;
  }
  const state = c?.data?.header?.competitions?.[0]?.status?.type?.state;
  const maxAge = state === "post" ? 3600000 : state === "in" || new Date(a.kickoff).getTime() - Date.now() < 300000 ? 175000 : 600000;
  // pop-up du match ouvert ou statistiques affichées : la fiche suit toutes les 5 minutes
  const popup = stats || !!document.querySelector(`[data-rf-popup="${CSS.escape(k)}"]`);
  if (!c || Date.now() - c.ts > maxAge || (popup && Date.now() - (c.popTs || 0) > maxAge)) {
    const popTs = popup ? Date.now() : c?.popTs;
    const entry = (rfDetCache[k] = { ...(c || {}), loading: true, ts: c ? c.ts : 0 });
    entry.p = rfDetail(a, "summary", popup)
      .then((d) => { rfDetCache[k] = { data: d, ts: Date.now(), popTs }; })
      .catch((err) => { rfDetCache[k] = { data: c?.data, error: err.message, ts: Date.now(), popTs }; });
    entry.p.then(done);
  }
  return c;
}

// Onglet « Statistiques » du popup
function rfLoadStats(box, a, fr, group = "key") {
  const draw = () => {
    if (!box.isConnected || box.hidden) return;
    const c = rfDetCache[`${rfKey(a)}|${a.event_id}`];
    if (!c || (!c.data && c.loading)) box.innerHTML = `<div class="st-wait">${fr ? "Chargement…" : "Loading…"}</div>`;
    else if (!c.data) box.innerHTML = `<div class="st-wait">${fr ? "Impossible de charger les statistiques" : "Could not load stats"} (${rfEsc(c.error)})</div>`;
    else box.innerHTML = rfStatsTabs(group, fr) + rfStatsHtml(c.data, group, fr);
    box.querySelectorAll("[data-group]").forEach((b) => (b.onclick = () => rfLoadStats(box, a, fr, b.dataset.group)));
  };
  clearInterval(box._rfTimer);
  if (!a.event_id || !a.league_code) {
    box.innerHTML = `<div class="st-wait">${fr ? "Statistiques indisponibles : redémarre Home Assistant." : "Stats unavailable: restart Home Assistant."}</div>`;
    return;
  }
  const load = () => rfSummary(a, draw, true);
  load();
  draw();
  box._rfTimer = setInterval(() => {
    if (!box.isConnected || box.hidden) return clearInterval(box._rfTimer);
    load();
  }, 30000);
}

// Carte « Statistiques » : suit le match choisi dans la carte « Journée »
class RoyalFootStatsCard extends RoyalFootBase {
  constructor() {
    super();
    this._group = "key";
    this.shadowRoot.addEventListener("click", (ev) => {
      const el = ev.target.closest && ev.target.closest("[data-group]");
      if (!el) return;
      this._group = el.dataset.group;
      this._render();
    });
  }

  connectedCallback() {
    clearInterval(this._timer);
    this._timer = setInterval(() => this._render(), 30000);
    rfSelStore.cards.add(this);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    rfSelStore.cards.delete(this);
  }

  getCardSize() {
    return 8;
  }

  _onSel() {
    this._render();
  }

  _body(st, t) {
    const fr = t === RF_TEXT.fr;
    // Uniquement le match choisi dans la carte « Journée »
    const a = rfSelStore.sel[rfKey(st.attributes)] || {};
    const title = `<div class="title"><ha-icon icon="mdi:chart-bar"></ha-icon>${rfEsc(this._config.name || a.league || st.attributes.league || (fr ? "Statistiques" : "Stats"))}</div>`;
    if (!a.event_id || !a.league_code) return `<style>${RF_STATS_CSS}</style>${title}<div class="st-wait">${fr ? "Veuillez sélectionner un match dans la carte « Journée »." : "Please select a match in the Matchday card."}</div>`;
    const c = rfSummary(a, () => this._render(), true);
    const d = c?.data ? rfStatsData(c.data) : null;
    const played = d && ["in", "post"].includes(d.state);
    const status = !d ? "" : d.state === "in" ? rfClockLabel(d.half ? "HALFTIME" : d.clock, fr) : d.state === "post" ? t.finished
      : this._fmtDate(a.kickoff, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const score = played ? `${rfEsc(d.score.home ?? 0)} - ${rfEsc(d.score.away ?? 0)}` : "–";
    const body = d ? rfStatsTabs(this._group, fr) + rfStatsHtml(c.data, this._group, fr)
      : `<div class="st-wait">${c?.error ? `${fr ? "Impossible de charger les statistiques" : "Could not load stats"} (${rfEsc(c.error)})` : (fr ? "Chargement…" : "Loading…")}</div>`;
    return `<style>${RF_STATS_CSS}</style>${title}
      <div class="st-head">${rfLogo(a.home_logo)}<div class="st-mid">${score}<small>${rfEsc(status)}</small></div>${rfLogo(a.away_logo)}</div>
      ${body}`;
  }

  static getConfigElement() {
    return rfEditor("stats");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(prochain_match|next_match)$/) };
  }
}

// ------------------------------------------------------- Popup état de forme
// Remplace l'ancienne ressource de tableau de bord (évite un double popup)
window.__rf2FormPopup = true;

// ------------------------------------------------------------- Compositions
const rfDepth = (p) => {
  const x = String(p.position?.abbreviation || "").split("-")[0];
  if (x === "G" || x === "GK") return 0;
  if (["CD", "CB", "LB", "RB", "D", "SW"].includes(x)) return 1;
  if (x === "LWB" || x === "RWB") return 1.5;
  if (x === "DM" || x === "CDM") return 2;
  if (x === "AM" || x === "CAM") return 4;
  if (["F", "CF", "ST", "LF", "RF", "LW", "RW", "S"].includes(x)) return 5;
  return 3;
};
// -2 aile gauche … +2 aile droite
const rfSide = (p) => {
  const x = String(p.position?.abbreviation || "");
  if (/^(LB|LWB|LM|LW|LF)$/.test(x)) return -2;
  if (/^(RB|RWB|RM|RW|RF)$/.test(x)) return 2;
  return /-L$/.test(x) ? -1 : /-R$/.test(x) ? 1 : 0;
};

function rfLines(team) {
  const starters = (team.roster || []).filter((p) => p.starter);
  const keeper = starters.filter((p) => rfDepth(p) === 0);
  const field = starters.filter((p) => rfDepth(p) !== 0).sort((x, y) => rfDepth(x) - rfDepth(y));
  let sizes = String(team.formation || "").split("-").map(Number);
  let lines = [];
  if (sizes.every((n) => n > 0) && sizes.reduce((s, n) => s + n, 0) === field.length) {
    let i = 0;
    lines = sizes.map((n) => field.slice(i, (i += n)));
  } else {
    for (const d of [...new Set(field.map(rfDepth))]) lines.push(field.filter((p) => rfDepth(p) === d));
  }
  return [keeper, ...lines].filter((l) => l.length);
}

const rfShort = (p) => p.athlete?.lastName || p.athlete?.shortName || p.athlete?.displayName || "?";
const rfFace = (p, team) =>
  `<span class="face" data-pn="${rfEsc(p.athlete?.displayName || p.athlete?.fullName || "")}" data-pt="${rfEsc(team || "")}"><ha-icon icon="mdi:account"></ha-icon></span>`;
// Cartons {id joueur: {y, r}}, d'après les statistiques des joueurs, sinon les faits de match
let rfCardMap = {};
function rfCards(data) {
  const map = {};
  const at = (id) => (map[id] = map[id] || { y: 0, r: 0 });
  const stat = (p, n) => Number((p.stats || []).find((s) => s.name === n)?.value ?? (p.stats || []).find((s) => s.name === n)?.displayValue ?? 0) || 0;
  for (const r of data.rosters || []) {
    for (const p of r.roster || []) {
      const id = p.athlete?.id;
      if (id == null) continue;
      const y = stat(p, "yellowCards"), rd = stat(p, "redCards");
      if (y || rd) Object.assign(at(id), { y, r: rd });
    }
  }
  const events = [...(data.keyEvents || []), ...(data.plays || [])];
  const seen = new Set();
  for (const e of events) {
    const type = String(e.type?.type || e.type?.text || e.type?.id || "").toLowerCase();
    const yellow = /yellow/.test(type) && !/red/.test(type), red = /red/.test(type);
    if (!yellow && !red) continue;
    const id = (e.participants || [])[0]?.athlete?.id;
    const key = `${e.id ?? ""}${id}${type}${e.clock?.displayValue ?? ""}`;
    if (id == null || seen.has(key)) continue;
    seen.add(key);
    // les statistiques font foi quand elles existent
    if (map[id]) continue;
    (map[`ev${id}`] = map[`ev${id}`] || { y: 0, r: 0 })[yellow ? "y" : "r"]++;
  }
  for (const k of Object.keys(map)) if (k.startsWith("ev")) { map[k.slice(2)] = map[k.slice(2)] || map[k]; delete map[k]; }
  return map;
}
// Buteurs {id joueur: nombre de buts} (hors csc et tirs au but de la séance)
let rfGoalMap = {};
function rfGoals(data) {
  const map = {};
  for (const r of data.rosters || []) {
    for (const p of r.roster || []) {
      const s = (p.stats || []).find((x) => x.name === "totalGoals");
      const n = Number(s?.value ?? s?.displayValue ?? 0) || 0;
      if (p.athlete?.id != null && n) map[p.athlete.id] = n;
    }
  }
  if (Object.keys(map).length) return map; // les statistiques font foi
  const seen = new Set();
  for (const e of [...(data.keyEvents || []), ...(data.plays || [])]) {
    const type = String(e.type?.type || e.type?.text || e.type?.id || "").toLowerCase();
    if (!/goal|scored/.test(type) || /own|miss|save/.test(type) || e.shootout) continue;
    const id = (e.participants || [])[0]?.athlete?.id;
    const key = `${e.id ?? ""}${id}${e.clock?.displayValue ?? ""}`;
    if (id == null || seen.has(key)) continue;
    seen.add(key);
    map[id] = (map[id] || 0) + 1;
  }
  return map;
}
const rfSub = (p) => {
  const c = rfCardMap[p.athlete?.id] || {};
  const g = rfGoalMap[p.athlete?.id] || 0;
  return (g ? `<span class="gl">${g > 3 ? `⚽×${g}` : "⚽".repeat(g)}</span>` : "") + (c.y ? '<b class="cd y"></b>'.repeat(Math.min(c.r ? c.y : c.y, 2)) : "") + (c.r ? '<b class="cd r"></b>' : "") +
    (p.subbedOut ? '<i class="out">▼</i>' : p.subbedIn ? '<i class="in">▲</i>' : "");
};

function rfLineupHtml(data, a, fr) {
  const rosters = data.rosters || [];
  rfCardMap = rfCards(data);
  rfGoalMap = rfGoals(data);
  const home = rosters.find((r) => r.homeAway === "home");
  const away = rosters.find((r) => r.homeAway === "away");
  if (![home, away].every((r) => r?.roster?.some((p) => p.starter))) {
    return `<div class="wait">${fr ? "Compositions pas encore disponibles.<br>Elles sont publiées environ 15 min avant le coup d'envoi."
      : "Lineups not available yet.<br>They are usually published about 15 min before kick-off."}</div>`;
  }
  const half = (team, name, logo, top, level) => {
    // équipe du haut : elle attaque vers le bas, sa droite est à notre gauche
    let lines = rfLines(team).map((l) => l.slice().sort((x, y) => (top ? -1 : 1) * (rfSide(x) - rfSide(y))));
    if (!top) lines = lines.reverse();
    const head = `<div class="th">${rfLogo(logo, 26)}<b>${rfEsc(name)}</b>${rfLvl(level)}<span>${rfEsc(team.formation || "")}</span></div>`;
    const body = lines.map((l) => `<div class="line">${l.map((p) =>
      `<div class="pl">${rfFace(p, name)}<small><span class="nm">${rfEsc(p.jersey || "")} ${rfEsc(rfShort(p))}</span>${rfSub(p)}</small></div>`).join("")}</div>`).join("");
    const box = '<div class="area"></div>';
    return top ? `${head}<div class="half top">${box}${body}</div>` : `<div class="half bottom">${body}${box}</div>${head}`;
  };
  const roles = fr ? ["Gardien", "Défenseur", "Milieu", "Attaquant", "Remplaçant"] : ["Goalkeeper", "Defender", "Midfielder", "Forward", "Substitute"];
  const role = (p) => {
    const x = String(p.athlete?.position?.abbreviation || p.position?.abbreviation || "");
    return roles[{ G: 0, D: 1, M: 2, F: 3 }[x] ?? 4];
  };
  const bench = (team, cls, tname) => (team.roster || []).filter((p) => !p.starter).map((p) =>
    `<div class="b ${cls}">${rfFace(p, tname)}<div><div class="bn"><span class="nm">${rfEsc(p.athlete?.displayName || "?")}</span>${rfSub(p)}</div>
      <small>${role(p)}${p.jersey ? ` n°${rfEsc(p.jersey)}` : ""}</small></div></div>`).join("");
  return `<div class="pitch">${half(home, a.home_team, a.home_logo, true, a.home_level)}${half(away, a.away_team, a.away_logo, false, a.away_level)}</div>
    <div class="bh">${rfLogo(a.home_logo, 30)}<b>${fr ? "Banc" : "Bench"}</b>${rfLogo(a.away_logo, 30)}</div>
    <div class="cols bench"><div>${bench(home, "", a.home_team)}</div><div>${bench(away, "r", a.away_team)}</div></div>`;
}

// Photos manquantes (absentes de la source) : cherchées côté Home Assistant (Wikimedia).
// La recherche prend un moment : la carte redemande toutes les 6 s et complète les visages au fur et à mesure.
// Attribution des portraits (licences Creative Commons)
function rfAddCredits(box, credits) {
  const entries = Object.entries(credits || {});
  if (!entries.length || !box.isConnected) return;
  let el = box.querySelector("details.cred");
  if (!el) {
    box.insertAdjacentHTML("beforeend", '<details class="cred" style="font-size:11px;opacity:.65;margin-top:8px"><summary>Photos : Wikimedia Commons</summary><div></div></details>');
    el = box.querySelector("details.cred");
  }
  const list = el.lastElementChild;
  for (const [n, c] of entries) {
    if (![...list.children].some((x) => x.dataset.n === n)) {
      list.insertAdjacentHTML("beforeend", `<div data-n="${rfEsc(n)}">${rfEsc(n)} : ${rfEsc(c)}</div>`);
    }
  }
}

async function rfFillPhotos(box) {
  const hass = document.querySelector("home-assistant")?.hass;
  if (!hass?.connection) return;
  const faces = () => [...box.querySelectorAll(".face[data-pn]")].filter((f) => f.getAttribute("data-pn") && !f.querySelector("img"));
  for (let round = 0; round < 20 && box.isConnected; round++) {
    const todo = faces();
    if (!todo.length) return;
    const seen = new Set();
    const players = [];
    for (const f of todo) {
      const name = f.getAttribute("data-pn");
      if (seen.has(name)) continue;
      seen.add(name);
      players.push({ name, team: f.getAttribute("data-pt") || "" });
    }
    let res;
    try {
      res = await hass.connection.sendMessagePromise({ type: "royal_foot_tv/player_photos", players });
    } catch (e) {
      return; // intégration pas à jour : on garde l'icône
    }
    rfAddCredits(box, res.credits);
    for (const f of todo) {
      const url = res.photos?.[f.getAttribute("data-pn")];
      if (url) {
        f.insertAdjacentHTML("beforeend", `<img src="${rfEsc(url)}" onerror="this.remove()">`);
        f.removeAttribute("data-pn");
      } else if (url === "") f.removeAttribute("data-pn"); // aucune photo nulle part
    }
    if (!(res.pending || []).length) return;
    await new Promise((ok) => setTimeout(ok, 6000));
  }
}

async function rfLoadLineups(box, a, fr) {
  box.innerHTML = `<div class="wait">${fr ? "Chargement…" : "Loading…"}</div>`;
  try {
    box.innerHTML = rfLineupHtml(await rfDetail(a, "lineups"), a, fr);
    rfFillPhotos(box);
  } catch (err) {
    box.innerHTML = `<div class="wait">${fr ? "Impossible de charger les compositions" : "Could not load lineups"} (${rfEsc(err.message)})</div>`;
  }
}

// Tirs au but : ligne « tab. 4 - 3 » affichée sous le score du temps réglementaire
function rfPens(hp, ap, tabLabel) {
  if (hp == null || ap == null) return "";
  return `<div class="pens">${tabLabel || "tab."} ${hp} - ${ap}</div>`;
}

function rfFormPopup(a, t, theme, withStats) {
  const fr = t === RF_TEXT.fr;
  const label = { V: t.win, N: t.draw, D: t.loss };
  const dot = (r) => `<span class="dot ${["V", "N", "D"].includes(r) ? r : ""}">${label[r] || "?"}</span>`;
  const column = (name, logo, list, level) => {
    const rows = list.map((m) => `<div class="row">${dot(m.result)}<div>
      <b>${rfEsc(m.score ?? "-")} - ${rfEsc(m.opponent_score ?? "-")}</b> ${rfEsc(m.opponent)}${rfLvl(m.opponent_level)}
      <small>${m.at_home ? (fr ? "Domicile" : "Home") : (fr ? "Extérieur" : "Away")} · ${new Date(m.date).toLocaleDateString(fr ? "fr-FR" : "en-GB", { day: "2-digit", month: "2-digit" })}</small></div></div>`).join("");
    return `<div class="team">${rfLogo(logo, 52)}<h3>${rfEsc(name)}${rfLvl(level)}</h3>
      <div class="form">${list.map((m) => dot(m.result)).join("")}</div>
      ${rows || `<small>${t.noData}</small>`}</div>`;
  };
  // Score en en-tête (match en cours ou terminé), avec les tirs au but le cas échéant
  const played = ["in", "post"].includes(a.match_state) && a.home_score != null && a.away_score != null;
  const score = played
    ? `<div class="hs">${rfEsc(a.home_score)} - ${rfEsc(a.away_score)}${rfPens(a.home_pens, a.away_pens)}</div>`
    : "<span></span>";
  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "open" });
  queueMicrotask(() => rfWatchCrests(root, () => rfCrestMode));
  root.innerHTML = `<style>
    .back{position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.65);display:flex;align-items:center;justify-content:center;padding:12px}
    .box{box-sizing:border-box;width:100%;max-width:520px;max-height:85vh;overflow:auto;overscroll-behavior:contain;border-radius:18px;padding:16px;
      background:var(--card-background-color,#1c1c1e);color:var(--primary-text-color,#fff);font-family:var(--primary-font-family,sans-serif)}
    header{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:8px;font-weight:700}
    header>span:first-child{font-size:15px;line-height:1.2}
    header>button{justify-self:end}
    header .hs{justify-self:center;font-size:22px;line-height:1.2;white-space:nowrap;padding:5px 18px;border-radius:14px;
      border:2px solid var(--primary-color,#2aa5e0);background:var(--secondary-background-color,#2a2a2e)}
    header .hs{text-align:center}
    header .pens{font-size:13px;font-weight:700;letter-spacing:.5px;opacity:.75}
    button{background:none;border:0;color:inherit;font-size:26px;cursor:pointer}
    .cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px}
    .team{text-align:center}.team img{object-fit:contain}em.lvl{font-style:normal;font-size:10px;font-weight:700;padding:2px 5px;margin-left:6px;border-radius:6px;background:rgba(128,128,128,.28);vertical-align:middle}h3{margin:6px 0;font-size:15px}
    .form{display:flex;justify-content:center;gap:4px;margin-bottom:10px}
    .dot{display:inline-flex;flex:none;width:22px;height:22px;border-radius:50%;align-items:center;justify-content:center;font-size:12px;font-weight:700;color:#fff;background:#666}
    .dot.V{background:#2e9e5b}.dot.N{background:#8d99b3}.dot.D{background:#d64545}
    .row{display:flex;gap:6px;align-items:center;text-align:left;font-size:13px;padding:6px 0;border-top:1px solid rgba(128,128,128,.3)}
    small{display:block;opacity:.65;font-size:11px}
    .tabs{display:flex;margin:6px 0 10px}
    .tabs button{flex:1;font-size:14px;padding:8px;border-bottom:3px solid rgba(128,128,128,.3)}
    .tabs button.on{font-weight:700;border-bottom-color:var(--primary-color,#2aa5e0)}
    [hidden]{display:none!important}
    .pitch{background:#47704f;color:#fff;border-radius:16px;overflow:hidden}
    .th{display:flex;align-items:center;gap:8px;padding:8px 10px}.th img{object-fit:contain}
    .th span{margin-left:auto;background:#14532d;border-radius:999px;padding:3px 10px;font-weight:700;font-size:13px}
    .half{display:flex;flex-direction:column;gap:16px;padding:10px 0;position:relative}
    .half.top{border-top:2px solid #82b08b;border-bottom:1px solid #82b08b}
    .half.bottom{border-top:1px solid #82b08b;border-bottom:2px solid #82b08b}
    .area{position:absolute;left:22%;right:22%;height:76px;border:2px solid #82b08b}
    .top .area{top:0;border-top:0}.bottom .area{bottom:0;border-bottom:0}
    .line{display:flex;position:relative}
    .pl{flex:1;min-width:0;text-align:center}
    .pl small{opacity:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:3px;padding:0 1px}
    .face{display:inline-grid;place-items:center;position:relative;flex:none;width:42px;height:42px;border-radius:12px;overflow:hidden;background:#41434d;color:#e8edf7;--mdc-icon-size:32px}
    .face img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#fff}
    .pl small{display:flex;justify-content:center;align-items:center;min-width:0}
    .nm{overflow:hidden;text-overflow:ellipsis;min-width:0}
    .bn{display:flex;align-items:center}.b.r .bn{justify-content:flex-end}
    .gl{flex:none;font-size:10px;margin-left:3px;line-height:1;white-space:nowrap}
    .cd{display:inline-block;flex:none;width:8px;height:11px;border-radius:2px;margin-left:4px}.cd.y{background:#f5c518}.cd.r{background:#e53935}
    i{flex:none;font-style:normal;font-size:9px;margin-left:3px}i.out{color:#ff7b7b}i.in{color:#6ee787}
    .bh{display:flex;justify-content:space-between;align-items:center;padding:14px 4px 8px}.bh img{object-fit:contain}
    .b{display:flex;gap:8px;align-items:center;padding:6px 0;border-top:1px solid rgba(128,128,128,.3)}
    .b.r{flex-direction:row-reverse;text-align:right}.b>div{min-width:0;flex:1}
    .bn{font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .wait{text-align:center;padding:28px 8px;opacity:.8}
    ${RF_STATS_CSS}
  </style><div class="back"><div class="box">
    <header><span>${rfEsc(a.league || "")}</span>${score}<button aria-label="${fr ? "Fermer" : "Close"}">×</button></header>
    <div class="tabs"><button data-tab="form">${fr ? "Forme" : "Form"}</button><button data-tab="lineups">${fr ? "Compositions" : "Lineups"}</button>${withStats ? `<button data-tab="stats">${fr ? "Statistiques" : "Stats"}</button>` : ""}</div>
    <div class="cols" data-panel="form">${column(a.home_team, a.home_logo, a.home_form || [], a.home_level)}${column(a.away_team, a.away_logo, a.away_form || [], a.away_level)}</div>
    <div data-panel="lineups"></div>
    ${withStats ? '<div data-panel="stats"></div>' : ""}
  </div></div>`;
  // Cadre du score aux couleurs du design de la carte (différent selon la compétition)
  const frame = root.querySelector(".hs");
  if (frame && theme) {
    if (theme.bg) frame.style.background = theme.bg;
    if (theme.fg) frame.style.color = theme.fg;
    const edge = theme.accent || theme.title || theme.border;
    if (edge) frame.style.borderColor = edge;
  }
  const close = () => {
    host.remove();
    window.removeEventListener("location-changed", close);
    window.removeEventListener("popstate", close);
  };
  root.querySelector("header button").onclick = close;
  const show = (tab) => {
    root.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    root.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== tab));
    // rechargé à chaque ouverture de l'onglet (remplacements pendant le match)
    if (tab === "lineups") rfLoadLineups(root.querySelector('[data-panel="lineups"]'), a, fr);
    if (tab === "stats") rfLoadStats(root.querySelector('[data-panel="stats"]'), a, fr);
  };
  root.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => show(b.dataset.tab)));
  show("form");
  root.querySelector(".back").onclick = (e) => { if (e.target.className === "back") close(); };
  // Empêche swipe_nav de changer de vue pendant le défilement du popup
  ["touchstart", "touchmove", "touchend"].forEach((n) => host.addEventListener(n, (e) => e.stopPropagation()));
  window.addEventListener("location-changed", close);
  window.addEventListener("popstate", close);
  host.setAttribute("data-rf-popup", `${rfKey(a)}|${a.event_id}`);
  document.body.appendChild(host);
}

// ------------------------------------------------------------ Prochain match
// ---------------------------------------------- Probabilité de victoire
// Fournie par Home Assistant (prévision Highlightly ou estimation locale)
function rfProba(data) {
  return data?.probabilities || null;
}

function rfProbaHtml(data, a, fr) {
  const title = `<div class="pb-title">${fr ? "Probabilité de victoire" : "Win probability"}</div>`;
  const p = rfProba(data);
  const note = p?.estimated ? `<div class="pb-none">${fr ? "Estimation d'après les résultats de la saison" : "Estimate from this season's results"}</div>` : "";
  if (!p) return `<div class="proba">${title}<div class="pb-none">${fr ? "Pas encore disponible pour ce match" : "Not available for this match yet"}</div></div>`;
  const comps = data.header?.competitions?.[0]?.competitors || [];
  const color = (side, fallback) => {
    const c = comps.find((x) => x.homeAway === side)?.team?.color;
    return /^[0-9a-f]{6}$/i.test(c || "") ? "#" + c : fallback;
  };
  const home = color("home", "#d93a32");
  const away = color("away", "#17263a");
  const col = (cls, name, value) => `<div class="${cls}"><span>${rfEsc(name)}</span><b>${value}%</b></div>`;
  return `<div class="proba">${title}${note}
    <div class="pb-cols">${col("pb-h", a.home_team, p.home)}${col("pb-d", fr ? "Match nul" : "Draw", p.draw)}${col("pb-a", a.away_team, p.away)}</div>
    <div class="pb-bar"><i style="flex:${p.home} 1 0;background:${home}"></i><i style="flex:${p.draw} 1 0;background:#d5d7dc"></i><i style="flex:${p.away} 1 0;background:${away}"></i></div>
  </div>`;
}

const RF_PROBA_CSS = `
  .proba { border-top: 1px solid var(--rf-line); margin-top: 12px; padding-top: 12px; }
  .pb-title { font-weight: 700; text-align: center; margin-bottom: 8px; }
  .pb-cols { display: grid; grid-template-columns: 1fr auto 1fr; gap: 8px; align-items: end; }
  .pb-cols span { display: block; font-size: 0.85em; color: var(--rf-muted); }
  .pb-cols b { font-size: 1.25em; font-variant-numeric: tabular-nums; }
  .pb-d { text-align: center; }
  .pb-a { text-align: right; }
  .pb-bar { display: flex; gap: 3px; margin-top: 8px; }
  .pb-bar i { height: 10px; border-radius: 5px; min-width: 6px; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.55); }
  .pb-none { text-align: center; font-size: 0.85em; color: var(--rf-muted); }
`;

class RoyalFootNextMatchCard extends RoyalFootBase {
  constructor() {
    super();
    // Clic : popup de forme (défaut), sinon l'action « tap_action » si elle est configurée
    this.shadowRoot.addEventListener("click", (ev) => {
      if (!this._config || !this._st) return;
      if (ev.target.closest && ev.target.closest("[data-reset]")) { rfSelect(this._key(), null); return; }
      if (this._config.popup !== false) {
        const cur = this._cur();
        if (cur.kickoff) {
          const cs = getComputedStyle(this);
          const theme = {};
          ["bg", "fg", "accent", "title", "border"].forEach((k) => (theme[k] = cs.getPropertyValue("--rf-" + k).trim()));
          rfFormPopup(cur, this._t, theme, this._config.popup_stats !== false);
        }
      } else if (this._config.tap_action) {
        this.dispatchEvent(new CustomEvent("hass-action", {
          bubbles: true, composed: true, detail: { config: this._config, action: "tap" },
        }));
      }
    });
  }

  setConfig(config) {
    super.setConfig(config);
    this.style.cursor = config.popup !== false || config.tap_action ? "pointer" : "";
  }

  connectedCallback() {
    super.connectedCallback();
    rfSelStore.cards.add(this);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    rfSelStore.cards.delete(this);
  }

  _key() {
    return rfKey(this._st && this._st.attributes);
  }

  // Match affiché : celui choisi dans la carte « journée », sinon celui du capteur
  _cur() {
    return rfSelStore.sel[this._key()] || (this._st && this._st.attributes) || {};
  }

  // Temps de jeu d'un match en cours : détail du match (rafraîchi toutes les 30 s), sinon valeur du capteur
  _clock(a) {
    const c = rfDetCache[`${rfKey(a)}|${a.event_id}`];
    const comp = c && c.data && c.data.header && c.data.header.competitions && c.data.header.competitions[0];
    const st = comp && comp.status;
    if (st && st.type && st.type.state === "in") {
      if (/halftime/i.test(st.type.name || "")) return "HALFTIME";
      if (st.displayClock) return String(st.displayClock);
    }
    return a.match_clock || "";
  }

  _onSel() {
    this._render();
  }

  // Buteurs (match en cours ou terminé), via le détail du match, mis en cache
  _scorers(a, t) {
    const none = { home: "", away: "" };
    if (!a.event_id || !a.league_code || !["in", "post"].includes(a.match_state)) return none;
    const c = rfSummary(a, () => this._render());
    return c && c.data ? rfScorersHtml(rfScorers(c.data, t), t) : none;
  }

  // Probabilité de victoire : avant, pendant et après le match
  _proba(a, t) {
    if (this._config.probability === false || !a.event_id || !a.league_code) return "";
    const c = rfSummary(a, () => this._render());
    if (!c || !c.data) return "";
    return `<style>${RF_PROBA_CSS}</style>${rfProbaHtml(c.data, a, t === RF_TEXT.fr)}`;
  }

  _countdown(iso, t) {
    const diff = new Date(iso).getTime() - Date.now();
    if (diff <= 60000) return t.now;
    const mins = Math.floor(diff / 60000);
    if (mins < 60) return `${t.kickoffIn} ${mins} min`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `${t.kickoffIn} ${hours} h ${String(mins % 60).padStart(2, "0")}`;
    const d = Math.floor(hours / 24);
    return `${t.kickoffIn} ${d} ${d > 1 ? t.days : t.day}`;
  }

  // Affiche uniquement le nom de la chaîne TV (sans le logo)
  // Une chaîne par ligne (superposées) : plusieurs diffuseurs ou un nom long ne doivent
  // jamais élargir la colonne centrale et écraser le nom des équipes.
  _tvHtml(a) {
    let names = Array.isArray(a.diffuseurs) ? a.diffuseurs : [];
    if (!names.length) names = String(a.diffuseurs_texte || a.diffuseur1 || "").split(" / ");
    names = names.map((n) => String(n).trim()).filter(Boolean);
    if (!names.length) return "";
    return `<div class="tv-under-time">${names.map((n) => `<span class="tv-name">${rfEsc(n)}</span>`).join("")}<a class="tv-source" href="https://www.footao.tv" target="_blank" rel="noopener" onclick="event.stopPropagation()">footao.tv</a></div>`;
  }

  _body(st, t) {
    const a = this._cur();
    if (!a.kickoff) {
      return `<div class="title">${rfEsc(this._config.name || a.team || "")}</div><div class="empty">${t.noMatch}</div>`;
    }
    const started = a.match_state === "in" || a.match_state === "post";
    const g = this._scorers(a, t);
    const mid = started
      ? `${a.home_score == null ? "" : `<div class="score">${a.home_score} - ${a.away_score}</div>`}${a.match_state === "in" && this._clock(a) ? `<div class="clock">${rfEsc(rfClockLabel(this._clock(a), t === RF_TEXT.fr))}</div>` : ""}${a.match_state === "post" ? rfPens(a.home_pens, a.away_pens) + `<span class="badge-fin">${t.finished}</span>` : ""}${a.match_state === "in" ? `<span class="badge-live">${t.live}</span>` : ""}${this._tvHtml(a)}`
      : `<div class="time">${a.time_confirmed === false ? (t === RF_TEXT.fr ? "À confirmer" : "TBC") : this._fmtDate(a.kickoff, { hour: "2-digit", minute: "2-digit" })}</div>${this._tvHtml(a)}`;
    const when = this._fmtDate(a.kickoff, { weekday: "long", day: "numeric", month: "long" });
    return `
      ${a._sel && !(this._st && this._st.attributes && this._st.attributes.knockout) ? `<div class="back" data-reset>↩ ${t.backNext}</div>` : ""}
      <div class="title"><ha-icon icon="mdi:soccer"></ha-icon>${rfEsc(a.league || "")}</div>
      <div class="match">
        <div class="team">${rfLogo(a.home_logo)}<span>${rfEsc(a.home_team)}</span>${rfLvl(a.home_level)}${g.home}</div>
        <div class="mid">${mid}</div>
        <div class="team">${rfLogo(a.away_logo)}<span>${rfEsc(a.away_team)}</span>${rfLvl(a.away_level)}${g.away}</div>
      </div>
      <div class="info">
        <div class="when">${rfEsc((a.match_state === "post" ? t.finished + " · " : "") + when)}</div>
        ${a.venue ? `<div class="muted">${rfEsc(a.venue)}${a.venue_usual ? (t === RF_TEXT.fr ? " (stade habituel)" : " (usual ground)") : ""}${a.venue_source === "wikipedia" ? " · Wikipédia (CC BY-SA)" : ""}</div>` : ""}
        ${rfPaused(a.live_paused && a.match_state !== "post", a.match_state === "in" ? a.live_data_at : null, rfLocale(this._hass))}
        ${started || a.time_confirmed === false ? "" : `<div class="count">${this._countdown(a.kickoff, t)}</div>`}
      </div>
      ${this._proba(a, t)}`;
  }

  static getConfigElement() {
    return rfEditor("next");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(prochain_match|next_match)$/) };
  }
}

// -------------------------------------------------------------------- Forme
class RoyalFootFormCard extends RoyalFootBase {
  _body(st, t) {
    const a = st.attributes;
    const list = a.last_matches || [];
    const title = `${t.form} – ${this._config.name || a.team || ""}`;
    if (!list.length) return `<div class="title">${rfEsc(title)}</div><div class="empty">${t.noData}</div>`;
    const label = { V: t.win, N: t.draw, D: t.loss };
    const cls = { V: "V", N: "N", D: "D loss" };
    const items = list
      .map((m) => {
        const mine = m.at_home ? m.home_score : m.away_score;
        const theirs = m.at_home ? m.away_score : m.home_score;
        return `<div class="f">
          ${rfLogo(m.opponent_logo)}
          <span class="pill ${cls[m.result] || "q"}">${label[m.result] || "?"}</span>
          <small>${mine ?? "-"}-${theirs ?? "-"}${m.home_pens != null ? `<br>tab. ${m.at_home ? m.home_pens : m.away_pens}-${m.at_home ? m.away_pens : m.home_pens}` : ""}</small>
        </div>`;
      })
      .join("");
    return `<div class="title"><ha-icon icon="mdi:chart-line"></ha-icon>${rfEsc(title)}</div><div class="form">${items}</div>`;
  }

  getCardSize() {
    return 2;
  }
  static getConfigElement() {
    return rfEditor("form");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(dernier_resultat|last_result)$/) };
  }
}

// --------------------------------------------------------------- Classement
class RoyalFootStandingsCard extends RoyalFootBase {
  constructor() {
    super();
    // Clic sur une ligne : choisit l'équipe (entité select), si select_entity est configuré
    this.shadowRoot.addEventListener("click", (ev) => {
      const row = ev.target && ev.target.closest ? ev.target.closest("tr[data-team]") : null;
      const entity = this._config && this._config.select_entity;
      if (!row || !entity || !this._hass) return;
      rfKeepScroll(this);
      this._hass.callService("select", "select_option", {
        entity_id: entity,
        option: row.getAttribute("data-team"),
      });
    });
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config?.entity];
    const sel = this._config?.select_entity ? hass.states[this._config.select_entity] : null;
    if (st !== this._st || sel !== this._sel) {
      this._st = st;
      this._sel = sel;
      this._render();
    }
  }

  _body(st, t) {
    const a = st.attributes;
    let rows = a.table || [];
    if (!rows.length) return `<div class="title">${t.standings}</div><div class="empty">${t.noData}</div>`;
    const max = parseInt(this._config.max_rows, 10);
    if (max > 0) rows = rows.slice(0, max);
    const hl = (Array.isArray(this._config.highlight)
      ? this._config.highlight
      : String(this._config.highlight || "").split(",")
    )
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const clickable = !!this._config.select_entity;
    const selName = String((this._sel && this._sel.state) || "").toLowerCase();
    const body = rows
      .map((r) => {
        const isSel = clickable && !!selName && r.team.toLowerCase() === selName;
        const on = isSel || hl.some((h) => r.team.toLowerCase().includes(h));
        const bg = r.zone ? `style="background:${rfEsc(r.zone)}"` : "";
        return `<tr class="${on ? "hl" : ""}${isSel ? " sel" : ""}" ${clickable ? `data-team="${rfEsc(r.team)}"` : ""} title="${rfEsc(r.zone_desc || "")}">
          <td><span class="rank" ${bg}>${r.rank}</span></td>
          <td class="t"><div class="tn">${rfLogo(r.logo)}<span>${rfEsc(r.team)}</span></div></td>
          <td class="pts">${r.points}</td><td>${r.played}</td><td class="opt">${r.wins}</td>
          <td class="opt">${r.draws}</td><td class="opt">${r.losses}</td><td>${r.goal_diff > 0 ? "+" : ""}${r.goal_diff}</td>
        </tr>`;
      })
      .join("");
    const title = this._config.name || `${t.standings} ${a.league || ""}`.trim();
    return `<div class="title"><ha-icon icon="mdi:trophy"></ha-icon>${rfEsc(title)}</div>
      <table>
        <tr><th>#</th><th class="t">${t.team}</th><th>${t.pts}</th><th>${t.played}</th>
        <th class="opt">${t.won}</th><th class="opt">${t.drawn}</th><th class="opt">${t.lost}</th><th>${t.diff}</th></tr>
        ${body}
      </table>`;
  }

  getCardSize() {
    return 8;
  }
  static getConfigElement() {
    return rfEditor("standings");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(classement|standings)$/) };
  }
}

// Étape de la compétition : « 10e journée sur 34 », « Journée 3 sur 8 », « 16es de finale »…
function rfRoundLabel(r, fr) {
  if (!r) return "";
  if (r.kind === "matchday") {
    const n = r.number, tot = r.total;
    if (fr) {
      if (r.europe) return `Journée ${n}${tot ? ` sur ${tot}` : ""}`;
      return `${n === 1 ? "1re" : n + "e"} journée${tot ? ` sur ${tot}` : ""}`;
    }
    return `Matchday ${n}${tot ? ` of ${tot}` : ""}`;
  }
  // En français, on compte les matchs (et non les équipes) : « Round of 64 » = 32es de finale
  const FR = { r64: "32es de finale", r32: "16es de finale", r16: "8es de finale", qf: "Quarts de finale",
    sf: "Demi-finales", final: "Finale", third: "Match pour la 3e place", playoff: "Barrages" };
  const EN = { r64: "Round of 64", r32: "Round of 32", r16: "Round of 16", qf: "Quarter-finals",
    sf: "Semi-finals", final: "Final", third: "Third-place match", playoff: "Play-offs" };
  if (r.stage === "round") return fr ? `${r.number === 1 ? "1er" : r.number + "e"} tour` : `Round ${r.number}`;
  return (fr ? FR : EN)[r.stage] || "";
}

// ------------------------------------------------------------------ Journée
class RoyalFootMatchdayCard extends RoyalFootBase {
  constructor() {
    super();
    // Clic sur le nom ou le logo d'une équipe : la choisit (entité select), si select_entity est configuré
    this.shadowRoot.addEventListener("click", (ev) => {
      const nav = ev.target && ev.target.closest ? ev.target.closest("[data-nav]") : null;
      if (nav) {
        const v = nav.getAttribute("data-nav");
        this._off = v === "0" ? 0 : (this._off || 0) + Number(v);
        this._render();
        return;
      }
      const el = ev.target && ev.target.closest ? ev.target.closest("[data-team]") : null;
      const entity = this._config && this._config.select_entity;
      // Par défaut, toucher une équipe sélectionne le match ; `select_team_on_tap: true` rétablit le choix de l'équipe
      if (el && entity && this._hass && this._config.select_team_on_tap) {
        rfKeepScroll(this);
        this._hass.callService("select", "select_option", {
          entity_id: entity,
          option: el.getAttribute("data-team"),
        });
        return;
      }
      // Clic sur la ligne (équipes, score ou heure) : affiche ce match dans la carte « Prochain match »
      const row = ev.target && ev.target.closest ? ev.target.closest("[data-mid]") : null;
      const m = row && this._mm && this._mm[row.getAttribute("data-mid")];
      const a = this._st && this._st.attributes;
      if (!m || !a) return;
      const key = rfKey(a);
      const cur = rfSelStore.sel[key];
      rfSelect(key, cur && cur.event_id === m.id ? null : {
        _sel: true, team: a.league, league: a.league, league_code: a.league_code, event_id: m.id,
        match_state: m.state, match_clock: m.clock, live_paused: m.live_paused, live_data_at: m.live_data_at, home_team: m.home, away_team: m.away, home_logo: m.home_logo, away_logo: m.away_logo,
        home_level: m.home_level, away_level: m.away_level, home_score: m.home_score, away_score: m.away_score,
        home_pens: m.home_pens, away_pens: m.away_pens, kickoff: m.kickoff, venue: m.venue, venue_usual: m.venue_usual, venue_source: m.venue_source, time_confirmed: m.time_confirmed,
        home_id: m.home_id, away_id: m.away_id, home_form: m.home_form, away_form: m.away_form, diffuseurs: m.diffuseurs, diffuseurs_texte: m.diffuseurs_texte,
        diffuseur1: m.diffuseur1,
      });
    });
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config?.entity];
    const sel = this._config?.select_entity ? hass.states[this._config.select_entity] : null;
    if (st !== this._st || sel !== this._sel) {
      this._st = st;
      this._sel = sel;
      this._render();
    }
  }

  connectedCallback() {
    super.connectedCallback();
    rfSelStore.cards.add(this);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    rfSelStore.cards.delete(this);
  }

  _onSel() {
    this._render();
  }

  _group(matches, withScore, t) {
    const locale = rfLocale(this._hass);
    this._mm = {};
    const selA = rfSelStore.sel[rfKey(this._st && this._st.attributes)];
    let lastDay = "";
    let html = "";
    for (const m of matches) {
      const d = new Date(m.kickoff);
      const day = d.toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "numeric" });
      if (day !== lastDay) {
        html += `<div class="day">${rfEsc(day.charAt(0).toUpperCase() + day.slice(1))}</div>`;
        lastDay = day;
      }
      const started = m.state !== "pre";
      const center = started
        ? m.state === "in" && m.home_score == null
          ? `<div class="sc t">${t.live}</div>`
          : `<div class="sc">${m.home_score ?? 0} - ${m.away_score ?? 0}${m.state === "post" ? rfPens(m.home_pens, m.away_pens) : ""}</div>`
        : `<div class="sc t">${m.time_confirmed === false ? "--:--" : d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })}</div>`;
      const clickable = !!this._config.select_entity;
      const selName = this._config.select_team_on_tap ? String((this._sel && this._sel.state) || "").toLowerCase() : "";
      const attrs = (name) =>
        clickable
          ? ` data-team="${rfEsc(name)}"${selName && String(name).toLowerCase() === selName ? ' class="sel"' : ""}`
          : "";
      const side = (cls, name, inner) =>
        clickable
          ? `<div class="${cls}"><div${attrs(name)} style="display:flex;align-items:center;gap:6px;min-width:0">${inner}</div></div>`
          : `<div class="${cls}">${inner}</div>`;
      if (m.id != null) this._mm[m.id] = m;
      const mid = m.id != null ? ` data-mid="${rfEsc(m.id)}"` : "";
      html += `<div class="row${selA && selA.event_id === m.id ? " msel" : ""}"${mid}>
        ${side("h", m.home, `${rfLvl(m.home_level)}<span>${rfEsc(m.home)}</span>${rfLogo(m.home_logo)}`)}
        ${center}
        ${side("a", m.away, `${rfLogo(m.away_logo)}<span>${rfEsc(m.away)}</span>${rfLvl(m.away_level)}`)}
      </div>${rfPaused(m.live_paused, m.state === "in" ? m.live_data_at : null, locale)}`;
    }
    return html;
  }

  _body(st, t) {
    const a = st.attributes;
    const fr = rfLocale(this._hass).startsWith("fr");
    const days = a.matchdays;
    if (!Array.isArray(days) || !days.length) {
      return `<div class="title">${t.results}</div><div class="empty">${t.noData}</div>`;
    }
    const cur = Math.min(Math.max(a.current_index || 0, 0), days.length - 1);
    const off = Math.min(Math.max(this._off || 0, -cur), days.length - 1 - cur);
    this._off = off;
    const idx = cur + off;
    const md = days[idx];
    const league = this._config.name || a.league || "";
    const label = rfRoundLabel(md.round, fr);
    const first = md.matches[0] && new Date(md.matches[0].kickoff);
    const last = md.matches[md.matches.length - 1] && new Date(md.matches[md.matches.length - 1].kickoff);
    const loc = rfLocale(this._hass);
    const fmt = (d) => d.toLocaleDateString(loc, { day: "numeric", month: "short" });
    const range = first ? (fmt(first) === fmt(last) ? fmt(first) : `${fmt(first)} – ${fmt(last)}`) : "";
    const btn = (dir, icon, disabled) =>
      `<button class="nav" data-nav="${dir}" ${disabled ? "disabled" : ""} aria-label="${dir < 0 ? (fr ? "Journée précédente" : "Previous matchday") : (fr ? "Journée suivante" : "Next matchday")}"><ha-icon icon="${icon}"></ha-icon></button>`;
    const sub = off === 0 ? "" : `<div class="back" data-nav="0">${fr ? "Revenir à la journée en cours" : "Back to current matchday"}</div>`;
    return `
      <div class="navbar">
        ${btn(-1, "mdi:chevron-left", idx <= 0)}
        <div class="navmid">
          <div class="navt">${rfEsc(label || league)}</div>
          <div class="navs">${rfEsc(label ? league + " · " : "")}${rfEsc(range)}</div>
        </div>
        ${btn(1, "mdi:chevron-right", idx >= days.length - 1)}
      </div>${sub}
      <div class="sec">${this._group(md.matches, true, t)}</div>`;
  }

  getCardSize() {
    return 8;
  }
  static getConfigElement() {
    return rfEditor("matchday");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(journee|matchday)$/) };
  }
}

// ------------------------------------------------------------ Éditeur visuel
class RoyalFootEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._build();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
  }

  _schema() {
    const t = RF_TEXT[rfLang(this._hass)];
    const schema = [
      {
        name: "entity",
        required: true,
        selector: { entity: { domain: "sensor", integration: "royal_foot_tv" } },
      },
      { name: "name", selector: { text: {} } },
      {
        name: "design",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "night", label: t.dNight },
              { value: "ha", label: t.dHa },
              { value: "light", label: t.dLight },
              { value: "stadium", label: t.dStadium },
              { value: "glass", label: t.dGlass },
              { value: "ucl", label: t.dUcl },
              { value: "uel", label: t.dUel },
              { value: "uecl", label: t.dUecl },
              { value: "cdf", label: t.dCdf },
              { value: "lp", label: t.dLp },
            ],
          },
        },
      },
    ];
    if (this.kind === "standings") {
      schema.push({ name: "max_rows", selector: { number: { min: 1, max: 20, mode: "box" } } });
      schema.push({ name: "highlight", selector: { text: {} } });
    }
    if (this.kind === "standings" || this.kind === "matchday") {
      schema.push({
        name: "select_entity",
        selector: { entity: { domain: "select", integration: "royal_foot_tv" } },
      });
    }
    if (this.kind === "matchday") schema.push({ name: "select_team_on_tap", selector: { boolean: {} } });
    return schema;
  }

  _build() {
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        this._config = ev.detail.value;
        this.dispatchEvent(
          new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true })
        );
      });
      this.appendChild(this._form);
    }
    const t = RF_TEXT[rfLang(this._hass)];
    const labels = { entity: t.entity, design: t.design, name: "Nom", crests: "Écussons", max_rows: t.rows, highlight: t.highlight, select_entity: "Entité de sélection d'équipe (clic)", select_team_on_tap: rfLang(this._hass) === "fr" ? "Toucher une équipe choisit l'équipe (au lieu du match)" : "Tapping a team selects the team (instead of the match)", default_tab: t.default_tab, popup: rfLang(this._hass) === "fr" ? "Popup forme et compositions au clic" : "Form and lineups popup on tap", probability: rfLang(this._hass) === "fr" ? "Probabilité de victoire" : "Win probability", popup_stats: rfLang(this._hass) === "fr" ? "Onglet « Statistiques » dans le popup" : "\"Stats\" tab in the popup" };
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = this._schema();
    this._form.computeLabel = (s) => labels[s.name] || s.name;
  }
}

function rfEditor(kind) {
  const el = document.createElement("royal-foot-tv-editor");
  el.kind = kind;
  return el;
}

function rfFindEntity(hass, re) {
  const ids = Object.keys(hass?.states || {}).filter(
    (id) => id.startsWith("sensor.") && re.test(id) && hass.entities?.[id]?.platform === "royal_foot_tv"
  );
  return ids[0] || "";
}

// ------------------------------------------------------- Buteurs et passeurs
Object.assign(RF_TEXT.fr, {
  scorers: "Buteurs",
  assisters: "Passeurs",
  goalsLbl: "Buts",
  assistsLbl: "Passes dé.",
  matchesLbl: "matchs",
  leadersTitle: "Meilleurs buteurs et passeurs",
  leadersName: "Buteurs et passeurs – Royal Foot TV",
  leadersDesc: "Top 10 des buteurs et top 10 des passeurs décisifs d'une compétition.",
  default_tab: "Onglet affiché par défaut",
  tabScorers: "Buteurs",
  tabAssisters: "Passeurs",
});
Object.assign(RF_TEXT.en, {
  scorers: "Top scorers",
  assisters: "Top assists",
  goalsLbl: "Goals",
  assistsLbl: "Assists",
  matchesLbl: "apps",
  leadersTitle: "Top scorers and assists",
  leadersName: "Scorers and assists – Royal Foot TV",
  leadersDesc: "Top 10 scorers and top 10 assist providers of a competition.",
  default_tab: "Tab shown by default",
  tabScorers: "Top scorers",
  tabAssisters: "Top assists",
});

const RF_LEADERS_STYLE = "<style>" +
  ".ltabs{display:flex;gap:6px;margin:2px 0 10px;padding:4px;border-radius:14px;background:var(--rf-hl)}" +
  ".ltab{flex:1;border:0;cursor:pointer;font:inherit;font-weight:600;font-size:.9em;padding:8px 6px;border-radius:10px;" +
  "background:transparent;color:var(--rf-muted);transition:background .2s,color .2s}" +
  ".ltab.on{background:var(--rf-accent);color:var(--rf-rank-fg, #fff)}" +
  "ha-card.stadium .ltab.on,ha-card.light .ltab.on,ha-card.ha .ltab.on{color:#fff}" +
  "ha-card.stadium .ltab.on{color:#14532d}" +
  ".lrow{display:flex;align-items:center;gap:10px;padding:7px 0;border-top:1px solid var(--rf-line)}" +
  ".lrow:first-of-type{border-top:0}" +
  ".lrk{flex:0 0 26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;" +
  "font-weight:700;font-size:.85em;background:var(--rf-rank);color:var(--rf-rank-fg)}" +
  ".lrow.top .lrk{background:var(--rf-title);color:#14213d}" +
  ".lph{flex:0 0 38px;width:38px;height:38px;border-radius:50%;object-fit:cover;background:var(--rf-hl);" +
  "display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.8em;color:var(--rf-soft);overflow:hidden}" +
  ".lph img{width:100%;height:100%;object-fit:cover}" +
  ".linf{flex:1;min-width:0}" +
  ".lnm{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
  ".ltm{display:flex;align-items:center;gap:5px;color:var(--rf-muted);font-size:.8em;white-space:nowrap;overflow:hidden}" +
  ".ltm img.logo{width:14px;height:14px}" +
  ".lbar{height:3px;border-radius:2px;margin-top:4px;background:var(--rf-line);overflow:hidden}" +
  ".lbar i{display:block;height:100%;background:var(--rf-accent);border-radius:2px}" +
  ".lval{flex:0 0 auto;text-align:right;font-weight:800;font-size:1.25em;line-height:1}" +
  ".lval small{display:block;margin-top:2px;font-weight:500;font-size:.5em;color:var(--rf-muted)}" +
  "</style>";

class RoyalFootLeadersCard extends RoyalFootBase {
  constructor() {
    super();
    this.shadowRoot.addEventListener("click", (ev) => {
      const b = ev.target && ev.target.closest ? ev.target.closest("button[data-tab]") : null;
      if (!b) return;
      this._tab = b.getAttribute("data-tab");
      this._render();
    });
  }

  _body(st, t) {
    const a = st.attributes;
    const tab = this._tab || (this._config.default_tab === "assisters" ? "assisters" : "scorers");
    const all = (tab === "assisters" ? a.assisters : a.scorers) || [];
    const max = parseInt(this._config.max_rows, 10) || 10;
    const rows = all.slice(0, max);
    const title = this._config.name || `${t.leadersTitle}${a.league ? " – " + a.league : ""}`;
    const unit = tab === "assisters" ? t.assistsLbl : t.goalsLbl;
    const best = rows.length ? Math.max(...rows.map((r) => r.value || 0), 1) : 1;
    const tabs = `<div class="ltabs">
      <button class="ltab${tab === "scorers" ? " on" : ""}" data-tab="scorers">⚽ ${t.scorers}</button>
      <button class="ltab${tab === "assisters" ? " on" : ""}" data-tab="assisters">🎯 ${t.assisters}</button>
    </div>`;
    const body = rows.length
      ? rows
          .map((r, i) => {
            const ini = String(r.name || "?").split(/\s+/).map((w) => w[0]).slice(-2).join("").toUpperCase();
            const photo = r.photo
              ? `<span class="lph"><img src="${rfEsc(r.photo)}" loading="lazy" onerror="this.parentNode.textContent='${rfEsc(ini)}'"></span>`
              : `<span class="lph">${rfEsc(ini)}</span>`;
            const played = r.played != null ? ` · ${r.played} ${t.matchesLbl}` : "";
            return `<div class="lrow${i === 0 ? " top" : ""}">
              <span class="lrk">${r.rank || i + 1}</span>${photo}
              <div class="linf"><div class="lnm">${rfEsc(r.name)}</div>
                <div class="ltm">${rfLogo(r.team_logo, 14)}<span>${rfEsc(r.team)}${played}</span></div>
                <div class="lbar"><i style="width:${Math.round(((r.value || 0) / best) * 100)}%"></i></div></div>
              <div class="lval">${r.value}<small>${unit}</small></div>
            </div>`;
          })
          .join("")
      : `<div class="empty">${t.noData}</div>`;
    return `${RF_LEADERS_STYLE}<div class="title"><ha-icon icon="mdi:soccer"></ha-icon>${rfEsc(title)}</div>${tabs}${a.note ? `<div class="ltm" style="margin:6px 0">${rfEsc(a.note)}</div>` : ""}${body}`;
  }

  getCardSize() {
    return 9;
  }
  static getConfigElement() {
    return rfEditor("leaders");
  }
  static getStubConfig(hass) {
    return { entity: rfFindEntity(hass, /(buteurs|scorers|leaders)/) };
  }
}

// -------------------------------------------------------------- Enregistrement
// ------------------------------------------------------------- Mes équipes
Object.assign(RF_TEXT.fr, {
  teamsName: "Mes équipes",
  teamsDesc: "Toutes tes équipes favorites : forme, prochain match et jour de match.",
  teamsTitle: "Mes équipes",
  teamsNone: "Aucune équipe trouvée (intégration Royal Foot TV configurée ?)",
  matchToday: "Jour de match",
});
Object.assign(RF_TEXT.en, {
  teamsName: "My teams",
  teamsDesc: "All your favorite teams: form, next match and match day.",
  teamsTitle: "My teams",
  teamsNone: "No team found (is the Royal Foot TV integration set up?)",
  matchToday: "Match day",
});

const RF_TEAMS_STYLE = "<style>" +
  ".tm-h{padding:14px 16px 8px;font-weight:700;font-size:1.1em;color:var(--rf-title)}" +
  ".tm{display:grid;grid-template-columns:36px minmax(0,1fr) auto;gap:10px;align-items:center;padding:10px 16px;border-top:1px solid var(--rf-line)}" +
  ".tm .logo{width:32px;height:32px;object-fit:contain}" +
  ".tm-n{font-weight:600;color:var(--rf-fg);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
  ".tm-s{font-size:.85em;color:var(--rf-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
  ".tm-r{display:flex;flex-direction:column;align-items:flex-end;gap:4px}" +
  ".tm-ps{display:flex;gap:3px}" +
  ".tm-p{font-style:normal;width:18px;height:18px;border-radius:50%;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;color:#fff}" +
  ".rV{background:var(--rf-win)}.rN{background:var(--rf-draw)}.rD{background:var(--rf-loss)}" +
  ".tm-b{font-size:.7em;font-weight:700;text-transform:uppercase;letter-spacing:.04em;padding:2px 8px;border-radius:999px;background:var(--rf-accent);color:var(--rf-rank-fg)}" +
  ".tm-b.live{background:var(--rf-loss);color:#fff}" +
  "@container (max-width:340px){.tm-ps{display:none}}" +
  "</style>";

class RoyalFootTeamsCard extends RoyalFootBase {
  static getConfigElement() {
    return rfEditor("teams");
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = config || {};
    this._lastSig = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = JSON.stringify(this._teams(hass));
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this._render();
    }
  }

  // Détecte automatiquement les capteurs Royal Foot TV : aucune entité à choisir
  _teams(hass) {
    const out = {};
    for (const [id, st] of Object.entries((hass && hass.states) || {})) {
      if (!id.startsWith("sensor.")) continue;
      const a = st.attributes;
      const reg = hass.entities && hass.entities[id];
      if (!a || !a.team || a.selection || (reg && reg.platform !== "royal_foot_tv")) continue;
      const e = out[a.team] || (out[a.team] = { name: a.team, logo: a.team_logo || "", played: [] });
      if (a.last_matches) {
        // Une même équipe peut avoir plusieurs compétitions : on réunit leurs derniers matchs
        for (const m of a.last_matches) e.played.push(m);
        if (a.team_logo) e.logo = a.team_logo;
      } else if (a.kickoff && a.opponent) {
        // Prochain match toutes compétitions confondues : un match en cours d'abord, sinon le plus proche
        const cur = e.next;
        const live = (x) => x.match_state === "in";
        const ts = (x) => new Date(x.kickoff).getTime();
        if (!cur || (live(a) && !live(cur)) || (live(a) === live(cur) && ts(a) < ts(cur))) e.next = a;
        if (a.team_logo) e.logo = a.team_logo;
      }
    }
    // Forme = les 5 derniers matchs joués, toutes compétitions confondues (du plus ancien au plus récent)
    const when = (m) => {
      const t = new Date(m.date).getTime();
      return Number.isNaN(t) ? 0 : t;
    };
    return Object.values(out).map(({ played, ...rest }) => ({
      ...rest,
      form: played.slice().sort((x, y) => when(x) - when(y)).slice(-5).map((m) => m.result),
    }));
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = this._t;
    const teams = this._teams(this._hass);
    if (!teams.length) {
      this._frame('<div class="err">' + t.teamsNone + "</div>");
      return;
    }
    const locale = rfLocale(this._hass);
    const now = new Date();
    const info = teams.map((tm) => {
      const n = tm.next;
      const d = n ? new Date(n.kickoff) : null;
      const live = !!n && n.match_state === "in";
      const today = !!d && d.toDateString() === now.toDateString();
      return { tm, n, d, live, today };
    });
    info.sort((x, y) => {
      const rk = (z) => (z.live ? 0 : z.today ? 1 : 2);
      if (rk(x) !== rk(y)) return rk(x) - rk(y);
      return (x.d ? x.d.getTime() : Infinity) - (y.d ? y.d.getTime() : Infinity);
    });
    let html = '<div class="tm-h">' + rfEsc(this._config.name || t.teamsTitle) + "</div>";
    for (const z of info) {
      let sub = t.noMatch;
      if (z.n) {
        const opp = (z.n.at_home ? "vs " : "@ ") + z.n.opponent;
        if (z.live) {
          sub = t.live + (z.n.home_score == null ? "" : " · " + z.n.home_score + " - " + z.n.away_score) + " · " + opp;
        } else {
          const when = z.today
            ? z.d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })
            : z.d.toLocaleDateString(locale, { weekday: "short", day: "numeric", month: "short" }) +
              " " + z.d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
          sub = opp + " · " + when;
        }
      }
      const badge = z.live
        ? '<span class="tm-b live">' + t.live + "</span>"
        : z.today
        ? '<span class="tm-b">' + t.matchToday + "</span>"
        : "";
      const pills = (z.tm.form || [])
        .slice(-5)
        .map((r) => '<i class="tm-p r' + rfEsc(r) + '">' + rfEsc(r) + "</i>")
        .join("");
      html +=
        '<div class="tm">' + rfLogo(z.tm.logo, 32) +
        '<div><div class="tm-n">' + rfEsc(z.tm.name) + '</div><div class="tm-s">' + rfEsc(sub) + "</div></div>" +
        '<div class="tm-r">' + badge + '<div class="tm-ps">' + pills + "</div></div></div>";
    }
    this._frame(RF_TEAMS_STYLE + html);
  }
}

// L'éditeur de cette carte n'a pas de champ « entité » (détection automatique)
const RF_EDITOR_SCHEMA = RoyalFootEditor.prototype._schema;
RoyalFootEditor.prototype._schema = function () {
  const s = RF_EDITOR_SCHEMA.call(this);
  return this.kind === "teams" ? s.filter((f) => f.name !== "entity") : s;
};

// Option animations dans editeur visuel (activee par defaut)
Object.assign(RF_TEXT.fr, { animations: "Animations", statsName: "Statistiques du match – Royal Foot TV", statsDesc: "Statistiques du match sélectionné." });
Object.assign(RF_TEXT.en, { animations: "Animations", statsName: "Match stats – Royal Foot TV", statsDesc: "Stats of the selected match." });
const RF_EDITOR_SCHEMA2 = RoyalFootEditor.prototype._schema;
RoyalFootEditor.prototype._schema = function () {
  const base = RF_EDITOR_SCHEMA2.call(this);
  base.push({ name: "animations", selector: { boolean: {} } });
  if (this.kind === "next") base.push({ name: "probability", selector: { boolean: {} } }, { name: "popup", selector: { boolean: {} } }, { name: "popup_stats", selector: { boolean: {} } });
  if (this.kind === "leaders") {
    const t = RF_TEXT[rfLang(this._hass)];
    base.push({ name: "max_rows", selector: { number: { min: 3, max: 10, mode: "box" } } });
    base.push({
      name: "default_tab",
      selector: { select: { mode: "dropdown", options: [
        { value: "scorers", label: t.tabScorers },
        { value: "assisters", label: t.tabAssisters },
      ] } },
    });
  }
  return base;
};

const RF_EDITOR_SETCFG = RoyalFootEditor.prototype.setConfig;
RoyalFootEditor.prototype.setConfig = function (config) {
  return RF_EDITOR_SETCFG.call(this, Object.assign({ animations: true }, this.kind === "next" ? { probability: true, popup: true, popup_stats: true } : {}, config));
};

const RF_CARDS = [
  ["royal-foot-tv-next-match-card", RoyalFootNextMatchCard, "nextName", "nextDesc"],
  ["royal-foot-tv-form-card", RoyalFootFormCard, "formName", "formDesc"],
  ["royal-foot-tv-standings-card", RoyalFootStandingsCard, "standingsName", "standingsDesc"],
  ["royal-foot-tv-matchday-card", RoyalFootMatchdayCard, "matchdayName", "matchdayDesc"],
  ["royal-foot-tv-teams-card", RoyalFootTeamsCard, "teamsName", "teamsDesc"],
  ["royal-foot-tv-leaders-card", RoyalFootLeadersCard, "leadersName", "leadersDesc"],
  ["royal-foot-tv-stats-card", RoyalFootStatsCard, "statsName", "statsDesc"],
];

// Écussons : la carte affiche les images personnelles ou les initiales (réglage « crests »)
let rfCrestMode = "images";
function rfInitials(src) {
  const p = new URLSearchParams(src.split("#")[1] || "");
  const name = p.get("n") || "?";
  const words = name.replace(/-/g, " ").split(/\s+/).filter((w) => w && !["fc", "de", "le", "la", "as"].includes(w.toLowerCase()));
  const text = (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || name).slice(0, 3)).toUpperCase();
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'><path d='M4 4h32v20q0 10-16 14Q4 34 4 24z' fill='hsl(${p.get("h") || 0},55%,35%)'/><text x='20' y='24' font-family='sans-serif' font-size='12' font-weight='700' fill='white' text-anchor='middle'>${text}</text></svg>`;
  return "data:image/svg+xml," + encodeURIComponent(svg);
}
function rfApplyCrests(root, mode) {
  for (const img of root.querySelectorAll("img")) {
    const src = img.getAttribute("src") || "";
    if (mode === "initials" && src.includes("/royal_foot_tv/logos/")) {
      img.dataset.orig = src;
      img.setAttribute("src", rfInitials(src));
    } else if (mode !== "initials" && img.dataset.orig) {
      const orig = img.dataset.orig;
      delete img.dataset.orig;
      img.setAttribute("src", orig);
    }
  }
}
function rfWatchCrests(root, mode) {
  new MutationObserver(() => rfApplyCrests(root, mode()))
    .observe(root, { subtree: true, childList: true, attributes: true, attributeFilter: ["src"] });
  rfApplyCrests(root, mode());
}
for (const [, klass] of RF_CARDS) {
  const connected = klass.prototype.connectedCallback;
  const setConfig = klass.prototype.setConfig;
  klass.prototype.connectedCallback = function () {
    if (connected) connected.call(this);
    if (this.shadowRoot && !this._crestWatch) {
      this._crestWatch = true;
      rfWatchCrests(this.shadowRoot, () => this._config?.crests);
      this.addEventListener("click", () => { rfCrestMode = this._config?.crests || "images"; }, true);
    }
  };
  klass.prototype.setConfig = function (config) {
    setConfig.call(this, config);
    queueMicrotask(() => this.shadowRoot && rfApplyCrests(this.shadowRoot, config.crests));
  };
}
const RF_EDITOR_SCHEMA3 = RoyalFootEditor.prototype._schema;
RoyalFootEditor.prototype._schema = function () {
  const fr = rfLang(this._hass) === "fr";
  return [...RF_EDITOR_SCHEMA3.call(this), { name: "crests", selector: { select: { mode: "list", options: [
    { value: "images", label: fr ? "Écussons (images importées)" : "Crests (imported images)" },
    { value: "initials", label: fr ? "Initiales des clubs" : "Club initials" },
  ] } } }];
};

// On déclare les cartes une fois l'interface de HA démarrée : HA installe un
// polyfill de registre d'éléments qui ne « voit » pas les éléments déclarés avant lui
// (sinon : « Custom element not found » et prévisualisations qui tournent sans fin).
function rfRegisterAll() {
  if (!customElements.get("royal-foot-tv-editor")) {
    customElements.define("royal-foot-tv-editor", RoyalFootEditor);
  }

  window.customCards = window.customCards || [];
  for (const [tag, klass, nameKey, descKey] of RF_CARDS) {
    if (!customElements.get(tag)) customElements.define(tag, klass);
    const t = RF_TEXT[(navigator.language || "en").toLowerCase().startsWith("fr") ? "fr" : "en"];
    window.customCards.push({ type: tag, name: t[nameKey], description: t[descKey], preview: false });
  }
}

customElements.whenDefined("home-assistant").then(rfRegisterAll);

console.info(`%c ROYAL-FOOT-TV %c v${RF_VERSION} `, "background:#2aa5e0;color:#fff", "background:#101a33;color:#fff");
