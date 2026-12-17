#!/bin/bash
# Entry point for the original dial scripts and the configurator.
cd "${SDP_HOME:-$(dirname "$0")/..}" || exit 1
case "$OSTYPE" in
    msys*|cygwin*) exec python -m streamdeckpro.macro "$@" ;;
    *) exec python3 -m streamdeckpro.macro "$@" ;;
esac
