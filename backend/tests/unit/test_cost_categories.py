"""Unit test per il raggruppamento dei costi della dashboard."""
import pytest

from app.cost_categories import cost_category, cost_label, group_costs


@pytest.mark.parametrize("descrizione,attesa", [
    ("Affitto studio - 2026-06", "Affitto studi"),
    ("studio rossi febbraio", "Affitto studi"),
    ("cauzione + spese registrazione contratto", "Affitto studi"),
    ("ENPAP", "ENPAP"),
    ("F24 tasse", "Tasse"),
    ("tasse acconto", "Tasse"),
    ("iscrizione ordine psicologi 2026", "Ordine psicologi"),
    ("assicurazione", "Assicurazione"),
    ("assicurazione studio", "Assicurazione"),
    ("Backup sito - Google Drive - 2026-01", "Sito web"),
    ("Pagamento dominio esempio.it", "Sito web"),
    ("Publiacqua", "Utenze"),
    ("Alia", "Utenze"),
    ("carte stimolo", "Altro"),
    ("materiale Italia", "Altro"),      # «alia» dentro una parola non conta
    ("privacy e archivio", "Altro"),    # «iva» dentro una parola non conta
    ("", "Altro"),
    (None, "Altro"),
])
def test_cost_category(descrizione, attesa):
    assert cost_category(descrizione) == attesa


@pytest.mark.parametrize("descrizione,attesa", [
    ("Affitto studio - 2026-06", "Affitto studio"),
    ("studio rossi febbraio", "Studio rossi"),
    ("studio rossi settembre 2025", "Studio rossi"),
    ("affitto studio rossi gennaio", "Studio rossi"),
    ("Backup sito - Google Drive - 2026-01", "Backup sito - Google Drive"),
    ("ENPAP", "ENPAP"),
    ("maggio 2026", "Maggio 2026"),     # se resta vuoto si tiene la descrizione intera
])
def test_cost_label(descrizione, attesa):
    assert cost_label(descrizione) == attesa


def test_group_costs_orders_sums_and_merges_months():
    gruppi = group_costs([
        ("cancelleria", 500), ("ENPAP", 100),
        ("Affitto - 2026-01", 150), ("Affitto - 2026-02", 150), ("studio rossi", 100),
    ])
    assert [(g['categoria'], g['totale'], g['percentuale']) for g in gruppi] == [
        ("Affitto studi", 400.0, 40.0), ("ENPAP", 100.0, 10.0), ("Altro", 500.0, 50.0),
    ]
    assert gruppi[0]['voci'] == [
        {'descrizione': 'Affitto', 'totale': 300.0, 'conteggio': 2},
        {'descrizione': 'Studio rossi', 'totale': 100.0, 'conteggio': 1},
    ]


def test_group_costs_empty():
    assert group_costs([]) == []
