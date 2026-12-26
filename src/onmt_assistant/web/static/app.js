"use strict";

const fil = document.getElementById("fil");
const champ = document.getElementById("question");
const bouton = document.querySelector("#formulaire button");
const historique = [];
const SVG = "http://www.w3.org/2000/svg";

// Tout le texte passe par textContent : aucune injection HTML possible.
function creer(balise, texte, classe) {
  const element = document.createElement(balise);
  if (texte !== undefined) element.textContent = texte;
  if (classe) element.className = classe;
  return element;
}

function dessin(balise, attributs, texte) {
  const element = document.createElementNS(SVG, balise);
  for (const [nom, valeur] of Object.entries(attributs)) element.setAttribute(nom, valeur);
  if (texte !== undefined) element.textContent = texte;
  return element;
}

function graphique(donnees, spec) {
  if (!spec || !donnees.length) return null;
  const valeurs = donnees.map((ligne) => Number(ligne[spec.y]) || 0);
  const max = Math.max(...valeurs, 1);
  const L = 640, H = 240, G = 80, B = 30, T = 15;
  const pas = (L - G - 10) / donnees.length;
  const x = (i) => G + pas * (i + 0.5);
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const svg = dessin("svg", { viewBox: `0 0 ${L} ${H}`, role: "img",
                              "aria-label": `${spec.y} par ${spec.x}` });
  for (const part of [0, 0.5, 1]) {
    svg.append(dessin("line", { x1: G, x2: L, y1: y(max * part), y2: y(max * part),
                                stroke: "#d3ded9" }));
    svg.append(dessin("text", { x: G - 6, y: y(max * part) + 4, "text-anchor": "end" },
                      Math.round(max * part).toLocaleString("fr-FR")));
  }
  const saut = Math.ceil(donnees.length / 8);
  donnees.forEach((ligne, i) => {
    if (spec.type !== "line") {
      svg.append(dessin("rect", { x: x(i) - pas * 0.35, y: y(valeurs[i]), width: pas * 0.7,
                                  height: H - B - y(valeurs[i]), fill: "#0b5d4b" }));
    }
    if (i % saut === 0) {
      svg.append(dessin("text", { x: x(i), y: H - 10, "text-anchor": "middle" }, ligne[spec.x]));
    }
  });
  if (spec.type === "line") {
    svg.append(dessin("polyline", { fill: "none", stroke: "#0b5d4b", "stroke-width": 2,
                                    points: valeurs.map((v, i) => `${x(i)},${y(v)}`).join(" ") }));
    valeurs.forEach((v, i) => svg.append(dessin("circle", { cx: x(i), cy: y(v), r: 3,
                                                            fill: "#0b5d4b" })));
  }
  return svg;
}

function tableau(donnees) {
  const table = creer("table");
  const colonnes = Object.keys(donnees[0]);
  const entete = table.insertRow();
  colonnes.forEach((c) => entete.append(creer("th", c)));
  donnees.forEach((ligne) => {
    const rangee = table.insertRow();
    colonnes.forEach((c) => { rangee.insertCell().textContent = ligne[c]; });
  });
  return table;
}

function detail(titre, contenu) {
  const bloc = creer("details");
  bloc.append(creer("summary", titre), contenu);
  return bloc;
}

function completer(zone, reponse) {
  const schema = graphique(reponse.donnees, reponse.graphique);
  if (schema) zone.append(schema);
  if (reponse.donnees.length) zone.append(detail("Données", tableau(reponse.donnees)));
  if (reponse.sources.length) {
    const liste = creer("ul");
    reponse.sources.forEach((s) => liste.append(creer("li",
      s.qvd ? `${s.qvd} — ${s.filtres}` : `${s.document}${s.kpi ? " (KPI " + s.kpi + ")" : ""}`)));
    zone.append(detail("Sources", liste));
  }
  if (reponse.sql) zone.append(detail("Requête SQL", creer("pre", reponse.sql)));
}

// Le serveur envoie des blocs "event: ...\ndata: ...\n\n" (Server-Sent Events).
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

async function envoyer(question) {
  fil.append(creer("div", question, "message moi"));
  const zone = creer("div", undefined, "message");
  const etapes = creer("ol");
  const raisonnement = detail("Raisonnement", etapes);
  raisonnement.open = true;
  const texte = creer("p", "…");
  zone.append(raisonnement, texte);
  fil.append(zone);

  let ecrit = "";
  let termine = false;
  const corps = {
    question,
    utilisateur: document.getElementById("utilisateur").value || "anonyme",
    profil: document.getElementById("profil").value,
    historique: [...historique],
  };
  try {
    const http = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corps),
    });
    if (!http.ok) throw new Error(`Erreur ${http.status}`);
    await lireFlux(http, (nom, contenu) => {
      if (nom === "etape") etapes.append(creer("li", contenu));
      if (nom === "erreur") throw new Error(contenu);
      if (nom === "token") { ecrit += contenu; texte.textContent = ecrit; }
      if (nom === "fin") {
        termine = true;
        texte.textContent = contenu.reponse;
        completer(zone, contenu);
        historique.push({ role: "user", content: question },
                        { role: "assistant", content: contenu.reponse });
      }
    });
    if (!termine) throw new Error("Réponse interrompue");
  } catch (erreur) {
    texte.textContent = `Impossible d'obtenir la réponse (${erreur.message}).`;
    texte.className = "erreur";
  }
  zone.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

document.getElementById("formulaire").addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = champ.value.trim();
  if (!question) return;
  champ.value = "";
  bouton.disabled = true;
  await envoyer(question);
  bouton.disabled = false;
  champ.focus();
});