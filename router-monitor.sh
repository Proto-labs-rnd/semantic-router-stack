#!/bin/bash
# Router V3 Health Monitor
# Checks the production router and alerts via ntfy if issues detected
# Usage: ./tools/router-monitor.sh [--alert]

ROUTER_URL="http://127.0.0.1:8905"
NTFY_URL="https://ntfy.homelab"  # Adjust to your ntfy instance
NTFY_TOPIC="labs-router"
ALERT=false
[ "${1:-}" = "--alert" ] && ALERT=true

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo "🧭 Router V3 Health Check — $(date '+%Y-%m-%d %H:%M')"
echo "═══════════════════════════════════════════════════"

# 1. Health endpoint
HEALTH=$(curl -sf "$ROUTER_URL/health" 2>/dev/null)
if [ -z "$HEALTH" ]; then
    echo -e "${RED}❌ Router DOWN — no response${NC}"
    $ALERT && curl -sf "$NTFY_URL/$NTFY_TOPIC" -d "🚨 Router V3 DOWN" >/dev/null 2>&1
    exit 1
fi

STATUS=$(echo "$HEALTH" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null)
INIT=$(echo "$HEALTH" | python3 -c "import sys,json; print(json.load(sys.stdin)['initialized'])" 2>/dev/null)
QUERIES=$(echo "$HEALTH" | python3 -c "import sys,json; print(json.load(sys.stdin)['total_queries'])" 2>/dev/null)

if [ "$STATUS" = "ok" ] && [ "$INIT" = "True" ]; then
    echo -e "${GREEN}✅ Router UP — initialized, $QUERIES queries served${NC}"
else
    echo -e "${YELLOW}⚠️ Router status: $STATUS, initialized: $INIT${NC}"
    $ALERT && curl -sf "$NTFY_URL/$NTFY_TOPIC" -d "⚠️ Router V3 unhealthy: status=$STATUS init=$INIT" >/dev/null 2>&1
fi

# 2. Latency test
START=$(date +%s%N)
ROUTE=$(curl -sf -X POST "$ROUTER_URL/route" -H "Content-Type: application/json" \
    -d '{"query":"test health check"}' 2>/dev/null)
END=$(date +%s%N)

if [ -z "$ROUTE" ]; then
    echo -e "${RED}❌ Route endpoint failed${NC}"
    exit 1
fi

LATENCY=$(( (END - START) / 1000000 ))
ROUTE_NAME=$(echo "$ROUTE" | python3 -c "import sys,json; print(json.load(sys.stdin)['route'])" 2>/dev/null)
CONF=$(echo "$ROUTE" | python3 -c "import sys,json; print(json.load(sys.stdin)['confidence'])" 2>/dev/null)
METHOD=$(echo "$ROUTE" | python3 -c "import sys,json; print(json.load(sys.stdin)['method'])" 2>/dev/null)

if [ "$LATENCY" -lt 100 ]; then
    echo -e "${GREEN}✅ Latency: ${LATENCY}ms → $ROUTE_NAME (conf=$CONF, $METHOD)${NC}"
elif [ "$LATENCY" -lt 1000 ]; then
    echo -e "${YELLOW}⚠️ Latency: ${LATENCY}ms → $ROUTE_NAME (slow)${NC}"
else
    echo -e "${RED}❌ Latency: ${LATENCY}ms → $ROUTE_NAME (too slow!)${NC}"
    $ALERT && curl -sf "$NTFY_URL/$NTFY_TOPIC" -d "🚨 Router V3 slow: ${LATENCY}ms" >/dev/null 2>&1
fi

# 3. Quick accuracy spot-check
FAIL=0
check() {
    local QUERY="$1" EXPECTED="$2"
    GOT=$(curl -sf -X POST "$ROUTER_URL/route" -H "Content-Type: application/json" \
        -d "{\"query\":\"$QUERY\"}" | python3 -c "import sys,json; print(json.load(sys.stdin)['route'])" 2>/dev/null)
    if [ "$GOT" = "$EXPECTED" ]; then
        echo -e "  ${GREEN}✓${NC} '$QUERY' → $GOT"
    else
        echo -e "  ${RED}✗${NC} '$QUERY' → $GOT (expected $EXPECTED)"
        FAIL=$((FAIL+1))
    fi
}

echo ""
echo "Spot-check (5 queries):"
check "déploie monitoring" "ops_request"
check "debug the code" "dev_request"
check "sécurise le serveur" "security_alert"
check "Surveille les services" "monitoring"
check "benchmark the model" "experiment_request"

if [ $FAIL -gt 0 ]; then
    echo -e "${RED}❌ $FAIL/5 spot checks failed${NC}"
    $ALERT && curl -sf "$NTFY_URL/$NTFY_TOPIC" -d "🚨 Router V3 accuracy: $FAIL/5 failures" >/dev/null 2>&1
else
    echo -e "${GREEN}✅ 5/5 spot checks passed${NC}"
fi

# 4. Stats
echo ""
STATS=$(curl -sf "$ROUTER_URL/stats" 2>/dev/null)
if [ -n "$STATS" ]; then
    echo "$STATS" | python3 -c "
import sys, json
s = json.load(sys.stdin)
print(f\"Total queries: {s['total_queries']}\")
for r, c in sorted(s['route_distribution'].items(), key=lambda x: -x[1]):
    print(f\"  {r}: {c}\")
for m, c in sorted(s['method_distribution'].items(), key=lambda x: -x[1]):
    print(f\"  method {m}: {c}\")
" 2>/dev/null
fi

echo ""
echo "═══════════════════════════════════════════════════"
[ $FAIL -eq 0 ] && echo -e "${GREEN}🧭 All checks passed${NC}" || echo -e "${RED}🧭 Issues detected${NC}"
