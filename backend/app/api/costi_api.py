from flask import Blueprint, request, jsonify
from app.models import db, Costo, CostoRicorrente, CostoRicorrenteEscluso
from datetime import date, datetime, timedelta
from sqlalchemy import extract, func
from sqlalchemy.exc import IntegrityError
import calendar

from app.timezone import today_local

# Crea un Blueprint per le rotte API dei costi
costi_bp = Blueprint('costi_bp', __name__)

FREQUENZE_RICORRENZA = {
    'mensile': 1,
    'trimestrale': 3,
    'annuale': 12,
}


def parse_date(value, field_name):
    if not value:
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError as exc:
        raise ValueError(f"{field_name} deve avere formato YYYY-MM-DD") from exc


def bool_from_payload(data, key, default=False):
    value = data.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('true', '1', 'yes', 'on')
    return bool(value)


def add_months(source_date, months):
    month_index = source_date.month - 1 + months
    year = source_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(source_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def due_date_for_period(year, month, day):
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


def serialize_cost(costo):
    return {
        "id": costo.id,
        "descrizione": costo.descrizione,
        "anno_riferimento": costo.anno_riferimento,
        "data_pagamento": costo.data_pagamento.strftime('%Y-%m-%d'),
        "totale": costo.totale,
        "pagato": costo.pagato,
        "ricorrenza_id": costo.ricorrenza_id,
        "periodo_riferimento": costo.periodo_riferimento
    }


def serialize_recurring_cost(ricorrenza):
    return {
        "id": ricorrenza.id,
        "descrizione": ricorrenza.descrizione,
        "totale": ricorrenza.totale,
        "frequenza": ricorrenza.frequenza,
        "giorno_scadenza": ricorrenza.giorno_scadenza,
        "data_inizio": ricorrenza.data_inizio.strftime('%Y-%m-%d'),
        "data_fine": ricorrenza.data_fine.strftime('%Y-%m-%d') if ricorrenza.data_fine else None,
        "pagato_default": ricorrenza.pagato_default,
        "attivo": ricorrenza.attivo
    }


def build_recurring_cost(data):
    frequenza = data.get('frequenza', 'mensile')
    if frequenza not in FREQUENZE_RICORRENZA:
        raise ValueError("Frequenza non valida")

    giorno_scadenza = int(data.get('giorno_scadenza', 1))
    if giorno_scadenza < 1 or giorno_scadenza > 31:
        raise ValueError("Il giorno di scadenza deve essere tra 1 e 31")

    totale = float(data['totale'])
    if totale <= 0:
        raise ValueError("Il totale deve essere positivo")

    data_inizio = parse_date(data.get('data_inizio'), 'data_inizio')
    if not data_inizio:
        raise ValueError("La data di inizio è obbligatoria")

    data_fine = parse_date(data.get('data_fine'), 'data_fine')
    if data_fine and data_fine < data_inizio:
        raise ValueError("La data di fine non può precedere la data di inizio")

    return CostoRicorrente(
        descrizione=data['descrizione'],
        totale=totale,
        frequenza=frequenza,
        giorno_scadenza=giorno_scadenza,
        data_inizio=data_inizio,
        data_fine=data_fine,
        pagato_default=bool_from_payload(data, 'pagato_default', False),
        attivo=bool_from_payload(data, 'attivo', True)
    )


def end_recurring_cost_from(ricorrenza, periodo):
    """Chiude la ricorrenza prima di `periodo` (YYYY-MM) e toglie i costi da lì in poi."""
    data_fine = date(int(periodo[:4]), int(periodo[5:7]), 1) - timedelta(days=1)
    if data_fine < ricorrenza.data_inizio:
        # Primo periodo: prima non c'è più niente da generare.
        ricorrenza.attivo = False
    elif ricorrenza.data_fine is None or data_fine < ricorrenza.data_fine:
        ricorrenza.data_fine = data_fine
    return Costo.query.filter(
        Costo.ricorrenza_id == ricorrenza.id,
        Costo.periodo_riferimento >= periodo
    ).delete(synchronize_session=False)


def generate_recurring_costs(until_date=None, commit=True):
    until_date = until_date or today_local()
    created = 0
    ricorrenze = CostoRicorrente.query.filter_by(attivo=True).all()

    for ricorrenza in ricorrenze:
        step_months = FREQUENZE_RICORRENZA[ricorrenza.frequenza]
        current = date(ricorrenza.data_inizio.year, ricorrenza.data_inizio.month, 1)
        end_date = min(ricorrenza.data_fine or until_date, until_date)
        periods_to_generate = []

        while current <= end_date:
            due_date = due_date_for_period(current.year, current.month, ricorrenza.giorno_scadenza)
            if due_date >= ricorrenza.data_inizio and due_date <= end_date:
                periodo = f"{current.year:04d}-{current.month:02d}"
                periods_to_generate.append((periodo, due_date, current.year))
            current = add_months(current, step_months)

        if not periods_to_generate:
            continue

        existing_periods = {
            row[0] for row in db.session.query(Costo.periodo_riferimento)
            .filter(
                Costo.ricorrenza_id == ricorrenza.id,
                Costo.periodo_riferimento.in_([period for period, _, _ in periods_to_generate])
            )
            .all()
        }
        # Letti dopo i costi esistenti: se una cancellazione arriva fra le due query,
        # il periodo risulta comunque o esistente o escluso.
        existing_periods.update(
            row[0] for row in db.session.query(CostoRicorrenteEscluso.periodo_riferimento)
            .filter(CostoRicorrenteEscluso.ricorrenza_id == ricorrenza.id)
            .all()
        )

        for periodo, due_date, anno_riferimento in periods_to_generate:
            if periodo in existing_periods:
                continue
            try:
                with db.session.begin_nested():
                    db.session.add(Costo(
                        descrizione=f"{ricorrenza.descrizione} - {periodo}",
                        anno_riferimento=anno_riferimento,
                        data_pagamento=due_date,
                        totale=ricorrenza.totale,
                        pagato=ricorrenza.pagato_default,
                        ricorrenza_id=ricorrenza.id,
                        periodo_riferimento=periodo
                    ))
                    db.session.flush()
                created += 1
                existing_periods.add(periodo)
            except IntegrityError:
                # Un altro worker ha generato lo stesso periodo tra lookup e insert.
                existing_periods.add(periodo)

    if created and commit:
        db.session.commit()
    return created


@costi_bp.route('/costs', methods=['POST'])
def add_costo():
    """Endpoint per l'aggiunta di un nuovo costo."""
    data = request.get_json()
    try:
        nuovo_costo = Costo(
            descrizione=data['descrizione'],
            anno_riferimento=data['anno_riferimento'],
            data_pagamento=parse_date(data['data_pagamento'], 'data_pagamento'),
            totale=data['totale'],
            pagato=data.get('pagato', False)
        )
        db.session.add(nuovo_costo)
        db.session.commit()
        return jsonify({"message": "Costo aggiunto con successo!", "id": nuovo_costo.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante l'aggiunta del costo: {str(e)}"}), 500

@costi_bp.route('/costs', methods=['GET'])
def get_costs():
    """Endpoint per ottenere tutti i costi."""
    try:
        generate_recurring_costs(commit=False)
        costs = Costo.query.order_by(Costo.data_pagamento.desc()).all()
        costs_data = [serialize_cost(c) for c in costs]
        db.session.commit()
        return jsonify(costs_data), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante il recupero dei costi: {str(e)}"}), 500


@costi_bp.route('/costs/stats', methods=['GET'])
def get_costs_stats():
    """Endpoint per ottenere le statistiche dei costi."""
    try:
        generate_recurring_costs(commit=False)
        year = request.args.get('year', type=int)
        query = Costo.query

        if year:
            query = query.filter(Costo.anno_riferimento == year)

        totale_annuo = query.with_entities(func.coalesce(func.sum(Costo.totale), 0)).scalar() or 0

        if year:
            mese_expr = extract('month', Costo.data_pagamento)
            per_mese_rows = (
                db.session.query(
                    mese_expr.label('mese'),
                    func.coalesce(func.sum(Costo.totale), 0).label('totale')
                )
                .filter(Costo.anno_riferimento == year)
                .group_by(mese_expr)
                .order_by(mese_expr)
                .all()
            )
            data = {
                "anno_selezionato": year,
                "totale_annuo": float(totale_annuo),
                "per_mese": [
                    {"mese": int(row.mese), "totale": float(row.totale)}
                    for row in per_mese_rows
                ]
            }
            db.session.commit()
            return jsonify(data), 200

        per_anno_rows = (
            db.session.query(
                Costo.anno_riferimento.label('anno'),
                func.coalesce(func.sum(Costo.totale), 0).label('totale')
            )
            .group_by(Costo.anno_riferimento)
            .order_by(Costo.anno_riferimento)
            .all()
        )
        data = {
            "anno_selezionato": None,
            "totale_annuo": float(totale_annuo),
            "per_anno": [
                {"anno": int(row.anno), "totale": float(row.totale)}
                for row in per_anno_rows
            ]
        }
        db.session.commit()
        return jsonify(data), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante il recupero delle statistiche dei costi: {str(e)}"}), 500


@costi_bp.route('/costs/unpaid', methods=['GET'])
def get_unpaid_costs():
    """Endpoint per ottenere i costi non pagati."""
    try:
        generate_recurring_costs(commit=False)
        costs = (
            Costo.query
            .filter(Costo.pagato == False)
            .order_by(Costo.data_pagamento.asc())
            .all()
        )
        costs_data = [serialize_cost(c) for c in costs]
        db.session.commit()
        return jsonify(costs_data), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante il recupero dei costi non pagati: {str(e)}"}), 500

@costi_bp.route('/costs/<int:costo_id>', methods=['GET'])
def get_single_cost(costo_id):
    """Endpoint per ottenere un singolo costo."""
    costo = Costo.query.get_or_404(costo_id)
    return jsonify(serialize_cost(costo)), 200

@costi_bp.route('/costs/<int:costo_id>', methods=['PUT'])
def update_costo(costo_id):
    """Endpoint per la modifica di un costo esistente."""
    costo = Costo.query.get_or_404(costo_id)
    data = request.get_json()
    try:
        costo.descrizione = data.get('descrizione', costo.descrizione)
        costo.anno_riferimento = data.get('anno_riferimento', costo.anno_riferimento)
        costo.data_pagamento = parse_date(data.get('data_pagamento'), 'data_pagamento') if data.get('data_pagamento') else costo.data_pagamento
        costo.totale = data.get('totale', costo.totale)
        costo.pagato = data.get('pagato', costo.pagato)
        
        db.session.commit()
        return jsonify({"message": "Costo aggiornato con successo!"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante l'aggiornamento del costo: {str(e)}"}), 500

@costi_bp.route('/costs/<int:costo_id>', methods=['DELETE'])
def delete_costo(costo_id):
    """Endpoint per l'eliminazione di un costo.

    Per un costo ricorrente si toglie solo quel periodo; con `?successivi=true` la
    ricorrenza finisce prima di quel periodo e si tolgono anche i costi seguenti.
    """
    costo = Costo.query.get_or_404(costo_id)
    ricorrente = bool(costo.ricorrenza_id and costo.periodo_riferimento)
    try:
        if ricorrente and bool_from_payload(request.args, 'successivi'):
            eliminati = end_recurring_cost_from(costo.ricorrenza, costo.periodo_riferimento)
            db.session.commit()
            return jsonify({"message": "Costo ricorrente terminato con successo!", "eliminati": eliminati}), 200
        if ricorrente:
            # Senza questa traccia il periodo verrebbe rigenerato alla prossima lettura.
            db.session.merge(CostoRicorrenteEscluso(
                ricorrenza_id=costo.ricorrenza_id,
                periodo_riferimento=costo.periodo_riferimento
            ))
        db.session.delete(costo)
        db.session.commit()
        return jsonify({"message": "Costo eliminato con successo!"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante l'eliminazione del costo: {str(e)}"}), 500


@costi_bp.route('/recurring-costs', methods=['GET'])
def get_recurring_costs():
    """Endpoint per ottenere le regole dei costi ricorrenti."""
    try:
        recurring_costs = CostoRicorrente.query.order_by(CostoRicorrente.descrizione.asc()).all()
        return jsonify([serialize_recurring_cost(c) for c in recurring_costs]), 200
    except Exception as e:
        return jsonify({"message": f"Errore durante il recupero dei costi ricorrenti: {str(e)}"}), 500


@costi_bp.route('/recurring-costs', methods=['POST'])
def add_recurring_cost():
    """Endpoint per creare una nuova regola di costo ricorrente."""
    data = request.get_json()
    try:
        ricorrenza = build_recurring_cost(data)
        db.session.add(ricorrenza)
        db.session.flush()
        generate_recurring_costs(commit=False)
        db.session.commit()
        return jsonify({
            "message": "Costo ricorrente aggiunto con successo!",
            "id": ricorrenza.id
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante l'aggiunta del costo ricorrente: {str(e)}"}), 500


@costi_bp.route('/recurring-costs/<int:ricorrenza_id>', methods=['GET'])
def get_single_recurring_cost(ricorrenza_id):
    """Endpoint per ottenere una singola regola di costo ricorrente."""
    ricorrenza = CostoRicorrente.query.get_or_404(ricorrenza_id)
    return jsonify(serialize_recurring_cost(ricorrenza)), 200


@costi_bp.route('/recurring-costs/<int:ricorrenza_id>', methods=['PUT'])
def update_recurring_cost(ricorrenza_id):
    """Endpoint per modificare una regola di costo ricorrente."""
    ricorrenza = CostoRicorrente.query.get_or_404(ricorrenza_id)
    data = request.get_json()
    try:
        if 'descrizione' in data:
            ricorrenza.descrizione = data['descrizione']
        if 'totale' in data:
            totale = float(data['totale'])
            if totale <= 0:
                raise ValueError("Il totale deve essere positivo")
            ricorrenza.totale = totale
        if 'frequenza' in data:
            if data['frequenza'] not in FREQUENZE_RICORRENZA:
                raise ValueError("Frequenza non valida")
            ricorrenza.frequenza = data['frequenza']
        if 'giorno_scadenza' in data:
            giorno_scadenza = int(data['giorno_scadenza'])
            if giorno_scadenza < 1 or giorno_scadenza > 31:
                raise ValueError("Il giorno di scadenza deve essere tra 1 e 31")
            ricorrenza.giorno_scadenza = giorno_scadenza
        if 'data_inizio' in data:
            ricorrenza.data_inizio = parse_date(data['data_inizio'], 'data_inizio')
        if 'data_fine' in data:
            ricorrenza.data_fine = parse_date(data['data_fine'], 'data_fine')
        if ricorrenza.data_fine and ricorrenza.data_fine < ricorrenza.data_inizio:
            raise ValueError("La data di fine non può precedere la data di inizio")
        if 'pagato_default' in data:
            ricorrenza.pagato_default = bool_from_payload(data, 'pagato_default', False)
        if 'attivo' in data:
            ricorrenza.attivo = bool_from_payload(data, 'attivo', True)

        db.session.flush()
        generate_recurring_costs(commit=False)
        db.session.commit()
        return jsonify({"message": "Costo ricorrente aggiornato con successo!"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante l'aggiornamento del costo ricorrente: {str(e)}"}), 500


@costi_bp.route('/recurring-costs/<int:ricorrenza_id>', methods=['DELETE'])
def delete_recurring_cost(ricorrenza_id):
    """Endpoint per disattivare una regola di costo ricorrente."""
    ricorrenza = CostoRicorrente.query.get_or_404(ricorrenza_id)
    try:
        ricorrenza.attivo = False
        db.session.commit()
        return jsonify({"message": "Costo ricorrente disattivato con successo!"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Errore durante la disattivazione del costo ricorrente: {str(e)}"}), 500
