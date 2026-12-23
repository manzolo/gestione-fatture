"""Raggruppa i costi per tipo leggendo la descrizione, senza chiedere niente a chi li inserisce."""
import re

ALTRO = 'Altro'

# La prima regola che corrisponde vince: le voci specifiche stanno prima di «studio»,
# che è la parola più generica.
_REGOLE = [
    ('ENPAP', r'enpap'),
    ('Tasse', r'f24|tass[ae]|impost[ae]|irpef|iva'),
    ('Ordine psicologi', r'ordine (degli )?psicologi'),
    ('Assicurazione', r'assicurazion[ei]|polizz[ae]'),
    ('Sito web', r'sito|dominio|hosting|backup|contabo'),
    ('Commercialista', r'commercialista'),
    ('Utenze', r'alia|publiacqua|acqua|luce|gas|enel|rifiuti|tari|bollett[ae]|internet|telefono'),
    ('Affitto studi', r'affitto|canone|cauzione|studio'),
]
_REGOLE = [(nome, re.compile(rf'\b(?:{parole})\b', re.IGNORECASE)) for nome, parole in _REGOLE]
# Quello che cambia da un mese all'altro nella stessa spesa: «- 2026-06», «febbraio», «2025»
_PERIODO = re.compile(
    r'\s+-\s+\d{4}-\d{2}$|\b(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|'
    r'settembre|ottobre|novembre|dicembre|20\d{2})\b',
    re.IGNORECASE,
)
_AFFITTO_DI = re.compile(r'^affitto (?=studio \S)', re.IGNORECASE)


def cost_category(descrizione):
    for nome, regola in _REGOLE:
        if regola.search(descrizione or ''):
            return nome
    return ALTRO


def cost_label(descrizione):
    """Nome della spesa senza il mese: «affitto studio rossi gennaio» -> «Studio rossi»."""
    nome = ' '.join(_PERIODO.sub(' ', descrizione or '').split())
    nome = _AFFITTO_DI.sub('', nome) or (descrizione or '').strip()
    return nome[:1].upper() + nome[1:]


def group_costs(costi):
    """Da [(descrizione, totale)] ai gruppi, dal più grande, con le voci che li compongono.

    I mesi della stessa spesa diventano una voce sola (vedi `cost_label`).
    «Altro» sta sempre in fondo.
    """
    gruppi = {}
    for descrizione, totale in costi:
        voci = gruppi.setdefault(cost_category(descrizione), {})
        voce = cost_label(descrizione)
        importo, conteggio = voci.get(voce, (0.0, 0))
        voci[voce] = (importo + float(totale or 0), conteggio + 1)

    complessivo = sum(importo for voci in gruppi.values() for importo, _ in voci.values())
    risultato = []
    for nome, voci in gruppi.items():
        totale = sum(importo for importo, _ in voci.values())
        risultato.append({
            'categoria': nome,
            'totale': round(totale, 2),
            'percentuale': round(totale / complessivo * 100, 1) if complessivo else 0.0,
            'voci': [
                {'descrizione': d, 'totale': round(importo, 2), 'conteggio': conteggio}
                for d, (importo, conteggio) in sorted(voci.items(), key=lambda v: -v[1][0])
            ],
        })
    return sorted(risultato, key=lambda g: (g['categoria'] == ALTRO, -g['totale']))
