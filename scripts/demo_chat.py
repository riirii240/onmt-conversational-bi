"""Chat en ligne de commande avec le vrai chatbot (Ollama + QVD + RAG).

Usage :  python scripts/demo_chat.py   (taper 'quit' pour sortir, 'profil analyste' pour changer)
"""

from onmt_assistant.agent.factory import build_orchestrator

if __name__ == "__main__":
    print("Chargement (QVD, index RAG, modèles)...")
    bot = build_orchestrator()
    profil, historique = "direction", []
    print("Prêt. Pose ta question (FR / AR / Darija / EN / ES).\n")
    while True:
        question = input(f"[{profil}] > ").strip()
        if not question:
            continue
        if question.lower() in {"quit", "exit", "q"}:
            break
        if question.startswith("profil "):
            profil = question.split()[1]
            continue
        rep = bot.ask(question, profil=profil, historique=historique)
        for etape in rep["etapes"]:
            print("   ·", etape)
        print(f"\n{'REFUS' if rep['refus'] else 'RÉPONSE'} ({', '.join(rep['agents'])}) :")
        print(" ", rep["reponse"])
        if rep["sources"]:
            print("  Sources :", rep["sources"])
        if rep["graphique"]:
            print("  Graphique proposé :", rep["graphique"])
        print()
        historique += [
            {"role": "user", "content": question},
            {"role": "assistant", "content": rep["reponse"]},
        ]
