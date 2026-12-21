#!/bin/bash
# lander-inode-guard.sh   prints ONE line when the landing host's free inodes on / drop under LANDER_INODE_MIN (default 1000000).
# 2026-12-21: free inodes fell 1.28M (09:40Z) -> 733K (11:40Z) -> 297K (12:40Z) and only a manual look noticed; at zero (06:08Z) the release failed.
# LANDER_DF_CMD overrides the probe (tests). A probe that fails prints a line too: a silent probe must never read as healthy.
set -euo pipefail
min=${LANDER_INODE_MIN:-1000000}
probe=${LANDER_DF_CMD:-ssh -i $HOME/.ssh/factory_lander_ed25519 -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=20 lander@91.99.42.179 df -i /}
rc=0; out=$($probe) || rc=$?
if [ "$rc" -ne 0 ]; then echo "LANDER INODE PROBE FAILED rc=$rc: cannot read the landing host's free inodes; check ssh to the lander"; exit 0; fi
free=$(printf '%s\n' "$out" | awk 'NR==2 {print $4}')
case "$free" in ''|*[!0-9]*) echo "LANDER INODE PROBE UNREADABLE: df output had no free-inode number: $(printf '%s' "$out" | tail -1 | cut -c1-80)"; exit 0;; esac
[ "$free" -ge "$min" ] || echo "LANDER FREE INODES $free < $min: at zero the release and every landing stop (06:08Z 2026-12-21); ask the founder for the cleanup yes (pklr-pkg-0-* in /tmp, foreman-ready) now"
exit 0
