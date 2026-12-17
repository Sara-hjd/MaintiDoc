"""Serveur MCP « maintidoc-gmao » : simule le service de maintenance (L3.2).

Expose trois outils MCP. L'autorisation est vérifiée CÔTÉ SERVEUR à chaque appel
(jeton utilisateur signé ; jeton d'approbation pour la création de ticket).

Lancement :
    python -m mcp_server.server                 # transport stdio (utilisé par le client MaintiDoc)
    python -m mcp_server.server --http 8765     # transport HTTP « streamable » (test avec MCP Inspector)
"""
from __future__ import annotations

import argparse

from mcp.server.fastmcp import FastMCP

from gmao import db, service

mcp = FastMCP(
    "maintidoc-gmao",
    log_level="WARNING",
    instructions=("Service de maintenance simulé (GMAO). Lecture de l'historique et des tickets ouverts ; "
                  "création de ticket uniquement avec un jeton d'approbation humaine."),
)


@mcp.tool()
def get_equipment_history(equipment_id: str, user_token: str, limit: int = 10) -> dict:
    """Historique des interventions d'un équipement (les plus récentes d'abord).

    equipment_id : identifiant (ex. CMP-101, PMP-201) ; user_token : identité signée de l'utilisateur."""
    return service.get_equipment_history(equipment_id, user_token, limit)


@mcp.tool()
def get_open_tickets(equipment_id: str, user_token: str) -> dict:
    """Tickets de maintenance non clos d'un équipement."""
    return service.get_open_tickets(equipment_id, user_token)


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str,
                  user_token: str, priority: str = "normale") -> dict:
    """Crée un ticket de maintenance. Exige un jeton d'approbation humaine lié au contenu exact.
    Idempotent : un contenu identique renvoie le ticket existant au lieu d'en créer un second."""
    return service.create_ticket(equipment_id, title, description, approval_token, user_token, priority)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--http", type=int, default=0, help="port HTTP (sinon stdio)")
    args = ap.parse_args()
    db.init_db()
    if args.http:
        mcp.settings.port = args.http
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
