# AfricaPay Infrastructure

Backend indépendant d'orchestration de paiements locaux. Cette première tranche est **sandbox uniquement** : aucune connexion à Airtel Money, Moov Money, MTN, Orange ou à une banque, aucun encaissement et aucun transfert réels.

## Démarrage local

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e '.[test]'
uvicorn app.main:app --reload
```

Documentation interactive : http://127.0.0.1:8000/docs

Tests : `pytest -q`

## Parcours sandbox

1. `POST /v1/merchants` pour créer un marchand.
2. `POST /v1/payment-intents` avec l'en-tête `Idempotency-Key`.
3. `POST /v1/sandbox/payments/{payment_id}/complete?outcome=success` pour simuler le succès (ou `failure`).
4. `GET /v1/merchants/{merchant_id}/transactions` pour consulter les transactions et totaux.

La commission est configurée en points de base : `500` = 5 %. Pour un paiement de 1 500 XAF, la commission de démonstration est de 75 XAF et le net marchand de 1 425 XAF.

## Limites assumées de cette tranche

- Stockage en mémoire : les données disparaissent au redémarrage. PostgreSQL et migrations sont la prochaine étape.
- Le endpoint sandbox n'est pas un connecteur opérateur.
- Les soldes affichés sont des calculs internes de démonstration, pas des fonds détenus ni un compte bancaire.
- Aucun règlement marchand, remboursement ou transfert réel n'est effectué.
- Avant toute production : authentification API par marchand, isolation/autorisation, PostgreSQL, ledger double entrée immuable, secrets gérés hors code, observabilité, conformité et intégration via PSP/banque autorisés.
