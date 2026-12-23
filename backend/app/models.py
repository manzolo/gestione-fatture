from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.ext.declarative import declarative_base

from app.timezone import today_local

db = SQLAlchemy()

# Base è necessaria per Alembic
Base = db.Model

class Cliente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    cognome = db.Column(db.String(100), nullable=False)
    codice_fiscale = db.Column(db.String(16), unique=True, nullable=False)
    luogo_nascita = db.Column(db.String(255))
    data_nascita = db.Column(db.Date)
    indirizzo = db.Column(db.String(200))
    citta = db.Column(db.String(255))
    cap = db.Column(db.String(5))
    flag_opposizione = db.Column(db.Boolean, default=False)

class Fattura(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    anno = db.Column(db.Integer, nullable=False)
    progressivo = db.Column(db.Integer, nullable=False)
    # Aggiunti nuovi campi
    data_fattura = db.Column(db.Date, nullable=False, default=today_local)
    data_pagamento = db.Column(db.Date)
    metodo_pagamento = db.Column(db.String(50))
    cliente_id = db.Column(db.Integer, db.ForeignKey('cliente.id'), nullable=False)
    importo_prestazione = db.Column(db.Float, nullable=False)
    bollo = db.Column(db.Boolean, default=False)
    descrizione = db.Column(db.String(255), nullable=False)
    totale = db.Column(db.Float, nullable=False)
    numero_sedute = db.Column(db.Float, nullable=False)
    tipo_seduta = db.Column(db.String(20), nullable=False, default='singola', server_default='singola')
    inviata_sts = db.Column(db.Boolean, default=False)
    protocollo_sts = db.Column(db.String(100), nullable=True)
    data_invio_sts = db.Column(db.DateTime, nullable=True)

    cliente = db.relationship('Cliente', backref=db.backref('fatture', lazy=True))

# Nuovo modello per gestire il progressivo annuale delle fatture
class FatturaProgressivo(db.Model):
    __tablename__ = 'fattura_progressivo'
    anno = db.Column(db.Integer, primary_key=True)
    last_progressivo = db.Column(db.Integer, default=0)

class Costo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    descrizione = db.Column(db.String(255), nullable=False)
    anno_riferimento = db.Column(db.Integer, nullable=False)
    data_pagamento = db.Column(db.Date, nullable=False, default=today_local)
    totale = db.Column(db.Float, nullable=False)
    pagato = db.Column(db.Boolean, default=False)
    ricorrenza_id = db.Column(db.Integer, db.ForeignKey('costo_ricorrente.id'), nullable=True)
    periodo_riferimento = db.Column(db.String(7), nullable=True)

    ricorrenza = db.relationship('CostoRicorrente', backref=db.backref('costi_generati', lazy=True))

    __table_args__ = (
        db.UniqueConstraint('ricorrenza_id', 'periodo_riferimento', name='uq_costo_ricorrenza_periodo'),
    )

class CostoRicorrente(db.Model):
    __tablename__ = 'costo_ricorrente'

    id = db.Column(db.Integer, primary_key=True)
    descrizione = db.Column(db.String(255), nullable=False)
    totale = db.Column(db.Float, nullable=False)
    frequenza = db.Column(db.String(20), nullable=False, default='mensile')
    giorno_scadenza = db.Column(db.Integer, nullable=False, default=1)
    data_inizio = db.Column(db.Date, nullable=False)
    data_fine = db.Column(db.Date, nullable=True)
    pagato_default = db.Column(db.Boolean, default=False)
    attivo = db.Column(db.Boolean, default=True)

class CostoRicorrenteEscluso(db.Model):
    """Periodo di una ricorrenza cancellato dall'utente: non va più rigenerato."""
    __tablename__ = 'costo_ricorrente_escluso'

    ricorrenza_id = db.Column(db.Integer, db.ForeignKey('costo_ricorrente.id'), primary_key=True)
    periodo_riferimento = db.Column(db.String(7), primary_key=True)
