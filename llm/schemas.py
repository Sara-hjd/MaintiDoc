"""Sorties structurées Pydantic de MaintiDoc (étape 2).

- `PhotoAnalysis` : ce que le VLM observe sur une photo d'équipement.
- `MaintiDocAnswer` : réponse finale avec citations, niveau de confiance,
  incertitudes et éventuelle demande de clarification.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Indicator(BaseModel):
    color: Literal["vert", "orange", "rouge", "bleu", "blanc", "inconnu"] = Field(
        description="Couleur du voyant")
    state: Literal["allumé fixe", "clignotant", "éteint", "inconnu"] = Field(
        description="État du voyant. 'clignotant' seulement si un indice visuel l'indique (motif, flou de mouvement).")
    label: str | None = Field(default=None, description="Libellé imprimé sous ou à côté du voyant, tel quel")


class PhotoAnalysis(BaseModel):
    equipment_type: Literal["compresseur", "pompe", "inconnu"] = Field(
        description="Type d'équipement déduit des éléments visibles")
    brand_model: str | None = Field(default=None, description="Marque et modèle lisibles, recopiés tels quels")
    indicators: list[Indicator] = Field(default_factory=list, description="Voyants ALLUMÉS ou clignotants visibles")
    display_code: str | None = Field(default=None, description="Code ou valeur lu sur l'afficheur, tel quel")
    visible_text: list[str] = Field(default_factory=list, description="Autres textes lisibles (boutons, étiquettes)")
    observations: str = Field(description="Description factuelle de la photo en 2 ou 3 phrases")
    image_quality: Literal["bonne", "moyenne", "mauvaise"] = Field(description="Lisibilité de la photo")
    ambiguities: list[str] = Field(default_factory=list,
                                   description="Ce qui ne peut pas être déterminé avec certitude sur la photo")


class Citation(BaseModel):
    source_id: str = Field(description="Identifiant de la source citée, par exemple S2")
    quote: str = Field(description="Courte citation exacte du passage qui justifie l'affirmation")


class MaintiDocAnswer(BaseModel):
    answer: str = Field(description="Réponse en français, structurée, chaque affirmation suivie de [Sx]")
    citations: list[Citation] = Field(default_factory=list, description="Sources utilisées")
    confidence: Literal["élevée", "moyenne", "faible"] = Field(
        description="élevée : réponse explicitement dans les sources ; moyenne : déduite ; faible : partielle")
    uncertainties: list[str] = Field(default_factory=list,
                                     description="Points incertains ou non couverts par les sources")
    needs_clarification: bool = Field(
        description="true si la question ou la photo est ambiguë (équipement, code ou état non identifiable)")
    clarification_question: str | None = Field(
        default=None, description="Question précise à poser au technicien si needs_clarification")
    safety_notes: list[str] = Field(default_factory=list,
                                    description="Rappels de sécurité issus des sources (consignation, habilitation)")


class TicketDecision(BaseModel):
    """Décision du LLM (étape 3) : faut-il proposer un ticket, et avec quel contenu ?"""
    ticket_needed: bool = Field(description="true si une intervention de maintenance doit être planifiée")
    reason: str = Field(description="Justification courte, fondée sur la documentation et l'historique")
    duplicate_of: str | None = Field(default=None,
                                     description="ticket_id d'un ticket OUVERT qui couvre déjà ce problème, sinon null")
    title: str | None = Field(default=None, description="Titre du ticket (moins de 80 caractères)")
    description: str | None = Field(default=None,
                                    description="Description : symptôme, code, historique pertinent, action proposée, procédure de référence")
    priority: Literal["basse", "normale", "haute", "urgente"] = Field(
        default="normale", description="urgente : arrêt de production ou risque sécurité ; haute : défaut récidivant")
