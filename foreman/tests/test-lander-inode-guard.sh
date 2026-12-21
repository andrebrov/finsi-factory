#!/bin/bash
set -euo pipefail
G="$(cd "$(dirname "$0")/.." && pwd)/lander-inode-guard.sh"; fail=0; T=$(mktemp -d)
mk() { { echo '#!/bin/bash'; echo 'echo "Filesystem Inodes IUsed IFree IUse Mounted"'; echo "echo \"/dev/x 100 1 $2 1 /\""; } > "$1"; }
mk $T/low 297155; mk $T/high 1500000
printf '#!/bin/bash\nexit 7\n' > $T/broken; printf '#!/bin/bash\necho garbage\n' > $T/garbage; chmod +x $T/*
o=$(LANDER_DF_CMD=$T/low bash "$G"); case "$o" in *"FREE INODES 297155"*) echo "ok fires under the threshold";; *) echo "FAIL no alarm at 297155: $o"; fail=1;; esac
o=$(LANDER_DF_CMD=$T/high bash "$G"); [ -z "$o" ] && echo "ok quiet above the threshold" || { echo "FAIL fired at 1.5M: $o"; fail=1; }
o=$(LANDER_DF_CMD=$T/broken bash "$G"); case "$o" in *"PROBE FAILED rc=7"*) echo "ok a failing probe is loud";; *) echo "FAIL failing probe was quiet: $o"; fail=1;; esac
o=$(LANDER_DF_CMD=$T/garbage bash "$G"); case "$o" in *"UNREADABLE"*) echo "ok unreadable output is loud";; *) echo "FAIL garbage read as healthy: $o"; fail=1;; esac
exit $fail
