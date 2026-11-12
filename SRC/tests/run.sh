#!/usr/bin/env bash
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# THE BIM SUITE IN ITS OWN PINNED ENVIRONMENT (ROAD-3735) — IFC tests included, never skipped.
#
#   PODS/POD.database/DATABASE.server.BIM/SRC/tests/run.sh            the whole suite (two venvs)
#   PODS/POD.database/DATABASE.server.BIM/SRC/tests/run.sh test_ifc_oracle test_ifc_vendored
#
# Builds (once, and again whenever its requirements file changes) two git-ignored venvs beside SRC/:
#   .venv-test   tests/requirements-test.txt    — ifcopenshell / ifctester / pytest, exact pins
#   .venv-ifcfm  workers/ifcfm/requirements.txt — the COBie worker's matched 0.8.5 pair, the image's own pins
# and runs tests/run.py in them, which FAILS when a test skips for want of the IFC toolchain (a skip is
# not a pass). APK_BIM_TEST_VENVS moves the venvs; PYTHON picks the interpreter (default python3).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENVS="${APK_BIM_TEST_VENVS:-$SRC}"
PY="${PYTHON:-python3}"
COBIE=(test_cobie_worker test_cobie_route)

venv() {   # venv <dir> <requirements> — (re)build when the requirements' hash changed
  local dir="$1" req="$2" want have
  want="$(sha256sum "$req" | cut -d' ' -f1)"
  have="$(cat "$dir/.requirements.sha256" 2>/dev/null || true)"
  if [[ "$want" != "$have" ]]; then
    echo "run.sh: building $dir from ${req#$SRC/}" >&2
    rm -rf "$dir"
    "$PY" -m venv "$dir"
    "$dir/bin/pip" install --quiet --disable-pip-version-check -r "$req"
    echo "$want" > "$dir/.requirements.sha256"
  fi
}

cd "$SRC"
venv "$VENVS/.venv-test" "$SRC/tests/requirements-test.txt"
venv "$VENVS/.venv-ifcfm" "$SRC/workers/ifcfm/requirements.txt"

if [[ $# -gt 0 ]]; then   # named modules: the COBie ones in the worker's venv, the rest in the test venv
  main=() cobie=()
  for m in "$@"; do [[ " ${COBIE[*]} " == *" $m "* ]] && cobie+=("$m") || main+=("$m"); done
  rc=0
  [[ ${#main[@]} -gt 0 ]] && { "$VENVS/.venv-test/bin/python" tests/run.py "${main[@]}" || rc=1; }
  [[ ${#cobie[@]} -gt 0 ]] && { "$VENVS/.venv-ifcfm/bin/python" tests/run.py "${cobie[@]}" || rc=1; }
  exit $rc
fi
rc=0
"$VENVS/.venv-test/bin/python" tests/run.py $(printf -- '--except %s ' "${COBIE[@]}") || rc=1
"$VENVS/.venv-ifcfm/bin/python" tests/run.py "${COBIE[@]}" || rc=1
exit $rc
