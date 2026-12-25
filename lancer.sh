#!/bin/sh
# specdb - lance l'appli locale (macOS, Linux)
cd "$(dirname "$0")" && exec python3 -m specdb "$@"
