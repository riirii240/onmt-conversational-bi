"use strict";

// ---------------------------------------------------------------------------
// ONMT · Assistant de pilotage — page de chat (aucune dépendance externe)
// Tout le texte reçu passe par textContent : aucune injection HTML possible.
// ---------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);
const fil = $("fil"), champ = $("question"), bouton = $("envoyer");
const SVG = "http://www.w3.org/2000/svg";
let historique = [];

const EXEMPLES = [
  ["Chiffre", "Combien de touristes français sont arrivés en 2025 ?"],
  ["Classement", "Top 5 des marchés émetteurs en 2025"],
  ["Évolution", "Évolution mensuelle des nuitées à Marrakech en 2025"],
  ["Comparaison", "Compare les arrivées françaises de 2024 et 2025"],
  ["Définition", "Que veut dire TCAM ?"],
  ["Analyse", "Analyse les arrivées des MRE en 2025 et donne des recommandations"],
  ["Darija", "شحال من ليلة دازو السياح فمراكش ؟"],
  ["Matrice BCG", "Positionne les marchés émetteurs sur la matrice BCG"],
  ["Note stratégique", "Prépare une note pour Mme la Ministre sur la performance 2025"],
  ["Benchmark pays", "Compare le Maroc à la Tunisie, l'Espagne, Dubaï, la Thaïlande et le Rwanda"],
  ["Dossier multi-étapes", "Prépare le benchmarking performance et budget pour la réunion du COMEX"],
  ["Nouvel indicateur", "Crée un indicateur China Readiness = arrivées chinoises / total des arrivées x 100"],
];

// ---------- préférences (gardées dans le navigateur) ----------
function lirePref(cle, defaut) {
  try { const v = localStorage.getItem(cle); return v === null ? defaut : JSON.parse(v); }
  catch { return defaut; }
}
function ecrirePref(cle, valeur) {
  try { localStorage.setItem(cle, JSON.stringify(valeur)); } catch { /* navigation privée */ }
}

// ---------- petits outils DOM ----------
function couleur(nom) {
  return getComputedStyle(document.documentElement).getPropertyValue(nom).trim();
}

function creer(balise, texte, classe) {
  const e = document.createElement(balise);
  if (texte !== undefined && texte !== null) e.textContent = texte;
  if (classe) e.className = classe;
  return e;
}
function dessin(balise, attributs, texte) {
  const e = document.createElementNS(SVG, balise);
  for (const [k, v] of Object.entries(attributs)) e.setAttribute(k, v);
  if (texte !== undefined) e.textContent = texte;
  return e;
}
const nombreFr = (v) => (typeof v === "number"
  ? v.toLocaleString("fr-FR", { maximumFractionDigits: 2 }) : v);

// Met en évidence les grands nombres (3 444 944) et les pourcentages, sans HTML brut.
// Analyse caractère par caractère : pas d'expression régulière, donc temps linéaire.
const ESPACES = new Set([" ", "\u202f", "\u00a0"]);
const estChiffre = (c) => c >= "0" && c <= "9";

function finDeNombre(texte, i) {
  let j = i;
  while (j < texte.length && estChiffre(texte[j])) j += 1;
  // groupes de milliers : espace suivi d'exactement 3 chiffres
  while (j + 3 < texte.length + 1 && ESPACES.has(texte[j]) && estChiffre(texte[j + 1] || "")
         && estChiffre(texte[j + 2] || "") && estChiffre(texte[j + 3] || "")
         && !estChiffre(texte[j + 4] || "")) {
    j += 4;
  }
  if ((texte[j] === "," || texte[j] === ".") && estChiffre(texte[j + 1] || "")) {
    j += 1;
    while (j < texte.length && estChiffre(texte[j])) j += 1;
  }
  return j;
}

function avecChiffres(parent, texte) {
  let debut = 0, i = 0;
  while (i < texte.length) {
    if (!estChiffre(texte[i]) || (i > 0 && estChiffre(texte[i - 1]))) { i += 1; continue; }
    let j = finDeNombre(texte, i);
    let fin = j;
    if (texte[fin] === " " && texte[fin + 1] === "%") fin += 2;
    else if (texte[fin] === "%") fin += 1;
    const chiffres = texte.slice(i, j).split("").filter(estChiffre).length;
    if (fin > j || chiffres >= 5) {
      parent.append(texte.slice(debut, i), creer("span", texte.slice(i, fin), "chiffre"));
      debut = fin;
    }
    i = Math.max(fin, i + 1);
  }
  parent.append(texte.slice(debut));
  return parent;
}

const TITRES = ["constat", "lecture", "piste", "hypothèse", "résultat", "périmètre"];

// Transforme le texte de l'assistant : titres « Lecture : », listes « - », paragraphes.
function mettreEnForme(texte) {
  const bloc = creer("div", undefined, "texte");
  bloc.dir = "auto";
  let liste = null;
  for (const brute of texte.split("\n")) {
    const ligne = brute.trim();
    if (!ligne) { liste = null; continue; }
    if ("-•*".includes(ligne[0]) && ligne[1] === " ") {
      if (!liste) { liste = creer("ul"); bloc.append(liste); }
      liste.append(avecChiffres(creer("li"), ligne.slice(2).trim()));
      continue;
    }
    liste = null;
    const deuxPoints = ligne.indexOf(":");
    let entete = deuxPoints > 0 ? ligne.slice(0, deuxPoints).trim() : "";
    if (estChiffre(entete[0] || "") && entete[1] === ".") entete = entete.slice(2).trim();
    if (entete.length >= 3 && entete.length <= 40
        && TITRES.some((mot) => entete.toLowerCase().startsWith(mot))) {
      bloc.append(creer("h4", entete));
      const suite = ligne.slice(deuxPoints + 1).trim();
      if (suite) bloc.append(avecChiffres(creer("p"), suite));
      continue;
    }
    bloc.append(avecChiffres(creer("p"), ligne));
  }
  return bloc;
}

// ---------- graphique SVG (courbe ou barres) ----------
function nuage(donnees, spec) {
  const L = 720, H = 320, G = 56, B = 40, T = 16;
  const xs = donnees.map((l) => Number(l[spec.x]) || 0), ys = donnees.map((l) => Number(l[spec.y]) || 0);
  const xMax = Math.max(...xs) * 1.1, yMin = Math.min(0, ...ys) - 2, yMax = Math.max(...ys) + 2;
  const x = (v) => G + (L - G - 20) * (v / xMax), y = (v) => T + (H - T - B) * (1 - (v - yMin) / (yMax - yMin));
  const svg = dessin("svg", { viewBox: `0 0 ${L} ${H}`, class: "graphe", role: "img",
                              "aria-label": `${spec.y} selon ${spec.x}` });
  const xMoy = 100 / donnees.length, yMoy = ys.reduce((a, b) => a + b, 0) / ys.length;
  svg.append(dessin("line", { x1: x(xMoy), x2: x(xMoy), y1: T, y2: H - B, stroke: couleur("--grille"), "stroke-dasharray": "4" }));
  svg.append(dessin("line", { x1: G, x2: L - 20, y1: y(yMoy), y2: y(yMoy), stroke: couleur("--grille"), "stroke-dasharray": "4" }));
  svg.append(dessin("text", { x: L - 20, y: H - 12, "text-anchor": "end" }, "part de marché (%) →"));
  svg.append(dessin("text", { x: G, y: T - 4 }, "↑ croissance (%)"));
  donnees.forEach((l, i) => {
    const c = dessin("circle", { cx: x(xs[i]), cy: y(ys[i]), r: 6, fill: couleur("--primary"), opacity: 0.8 });
    c.append(dessin("title", {}, `${l[spec.label]} : part ${nombreFr(xs[i])} %, croissance ${nombreFr(ys[i])} %`));
    svg.append(c, dessin("text", { x: x(xs[i]) + 9, y: y(ys[i]) + 4, fill: couleur("--fg") }, l[spec.label]));
  });
  return svg;
}

function graphique(donnees, spec) {
  if (!spec || !donnees || donnees.length < 2) return null;
  if (spec.type === "scatter") return nuage(donnees, spec);
  const valeurs = donnees.map((l) => Number(l[spec.y]) || 0);
  const max = Math.max(...valeurs, 1) * 1.08;
  const L = 720, H = 260, G = 78, B = 34, T = 16;
  const pas = (L - G - 10) / donnees.length;
  const x = (i) => G + pas * (i + 0.5);
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const svg = dessin("svg", { viewBox: `0 0 ${L} ${H}`, class: "graphe", role: "img",
                              "aria-label": `${spec.y} par ${spec.x}` });
  for (const part of [0, 0.25, 0.5, 0.75, 1]) {
    svg.append(dessin("line", { x1: G, x2: L - 5, y1: y(max * part), y2: y(max * part),
                                stroke: couleur("--grille") }));
    svg.append(dessin("text", { x: G - 8, y: y(max * part) + 4, "text-anchor": "end" },
                      Math.round(max * part).toLocaleString("fr-FR")));
  }
  const saut = Math.ceil(donnees.length / 10);
  donnees.forEach((ligne, i) => {
    if (spec.type !== "line") {
      const r = dessin("rect", { x: x(i) - pas * 0.32, y: y(valeurs[i]), width: pas * 0.64,
                                 height: Math.max(0, H - B - y(valeurs[i])), rx: 4,
                                 fill: i === 0 ? couleur("--primary") : couleur("--primary2") });
      r.append(dessin("title", {}, `${ligne[spec.x]} : ${nombreFr(valeurs[i])}`));
      svg.append(r);
      if (donnees.length <= 12) {
        svg.append(dessin("text", { x: x(i), y: y(valeurs[i]) - 5, "text-anchor": "middle",
                                    fill: couleur("--primary") }, nombreFr(valeurs[i])));
      }
    }
    if (i % saut === 0) {
      svg.append(dessin("text", { x: x(i), y: H - 12, "text-anchor": "middle" }, ligne[spec.x]));
    }
  });
  if (spec.type === "line") {
    const pts = valeurs.map((v, i) => `${x(i)},${y(v)}`);
    svg.append(dessin("polygon", { points: `${x(0)},${H - B} ${pts.join(" ")} ${x(valeurs.length - 1)},${H - B}`,
                                   fill: couleur("--primary"), opacity: 0.08 }));
    svg.append(dessin("polyline", { points: pts.join(" "), fill: "none", stroke: couleur("--primary"),
                                    "stroke-width": 2.5, "stroke-linejoin": "round" }));
    valeurs.forEach((v, i) => {
      const c = dessin("circle", { cx: x(i), cy: y(v), r: 3.5, fill: couleur("--bg"), stroke: couleur("--primary"),
                                   "stroke-width": 2 });
      c.append(dessin("title", {}, `${donnees[i][spec.x]} : ${nombreFr(v)}`));
      svg.append(c);
    });
  }
  return svg;
}

function tableau(donnees) {
  const zone = creer("div", undefined, "tableau");
  const table = creer("table");
  const colonnes = Object.keys(donnees[0]);
  const entete = table.createTHead().insertRow();
  colonnes.forEach((c) => entete.append(creer("th", c)));
  const corps = table.createTBody();
  donnees.forEach((ligne) => {
    const rangee = corps.insertRow();
    colonnes.forEach((c) => {
      const cellule = rangee.insertCell();
      cellule.textContent = nombreFr(ligne[c]);
      if (typeof ligne[c] === "number") cellule.className = "n";
    });
  });
  zone.append(table);
  return zone;
}

function detail(titre, contenu, ouvert = false) {
  const bloc = creer("details");
  bloc.open = ouvert;
  bloc.append(creer("summary", titre), contenu);
  return bloc;
}

// ---------- affichage d'une réponse complète ----------
function afficherReponse(carte, reponse, etapes, duree) {
  carte.replaceChildren();
  carte.classList.toggle("refus", Boolean(reponse.refus));

  const meta = creer("div", undefined, "meta");
  (reponse.agents || []).forEach((a) => meta.append(creer("span", a, "puce agent")));
  if (reponse.langue) meta.append(creer("span", reponse.langue.toUpperCase(), "puce"));
  meta.append(creer("span", `⏱ ${duree.toFixed(1).replace(".", ",")} s`, "puce"));
  carte.append(meta, mettreEnForme(reponse.reponse || ""));

  const schema = graphique(reponse.donnees, reponse.graphique);
  if (schema) carte.append(schema);

  if (reponse.lien && reponse.lien.url) {
    const a = creer("a", `Ouvrir la note (${reponse.lien.classification})`, "ouvrir");
    a.href = reponse.lien.url; a.target = "_blank"; a.rel = "noopener";
    carte.append(a);
    if (reponse.lien.email) {
      const m = creer("a", "Télécharger l'e-mail prêt à envoyer", "ouvrir");
      m.href = reponse.lien.email; m.style.marginLeft = "8px";
      carte.append(m);
    }
    chargerNotes().catch(console.error);
  }
  if (reponse.sources && reponse.sources.length) {
    const zone = creer("div", undefined, "sources");
    reponse.sources.forEach((s) => zone.append(creer("span",
      s.qvd ? `${s.qvd} · ${s.filtres || "toutes les lignes"}`
            : `${s.document}${s.kpi ? " · KPI " + s.kpi : ""}`, "source")));
    carte.append(zone);
  }
  if (reponse.donnees && reponse.donnees.length > 1) {
    carte.append(detail(`Données (${reponse.donnees.length} lignes)`, tableau(reponse.donnees)));
  }
  if (lirePref("voirRaisonnement", false) && etapes.length) {
    const ol = creer("ol");
    etapes.forEach((e) => ol.append(creer("li", e)));
    carte.append(detail(`Raisonnement (${etapes.length} étapes)`, ol));
  }
  if (lirePref("voirSql", false) && reponse.sql) {
    carte.append(detail("Requête SQL", creer("pre", reponse.sql)));
  }
  const actions = creer("div", undefined, "actions");
  const copier = creer("button", "Copier");
  copier.type = "button";
  copier.onclick = async () => {
    try { await navigator.clipboard.writeText(reponse.reponse); copier.textContent = "Copié"; }
    catch { copier.textContent = "Copie impossible"; }
  };
  actions.append(copier);
  carte.append(actions);
}

// ---------- lecture du flux Server-Sent Events ----------
async function lireFlux(reponseHttp, traiter) {
  const lecteur = reponseHttp.body.getReader();
  const decodeur = new TextDecoder();
  let tampon = "";
  for (;;) {
    const { done, value } = await lecteur.read();
    if (done) break;
    tampon += decodeur.decode(value, { stream: true });
    const blocs = tampon.split("\n\n");
    tampon = blocs.pop();
    for (const bloc of blocs) {
      const [evenement, donnees] = bloc.split("\n");
      traiter(evenement.slice("event: ".length), JSON.parse(donnees.slice("data: ".length)));
    }
  }
}

// ---------- envoi d'une question ----------
async function envoyer(question) {
  $("accueil")?.remove();
  fil.append(creer("div", question, "moi"));
  const ligne = creer("div", undefined, "bot");
  const carte = creer("div", undefined, "carteReponse");
  ligne.append(creer("div", "ONMT", "avatar"), carte);
  fil.append(ligne);

  const attente = creer("div", undefined, "attente");
  const points = creer("span", undefined, "points");
  points.append(creer("i"), creer("i"), creer("i"));
  const statut = creer("span", "Analyse de la question…");
  attente.append(points, statut);
  carte.append(attente);
  ligne.scrollIntoView({ behavior: "smooth", block: "end" });

  const debut = performance.now();
  const etapes = [];
  let termine = false;
  try {
    const http = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        utilisateur: $("utilisateur").value || "anonyme",
        profil: $("profil").value,
        historique: historique.slice(-100),  // 50 échanges (exigence 5)
      }),
    });
    if (!http.ok) throw new Error(`erreur ${http.status}`);
    await lireFlux(http, (nom, contenu) => {
      if (nom === "etape") { etapes.push(contenu); statut.textContent = contenu; }
      if (nom === "erreur") throw new Error(contenu);
      if (nom === "fin") {
        termine = true;
        afficherReponse(carte, contenu, contenu.etapes || etapes, (performance.now() - debut) / 1000);
        historique.push({ role: "user", content: question },
                        { role: "assistant", content: contenu.reponse });
      }
    });
    if (!termine) throw new Error("réponse interrompue");
  } catch (erreur) {
    carte.replaceChildren(creer("p", `Impossible d'obtenir la réponse (${erreur.message}).`, "erreur"));
  }
  ligne.scrollIntoView({ behavior: "smooth", block: "end" });
}

// ---------- alertes proactives (exigence 9 : mode PUSH, sans requête humaine) ----------
const alertesVues = new Set();
let premierChargement = true;

function afficherAlertes(rapport) {
  const zone = $("alertes");
  const liste = rapport.alertes || [];
  $("nbAlertes").textContent = liste.length;
  $("nbAlertes").classList.toggle("actif", liste.length > 0);
  zone.replaceChildren();
  if (!liste.length) {
    zone.append(creer("p", rapport.analyse_le ? "Aucune anomalie détectée." : "Pas encore d'analyse.", "vide"));
    return;
  }
  liste.forEach((a) => {
    const bouton = creer("button", undefined, `alerte ${a.gravite}`);
    bouton.type = "button";
    const titre = creer("b");
    const pct = `${a.variation > 0 ? "+" : ""}${(a.variation * 100).toFixed(1).replace(".", ",")} %`;
    titre.append(`${a.agent} · ${a.dimension}`, creer("span", pct));
    bouton.append(titre, a.message);
    const chaine = (a.collaboration || []).map((c) => c.agent.replace("Agent ", "")).join(" → ");
    if (chaine) bouton.append(creer("small", chaine, "chaine"));
    const details = creer("div", undefined, "constats");
    details.hidden = true;
    (a.collaboration || []).forEach((c) => {
      const ligne = creer("p");
      ligne.append(creer("b", `${c.agent} : `), c.constat);
      details.append(ligne);
    });
    const nuitees = a.indicateur === "nuitees";
    const analyser = creer("a", "Analyser dans le chat →", "analyser");
    analyser.href = "#";
    analyser.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      poser(`Analyse les ${nuitees ? "nuitées à" : "arrivées du marché"} ${a.dimension} `
        + `et explique l'écart de ${pct} de ${a.date} par rapport à l'attendu`);
    };
    details.append(analyser);
    bouton.append(details);
    bouton.onclick = () => { details.hidden = !details.hidden; };
    zone.append(bouton);
    if (!alertesVues.has(a.id) && !premierChargement) {
      const toast = creer("div", `Nouvelle alerte — ${a.message}`, "toast");
      document.body.append(toast);
      setTimeout(() => toast.remove(), 9000);
    }
    alertesVues.add(a.id);
  });
  premierChargement = false;
}

async function chargerNotes() {
  const profil = $("profil").value;
  try {
    const notes = await (await fetch(`/rapports?profil=${encodeURIComponent(profil)}`)).json();
    const zone = $("notes");
    zone.replaceChildren();
    if (!notes.length) { zone.append(creer("p", "Aucune note pour ce profil.", "vide")); return; }
    notes.slice(0, 6).forEach((n) => {
      const a = creer("a", n.titre, "note");
      a.href = `/rapports/${n.id}?profil=${encodeURIComponent(profil)}`; a.target = "_blank";
      a.append(creer("small", `${n.classification} · v${n.version} · ${n.cree_le.slice(0, 10)}`));
      zone.append(a);
    });
  } catch { /* API indisponible */ }
}

$("fichierCsv").onchange = async () => {
  const fichier = $("fichierCsv").files[0];
  if (!fichier) return;
  $("accueil")?.remove();
  const ligne = creer("div", undefined, "bot");
  const carte = creer("div", undefined, "carteReponse");
  ligne.append(creer("div", "ONMT", "avatar"), carte);
  fil.append(creer("div", `Injection de la source « ${fichier.name} »`, "moi"), ligne);
  try {
    const http = await fetch("/sources/csv", { method: "POST", headers: { "Content-Type": "application/json" },
                                              body: JSON.stringify({ contenu: await fichier.text() }) });
    const r = await http.json();
    if (!http.ok) throw new Error(r.detail || http.status);
    const details = [...r.divergentes.map((d) => `- ${d.cle} ${d.date} : CSV ${nombreFr(d.csv)} / QVD ${nombreFr(d.qvd)} (${(d.ecart * 100).toFixed(1)} %)`),
                     ...r.nouvelles.map((d) => `- ${d.cle} ${d.date} : ${nombreFr(d.csv)} (absente du QVD)`)];
    carte.append(mettreEnForme(`Vérification croisée : ${r.message}\n${details.join("\n")}`));
  } catch (erreur) {
    carte.append(creer("p", `Source refusée : ${erreur.message}`, "erreur"));
  }
  $("fichierCsv").value = "";
  ligne.scrollIntoView({ behavior: "smooth", block: "end" });
};

async function chargerAlertes() {
  const profil = encodeURIComponent($("profil").value);
  try { afficherAlertes(await (await fetch(`/alertes?profil=${profil}`)).json()); }
  catch { /* API indisponible */ }
}

// ---------- initialisation de la page ----------
function poser(question) {
  if (bouton.disabled) return;
  champ.value = question;
  $("formulaire").requestSubmit();
  $("cote").classList.remove("ouvert");
}

EXEMPLES.forEach(([genre, question]) => {
  const b = creer("button", undefined, "exemple");
  b.type = "button";
  b.append(creer("em", genre), question);
  b.onclick = () => poser(question);
  $("exemples").append(b);
});
const CARTES = ["Chiffre", "Matrice BCG", "Note stratégique", "Nouvel indicateur", "Analyse", "Darija"];
EXEMPLES.filter(([genre]) => CARTES.includes(genre)).forEach(([genre, question]) => {
  const c = creer("button", undefined, "carte");
  c.type = "button";
  const MOTIFS = { "Chiffre": "zellige", "Matrice BCG": "rosace", "Note stratégique": "arche",
    "Nouvel indicateur": "etoile", "Analyse": "lanterne", "Darija": "fontaine" };
  c.append(creer("span", undefined, `carte-icone motif-${MOTIFS[genre] || "etoile"}`), creer("b", genre), question);
  c.onclick = () => poser(question);
  $("cartes").append(c);
});

for (const id of ["voirRaisonnement", "voirSql"]) {
  $(id).checked = lirePref(id, false);
  $(id).onchange = () => ecrirePref(id, $(id).checked);
}
$("profil").value = lirePref("profil", "direction");
$("utilisateur").value = lirePref("utilisateur", "rihab");
const majBadge = () => {
  $("profilBadge").textContent = `Profil : ${$("profil").selectedOptions[0].textContent}`;
};
$("profil").onchange = () => { ecrirePref("profil", $("profil").value); majBadge(); };
$("utilisateur").onchange = () => ecrirePref("utilisateur", $("utilisateur").value);
majBadge();

$("nouvelle").onclick = () => { historique = []; location.reload(); };
$("menu").onclick = () => $("cote").classList.toggle("ouvert");
$("fermer").onclick = () => $("cote").classList.remove("ouvert");
document.querySelector("main").addEventListener("click", () => $("cote").classList.remove("ouvert"));

champ.addEventListener("input", () => {
  champ.style.height = "auto";
  champ.style.height = `${Math.min(champ.scrollHeight, 160)}px`;
});
champ.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("formulaire").requestSubmit(); }
});
$("formulaire").addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = champ.value.trim();
  if (!question || bouton.disabled) return;
  champ.value = "";
  champ.style.height = "auto";
  bouton.disabled = true;
  await envoyer(question);
  bouton.disabled = false;
  champ.focus();
});

fetch("/health").then((r) => r.json()).then(() => {
  $("etat").className = "pastille ok"; $("etatTexte").textContent = "Assistant connecté";
}).catch(() => {
  $("etat").className = "pastille ko"; $("etatTexte").textContent = "API injoignable";
});
$("analyser").onclick = async () => {
  $("analyser").textContent = "Analyse…";
  try { afficherAlertes(await (await fetch(`/alertes/analyser?profil=${$("profil").value}`, { method: "POST" })).json()); }
  catch { /* pas de QVD (Azure) */ }
  $("analyser").textContent = "Relancer l'analyse";
};
chargerAlertes().catch(console.error);
chargerNotes().catch(console.error);
$("profil").addEventListener("change", () => { chargerNotes().catch(console.error); });
setInterval(() => { chargerAlertes().catch(console.error); }, 20000);
champ.focus();


/* ---------- bandeau de KPI (cockpit) ---------- */
function sparkline(serie) {
  if (!serie || serie.length < 2) return null;
  const L = 96, H = 30, max = Math.max(...serie), min = Math.min(...serie);
  const pts = serie.map((v, i) => `${(i / (serie.length - 1)) * L},${H - 3 - ((v - min) / (max - min || 1)) * (H - 6)}`);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${L} ${H}`); svg.setAttribute("class", "spark");
  const aire = document.createElementNS(svg.namespaceURI, "polygon");
  aire.setAttribute("points", `0,${H} ${pts.join(" ")} ${L},${H}`);
  const ligne = document.createElementNS(svg.namespaceURI, "polyline");
  ligne.setAttribute("points", pts.join(" "));
  svg.append(aire, ligne);
  return svg;
}

async function chargerCockpit() {
  const zone = $("cockpit");
  let donnees;
  try {
    const r = await fetch(`/kpis?profil=${$("profil").value}`);
    if (!r.ok) throw new Error(r.status);
    donnees = await r.json();
  } catch { zone.hidden = true; return; }
  zone.hidden = false;
  zone.replaceChildren();
  donnees.cartes.forEach((c) => {
    const carte = creer("div", undefined, `kpi kpi-${c.cle}`);
    carte.title = `Source : ${c.source} · année ${donnees.annee}`;
    carte.append(creer("span", c.libelle, "kpi-libelle"), creer("strong", c.affichage, "kpi-valeur"));
    if (c.variation !== null && c.variation !== undefined) {
      const v = (c.variation * 100).toFixed(1).replace(".", ",");
      carte.append(creer("span", `${c.variation >= 0 ? "▲ +" : "▼ "}${v} % vs ${donnees.annee - 1}`,
        `kpi-var ${c.variation >= 0 ? "hausse" : "baisse"}`));
    } else if (c.cle === "alertes") {
      carte.append(creer("span", c.valeur ? "à examiner" : "tout est normal",
        `kpi-var ${c.valeur ? "baisse" : "hausse"}`));
      if (c.valeur) carte.classList.add("alerte-on");
    } else {
      carte.append(creer("span", `année ${donnees.annee}`, "kpi-var"));
    }
    const s = sparkline(c.serie);
    if (s) carte.append(s);
    else carte.append(creer("span", undefined,
      `kpi-icone motif-${c.cle === "alertes" ? (c.valeur ? "cloche" : "etoile") : "valise"}`));
    zone.append(carte);
  });
}

/* ---------- thème clair / sombre ---------- */
function appliquerTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const lune = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';
  const soleil = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>';
  $("theme").innerHTML = theme === "sombre" ? `${soleil}<span>Jour</span>` : `${lune}<span>Nuit</span>`;
  try { localStorage.setItem("onmt-theme", theme); } catch { /* stockage indisponible */ }
}
let themeInitial = "clair";
try {
  themeInitial = localStorage.getItem("onmt-theme")
    || (matchMedia("(prefers-color-scheme: dark)").matches ? "sombre" : "clair");
} catch { /* stockage indisponible */ }
appliquerTheme(themeInitial);
$("theme").onclick = () => appliquerTheme(document.documentElement.dataset.theme === "sombre" ? "clair" : "sombre");

chargerCockpit().catch(console.error);
$("profil").addEventListener("change", () => { chargerCockpit().catch(console.error); });
setInterval(() => { chargerCockpit().catch(console.error); }, 60000);
