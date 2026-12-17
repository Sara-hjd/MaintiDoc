"""Service de maintenance simulé (GMAO) exposé par le serveur MCP de MaintiDoc (étape 3).

- `security` : jetons signés (identité utilisateur, approbation d'un ticket).
- `db`       : base SQLite (équipements, interventions, tickets) initialisée avec des données fictives.
- `users`    : comptes applicatifs de démonstration et leurs rôles.
"""
