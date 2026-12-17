#!/usr/bin/env bash

set -u

VPN_NAME="badcompany2-IKEv2-tls"
RECONNECT_SCRIPT="/usr/local/sbin/reconnect-vpn.sh"
LOG_TAG="vpn-monitor"
TARGET_URL="https://10.0.0.63/"
MAX_ATTEMPTS=5
COOLDOWN_SECONDS=300
COOLDOWN_FILE="/run/vpn-monitor.last-reconnect"
delay=2

if [[ -r "$COOLDOWN_FILE" ]]; then
    IFS= read -r last_reconnect < "$COOLDOWN_FILE" || last_reconnect=""
    if [[ "$last_reconnect" =~ ^[0-9]+$ ]]; then
        now=$(date +%s)
        elapsed=$((now - last_reconnect))
        if ((elapsed < COOLDOWN_SECONDS)); then
            remaining=$((COOLDOWN_SECONDS - elapsed))
            logger -t "$LOG_TAG" \
                "Reconnect cooldown active; skipping monitoring for ${remaining}s."
            exit 0
        fi
    fi
fi

if nmcli -g NAME connection show --active | grep -Fxq "$VPN_NAME"; then

    for ((attempt = 1; attempt <= MAX_ATTEMPTS; attempt++)); do
        if curl --noproxy '*' --fail --silent --insecure \
            --connect-timeout 3 --max-time 4 \
            --output /dev/null "$TARGET_URL"; then
            exit 0
        fi

        logger -t "$LOG_TAG" \
            "Connectivity check failed for: $TARGET_URL (attempt $attempt/$MAX_ATTEMPTS)"

        if ((attempt < MAX_ATTEMPTS)); then
            sleep "$delay"
            delay=$((delay * 2))
        fi
    done

    logger -t "$LOG_TAG" "Connectivity unavailable after $MAX_ATTEMPTS attempts. Reconnecting."

else

    logger -t "$LOG_TAG" "VPN is disconnected: $VPN_NAME. Reconnecting."
fi

"$RECONNECT_SCRIPT"
reconnect_status=$?
date +%s > "$COOLDOWN_FILE"
exit "$reconnect_status"
