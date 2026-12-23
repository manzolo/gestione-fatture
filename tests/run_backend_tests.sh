#!/bin/bash

# NON usare set -e perché vogliamo gestire gli errori manualmente
# set -e

BASE_URL="http://localhost:8000/api"
HEALTH_URL="http://localhost:8000/health"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

success_count=0
fail_count=0
LAST_BODY=""
LAST_HTTP_CODE=""

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║           🧪 BACKEND API TESTS                             ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

echo -e "${YELLOW}⏳ Attendo che i servizi siano pronti...${NC}"
max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
  if curl -s -f "$HEALTH_URL" > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Backend è pronto!${NC}"
    break
  fi
  attempt=$((attempt + 1))
  echo -e "${YELLOW}   Tentativo $attempt/$max_attempts...${NC}"
  sleep 2
done

if [ $attempt -eq $max_attempts ]; then
  echo -e "${RED}❌ Timeout: Backend non disponibile${NC}"
  exit 1
fi

sleep 2

function curl_check() {
  local method=$1
  local url=$2
  local data=$3
  local description=$4

  if [ -n "$description" ]; then
    echo -e "\n${BLUE}🔧 $description${NC}"
  fi
  echo -e "${YELLOW}   [$method] $url${NC}"

  local response
  local http_code
  local body

  if [[ "$method" == "GET" ]]; then
    response=$(curl -s -w "\n%{http_code}" "$url" 2>&1) || true
  elif [[ "$method" == "DELETE" ]]; then
    response=$(curl -s -X DELETE -w "\n%{http_code}" "$url" 2>&1) || true
  elif [[ "$method" == "POST" ]]; then
    response=$(curl -s -X POST -H "Content-Type: application/json" -d "$data" -w "\n%{http_code}" "$url" 2>&1) || true
  elif [[ "$method" == "PUT" ]]; then
    response=$(curl -s -X PUT -H "Content-Type: application/json" -d "$data" -w "\n%{http_code}" "$url" 2>&1) || true
  else
    echo -e "${RED}   ✗ Metodo non supportato${NC}"
    ((fail_count++))
    return 0
  fi

  # Estrai il codice HTTP (ultima riga)
  http_code=$(echo "$response" | tail -n1)
  # Estrai il body (tutto tranne l'ultima riga)
  body=$(echo "$response" | sed '$d')
  LAST_BODY="$body"
  LAST_HTTP_CODE="$http_code"

  if [[ "$http_code" == "400" ]] && [[ "$body" == *"fatture associate"* ]]; then
    echo -e "${GREEN}   ✓ Status: $http_code (EXPECTED)${NC}"
    ((success_count++))
  elif [[ "$http_code" == "409" ]]; then
    echo -e "${GREEN}   ✓ Status: $http_code (EXPECTED DUPLICATE)${NC}"
    ((success_count++))
  elif [[ "$http_code" =~ ^2[0-9][0-9]$ ]]; then
    echo -e "${GREEN}   ✓ Status: $http_code${NC}"
    ((success_count++))
  else
    echo -e "${RED}   ✗ Status: $http_code${NC}"
    ((fail_count++))
  fi

  if [[ ${#body} -lt 500 ]] && [[ -n "$body" ]]; then
    echo -e "   Response: ${body:0:200}"
  fi
}

echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  SEZIONE: Health Check${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
curl_check GET "$HEALTH_URL" "" "Health Check"

echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  SEZIONE: Gestione Clienti${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

curl_check GET "$BASE_URL/clients" "" "Lista clienti vuota"
curl_check POST "$BASE_URL/clients" '{"nome":"Maria","cognome":"Rossi","codice_fiscale":"RSSMRA81A01H501Z","luogo_nascita":"Borgo San Lorenzo","data_nascita":"1981-01-01","indirizzo":"Via Roma 123","citta":"Firenze","cap":"50100"}' "Crea cliente Mario Rossi"
curl_check GET "$BASE_URL/clients" "" "Lista clienti con Mario"
curl_check GET "$BASE_URL/clients/1" "" "Dettaglio cliente 1"
curl_check PUT "$BASE_URL/clients/1" '{"nome":"Mario","cognome":"Bianchi","luogo_nascita":"Firenze","data_nascita":"1981-01-15","indirizzo":"Via Milano 45"}' "Aggiorna cliente (nome, luogo/data di nascita e indirizzo)"
curl_check GET "$BASE_URL/clients/1" "" "Verifica aggiornamento"

echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  SEZIONE: Giustificativo di presenza${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

function check_giustificativo() {
  local url=$1
  local description=$2
  echo -e "\n${BLUE}🔧 $description${NC}"
  echo -e "${YELLOW}   [GET] $url${NC}"
  local tmpfile
  tmpfile=$(mktemp /tmp/giustificativo_XXXXXX.zip)
  local http_code
  http_code=$(curl -s -w "%{http_code}" -o "$tmpfile" "$url")
  if [[ "$http_code" =~ ^2[0-9][0-9]$ ]] && [[ "$(head -c 2 "$tmpfile")" == "PK" ]]; then
    echo -e "${GREEN}   ✓ Status: $http_code (ZIP valido, $(du -h "$tmpfile" | cut -f1))${NC}"
    ((success_count++))
  else
    echo -e "${RED}   ✗ Status: $http_code (ZIP non valido)${NC}"
    ((fail_count++))
  fi
  rm -f "$tmpfile"
}

check_giustificativo "$BASE_URL/clients/1/giustificativo" "Download giustificativo (data/ora correnti)"
check_giustificativo "$BASE_URL/clients/1/giustificativo?data=2026-01-10&ora_inizio=16:00&ora_fine=17:00" "Download giustificativo con data e orari espliciti"

echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  SEZIONE: Gestione Fatture${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

curl_check POST "$BASE_URL/invoices" '{"data_fattura":"2025-01-15","data_pagamento":"2025-01-20","metodo_pagamento":"Bonifico","cliente_id":1,"numero_sedute":1,"inviata_sts":false}' "Crea fattura"
curl_check DELETE "$BASE_URL/clients/1" "" "Elimina cliente con fatture (deve fallire)"
curl_check POST "$BASE_URL/clients" '{"nome":"Luigi","cognome":"Verdi","codice_fiscale":"VRDLGU80A01H501Y"}' "Crea cliente Luigi"
curl_check DELETE "$BASE_URL/clients/2" "" "Elimina cliente senza fatture"
curl_check GET "$BASE_URL/invoices" "" "Lista fatture"
curl_check GET "$BASE_URL/invoices/1" "" "Dettaglio fattura"
curl_check PUT "$BASE_URL/invoices/1" '{"data_fattura":"2025-02-01","data_pagamento":"2025-02-05","metodo_pagamento":"Contanti","cliente_id":1,"numero_sedute":2,"inviata_sts":true}' "Aggiorna fattura"

# Tipo di seduta: verifica un campo del body JSON dell'ultima risposta
function expect_json() {
  local expr=$1
  local expected=$2
  local actual
  actual=$(echo "$LAST_BODY" | jq -r "$expr" 2>/dev/null)
  if [[ "$actual" == "$expected" ]]; then
    echo -e "${GREEN}   ✓ $expr = $expected${NC}"
    ((success_count++))
  else
    echo -e "${RED}   ✗ $expr = '$actual' (atteso '$expected')${NC}"
    ((fail_count++))
  fi
}

curl_check GET "$BASE_URL/invoices/1" "" "Fattura esistente: tipo seduta di default"
expect_json '.tipo_seduta' 'singola'
expect_json '.descrizione' 'n. 2 di Sedute di consulenza psicologica'

curl_check POST "$BASE_URL/invoices" '{"data_fattura":"2025-03-10","metodo_pagamento":"Contanti","cliente_id":1,"numero_sedute":1,"tipo_seduta":"coppia","prezzo_totale_unitario":70,"inviata_sts":false}' "Crea fattura seduta di coppia (70 €)"
coppia_id=$(echo "$LAST_BODY" | jq -r '.id // empty')
curl_check GET "$BASE_URL/invoices/${coppia_id}" "" "Dettaglio fattura di coppia"
expect_json '.tipo_seduta' 'coppia'
expect_json '.descrizione' 'n. 1 di Seduta di consulenza psicologica di coppia'
expect_json '.prezzo_totale_unitario == 70' 'true'
expect_json '.totale' '70.00'

curl_check PUT "$BASE_URL/invoices/${coppia_id}" '{"data_fattura":"2025-03-10","metodo_pagamento":"Contanti","cliente_id":1,"numero_sedute":1,"prezzo_totale_unitario":75,"inviata_sts":false}' "Prezzo di coppia modificato a mano, tipo non inviato"
curl_check GET "$BASE_URL/invoices/${coppia_id}" "" "Il tipo resta di coppia, il prezzo è quello a mano"
expect_json '.tipo_seduta' 'coppia'
expect_json '.prezzo_totale_unitario == 75' 'true'

echo -e "\n${BLUE}🔧 Tipo di seduta sconosciuto (deve dare 400)${NC}"
bad_code=$(curl -s -o /dev/null -w "%{http_code}" -X POST -H "Content-Type: application/json" \
  -d '{"data_fattura":"2025-03-10","metodo_pagamento":"Contanti","cliente_id":1,"numero_sedute":1,"tipo_seduta":"famiglia"}' "$BASE_URL/invoices")
if [[ "$bad_code" == "400" ]]; then
  echo -e "${GREEN}   ✓ Status: 400 (EXPECTED)${NC}"; ((success_count++))
else
  echo -e "${RED}   ✗ Status: $bad_code (atteso 400)${NC}"; ((fail_count++))
fi

echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  SEZIONE: Gestione Costi${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

curl_check GET "$BASE_URL/costs" "" "Lista costi vuota"
curl_check POST "$BASE_URL/costs" '{"descrizione":"Abbonamento software","anno_riferimento":2025,"data_pagamento":"2025-08-12","totale":49.99,"pagato":false}' "Crea costo"
created_cost_id=$(echo "$LAST_BODY" | jq -r '.id // empty')
created_cost_id=${created_cost_id:-1}
curl_check GET "$BASE_URL/costs" "" "Lista costi con abbonamento"
curl_check GET "$BASE_URL/costs/unpaid" "" "Lista costi non pagati con abbonamento"
curl_check GET "$BASE_URL/costs/$created_cost_id" "" "Dettaglio costo"
curl_check PUT "$BASE_URL/costs/$created_cost_id" '{"descrizione":"Abbonamento (aggiornato)","anno_riferimento":2025,"data_pagamento":"2025-08-12","totale":59.99,"pagato":true}' "Aggiorna costo"
curl_check GET "$BASE_URL/costs/$created_cost_id" "" "Verifica aggiornamento costo"
curl_check GET "$BASE_URL/costs/unpaid" "" "Lista costi non pagati dopo pagamento"
curl_check DELETE "$BASE_URL/costs/$created_cost_id" "" "Elimina costo"
curl_check GET "$BASE_URL/costs" "" "Lista costi vuota dopo delete"
curl_check GET "$BASE_URL/recurring-costs" "" "Lista costi ricorrenti vuota"
curl_check POST "$BASE_URL/recurring-costs" '{"descrizione":"Affitto studio","totale":800.00,"frequenza":"mensile","giorno_scadenza":1,"data_inizio":"2026-01-01","data_fine":null,"pagato_default":true,"attivo":true}' "Crea costo ricorrente mensile"
created_recurring_id=$(echo "$LAST_BODY" | jq -r '.id // empty')
created_recurring_id=${created_recurring_id:-1}
curl_check GET "$BASE_URL/recurring-costs" "" "Lista costi ricorrenti con affitto"
curl_check GET "$BASE_URL/recurring-costs/$created_recurring_id" "" "Dettaglio costo ricorrente"
curl_check GET "$BASE_URL/costs" "" "Genera e lista occorrenze ricorrenti"
curl_check GET "$BASE_URL/costs/stats?year=2026" "" "Statistiche costi con occorrenze ricorrenti"
expect_json '.per_categoria[0].categoria' "Affitto studi"
expect_json '(.per_categoria | map(.totale) | add) == .totale_annuo' "true"
curl_check PUT "$BASE_URL/recurring-costs/$created_recurring_id" '{"descrizione":"Affitto studio aggiornato","totale":850.00,"frequenza":"mensile","giorno_scadenza":5,"data_inizio":"2026-01-01","data_fine":null,"pagato_default":false,"attivo":true}' "Aggiorna costo ricorrente"
curl_check GET "$BASE_URL/recurring-costs/$created_recurring_id" "" "Verifica aggiornamento costo ricorrente"

# Un mese cancellato di una regola attiva non deve ricomparire (gli altri restano)
period_count() { echo "[.[] | select(.ricorrenza_id == $created_recurring_id and .periodo_riferimento == \"$1\")] | length"; }
curl_check GET "$BASE_URL/costs" "" "Lista costi prima di cancellare un mese ricorrente"
expect_json "$(period_count 2026-02)" "1"
deleted_period_id=$(echo "$LAST_BODY" | jq -r ".[] | select(.ricorrenza_id == $created_recurring_id and .periodo_riferimento == \"2026-02\") | .id")
curl_check DELETE "$BASE_URL/costs/$deleted_period_id" "" "Elimina un mese di una regola attiva"
curl_check PUT "$BASE_URL/recurring-costs/$created_recurring_id" '{"attivo":true}' "Salva di nuovo la regola"
curl_check GET "$BASE_URL/costs" "" "Il mese cancellato non ricompare"
expect_json "$(period_count 2026-02)" "0"
expect_json "$(period_count 2026-01)" "1"
expect_json "$(period_count 2026-03)" "1"

# "Questo e i successivi": la regola finisce il mese prima, i precedenti restano
period_id() { echo "$LAST_BODY" | jq -r ".[] | select(.ricorrenza_id == $created_recurring_id and .periodo_riferimento == \"$1\") | .id"; }
curl_check DELETE "$BASE_URL/costs/$(period_id 2026-04)?successivi=true" "" "Termina la ricorrenza da aprile"
curl_check GET "$BASE_URL/costs" "" "Restano solo i mesi prima di aprile"
expect_json "[.[] | select(.ricorrenza_id == $created_recurring_id) | .periodo_riferimento] | sort | join(\",\")" "2026-01,2026-03"
first_period_id=$(period_id 2026-01)
curl_check GET "$BASE_URL/recurring-costs/$created_recurring_id" "" "La regola ha la data di fine"
expect_json '.data_fine' "2026-03-31"
expect_json '.attivo' "true"
curl_check DELETE "$BASE_URL/costs/$first_period_id?successivi=true" "" "Termina la ricorrenza dal primo mese"
curl_check GET "$BASE_URL/costs" "" "Nessun costo della regola"
expect_json "[.[] | select(.ricorrenza_id == $created_recurring_id)] | length" "0"
curl_check GET "$BASE_URL/recurring-costs/$created_recurring_id" "" "La regola è spenta"
expect_json '.attivo' "false"

curl_check DELETE "$BASE_URL/recurring-costs/$created_recurring_id" "" "Disattiva costo ricorrente"
curl_check GET "$BASE_URL/recurring-costs/$created_recurring_id" "" "Verifica costo ricorrente disattivato"

echo -e "\n${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║                 📊 RIEPILOGO TEST BACKEND                  ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo -e "\n${GREEN}  ✓ Successi: $success_count${NC}"
echo -e "${RED}  ✗ Falliti:  $fail_count${NC}"
echo ""

if ((fail_count > 0)); then
  echo -e "${RED}❌ ALCUNI TEST FALLITI${NC}\n"
  exit 1
else
  echo -e "${GREEN}✅ TUTTI I TEST PASSATI${NC}\n"
  exit 0
fi
