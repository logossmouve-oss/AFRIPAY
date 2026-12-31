# Roadmap

## Lot 0 — Sandbox API (livré dans cette base)
- Marchands et configuration de commission
- Payment intents XAF
- Idempotency key
- Simulation de paiement succès/échec
- Webhook HMAC
- Totaux bruts / commission / net marchand

## Lot 1 — Socle persistant et sécurité
- PostgreSQL + migrations
- Authentification par clé API, hash des clés et rotation
- Isolation stricte des marchands
- Ledger double entrée immuable et tests de cohérence
- Outbox transactionnelle et reprise des webhooks

## Lot 2 — Connecteurs partenaires
- Contrat d'interface provider
- Adaptateurs sandbox contractuels
- Premier PSP/opérateur selon accès officiel, contrat et documentation
- Vérification des signatures et réconciliation fournisseur

## Lot 3 — Exploitation
- Console opérations et portail marchand
- Rapprochement, rapports et exports
- Remboursements et règlements uniquement via partenaire habilité

## Règle de conformité
AfricaPay ne doit pas recevoir, conserver ou redistribuer des fonds clients dans un compte ordinaire de l'entreprise. Les flux réels et le cantonnement/règlement doivent être portés par une banque ou un prestataire autorisé, selon le cadre réglementaire applicable et un avis juridique local.
