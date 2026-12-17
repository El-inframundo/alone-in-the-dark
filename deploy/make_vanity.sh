#!/bin/sh
# Generate a vanity onion v3 address starting with "alone" for
# ALONE IN THE DARK, then print the exact torrc lines to enable it.
#
# Prerequisites (pick one, both free):
#   Debian/Ubuntu:  sudo apt install mkp224o
#   From source:    git clone https://github.com/cathugger/mkp224o
#                   cd mkp224o && ./autogen.sh && ./configure && make
#
# Estimated time for a 5-character prefix like "alone" on a modern CPU:
# minutes. Do NOT run this on a machine you do not control: the key IS
# the service identity.
#
# Usage:  ./make_vanity.sh [output-dir]     (default: ./keys)
set -eu

OUT="${1:-keys}"
FILTER="${AITD_FILTER:-alone}"   # 5 chars = minutes; 6+ chars = hours
mkdir -p "$OUT"
chmod 700 "$OUT"

echo "searching for an onion address starting with: $FILTER"
echo "(stop mkp224o with Ctrl+C once you like a candidate)"
mkp224o -d "$OUT" -n 1 "$FILTER"

FOUND=$(find "$OUT" -maxdepth 1 -type d -name "${FILTER}*" | head -n 1)
if [ -z "$FOUND" ]; then
    echo "no candidate produced; rerun the script" >&2
    exit 1
fi
ADDR=$(basename "$FOUND")
echo
echo "found: $ADDR.onion"
echo
echo "add these lines to /etc/tor/torrc (adjust paths):"
cat <<EOF

HiddenServiceDir $(pwd)/$OUT/$ADDR/
HiddenServicePort 80 127.0.0.1:8000
# if the site runs on another port, change 8000 above AND set PORT:
#   PORT=8000 python3 app.py
EOF
echo
echo "then:  sudo systemctl reload tor"
echo "the hostname file contains the final address:"
echo "  cat $OUT/$ADDR/hostname"
echo
echo "keep the keys directory backed up OFFLINE; whoever holds it owns"
echo "the address. Never commit it to git (already gitignored)."
