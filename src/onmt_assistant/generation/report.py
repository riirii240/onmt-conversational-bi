"""Notes stratégiques générées depuis les QVD par une seule instruction (exigences 17 à 20).

Les sections chiffrées sont calculées en SQL (indicateurs.py) : le LLM rédige seulement les
recommandations, à partir de ces faits, et tout chiffre qu'il inventerait est retiré.
Une note peut ensuite être modifiée par conversation sans être régénérée (ajout ou retrait
d'une section, changement d'audience, traduction).
"""

from __future__ import annotations

import html
import re
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

from onmt_assistant.agent.guardrails import PROFILS
from onmt_assistant.generation import indicateurs as ind
from onmt_assistant.generation import stockage

AUDIENCES = {
    "ministre": {
        "titre": "Note à l'attention de Madame la Ministre — Performance touristique {annee}",
        "sections": ["resume", "alertes", "recommandations"],
        "classification": "Confidentiel",
        "ton": "synthétique (une page, décisions attendues)",
    },
    "dg": {
        "titre": "Note de pilotage pour la Direction Générale — {annee}",
        "sections": [
            "resume",
            "diagnostic",
            "marches",
            "saisonnalite",
            "territoires",
            "alertes",
            "recommandations",
        ],
        "classification": "Interne",
        "ton": "opérationnel (leviers et actions)",
    },
    "regional": {
        "titre": "Note territoriale — {destination} — {annee}",
        "sections": ["resume", "territoires", "saisonnalite", "recommandations"],
        "classification": "Interne",
        "ton": "territorial (focus destination)",
    },
    "omt": {
        "titre": "Tourism performance report — Morocco — {annee} (UNWTO format)",
        "sections": ["resume", "diagnostic", "marches", "recommandations"],
        "classification": "Public",
        "ton": "international (indicateurs OMT standard)",
    },
}
SECTIONS_SENSIBLES = {"budget": "finance", "connectivite": "commercial"}
TITRES = {
    "resume": "Résumé exécutif",
    "diagnostic": "Diagnostic pluriannuel",
    "marches": "Marchés émetteurs",
    "saisonnalite": "Saisonnalité",
    "territoires": "Performance territoriale",
    "alertes": "Alertes en cours",
    "budget": "Budget et engagements (module Finance)",
    "connectivite": "Connectivité aérienne (module Commercial)",
    "recommandations": "Recommandations par levier stratégique",
}
MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
    "septembre", "octobre", "novembre", "décembre",
]  # fmt: skip
MOTS_AUDIENCE = {
    "ministre": "ministre",
    "dg": "direction générale",
    "regional": "régional",
    "omt": "omt",
}
MOTS_SECTIONS = {
    "budget": ("budget", "financ", "engagement"),
    "connectivite": ("connectivit", "aérien", "aerien", "siège", "siege"),
    "saisonnalite": ("saison",),
    "territoires": ("territ", "région", "region"),
    "marches": ("marché", "marche"),
    "diagnostic": ("diagnostic", "historique"),
}


def _virgule(texte: str) -> str:
    return texte.replace(".", ",")


# ---------- sections chiffrées (SQL déterministe) ----------
def _section_resume(engine, annee: int, contexte: dict) -> dict:
    arr = ind.total(engine, "arrivees", annee)
    arr_p = ind.total(engine, "arrivees", annee - 1)
    ati = ind.total(engine, "arrivees", annee, "marche <> 'MRE'")
    nui = ind.total(engine, "nuitees", annee)
    puces = [
        f"Arrivées totales : {ind.nombre(arr)} ({ind.pourcent(ind.tca(arr, arr_p))} sur un an).",
        f"ATI (hors MRE) : {ind.nombre(ati)} ; MRE : {ind.nombre(arr - ati)}.",
        f"Nuitées : {ind.nombre(nui)}.",
    ]
    if arr:
        puces.append(f"Durée moyenne de séjour (DMS) : {_virgule(f'{nui / arr:.2f}')} nuit(s).")
    sources = ["arrivees.qvd", "nuitees.qvd"]
    if "recettes" in contexte["tables"]:
        rec = ind.total(engine, "recettes", annee)
        dmt = rec / arr if arr else 0
        puces.append(
            f"Recettes touristiques (TRP) : {ind.nombre(rec)} MAD ; dépense moyenne par "
            f"touriste (DMT) : {ind.nombre(dmt)} MAD."
        )
        sources.append("recettes.qvd")
    return {"cle": "resume", "puces": puces, "sources": sources}


def _section_diagnostic(engine, annee: int, contexte: dict) -> dict:
    periode = [a for a in ind.annees(engine) if a <= annee]
    lignes = [
        [
            str(a),
            ind.nombre(ind.total(engine, "arrivees", a)),
            ind.nombre(ind.total(engine, "nuitees", a)),
        ]
        for a in periode
    ]
    debut, fin = periode[0], periode[-1]
    taux = ind.tcam(
        ind.total(engine, "arrivees", debut), ind.total(engine, "arrivees", fin), fin - debut
    )
    return {
        "cle": "diagnostic",
        "tableau": {"colonnes": ["Année", "Arrivées", "Nuitées"], "lignes": lignes},
        "puces": [f"TCAM des arrivées {debut}-{fin} : {ind.pourcent(taux)}."],
        "sources": ["arrivees.qvd", "nuitees.qvd"],
    }


def _section_marches(engine, annee: int, contexte: dict) -> dict:
    rep = ind.repartition(engine, "arrivees", annee)
    prec = ind.repartition(engine, "arrivees", annee - 1).set_index("cle")["valeur"]
    total = float(rep["valeur"].sum())
    lignes = [
        [
            r.cle,
            ind.nombre(r.valeur),
            _virgule(f"{r.valeur / total:.1%}"),
            ind.pourcent(ind.tca(r.valeur, float(prec.get(r.cle, 0)))),
        ]
        for r in rep.head(6).itertuples()
    ]
    hhi = ind.herfindahl(list(rep["valeur"]))
    return {
        "cle": "marches",
        "tableau": {"colonnes": ["Marché", "Arrivées", "Part", "TCA"], "lignes": lignes},
        "puces": [
            f"Indice de concentration (ICME, Herfindahl) : {_virgule(f'{hhi:.3f}')} ; "
            f"indice de diversification (IDT) : {_virgule(f'{1 - hhi:.3f}')}."
        ],
        "sources": ["arrivees.qvd"],
    }


def _section_saisonnalite(engine, annee: int, contexte: dict) -> dict:
    mois = ind.mensuel(engine, "arrivees", annee)
    pic = int(mois.loc[mois["valeur"].idxmax(), "mois"])
    creux = int(mois.loc[mois["valeur"].idxmin(), "mois"])
    indice = _virgule(f"{ind.ism(list(mois['valeur'])):.2f}")
    return {
        "cle": "saisonnalite",
        "puces": [
            f"Indice de saisonnalité (ISM) : {indice}.",
            f"Mois le plus fort : {MOIS[pic - 1]} ; mois le plus faible : {MOIS[creux - 1]}.",
        ],
        "sources": ["arrivees.qvd"],
    }


def _section_territoires(engine, annee: int, contexte: dict) -> dict:
    rep = ind.repartition(engine, "nuitees", annee).reset_index(drop=True)
    total = float(rep["valeur"].sum())
    lignes = [
        [r.cle, ind.nombre(r.valeur), _virgule(f"{r.valeur / total:.1%}")] for r in rep.itertuples()
    ]
    coefficient = _virgule(f"{ind.gini(list(rep['valeur'])):.3f}")
    puces = [f"Coefficient de Gini touristique (CGT) : {coefficient}."]
    focus = contexte.get("destination")
    rang = rep.index[rep["cle"] == focus]
    if focus and len(rang):
        puces.append(f"{focus} : {int(rang[0]) + 1}e destination du Royaume en nuitées.")
    return {
        "cle": "territoires",
        "tableau": {"colonnes": ["Destination", "Nuitées", "Part"], "lignes": lignes[:10]},
        "puces": puces,
        "sources": ["nuitees.qvd"],
    }


def _section_alertes(engine, annee: int, contexte: dict) -> dict:
    puces = [a["message"] for a in contexte.get("alertes", [])[:5]]
    return {
        "cle": "alertes",
        "puces": puces or ["Aucune anomalie détectée sur les KPI."],
        "sources": ["agent de surveillance"],
    }


def _section_budget(engine, annee: int, contexte: dict) -> dict:
    rep = ind.repartition(engine, "engagements", annee)
    return {
        "cle": "budget",
        "tableau": {
            "colonnes": ["Rubrique", "Engagé (MAD)"],
            "lignes": [[r.cle, ind.nombre(r.valeur)] for r in rep.itertuples()],
        },
        "puces": [f"Total engagé : {ind.nombre(float(rep['valeur'].sum()))} MAD."],
        "sources": ["engagements.qvd"],
    }


def _section_connectivite(engine, annee: int, contexte: dict) -> dict:
    rep = ind.repartition(engine, "partenariats_aeriens", annee)
    return {
        "cle": "connectivite",
        "tableau": {
            "colonnes": ["Compagnie", "Sièges programmés"],
            "lignes": [[r.cle, ind.nombre(r.valeur)] for r in rep.itertuples()],
        },
        "puces": [f"Sièges programmés : {ind.nombre(float(rep['valeur'].sum()))}."],
        "sources": ["partenariats_aeriens.qvd"],
    }


CALCULS = {
    "resume": _section_resume,
    "diagnostic": _section_diagnostic,
    "marches": _section_marches,
    "saisonnalite": _section_saisonnalite,
    "territoires": _section_territoires,
    "alertes": _section_alertes,
    "budget": _section_budget,
    "connectivite": _section_connectivite,
}
REGLES = [
    "Marchés : diversifier les marchés émetteurs pour réduire la dépendance aux premiers.",
    "Saisonnalité : programmer campagnes et capacités aériennes en basse saison.",
    "Territoires : orienter une partie des flux vers les destinations émergentes.",
    "Promotion : renforcer les marchés en croissance et traiter les alertes en cours.",
]


# ---------- recommandations (LLM encadré) ----------
def _recommandations(sections: list[dict], audience: str, router=None) -> dict:
    faits = "\n".join(p for s in sections for p in s.get("puces", []))
    puces: list[str] = []
    if router is not None:
        prompt = (
            "Tu es conseiller stratégique de l'ONMT. À partir UNIQUEMENT des faits ci-dessous, "
            f"propose 4 recommandations actionnables, ton {AUDIENCES[audience]['ton']}, une par "
            "levier (marchés, saisonnalité, territoires, promotion). Une recommandation par "
            "ligne commençant par « - ». N'écris aucun nombre absent des faits.\n\n"
            f"Faits :\n{faits}\n\nRecommandations :"
        )
        try:
            texte = router.run("report", prompt).text
        except Exception:  # noqa: BLE001 - repli sur les règles métier
            texte = ""
        for ligne in texte.splitlines():
            ligne = ligne.strip().lstrip("-•* ").strip()
            nombres = re.findall(r"\d[\d ]{3,}\d", ligne)
            if len(ligne) > 15 and all(n in faits for n in nombres):
                puces.append(ligne)
    return {
        "cle": "recommandations",
        "puces": puces[:5] or REGLES,
        "sources": ["faits calculés ci-dessus"],
    }


# ---------- génération, classification, modification, rendu ----------
def classer(rapport: dict) -> None:
    """Classification automatique selon l'audience et les données sensibles incluses."""
    cles = {s["cle"] for s in rapport["sections"]}
    domaines = {SECTIONS_SENSIBLES[c] for c in cles if c in SECTIONS_SENSIBLES}
    niveau = stockage.NIVEAUX.index(AUDIENCES[rapport["audience"]]["classification"])
    if "finance" in domaines:
        niveau = max(niveau, stockage.NIVEAUX.index("Confidentiel"))
    rapport["classification"] = stockage.NIVEAUX[niveau]
    rapport["domaines"] = sorted(domaines)


def generer(
    engine,
    profil: str,
    audience: str = "dg",
    annee: int | None = None,
    destination: str | None = None,
    router=None,
    alertes: list | None = None,
    auteur: str = "anonyme",
) -> dict:
    disponibles = ind.annees(engine)
    annee = annee if annee in disponibles else disponibles[-1]
    contexte = {
        "tables": ind.tables(engine),
        "destination": destination or "Marrakech",
        "alertes": alertes or [],
    }
    autorises = set(PROFILS.get(profil, set()))
    noms = [n for n in AUDIENCES[audience]["sections"] if n != "recommandations"]
    if audience == "dg":  # la DG reçoit aussi budget et connectivité si le profil y a droit
        noms += [s for s, d in SECTIONS_SENSIBLES.items() if d in autorises]
    sections = [CALCULS[n](engine, annee, contexte) for n in noms]
    sections.append(_recommandations(sections, audience, router))
    rapport = {
        "id": uuid.uuid4().hex[:12],
        "audience": audience,
        "annee": annee,
        "destination": contexte["destination"],
        "titre": AUDIENCES[audience]["titre"].format(
            annee=annee, destination=contexte["destination"]
        ),
        "cree_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "auteur": auteur,
        "version": 1,
        "historique": ["Création"],
        "sections": sections,
    }
    classer(rapport)
    stockage.enregistrer(rapport)
    return rapport


def _changer_section(rapport: dict, texte: str, engine, profil: str) -> str | None:
    retirer = any(m in texte for m in ("retire", "supprime", "enlève", "enleve"))
    cles = [s["cle"] for s in rapport["sections"]]
    for section, mots in MOTS_SECTIONS.items():
        if not any(m in texte for m in mots):
            continue
        if retirer and section in cles:
            rapport["sections"] = [s for s in rapport["sections"] if s["cle"] != section]
            return f"Section « {TITRES[section]} » retirée"
        if not retirer and section not in cles:
            domaine = SECTIONS_SENSIBLES.get(section)
            if domaine and domaine not in set(PROFILS.get(profil, set())):
                raise PermissionError(f"le profil {profil} n'a pas accès au module {domaine}")
            contexte = {"tables": ind.tables(engine), "destination": rapport.get("destination")}
            nouvelle = CALCULS[section](engine, rapport["annee"], contexte)
            rapport["sections"].insert(len(rapport["sections"]) - 1, nouvelle)
            return f"Section « {TITRES[section]} » ajoutée"
    return None


def modifier(rapport: dict, instruction: str, engine, profil: str, router=None) -> str:
    """Modifie la note sans la régénérer. Renvoie la description du changement."""
    texte = instruction.lower()
    try:
        changement = _changer_section(rapport, texte, engine, profil)
    except PermissionError as refus:
        return f"Refus : {refus}."
    if changement is None:
        audience = next((a for a, mot in MOTS_AUDIENCE.items() if mot in texte), None)
        langue = next((lg for lg in ("anglais", "arabe", "espagnol") if lg in texte), None)
        if audience:
            rapport["audience"] = audience
            rapport["titre"] = AUDIENCES[audience]["titre"].format(
                annee=rapport["annee"], destination=rapport.get("destination")
            )
            changement = f"Audience changée : {audience}"
        elif langue and router is not None:
            resume = rapport["sections"][0]
            prompt = (
                f"Traduis fidèlement en {langue}, une phrase par ligne, sans rien ajouter :\n"
                + "\n".join(resume["puces"])
            )
            lignes = router.run("report", prompt).text.splitlines()
            resume["puces"] = [x.strip() for x in lignes if x.strip()]
            changement = f"Résumé traduit en {langue}"
        else:
            return (
                "Modification non comprise : ajoute ou retire une section (budget, connectivité, "
                "saisonnalité, territoires, marchés), change d'audience ou demande une traduction."
            )
    rapport["version"] += 1
    rapport["historique"].append(changement)
    classer(rapport)
    stockage.enregistrer(rapport)
    return changement


STYLE = """
body{font:14px/1.6 system-ui,sans-serif;color:#0f172a;max-width:820px;margin:32px auto;
padding:0 24px}header{border-bottom:3px solid #0b5d4b;margin-bottom:18px;padding-bottom:10px}
.cl{display:inline-block;padding:2px 10px;border:1px solid #b91c1c;color:#b91c1c;
border-radius:4px;font-size:12px;font-weight:700;text-transform:uppercase}
h1{font-size:21px;margin:10px 0 4px}h2{font-size:15px;color:#0b5d4b;margin-top:22px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e2e8f0;
padding:5px 8px;text-align:left}th{background:#ecfdf5}.src,.meta{color:#64748b;font-size:12px}
button{margin-top:8px}@media print{button{display:none}}
"""


def rendre_html(rapport: dict) -> str:
    """Note imprimable en PDF depuis le navigateur (charte ONMT sobre)."""
    e = html.escape
    blocs = []
    for s in rapport["sections"]:
        bloc = [f"<h2>{e(TITRES.get(s['cle'], s['cle']))}</h2>"]
        if s.get("tableau"):
            t = s["tableau"]
            entete = "".join(f"<th>{e(c)}</th>" for c in t["colonnes"])
            corps = "".join(
                "<tr>" + "".join(f"<td>{e(str(v))}</td>" for v in ligne) + "</tr>"
                for ligne in t["lignes"]
            )
            bloc.append(f"<table><tr>{entete}</tr>{corps}</table>")
        if s.get("puces"):
            bloc.append("<ul>" + "".join(f"<li>{e(p)}</li>" for p in s["puces"]) + "</ul>")
        bloc.append(f"<p class='src'>Sources : {e(', '.join(s.get('sources', [])))}</p>")
        blocs.append("".join(bloc))
    meta = (
        f"ONMT — généré le {e(rapport['cree_le'][:10])} — version {rapport['version']} — "
        f"{e(' ; '.join(rapport['historique']))}"
    )
    return (
        f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        f"<title>{e(rapport['titre'])}</title><style>{STYLE}</style></head><body><header>"
        f"<span class='cl'>{e(rapport['classification'])}</span><h1>{e(rapport['titre'])}</h1>"
        f"<div class='meta'>{meta}</div>"
        "<button onclick='window.print()'>Imprimer / enregistrer en PDF</button></header>"
        f"{''.join(blocs)}</body></html>"
    )


def courriel(rapport: dict, destinataire: str = "direction.strategie@onmt.ma") -> bytes:
    """E-mail prêt à envoyer (.eml) avec la note en pièce jointe (dernière étape de l'exigence 10).

    L'envoi réel passe par le serveur de messagerie de l'ONMT : le prototype prépare le message.
    """
    message = EmailMessage()
    message["Subject"] = f"[{rapport['classification']}] {rapport['titre']}"
    message["From"] = "assistant-ia@onmt.ma"
    message["To"] = destinataire
    message["X-Classification"] = rapport["classification"]
    message.set_content(resume_chat(rapport) + "\n\nLa note complète est jointe.")
    message.add_attachment(
        rendre_html(rapport).encode("utf-8"),
        maintype="text",
        subtype="html",
        filename=f"note_{rapport['id']}.html",
    )
    return message.as_bytes()


def resume_chat(rapport: dict) -> str:
    """Texte affiché dans le chat après la génération (le résumé exécutif + le lien)."""
    resume = next((s for s in rapport["sections"] if s["cle"] == "resume"), {"puces": []})
    puces = "\n".join(f"- {p}" for p in resume["puces"])
    return (
        f"Note générée : {rapport['titre']} (classification : {rapport['classification']}).\n"
        f"Résumé exécutif :\n{puces}"
    )
